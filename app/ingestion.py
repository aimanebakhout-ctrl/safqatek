"""PDF to pages: native text when present, otherwise pre-processing and OCR."""
import base64
import io
from dataclasses import dataclass

import pymupdf
import pytesseract
from PIL import Image, ImageFilter, ImageOps

from . import config

MIN_NATIVE_CHARS = 80
MAX_PAGES = 300


@dataclass
class Page:
    num: int
    text: str
    method: str  # natif | ocr | image
    image_b64: str | None = None


def render_page(path: str, num: int, dpi: int = 110) -> bytes:
    with pymupdf.open(path) as doc:
        if not 1 <= num <= doc.page_count:
            raise IndexError(num)
        return doc[num - 1].get_pixmap(dpi=dpi).tobytes("png")


def preprocess(png: bytes) -> Image.Image:
    image = ImageOps.grayscale(Image.open(io.BytesIO(png)))
    return ImageOps.autocontrast(image).filter(ImageFilter.MedianFilter(3))


def ocr(image: Image.Image) -> str:
    installed = set(pytesseract.get_languages())
    langs = "+".join(x for x in config.OCR_LANGS.split("+") if x in installed) or "eng"
    return pytesseract.image_to_string(image, lang=langs, timeout=60)


def read_pdf(path: str) -> list[Page]:
    pages: list[Page] = []
    with pymupdf.open(path) as doc:
        if doc.needs_pass:
            raise ValueError("PDF protégé par mot de passe.")
        if doc.page_count > MAX_PAGES:
            raise ValueError(f"PDF trop long (plus de {MAX_PAGES} pages).")
        texts = [page.get_text() for page in doc]
    for num, text in enumerate(texts, start=1):
        if len(text.strip()) >= MIN_NATIVE_CHARS:
            pages.append(Page(num, text, "natif"))
            continue
        png = render_page(path, num, dpi=250)
        try:
            text = ocr(preprocess(png))
        except (RuntimeError, pytesseract.TesseractError, pytesseract.TesseractNotFoundError):
            text = ""
        if len(text.strip()) < MIN_NATIVE_CHARS and config.LLM_VISION:
            pages.append(Page(num, text, "image", base64.b64encode(png).decode()))
        else:
            pages.append(Page(num, text, "ocr"))
    return pages
