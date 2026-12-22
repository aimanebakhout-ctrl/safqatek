"""PDF to pages: native text when present, otherwise pre-processing and OCR."""
import base64
import io
import logging
from dataclasses import dataclass

import numpy as np
import pymupdf
import pytesseract
from PIL import Image, ImageFilter, ImageOps

from . import config

MIN_NATIVE_CHARS = 80
MAX_PAGES = 300
log = logging.getLogger("safqatek")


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


def skew_angle(image: Image.Image) -> float:
    """Angle that makes text lines the sharpest (projection profile), within 6 degrees."""
    small = image.copy()
    small.thumbnail((800, 800))
    ink = Image.fromarray(((np.asarray(small) < 128) * 255).astype(np.uint8))

    def sharpness(angle: float) -> float:
        rows = np.asarray(ink.rotate(angle, fillcolor=0), dtype=float).sum(axis=1)
        return float(np.square(np.diff(rows)).sum())

    return max((a / 2 for a in range(-12, 13)), key=lambda a: (sharpness(a), -abs(a)))


def adaptive_threshold(image: Image.Image, radius: int = 25, offset: int = 15) -> Image.Image:
    """Black where a pixel is darker than its neighbourhood: copes with shadows and stamps."""
    local = np.asarray(image.filter(ImageFilter.BoxBlur(radius)), dtype=np.int16)
    pixels = np.asarray(image, dtype=np.int16)
    return Image.fromarray(np.where(pixels < local - offset, 0, 255).astype(np.uint8))


def preprocess(png: bytes) -> Image.Image:
    image = ImageOps.grayscale(Image.open(io.BytesIO(png)))
    image = ImageOps.autocontrast(image).filter(ImageFilter.MedianFilter(3))
    angle = skew_angle(image)
    if angle:
        image = image.rotate(angle, expand=True, fillcolor=255, resample=Image.Resampling.BICUBIC)
    return adaptive_threshold(image)


def ocr(image: Image.Image) -> str:
    installed = set(pytesseract.get_languages())
    langs = "+".join(x for x in config.OCR_LANGS.split("+") if x in installed) or "eng"
    return pytesseract.image_to_string(image, lang=langs, timeout=60)


def read_pdf(path: str, on_ocr=lambda: None) -> list[Page]:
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
        on_ocr()
        png = render_page(path, num, dpi=250)
        try:
            text = ocr(preprocess(png))
        except (RuntimeError, pytesseract.TesseractError, pytesseract.TesseractNotFoundError):
            text = ""
        if len(text.strip()) < MIN_NATIVE_CHARS and config.LLM_VISION:
            pages.append(Page(num, text, "image", base64.b64encode(png).decode()))
        else:
            pages.append(Page(num, text, "ocr"))
    for page in pages:
        log.info("page %s: method %s", page.num, page.method)
    return pages
