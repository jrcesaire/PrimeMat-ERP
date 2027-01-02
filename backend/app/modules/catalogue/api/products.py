"""
Endpoints API du module Catalogue — produits, catégories, unités, tôles BAC.
"""
from __future__ import annotations

import logging
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response, UploadFile, status
from sqlalchemy import func, or_, select

from app.api.deps import SessionDep
from app.core.dependencies.auth import get_current_active_user
from app.core.dependencies.permissions import require_permission
from app.core.models.user import User
from app.core.services.copy_on_write import (
    ensure_local_copy,
    hide_overridden,
    local_override,
    overridden_socle_ids,
    restore_group_version,
)
from app.core.services.record_lifecycle import (
    EVERYWHERE,
    RecordInUse,
    RecordLifecycle,
    SharedRecordReadOnly,
    http_detail,
)
from app.core.storage import storage
from app.core.tenant import get_current_agency
from app.shared.file_import import read_rows_from_bytes
from app.modules.catalogue.models.variant import (
    ProductProperty,
)
from app.modules.catalogue.models.product import (
    Product,
    ProductCategory,
    ProductUnit,
    UnitConversion,
)
from app.modules.catalogue.models.bac import BACSheet, BACCut
from app.modules.catalogue.schemas import (
    ProductCreate,
    ProductRead,
    ProductUpdate,
    ProductCategoryCreate,
    ProductCategoryRead,
    ProductUnitCreate,
    ProductUnitRead,
    ProductUnitUpdate,
    UnitConversionCreate,
    UnitConversionRead,
    BACSheetCreate,
    BACSheetRead,
    BACCutCreate,
    PropertyCreate,
    PropertyRead,
    PropertyUpdate,
    PropertyValueCreate,
    PropertyValueRead,
    PropertyValueUpdate,
    ProductAttributesUpdate,
    AttributeRead,
    ProductTaxRead,
    ProductRelatedRead,
    ProductPriceLineRead,
    ProductSupplierRead,
    VariantGenerate,
    VariantRead,
    VariantUpdate,
)
from app.modules.catalogue.services.product_service import CatalogueService
from app.modules.catalogue.services.product_image import (
    OUTPUT_CONTENT_TYPE,
    OUTPUT_EXTENSION,
    normalize_product_image,
)
from app.modules.catalogue.services.export_service import CatalogueExportService
from app.modules.catalogue.services.import_service import CatalogueImportService
from app.modules.catalogue.services.product_agency_service import (
    not_disabled_by_agency,
)
from app.shared.file_export import export_response
from app.shared.pagination import Limit, set_total_count, Skip
from app.shared.query import apply_sort, count_query

logger = logging.getLogger(__name__)

router = APIRouter()

#: ``Product.status`` d'un produit retiré des listes de choix.
ARCHIVED = "archived"


@router.get("/products", response_model=list[ProductRead])
async def list_products(
    session: SessionDep,
    response: Response,
    skip: Skip = 0,
    limit: Limit = 100,
    search: str | None = None,
    category_id: int | None = None,
    archived: bool | None = None,
    sort: Literal["name", "reference", "selling_price"] | None = None,
    order: Literal["asc", "desc"] = "asc",
    _: User = Depends(require_permission("product", "view")),
):
    """Produits paginés (total dans ``X-Total-Count``), filtrables et triables.

    ``archived`` absent : tous les produits, pour retrouver le nom d'un article
    sur un ancien document. Les écrans de choix écartent les archivés.
    """
    filters = []
    if search:
        like = f"%{search}%"
        filters.append(or_(Product.name.ilike(like), Product.reference.ilike(like)))
    if category_id is not None:
        filters.append(Product.category_id == category_id)
    if archived is not None:
        is_archived = Product.status == ARCHIVED
        filters.append(is_archived if archived else ~is_archived)
    # T-6.5 : un produit retiré de l'établissement n'apparaît **nulle part**
    # (catalogue, grille du PoS, sélecteurs de devis/commande). Le filtre est un
    # NOT EXISTS explicite : pas de jointure imposée à toutes les requêtes.
    availability = not_disabled_by_agency(get_current_agency())
    if availability is not None:
        filters.append(availability)

    stmt = apply_sort(
        select(Product).where(*filters),
        {
            "name": Product.name,
            "reference": Product.reference,
            "selling_price": Product.selling_price,
        },
        sort,
        order,
        default_column=Product.name,
    )
    result = await session.execute(stmt.offset(skip).limit(limit))
    products = list(result.scalars().all())
    # Socle surchargeable (D-06) : la version groupe est masquée au profit de
    # la version locale lorsqu'elle existe.
    agency_id = get_current_agency()
    if agency_id is not None:
        products = hide_overridden(
            products, await overridden_socle_ids(session, Product, agency_id)
        )
    total = await session.scalar(count_query(select(Product.id).where(*filters)))
    set_total_count(response, total or 0)
    return products


