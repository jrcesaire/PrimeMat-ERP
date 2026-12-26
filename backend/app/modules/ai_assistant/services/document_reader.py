"""Conversion du fichier reçu en blocs compréhensibles par le modèle.

Photos et PDF sont transmis visuellement ; Excel, CSV, Word et texte sont
convertis en texte brut. Le format est déduit de l'extension puis vérifié en
ouvrant réellement le fichier.
"""
from __future__ import annotations

import base64
import io
import zipfile
from typing import Any
from xml.etree import ElementTree

MAX_TEXT_CHARS = 60_000
MAX_PDF_PAGES = 20
MAX_IMAGE_SIDE = 2000
MAX_IMAGE_PIXELS = 60_000_000
MAX_DOCX_XML = 20 * 1024 * 1024

IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "webp", "gif"}
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def text_block(text: str) -> dict[str, Any]:
    if len(text) > MAX_TEXT_CHARS:
        raise ValueError("Demande trop longue : divisez-la en plusieurs envois.")
    return {"type": "text", "text": text}


def read_document(filename: str, content: bytes) -> tuple[str, dict[str, Any]]:
    """Retourne ``(type de source, bloc de contenu)`` ou lève ``ValueError``."""
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if not content:
        raise ValueError("Le fichier est vide.")
    if ext in IMAGE_EXTENSIONS:
        return "image", _image_block(content)
    if ext == "pdf":
        return "pdf", _pdf_block(content)
    if ext in {"xlsx", "xlsm", "csv"}:
        return "spreadsheet", text_block(_sheet_text(ext, content))
    if ext == "docx":
        return "word", text_block(_docx_text(content))
    if ext == "txt":
        return "text", text_block(_decode(content))
    raise ValueError(
        "Format non pris en charge. Utilisez une photo (JPG, PNG, WebP), un PDF, "
        "un fichier Word (.docx), Excel (.xlsx), CSV ou texte."
    )


def _image_block(content: bytes) -> dict[str, Any]:
    from PIL import Image, ImageOps

    try:
        with Image.open(io.BytesIO(content)) as image:
            if image.width * image.height > MAX_IMAGE_PIXELS:
                raise ValueError("Image trop grande : réduisez sa taille.")
            # Les photos de téléphone portent leur rotation dans les métadonnées.
            picture = ImageOps.exif_transpose(image).convert("RGB")
    except ValueError:
        raise
    except Exception as exc:  # noqa: BLE001 — Pillow lève des types variés
        raise ValueError("Image illisible ou endommagée.") from exc
    picture.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
    buffer = io.BytesIO()
    picture.save(buffer, format="JPEG", quality=88)
    return _source_block("image", "image/jpeg", buffer.getvalue())


def _pdf_block(content: bytes) -> dict[str, Any]:
    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(content))
        encrypted = reader.is_encrypted
        pages = 0 if encrypted else len(reader.pages)
    except Exception as exc:  # noqa: BLE001
        raise ValueError("PDF illisible ou endommagé.") from exc
    if encrypted:
        raise ValueError("PDF protégé par mot de passe : envoyez une version déverrouillée.")
    if pages > MAX_PDF_PAGES:
        raise ValueError(f"PDF trop long ({pages} pages, maximum {MAX_PDF_PAGES}).")
    return _source_block("document", "application/pdf", content)


def _source_block(kind: str, media_type: str, content: bytes) -> dict[str, Any]:
    return {
        "type": kind,
        "source": {
            "type": "base64",
            "media_type": media_type,
            "data": base64.standard_b64encode(content).decode("ascii"),
        },
    }


def _decode(content: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    return content.decode("latin-1")


def _sheet_text(ext: str, content: bytes) -> str:
    if ext == "csv":
        return _decode(content)
    from openpyxl import load_workbook

    try:
        workbook = load_workbook(io.BytesIO(content), data_only=True, read_only=True)
        parts: list[str] = []
        size = 0
        for sheet in workbook.worksheets:
            parts.append(f"# Feuille : {sheet.title}")
            for row in sheet.iter_rows(values_only=True):
                cells = ["" if value is None else str(value) for value in row]
                if any(cell.strip() for cell in cells):
                    parts.append(" | ".join(cells))
                    size += len(parts[-1])
                if size > MAX_TEXT_CHARS:
                    break
        workbook.close()
    except Exception as exc:  # noqa: BLE001
        raise ValueError("Fichier Excel illisible.") from exc
    return "\n".join(parts)


def _docx_text(content: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            if archive.getinfo("word/document.xml").file_size > MAX_DOCX_XML:
                raise ValueError("Document Word trop volumineux.")
            root = ElementTree.fromstring(archive.read("word/document.xml"))
    except (KeyError, zipfile.BadZipFile, ElementTree.ParseError) as exc:
        raise ValueError("Document Word illisible.") from exc

    def paragraph(node: ElementTree.Element) -> str:
        return "".join(
            (t.text or "") if t.tag == f"{_W}t" else " "
            for t in node.iter()
            if t.tag in {f"{_W}t", f"{_W}tab", f"{_W}br"}
        )

    lines: list[str] = []
    for block in root.findall(f"{_W}body/*"):
        if block.tag == f"{_W}tbl":
            for row in block.iter(f"{_W}tr"):
                cells = (
                    " ".join(paragraph(p) for p in cell.iter(f"{_W}p"))
                    for cell in row.findall(f"{_W}tc")
                )
                lines.append(" | ".join(cells))
        else:
            lines.append(paragraph(block))
    return "\n".join(line for line in lines if line.strip())
