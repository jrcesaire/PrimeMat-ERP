"""Normalisation des images produit — fonctions pures, sans stockage."""
from __future__ import annotations

import io

import pytest
from PIL import Image

from app.modules.catalogue.services.product_image import (
    MAX_IMAGE_BYTES,
    normalize_product_image,
)


def _image_bytes(fmt: str = "PNG", size: tuple[int, int] = (64, 64)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, (12, 120, 200)).save(buffer, format=fmt)
    return buffer.getvalue()


class TestNormalizeProductImage:
    def test_produit_du_webp(self):
        output = normalize_product_image(_image_bytes("PNG"))
        assert output[:4] == b"RIFF"
        assert output[8:12] == b"WEBP"

    def test_accepte_jpeg_et_webp(self):
        assert normalize_product_image(_image_bytes("JPEG"))[:4] == b"RIFF"
        assert normalize_product_image(_image_bytes("WEBP"))[:4] == b"RIFF"

    def test_reduit_les_grandes_images(self):
        output = normalize_product_image(_image_bytes("PNG", (2400, 1200)))
        with Image.open(io.BytesIO(output)) as image:
            assert max(image.size) <= 1200
            assert image.size == (1200, 600)

    def test_refuse_un_fichier_vide(self):
        with pytest.raises(ValueError, match="vide"):
            normalize_product_image(b"")

    def test_refuse_un_fichier_trop_lourd(self):
        with pytest.raises(ValueError, match="5 Mo"):
            normalize_product_image(b"x" * (MAX_IMAGE_BYTES + 1))

    def test_refuse_un_format_non_supporte(self):
        buffer = io.BytesIO()
        Image.new("RGB", (16, 16)).save(buffer, format="GIF")
        with pytest.raises(ValueError, match="Format"):
            normalize_product_image(buffer.getvalue())

    def test_refuse_un_contenu_non_image(self):
        with pytest.raises(ValueError, match="image valide"):
            normalize_product_image(b"ceci n'est pas une image")