# Déclaré AVANT /products/{product_id} : sinon « export » serait capturé
# comme identifiant et renverrait 422.
@router.get("/products/export")
async def export_products(
    session: SessionDep,
    format: str = "xlsx",
    template: bool = False,
    _: User = Depends(require_permission("product", "view")),
):
    """Export Excel / CSV du catalogue (aller‑retour avec l'import).

    - ``format`` : ``xlsx`` (défaut) ou ``csv`` ;
    - ``template=1`` : en‑têtes seuls → modèle vierge à remplir.
    """
    headers, rows = await CatalogueExportService(session).products(
        include_rows=not template
    )
    return export_response(format, "Produits", headers, rows)


@router.get("/products/lookup")
async def lookup_product_by_code(
    session: SessionDep,
    code: str,
    _: User = Depends(require_permission("product", "view")),
):
    """Recherche par scan : code-barres exact, sinon reference.

    Renvoie ``{"found": true, "product": ...}`` ou ``{"found": false}``. Un
    produit retiré de l'établissement est **introuvable** (R-41), mais la
    réponse le dit (`disabled: true`) : le vendeur doit comprendre pourquoi le
    scan échoue, pas croire à une erreur de saisie.
    """
    clean = (code or "").strip()
    if not clean:
        return {"found": False, "code": clean}

    match = or_(Product.barcode == clean, Product.reference == clean)
    agency_id = get_current_agency()
    availability = not_disabled_by_agency(agency_id)

    stmt = select(Product).where(match)
    if availability is not None:
        stmt = stmt.where(availability)
    product = (await session.execute(stmt.limit(1))).scalar_one_or_none()
    if product is not None and product.status == ARCHIVED:
        return {
            "found": False, "code": clean, "disabled": True,
            "message": "Produit archivé.",
        }
    if product is not None:
        return {"found": True, "product": product}

    if availability is not None:
        hidden = (
            await session.execute(select(Product.id).where(match).limit(1))
        ).scalar_one_or_none()
        if hidden is not None:
            return {
                "found": False,
                "code": clean,
                "disabled": True,
                "message": "Produit désactivé pour cet établissement.",
            }
    return {"found": False, "code": clean}


@router.post("/products", response_model=ProductRead, status_code=status.HTTP_201_CREATED)
async def create_product(
    session: SessionDep,
    body: ProductCreate,
    _: User = Depends(require_permission("product", "create")),
):
    service = CatalogueService(session)
    try:
        return await service.create_product(body)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/products/{product_id}", response_model=ProductRead)
