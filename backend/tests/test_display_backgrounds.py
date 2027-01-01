"""Images d'arrière-plan : réencodage, mesure, cloisonnement par entreprise."""
from __future__ import annotations

import asyncio
import io

import pytest
from PIL import Image
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.database import Base
from app.core.models.company import Agency, Company
from app.core.models.setting import Setting
from app.core.services import display_backgrounds as module
from app.core.services.display_backgrounds import (
    DisplayBackgroundService,
    prepare_background,
)
from app.core.storage.local import LocalStorage
from app.core.tenant import (
    reset_tenant_context,
    set_current_agency,
    set_current_company,
)


def _image(size=(400, 300), color="#808080", image_format="JPEG", mode="RGB") -> bytes:
    output = io.BytesIO()
    Image.new(mode, size, color).save(output, format=image_format)
    return output.getvalue()


def test_reencode_et_borne_les_dimensions():
    prepared = prepare_background(_image((3200, 1600)))
    sizes = {}
    for variant in module.VARIANTS:
        with Image.open(io.BytesIO(prepared[variant])) as image:
            assert image.format == "WEBP"
            sizes[variant] = image.size
    assert sizes == {"full": (2560, 1280), "blur": (480, 240), "thumb": (480, 240)}


def test_mesure_les_zones_sombres_et_claires():
    image = Image.new("RGB", (400, 400), "black")
    image.paste("white", (200, 0, 400, 400))
    output = io.BytesIO()
    image.save(output, format="PNG")
    prepared = prepare_background(output.getvalue())
    assert (prepared["dark"], prepared["light"]) == (0, 255)

    # Luminance perçue, pas moyenne des canaux : un rouge vif n'est pas sombre.
    red = prepare_background(_image(color="#ff0000", image_format="PNG"))
    assert red["dark"] == red["light"] == 127


def test_transparence_posee_sur_du_blanc():
    raw = _image(color=(0, 0, 0, 0), image_format="PNG", mode="RGBA")
    assert prepare_background(raw)["dark"] == 255


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        (b"", "vide"),
        (b"<svg onload=alert(1)>", "n'est pas une image"),
        (_image(image_format="GIF"), "n'est pas une image"),
        (_image()[:200], "n'est pas une image"),
        (b"x" * (module.MAX_BYTES + 1), "8 Mo"),
    ],
    ids=["vide", "svg", "gif", "tronque", "trop-lourd"],
)
def test_refuse_les_fichiers_invalides(raw, message):
    with pytest.raises(ValueError, match=message):
        prepare_background(raw)


def test_refuse_une_image_gigantesque(monkeypatch):
    monkeypatch.setattr(module, "MAX_PIXELS", 1000)
    with pytest.raises(ValueError, match="trop grande"):
        prepare_background(_image())


def test_bibliotheque_par_entreprise(tmp_path, monkeypatch):
    monkeypatch.setattr(module, "storage", LocalStorage(str(tmp_path)))

    async def scenario():
        engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        tables = [Company.__table__, Agency.__table__, Setting.__table__]
        async with engine.begin() as connection:
            await connection.run_sync(
                lambda sync: Base.metadata.create_all(sync, tables=tables)
            )
        try:
            async with async_sessionmaker(engine, expire_on_commit=False)() as session:
                first, second = Company(name="A", code="A"), Company(name="B", code="B")
                session.add_all([first, second])
                await session.flush()
                agency = Agency(company_id=first.id, name="Siège", short_code="AZG")
                session.add(agency)
                await session.commit()

                # Un établissement actif ne doit ni masquer ni dupliquer la liste.
                set_current_company(first.id)
                set_current_agency(agency.id)
                mine = DisplayBackgroundService(session, first.id)
                one, two = await mine.add(_image()), await mine.add(_image())
                assert [i["id"] for i in await mine.images()] == [one["id"], two["id"]]
                assert (await mine.read(one["id"], "blur"))[:4] == b"RIFF"
                assert await mine.read(one["id"], "../full") is None
                assert await mine.read("../../secret", "full") is None

                set_current_company(second.id)
                set_current_agency(None)
                other = DisplayBackgroundService(session, second.id)
                assert await other.images() == []
                assert await other.read(one["id"], "full") is None
                assert await other.delete(one["id"]) is False

                set_current_company(first.id)
                assert await mine.delete(one["id"]) is True
                assert [i["id"] for i in await mine.images()] == [two["id"]]
                assert len([p for p in tmp_path.rglob("*") if p.is_file()]) == 3

                monkeypatch.setattr(module, "MAX_IMAGES", 1)
                with pytest.raises(ValueError, match="au plus"):
                    await mine.add(_image())
        finally:
            reset_tenant_context()
            await engine.dispose()

    asyncio.run(scenario())


def test_routes_avant_la_route_generique():
    """`/settings/{key}` ne doit pas capter la bibliothèque."""
    from app.main import app

    paths = list(app.openapi()["paths"])
    prefix = "/api/v1/core/settings"
    assert paths.index(f"{prefix}/backgrounds") < paths.index(f"{prefix}/{{key}}")
