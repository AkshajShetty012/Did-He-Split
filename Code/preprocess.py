"""Image pre-processing for receipt photos using Pillow + Tesseract OSD.

Steps performed:
1. Convert to grayscale
2. Upscale small images so Tesseract reads small receipt fonts better
3. Rotate if Tesseract detects 90/180/270-degree orientation issue (deskew/orient)
4. Remove speckle noise with a median filter
5. Boost contrast and sharpen text edges
6. Save cleaned image alongside original (in output/) for before/after demo
"""

import os
import re
from typing import Tuple

import pytesseract
from PIL import Image, ImageEnhance, ImageFilter, ImageOps

import config

pytesseract.pytesseract.tesseract_cmd = config.TESSERACT_CMD


def _otsu_threshold(gray_img: Image.Image) -> int:
    """Compute a global Otsu threshold purely from a Pillow grayscale histogram."""
    hist = gray_img.histogram()
    total = sum(hist)
    if total == 0:
        return 128

    sum_total = sum(i * hist[i] for i in range(256))
    sum_bg = 0.0
    weight_bg = 0
    max_var = -1.0
    threshold = 128

    for t in range(256):
        weight_bg += hist[t]
        if weight_bg == 0:
            continue
        weight_fg = total - weight_bg
        if weight_fg == 0:
            break
        sum_bg += t * hist[t]
        mean_bg = sum_bg / weight_bg
        mean_fg = (sum_total - sum_bg) / weight_fg
        var_between = weight_bg * weight_fg * (mean_bg - mean_fg) ** 2
        if var_between > max_var:
            max_var = var_between
            threshold = t
    return threshold


def _auto_rotate(img: Image.Image) -> Tuple[Image.Image, int]:
    """Use Tesseract OSD to fix 90/180/270 degree rotated photos."""
    try:
        osd = pytesseract.image_to_osd(img)
        match = re.search(r"Rotate:\s*(\d+)", osd)
        if match:
            angle = int(match.group(1))
            if angle in (90, 180, 270):
                return img.rotate(-angle, expand=True), angle
    except Exception:
        pass
    return img, 0


def preprocess_receipt(image_path: str, output_dir: str = config.OUTPUT_DIR) -> str:
    """Pre-process a receipt image and return the path to the cleaned PNG."""
    if not os.path.exists(image_path):
        raise FileNotFoundError(f"Receipt image not found: {image_path}")

    os.makedirs(output_dir, exist_ok=True)
    stem = os.path.splitext(os.path.basename(image_path))[0]
    cleaned_path = os.path.join(output_dir, f"{stem}_cleaned.png")

    img = Image.open(image_path)
    # Apply EXIF phone camera orientation if present
    img = ImageOps.exif_transpose(img)

    # 1. Grayscale
    gray = img.convert("L")

    # 2. Upscale small receipts to improve OCR accuracy
    min_width = 1200
    if gray.width < min_width:
        scale = min_width / float(gray.width)
        new_size = (int(gray.width * scale), int(gray.height * scale))
        gray = gray.resize(new_size, Image.Resampling.LANCZOS)

    # 3. Auto-rotate / deskew check
    gray, rotated = _auto_rotate(gray)
    if rotated:
        print(f"[PREPROCESS] Auto-rotated receipt by {rotated} degrees")

    # 4. Noise removal (median filter smooths background speckles)
    denoised = gray.filter(ImageFilter.MedianFilter(size=3))

    # 5. Contrast boost + gentle sharpen
    contrasted = ImageOps.autocontrast(denoised, cutoff=1)
    sharpened = ImageEnhance.Sharpness(contrasted).enhance(1.6)

    # 6. Soft binarization using Otsu threshold
    thresh = _otsu_threshold(sharpened)
    binary = sharpened.point(lambda p: 255 if p > thresh else 0, mode="L")

    binary.save(cleaned_path)
    print(f"[PREPROCESS] Saved cleaned image: {cleaned_path}")
    return cleaned_path