async def get_product(
    session: SessionDep,
    product_id: int,
    _: User = Depends(require_permission("product", "view")),
):
    service = CatalogueService(session)
    product = await service.get_product(product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Produit introuvable")

    # Surcharge locale : c'est elle que l'établissement doit voir (D-06).
    agency_id = get_current_agency()
    if agency_id is not None:
        root_id = product.override_of_id or product.id
        override = await local_override(session, Product, root_id, agency_id)
        if override is not None:
            product = override
    return product


@router.post(
    "/products/{product_id}/override",
    response_model=ProductRead,
    status_code=status.HTTP_201_CREATED,
)
async def override_product(
    session: SessionDep,
    product_id: int,
    _: User = Depends(require_permission("product", "edit")),
):
    """Crée (ou retourne) la version locale d'un produit du socle (D-06)."""
    agency_id = get_current_agency()
    if agency_id is None:
        raise HTTPException(
            status_code=400,
            detail="Aucun établissement actif : impossible de personnaliser",
        )
    service = CatalogueService(session)
    product = await service.get_product(product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Produit introuvable")

    copy = await ensure_local_copy(session, Product, product, agency_id)
    await session.commit()
    await session.refresh(copy)
    return copy


@router.delete(
    "/products/{product_id}/override", status_code=status.HTTP_204_NO_CONTENT
)
async def restore_product(
    session: SessionDep,
    product_id: int,
    _: User = Depends(require_permission("product", "edit")),
):
    """« Rétablir la version groupe » : supprime la surcharge locale."""
    agency_id = get_current_agency()
    if agency_id is None:
        raise HTTPException(status_code=400, detail="Aucun établissement actif")

    service = CatalogueService(session)
    product = await service.get_product(product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Produit introuvable")

    root_id = product.override_of_id or product.id
    if not await restore_group_version(session, Product, root_id, agency_id):
        raise HTTPException(
            status_code=404, detail="Aucune personnalisation à rétablir"
        )
    await session.commit()
    return None
@router.get("/products/{product_id}/qr.png")
async def product_qr_png(
    session: SessionDep,
    product_id: int,
    _: User = Depends(require_permission("product", "view")),
):
    """Etiquette QR du produit (encod barcode sinon reference)."""
    import io

    import qrcode
    from fastapi.responses import Response

    product = await session.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Produit introuvable")
    content = product.barcode or product.reference or str(product.id)
    img = qrcode.make(content)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return Response(content=buf.getvalue(), media_type="image/png")


@router.post("/products/{product_id}/image", response_model=ProductRead)
async def upload_product_image(
    session: SessionDep,
    product_id: int,
    file: UploadFile,
    _: User = Depends(require_permission("product", "edit")),
):
    """Téléverse l'image principale du produit (JPEG, PNG ou WebP, ≤ 5 Mo).

    L'image est réencodée en WebP (côté max 1200 px) avant stockage : le format
    réel est vérifié, les métadonnées EXIF sont neutralisées. L'ancienne image
    est supprimée du stockage pour ne pas accumuler d'orphelins.
    """
    product = await session.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Produit introuvable")

    try:
        data = normalize_product_image(await file.read())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    previous_key = product.image_key
    key = f"products/{product_id}/{uuid4().hex}.{OUTPUT_EXTENSION}"
    await storage.upload(data, key, ContentType=OUTPUT_CONTENT_TYPE)

    updated = await CatalogueService(session).set_product_image(
        product_id, key, OUTPUT_CONTENT_TYPE
    )
    if previous_key and previous_key != key:
        try:
            await storage.delete(previous_key)
        except Exception:  # noqa: BLE001 — orphelin de stockage, sans impact métier
            logger.warning("Ancienne image non supprimée : %s", previous_key)
    return updated


@router.get("/products/{product_id}/image")
async def get_product_image(
    session: SessionDep,
    product_id: int,
    _: User = Depends(require_permission("product", "view")),
):
    """Sert l'image principale du produit (flux binaire authentifié)."""
    product = await session.get(Product, product_id)
    if product is None or not product.image_key:
        raise HTTPException(status_code=404, detail="Image introuvable")

    try:
        data = await storage.download(product.image_key)
    except (FileNotFoundError, OSError):
        logger.warning("Fichier image absent du stockage : %s", product.image_key)
        raise HTTPException(status_code=404, detail="Image introuvable")

    return Response(
        content=data,
        media_type=product.image_content_type or OUTPUT_CONTENT_TYPE,
        headers={"Cache-Control": "private, max-age=604800, immutable"},
    )


@router.delete("/products/{product_id}/image", status_code=status.HTTP_204_NO_CONTENT)
async def delete_product_image(
    session: SessionDep,
    product_id: int,
    _: User = Depends(require_permission("product", "edit")),
):
    """Retire l'image principale du produit et supprime le fichier stocké."""
    product = await session.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Produit introuvable")

    key = product.image_key
    await CatalogueService(session).clear_product_image(product_id)
    if key:
        try:
            await storage.delete(key)
        except Exception:  # noqa: BLE001 — orphelin de stockage, sans impact métier
            logger.warning("Image non supprimée du stockage : %s", key)
    return None


@router.put("/products/{product_id}", response_model=ProductRead)
async def update_product(
    session: SessionDep,
    product_id: int,
    body: ProductUpdate,
    _: User = Depends(require_permission("product", "edit")),
):
    """Met à jour un produit — **copy-on-write** sur une ligne du socle (D-06)."""
    service = CatalogueService(session)
    product = await service.get_product(product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Produit introuvable")

    agency_id = get_current_agency()
    target_id = product.id
    if agency_id is not None and product.agency_id is None:
        copy = await ensure_local_copy(session, Product, product, agency_id)
        target_id = copy.id

    try:
        updated = await service.update_product(target_id, body)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if updated is None:
        raise HTTPException(status_code=404, detail="Produit introuvable")
    return updated


@router.delete("/products/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_product(
    session: SessionDep,
    product_id: int,
    user: User = Depends(require_permission("product", "delete")),
):
    """Supprime un produit qui n'a jamais servi (409 ``record_in_use`` sinon).

    Le superadministrateur le supprime pour tous les établissements.
    """
    product = await session.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Produit introuvable")
    try:
        deleted = await RecordLifecycle(session, user).delete(product)
    except (RecordInUse, SharedRecordReadOnly) as exc:
        raise HTTPException(status_code=409, detail=http_detail(exc)) from exc
    for image_key in {row.image_key for row in deleted if row.image_key}:
        # Une version locale partage la photo de la fiche du groupe.
        still_used = await session.scalar(
            select(func.count()).select_from(Product)
            .where(Product.image_key == image_key)
            .execution_options(**EVERYWHERE)
        )
        if still_used:
            continue
        try:
            await storage.delete(image_key)
        except Exception:  # noqa: BLE001 — fichier déjà absent
            logger.warning("Image non supprimée du stockage : %s", image_key)
    return None


@router.post("/products/{product_id}/archive", response_model=ProductRead)
@router.post("/products/{product_id}/unarchive", response_model=ProductRead)
async def archive_product(
    session: SessionDep,
    request: Request,
    product_id: int,
    user: User = Depends(require_permission("product", "delete")),
):
    """Retire un produit des listes de choix, ou l'y remet."""
    product = await session.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Produit introuvable")
    try:
        return await RecordLifecycle(session, user).set_archived(
            product, request.url.path.endswith("/archive")
        )
    except SharedRecordReadOnly as exc:
        raise HTTPException(status_code=409, detail=http_detail(exc)) from exc


# ------------------------------------------------------------------ #
# Catégories
# ------------------------------------------------------------------ #
@router.get("/categories", response_model=list[ProductCategoryRead])
async def list_categories(
    session: SessionDep,
    _: User = Depends(require_permission("product", "view")),
):
    """Catégories — lisibles par tout profil autorisé à voir les produits."""
    result = await session.execute(
        select(ProductCategory).order_by(ProductCategory.id)
    )
    return list(result.scalars().all())


@router.get("/categories/usage")
async def category_usage(
    session: SessionDep,
    _: User = Depends(require_permission("product", "view")),
):
    """Nombre de produits par catégorie — sert à classer les plus utilisées au PoS."""
    rows = await session.execute(
        select(Product.category_id, func.count(Product.id))
        .where(Product.category_id.is_not(None))
        .group_by(Product.category_id)
    )
    return [
        {"category_id": category_id, "count": int(count)}
        for category_id, count in rows.all()
    ]


@router.get("/categories/tree")
async def get_category_tree(
    session: SessionDep,
    _: User = Depends(require_permission("product", "view")),
):
    """Arborescence des catégories avec mode de vente effectif résolu.

    - ``resolved_sale_mode`` : mode hérité (unit/length/dual)
    - ``sells_by_length`` : vrai si vente au mètre linéaire possible
    """
    service = CatalogueService(session)
    return await service.build_category_tree()


@router.post("/categories", response_model=ProductCategoryRead, status_code=status.HTTP_201_CREATED)
async def create_category(
    session: SessionDep,
    body: ProductCategoryCreate,
    user: User = Depends(require_permission("category", "create")),
):
    category = ProductCategory(**body.model_dump(), company_id=user.company_id)
    session.add(category)
    await session.commit()
    await session.refresh(category)
    return category


@router.put(
    "/categories/{category_id}",
    response_model=ProductCategoryRead,
)
async def update_category(
    session: SessionDep,
    category_id: int,
    body: ProductCategoryCreate,
    _: User = Depends(require_permission("category", "edit")),
):
    category = await session.get(ProductCategory, category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="Catégorie introuvable")
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(category, field, value)
    await session.commit()
    await session.refresh(category)
    return category


@router.delete(
    "/categories/{category_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_category(
    session: SessionDep,
    category_id: int,
    _: User = Depends(require_permission("category", "delete")),
):
    category = await session.get(ProductCategory, category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="Catégorie introuvable")
    await session.delete(category)
    await session.commit()
    return None


# ------------------------------------------------------------------ #
# Unités
# ------------------------------------------------------------------ #
@router.get("/units", response_model=list[ProductUnitRead])
async def list_units(
    session: SessionDep,
    user: User = Depends(require_permission("product", "view")),
):
    """Unités de mesure de l'entreprise (référentiel lisible avec le catalogue)."""
    stmt = select(ProductUnit).order_by(ProductUnit.id)
    if user.company_id:
        stmt = stmt.where(ProductUnit.company_id == user.company_id)
    result = await session.execute(stmt)
    return list(result.scalars().all())


@router.post("/units", response_model=ProductUnitRead, status_code=status.HTTP_201_CREATED)
async def create_unit(
    session: SessionDep,
    body: ProductUnitCreate,
    user: User = Depends(require_permission("unit", "create")),
):
    """Crée une unité de mesure (code unique par entreprise)."""
    code = (body.code or "").strip().upper()
    name = (body.name or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Le nom de l'unité est obligatoire")
    if not code:
        raise HTTPException(status_code=400, detail="Le code de l'unité est obligatoire")

    duplicate = (
        await session.execute(
            select(ProductUnit).where(
                ProductUnit.code == code,
                ProductUnit.company_id == user.company_id,
            )
        )
    ).scalars().first()
    if duplicate is not None:
        raise HTTPException(
            status_code=400,
            detail=f"Le code « {code} » est déjà utilisé par l'unité {duplicate.name}",
        )

    unit = ProductUnit(
        name=name,
        code=code,
        symbol=(body.symbol or "").strip() or None,
        company_id=user.company_id,
    )
    session.add(unit)
    await session.commit()
    await session.refresh(unit)
    return unit


@router.put("/units/{unit_id}", response_model=ProductUnitRead)
async def update_unit(
    session: SessionDep,
    unit_id: int,
    body: ProductUnitUpdate,
    user: User = Depends(require_permission("unit", "edit")),
):
    """Modifie une unité de mesure (nom, code, symbole, activation)."""
    unit = await session.get(ProductUnit, unit_id)
    if unit is None or (user.company_id and unit.company_id != user.company_id):
        raise HTTPException(status_code=404, detail="Unité introuvable")

    payload = body.model_dump(exclude_unset=True)
    if "name" in payload:
        name = (payload["name"] or "").strip()
        if not name:
            raise HTTPException(
                status_code=400, detail="Le nom de l'unité est obligatoire"
            )
        payload["name"] = name
    if "code" in payload:
        code = (payload["code"] or "").strip().upper()
        if not code:
            raise HTTPException(
                status_code=400, detail="Le code de l'unité est obligatoire"
            )
        duplicate = (
            await session.execute(
                select(ProductUnit).where(
                    ProductUnit.code == code,
                    ProductUnit.id != unit_id,
                    ProductUnit.company_id == unit.company_id,
                )
            )
        ).scalars().first()
        if duplicate is not None:
            raise HTTPException(
                status_code=400,
                detail=f"Le code « {code} » est déjà utilisé par l'unité {duplicate.name}",
            )
        payload["code"] = code
    if "symbol" in payload:
        payload["symbol"] = (payload["symbol"] or "").strip() or None

    for field, value in payload.items():
        setattr(unit, field, value)
    await session.commit()
    await session.refresh(unit)
    return unit


@router.delete("/units/{unit_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_unit(
    session: SessionDep,
    unit_id: int,
    user: User = Depends(require_permission("unit", "edit")),
):
    """Supprime une unité non utilisée par un produit ou une conversion."""
    unit = await session.get(ProductUnit, unit_id)
    if unit is None or (user.company_id and unit.company_id != user.company_id):
        raise HTTPException(status_code=404, detail="Unité introuvable")

    product_count = await session.scalar(
        select(func.count(Product.id)).where(
            or_(Product.sale_unit_id == unit_id, Product.purchase_unit_id == unit_id)
        )
    )
    conversion_count = await session.scalar(
        select(func.count(UnitConversion.id)).where(
            or_(
                UnitConversion.from_unit_id == unit_id,
                UnitConversion.to_unit_id == unit_id,
            )
        )
    )
    if (product_count or 0) > 0 or (conversion_count or 0) > 0:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Unité utilisée par {product_count or 0} produit(s) et "
                f"{conversion_count or 0} conversion(s) : désactivez-la plutôt "
                "que de la supprimer."
            ),
        )

    await session.delete(unit)
    await session.commit()
    return None


@router.get("/units/conversions", response_model=list[UnitConversionRead])
async def list_conversions(
    session: SessionDep,
    _: User = Depends(require_permission("unit", "view")),
):
    result = await session.execute(select(UnitConversion).order_by(UnitConversion.id))
    return list(result.scalars().all())


@router.post("/units/conversions", response_model=UnitConversionRead, status_code=status.HTTP_201_CREATED)
async def create_conversion(
    session: SessionDep,
    body: UnitConversionCreate,
    user: User = Depends(require_permission("unit", "create")),
):
    if body.factor <= 0:
        raise HTTPException(status_code=400, detail="Le facteur doit être positif")
    if body.from_unit_id == body.to_unit_id:
        raise HTTPException(
            status_code=400, detail="Les unités source et cible doivent différer"
        )
    conv = UnitConversion(**body.model_dump(), company_id=user.company_id)
    session.add(conv)
    await session.commit()
    await session.refresh(conv)
    return conv
# ------------------------------------------------------------------ #
# Tôles BAC
# ------------------------------------------------------------------ #
@router.post("/bac-sheets", response_model=BACSheetRead, status_code=status.HTTP_201_CREATED)
async def create_bac_sheet(
    session: SessionDep,
    body: BACSheetCreate,
    _: User = Depends(require_permission("product", "edit")),
):
    service = CatalogueService(session)
    return await service.create_bac_sheet(body)


@router.get("/bac-sheets/{sheet_id}", response_model=BACSheetRead)
async def get_bac_sheet(
    session: SessionDep,
    sheet_id: int,
    _: User = Depends(require_permission("product", "view")),
):
    service = CatalogueService(session)
    sheet = await service.get_bac_sheet(sheet_id)
    if sheet is None:
        raise HTTPException(status_code=404, detail="Tôle BAC introuvable")
    return sheet


@router.post("/bac-sheets/{sheet_id}/cuts", status_code=status.HTTP_201_CREATED)
async def add_bac_cut(
    session: SessionDep,
    sheet_id: int,
    body: BACCutCreate,
    _: User = Depends(require_permission("product", "edit")),
):
    service = CatalogueService(session)
    cut = await service.add_bac_cut(sheet_id, body.model_dump())
    if cut is None:
        raise HTTPException(status_code=404, detail="Tôle BAC introuvable")
    return cut


@router.delete("/bac-sheets/cuts/{cut_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_bac_cut(
    session: SessionDep,
    cut_id: int,
    _: User = Depends(require_permission("product", "edit")),
):
    service = CatalogueService(session)
    if not await service.delete_bac_cut(cut_id):
        raise HTTPException(status_code=404, detail="Coupe BAC introuvable")
    return None


# ------------------------------------------------------------------ #
# Import en masse (Excel / CSV)
# ------------------------------------------------------------------ #
@router.post("/products/import")
async def import_products(
    file: UploadFile,
    session: SessionDep,
    user: User = Depends(require_permission("product", "create")),
):
    """Import de produits depuis un fichier .xlsx ou .csv.

    Colonnes attendues (première ligne d'en-têtes) ::
        reference | nom | categorie | prix_achat | prix_vente | prix_ml
        | unite | vente_au_metre (oui/non) | marque | code_barre

    Ré-import idempotent : les produits existants (même référence) sont
    mis à jour. Les catégories/unités inconnues sont créées.
    """
    content = await file.read()
    rows = read_rows_from_bytes(file.filename or "import.csv", content)
    service = CatalogueImportService(session, company_id=user.company_id)
    return await service.import_products(rows)

# ------------------------------------------------------------------ #
# Variantes de produits — propriétés, valeurs, génération
# ------------------------------------------------------------------ #
@router.get("/properties", response_model=list[PropertyRead])
async def list_properties(
    session: SessionDep,
    user: User = Depends(require_permission("product", "view")),
):
    stmt = select(ProductProperty).order_by(
        ProductProperty.position, ProductProperty.id
    )
    if user.company_id:
        stmt = stmt.where(ProductProperty.company_id == user.company_id)
    result = await session.execute(stmt)
    return list(result.scalars().all())


@router.post("/properties", response_model=PropertyRead, status_code=status.HTTP_201_CREATED)
async def create_property(
    session: SessionDep,
    body: PropertyCreate,
    user: User = Depends(require_permission("product", "create")),
):
    service = CatalogueService(session)
    try:
        return await service.create_property(body, company_id=user.company_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.put("/properties/{property_id}", response_model=PropertyRead)
async def update_property(
    session: SessionDep,
    property_id: int,
    body: PropertyUpdate,
    _: User = Depends(require_permission("product", "edit")),
):
    """Renomme, réordonne ou désactive une propriété de la bibliothèque."""
    service = CatalogueService(session)
    try:
        prop = await service.update_property(
            property_id, body.model_dump(exclude_unset=True)
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if prop is None:
        raise HTTPException(status_code=404, detail="Propriété introuvable")
    return prop


@router.delete("/properties/{property_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_property(
    session: SessionDep,
    property_id: int,
    _: User = Depends(require_permission("product", "delete")),
):
    service = CatalogueService(session)
    if not await service.delete_property(property_id):
        raise HTTPException(status_code=404, detail="Propriété introuvable")
    return None


@router.post(
    "/properties/{property_id}/values",
    response_model=PropertyValueRead,
    status_code=status.HTTP_201_CREATED,
)
async def add_property_value(
    session: SessionDep,
    property_id: int,
    body: PropertyValueCreate,
    _: User = Depends(require_permission("product", "edit")),
):
    service = CatalogueService(session)
    try:
        value = await service.add_property_value(property_id, body)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if value is None:
        raise HTTPException(status_code=404, detail="Propriété introuvable")
    return value


@router.delete("/properties/{property_id}/values/{value_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_property_value(
    session: SessionDep,
    property_id: int,
    value_id: int,
    _: User = Depends(require_permission("product", "edit")),
):
    service = CatalogueService(session)
    if not await service.delete_property_value(value_id):
        raise HTTPException(status_code=404, detail="Valeur introuvable")
    return None


@router.get("/products/{product_id}/variants", response_model=list[VariantRead])
async def list_variants(
    session: SessionDep,
    product_id: int,
    _: User = Depends(require_permission("product", "view")),
):
    service = CatalogueService(session)
    return await service.list_variants(product_id)


@router.get("/products/{product_id}/attributes", response_model=list[AttributeRead])
async def product_attributes(
    session: SessionDep,
    product_id: int,
    _: User = Depends(require_permission("product", "view")),
):
    """Attributs **déclarés** du produit, avec les écarts de prix par valeur.

    Un produit sans attribut déclaré renvoie une liste vide : il n'expose donc
    aucune case à cocher en ligne de devis, conformément à la règle « pas
    d'attributs par défaut ».
    """
    service = CatalogueService(session)
    return await service.product_attributes(product_id)


@router.get("/products/{product_id}/taxes", response_model=list[ProductTaxRead])
async def product_taxes(
    session: SessionDep,
    product_id: int,
    _: User = Depends(require_permission("product", "view")),
):
    """Taxes de vente et d'achat liées au produit."""
    return await CatalogueService(session).list_product_taxes(product_id)


@router.get("/products/{product_id}/related", response_model=list[ProductRelatedRead])
async def product_related(
    session: SessionDep,
    product_id: int,
    _: User = Depends(require_permission("product", "view")),
):
    """Produits optionnels, accessoires et alternatives."""
    return await CatalogueService(session).list_product_related(product_id)


@router.get(
    "/products/{product_id}/price-lines", response_model=list[ProductPriceLineRead]
)
async def product_price_lines(
    session: SessionDep,
    product_id: int,
    _: User = Depends(require_permission("product", "view")),
):
    """Lignes de liste de prix du produit."""
    return await CatalogueService(session).list_product_price_lines(product_id)


@router.get(
    "/products/{product_id}/suppliers", response_model=list[ProductSupplierRead]
)
async def product_suppliers(
    session: SessionDep,
    product_id: int,
    _: User = Depends(require_permission("product", "view")),
):
    """Fournisseurs du produit (quantité, unité, prix, délai)."""
    return await CatalogueService(session).list_product_suppliers(product_id)


@router.put("/products/{product_id}/attributes", response_model=list[AttributeRead])
async def set_product_attributes(
    session: SessionDep,
    product_id: int,
    body: ProductAttributesUpdate,
    _: User = Depends(require_permission("product", "edit")),
):
    """Déclare les axes de variation autorisés sur le produit."""
    service = CatalogueService(session)
    try:
        if body.attributes is not None:
            return await service.set_product_attribute_inputs(
                product_id, body.attributes
            )
        return await service.set_product_properties(product_id, body.property_ids)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.patch("/properties/values/{value_id}", response_model=PropertyValueRead)
async def update_property_value(
    session: SessionDep,
    value_id: int,
    body: PropertyValueUpdate,
    _: User = Depends(require_permission("product", "edit")),
):
    """Règle le libellé et les écarts de prix d'une valeur d'attribut."""
    service = CatalogueService(session)
    try:
        value = await service.update_property_value(
            value_id, body.model_dump(exclude_unset=True)
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if value is None:
        raise HTTPException(status_code=404, detail="Valeur introuvable")
    return value


@router.post("/products/{product_id}/variants/generate", response_model=list[VariantRead])
async def generate_variants(
    session: SessionDep,
    product_id: int,
    body: VariantGenerate,
    _: User = Depends(require_permission("product", "edit")),
):
    """Génère les variantes (produit cartésien des valeurs choisies)."""
    service = CatalogueService(session)
    try:
        return await service.generate_variants(product_id, body)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.patch("/variants/{variant_id}", response_model=VariantRead)
async def update_variant(
    session: SessionDep,
    variant_id: int,
    body: VariantUpdate,
    _: User = Depends(require_permission("product", "edit")),
):
    service = CatalogueService(session)
    variant = await service.update_variant(variant_id, body)
    if variant is None:
        raise HTTPException(status_code=404, detail="Variante introuvable")
    return variant


@router.delete("/variants/{variant_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_variant(
    session: SessionDep,
    variant_id: int,
    _: User = Depends(require_permission("product", "delete")),
):
    service = CatalogueService(session)
    if not await service.delete_variant(variant_id):
        raise HTTPException(status_code=404, detail="Variante introuvable")
    return None
