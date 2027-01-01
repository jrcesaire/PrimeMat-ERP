"""
Images d'arrière-plan de l'interface (affichage « Atelier »).

Chaque entreprise a sa bibliothèque : la liste tient dans un paramètre JSON, les
fichiers dans le stockage. Une image est toujours **réencodée** en WebP :

- ``full`` : le fond de page ;
- ``blur`` : la même, petite et floutée, montrée à travers les cartes. Le flou
  est calculé une fois ici plutôt qu'en continu par le navigateur ;
- ``thumb`` : la vignette des Paramètres.

``dark`` et ``light`` (0-255) mesurent ses zones les plus sombres et les plus
claires : l'interface en déduit le voile nécessaire pour que le texte reste
lisible, quelle que soit la photo.
"""
from __future__ import annotations

import io
import json
import logging
from typing import Any
from uuid import uuid4

from PIL import Image, ImageFilter, ImageOps
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models.setting import Setting
from app.core.storage import storage
from app.core.tenant import INCLUDE_ALL_AGENCIES, INCLUDE_ALL_TENANTS

logger = logging.getLogger(__name__)

SETTING_KEY = "display_backgrounds"
MAX_BYTES = 8 * 1024 * 1024
MAX_PIXELS = 50_000_000
MAX_IMAGES = 12
FULL_SIDE = 2560
SMALL_SIDE = 480
ALLOWED_FORMATS = ("JPEG", "PNG", "WEBP")
VARIANTS = ("full", "blur", "thumb")


def _webp(image: Image.Image, quality: int) -> bytes:
    output = io.BytesIO()
    image.save(output, format="WEBP", quality=quality)
    return output.getvalue()


def _gray_level(red: int, green: int, blue: int) -> int:
    """Gris (0-255) de même luminance que la couleur, au sens des WCAG."""

    def linear(channel: int) -> float:
        value = channel / 255
        return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4

    luminance = 0.2126 * linear(red) + 0.7152 * linear(green) + 0.0722 * linear(blue)
    gray = luminance * 12.92 if luminance <= 0.0031308 else 1.055 * luminance ** (1 / 2.4) - 0.055
    return round(gray * 255)


def _luminance_range(image: Image.Image) -> tuple[int, int]:
    """Gris des zones les plus sombres et les plus claires, hors 2 % extrêmes."""
    sample = image.copy()
    sample.thumbnail((64, 64), Image.Resampling.BOX)
    data = sample.tobytes()
    levels = sorted(_gray_level(*data[i : i + 3]) for i in range(0, len(data), 3))
    margin = len(levels) // 50
    return levels[margin], levels[-1 - margin]


def prepare_background(raw: bytes) -> dict[str, Any]:
    """Valide l'image et produit ses versions. ``ValueError`` si refusée."""
    if not raw:
        raise ValueError("Le fichier image est vide")
    if len(raw) > MAX_BYTES:
        raise ValueError("L'image ne doit pas dépasser 8 Mo")
    try:
        with Image.open(io.BytesIO(raw), formats=ALLOWED_FORMATS) as source:
            # Dimensions lues avant décodage : un petit fichier peut décrire une
            # image gigantesque.
            if source.width * source.height > MAX_PIXELS:
                raise ValueError("L'image est trop grande (50 millions de pixels au plus)")
            image = ImageOps.exif_transpose(source)
            if image.has_transparency_data:
                rgba = image.convert("RGBA")
                image = Image.new("RGB", rgba.size, "white")
                image.paste(rgba, mask=rgba.getchannel("A"))
            else:
                image = image.convert("RGB")
    except ValueError:
        raise
    except Exception as exc:  # noqa: BLE001 — Pillow lève des erreurs variées
        raise ValueError("Le fichier n'est pas une image JPEG, PNG ou WebP valide") from exc

    image.thumbnail((FULL_SIDE, FULL_SIDE), Image.Resampling.LANCZOS)
    thumb = image.copy()
    thumb.thumbnail((SMALL_SIDE, SMALL_SIDE), Image.Resampling.LANCZOS)
    dark, light = _luminance_range(image)
    return {
        "full": _webp(image, 80),
        "blur": _webp(thumb.filter(ImageFilter.GaussianBlur(10)), 70),
        "thumb": _webp(thumb, 75),
        "dark": dark,
        "light": light,
    }


def _file_key(company_id: int | None, image_id: str, variant: str) -> str:
    return f"backgrounds/{company_id or 0}/{image_id}-{variant}.webp"


class DisplayBackgroundService:
    """Bibliothèque d'images d'une entreprise."""

    def __init__(self, session: AsyncSession, company_id: int | None):
        self.session = session
        self.company_id = company_id

    async def _row(self) -> Setting | None:
        # Portée exacte : les filtres automatiques masqueraient la règle
        # d'entreprise quand un établissement est actif.
        result = await self.session.execute(
            select(Setting)
            .where(
                Setting.key == SETTING_KEY,
                Setting.company_id == self.company_id,
                Setting.agency_id.is_(None),
            )
            .execution_options(**{INCLUDE_ALL_TENANTS: True, INCLUDE_ALL_AGENCIES: True})
        )
        return result.scalars().first()

    @staticmethod
    def _items(row: Setting | None) -> list[dict[str, Any]]:
        try:
            items = json.loads(row.value) if row else []
        except ValueError:
            return []
        return items if isinstance(items, list) else []

    async def images(self) -> list[dict[str, Any]]:
        return self._items(await self._row())

    async def _save(self, row: Setting | None, items: list[dict[str, Any]]) -> None:
        if row is None:
            row = Setting(
                key=SETTING_KEY,
                type="json",
                company_id=self.company_id,
                description="Images d'arrière-plan de l'interface",
            )
            self.session.add(row)
        row.value = json.dumps(items)
        await self.session.commit()

    async def add(self, raw: bytes) -> dict[str, Any]:
        row = await self._row()
        items = self._items(row)
        if len(items) >= MAX_IMAGES:
            raise ValueError(f"{MAX_IMAGES} images au plus : supprimez-en une d'abord")
        prepared = prepare_background(raw)
        item = {"id": uuid4().hex, "dark": prepared["dark"], "light": prepared["light"]}
        for variant in VARIANTS:
            await storage.upload(
                prepared[variant],
                _file_key(self.company_id, item["id"], variant),
                ContentType="image/webp",
            )
        await self._save(row, [*items, item])
        return item

    async def read(self, image_id: str, variant: str) -> bytes | None:
        """Contenu d'une image **de cette entreprise**, ``None`` si inconnue."""
        if variant not in VARIANTS or image_id not in {i.get("id") for i in await self.images()}:
            return None
        try:
            return await storage.download(_file_key(self.company_id, image_id, variant))
        except OSError:
            logger.warning("Arrière-plan absent du stockage : %s", image_id)
            return None

    async def delete(self, image_id: str) -> bool:
        row = await self._row()
        items = self._items(row)
        kept = [item for item in items if item.get("id") != image_id]
        if len(kept) == len(items):
            return False
        await self._save(row, kept)
        for variant in VARIANTS:
            try:
                await storage.delete(_file_key(self.company_id, image_id, variant))
            except Exception:  # noqa: BLE001 — orphelin de stockage, sans impact
                logger.warning("Arrière-plan non supprimé du stockage : %s", image_id)
        return True
