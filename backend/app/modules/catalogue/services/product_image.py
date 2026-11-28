"""Normalisation des images produit — logique pure, sans stockage.

Le fichier reçu est **réencodé** avant stockage : cela neutralise les images
malformées, les métadonnées EXIF et les extensions mensongères, tout en
ramenant la miniature à un poids raisonnable pour les listes du catalogue.
"""
from __future__ import annotations

import io

from PIL import Image, ImageOps

#: Taille maximale acceptée pour l'upload (5 Mo).
MAX_IMAGE_BYTES = 5 * 1024 * 1024
#: Côté maximal conservé dans le fichier normalisé.
MAX_IMAGE_SIDE = 1200
#: Formats acceptés en entrée (le format réel est vérifié par Pillow).
ALLOWED_FORMATS = ("JPEG", "PNG", "WEBP")
#: Type MIME produit.
OUTPUT_CONTENT_TYPE = "image/webp"
OUTPUT_EXTENSION = "webp"


def normalize_product_image(raw: bytes) -> bytes:
    """Valide et réencode une image en WebP.

    - refuse un fichier vide ou > 5 Mo ;
    - refuse tout format autre que JPEG/PNG/WebP (vérifié sur le contenu) ;
    - applique la rotation EXIF, préserve la transparence ;
    - limite le plus grand côté à 1200 px.

    Retourne les octets WebP. Lève ``ValueError`` avec un message utilisateur
    en cas de refus.
    """
    if not raw:
        raise ValueError("Le fichier image est vide")
    if len(raw) > MAX_IMAGE_BYTES:
        raise ValueError("L'image ne doit pas dépasser 5 Mo")

    try:
        with Image.open(io.BytesIO(raw)) as source:
            source.load()
            image_format = (source.format or "").upper()
            if image_format not in ALLOWED_FORMATS:
                raise ValueError("Format d'image non pris en charge (JPEG, PNG ou WebP)")
            image = ImageOps.exif_transpose(source)
    except ValueError:
        raise
    except Exception as exc:  # noqa: BLE001 — Pillow lève des erreurs variées
        raise ValueError("Le fichier n'est pas une image valide") from exc

    if image.mode == "P":
        image = image.convert("RGBA" if "transparency" in image.info else "RGB")
    elif image.mode in ("LA", "RGBA"):
        image = image.convert("RGBA")
    else:
        image = image.convert("RGB")

    if max(image.size) > MAX_IMAGE_SIDE:
        image.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE), Image.Resampling.LANCZOS)

    output = io.BytesIO()
    image.save(output, format="WEBP", quality=85, method=6)
    return output.getvalue()
