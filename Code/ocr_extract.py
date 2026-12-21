"""OCR text extraction (Tesseract) + LLM structured JSON parsing + sum validation."""

import os
import re
from typing import Any, Dict, List

import pytesseract
from PIL import Image

import config
from llm_client import call_llm_json

pytesseract.pytesseract.tesseract_cmd = config.TESSERACT_CMD


def run_tesseract_ocr(image_path: str) -> str:
    """Run Tesseract OCR on a receipt image and return raw extracted text."""
    img = Image.open(image_path)
    # PSM 6 = assume a single uniform block of text (usually best for receipts)
    text = pytesseract.image_to_string(img, config="--oem 3 --psm 6")
    return text.strip()


def _to_float(value: Any, default: float = 0.0) -> float:
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return float(value)
    cleaned = re.sub(r"[^0-9.\-]", "", str(value))
    try:
        return float(cleaned)
    except ValueError:
        return default


def _fallback_parse_ocr(ocr_text: str) -> Dict[str, Any]:
    """Simple regex parser used only when no LLM API key is configured."""
    items: List[Dict[str, Any]] = []
    tax = 0.0
    service_charge = 0.0
    subtotal = 0.0
    total = 0.0

    price_line_re = re.compile(r"^(.*?)\s+(\d+(?:\.\d{1,2})?)\s*$")
    qty_prefix_re = re.compile(r"^(\d+)\s*[xX\*]?\s+(.*)$")

    for raw_line in ocr_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        match = price_line_re.match(line)
        if not match:
            continue
        label = match.group(1).strip(" .:-")
        amount = float(match.group(2))
        lower = label.lower()

        if any(k in lower for k in ("grand total", "net total", "amount due", "total")):
            if "sub" in lower:
                subtotal = amount
            else:
                total = amount
        elif any(k in lower for k in ("tax", "gst", "cgst", "sgst", "vat")):
            tax += amount
        elif any(k in lower for k in ("service", "tip", "gratuity")):
            service_charge += amount
        elif any(k in lower for k in ("subtotal", "sub total", "sub-total")):
            subtotal = amount
        elif len(label) >= 2 and amount > 0:
            qty = 1.0
            name = label
            qmatch = qty_prefix_re.match(label)
            if qmatch and int(qmatch.group(1)) <= 50 and qmatch.group(2).strip():
                qty = float(qmatch.group(1))
                name = qmatch.group(2).strip()
            items.append(
                {
                    "name": name,
                    "qty": qty,
                    "unit_price": round(amount / qty, 2) if qty else amount,
                    "line_total": round(amount, 2),
                }
            )

    if subtotal == 0.0:
        subtotal = round(sum(i["line_total"] for i in items), 2)
    if total == 0.0:
        total = round(subtotal + tax + service_charge, 2)

    return {
        "items": items,
        "subtotal": round(subtotal, 2),
        "tax": round(tax, 2),
        "service_charge": round(service_charge, 2),
        "total": round(total, 2),
        "parser_used": "fallback_regex",
    }


def _normalize_bill_json(data: Dict[str, Any], parser_used: str) -> Dict[str, Any]:
    raw_items = data.get("items") or []
    items: List[Dict[str, Any]] = []
    for it in raw_items:
        name = str(it.get("name", "")).strip()
        if not name:
            continue
        qty = _to_float(it.get("qty"), 1.0)
        if qty <= 0:
            qty = 1.0
        line_total = _to_float(it.get("line_total"), 0.0)
        unit_price = _to_float(it.get("unit_price"), 0.0)
        if line_total == 0.0 and unit_price > 0:
            line_total = round(qty * unit_price, 2)
        if unit_price == 0.0 and line_total > 0:
            unit_price = round(line_total / qty, 2)
        items.append(
            {
                "name": name,
                "qty": qty,
                "unit_price": round(unit_price, 2),
                "line_total": round(line_total, 2),
            }
        )

    items_sum = round(sum(i["line_total"] for i in items), 2)
    tax = round(_to_float(data.get("tax"), 0.0), 2)
    service_charge = round(_to_float(data.get("service_charge"), 0.0), 2)
    total = round(_to_float(data.get("total"), items_sum + tax + service_charge), 2)
    computed_total = round(items_sum + tax + service_charge, 2)
    diff = round(abs(computed_total - total), 2)
    status = "OK" if diff <= config.ROUNDING_TOLERANCE else "NEEDS REVIEW"

    return {
        "items": items,
        "subtotal": items_sum,
        "tax": tax,
        "service_charge": service_charge,
        "total": total,
        "computed_total": computed_total,
        "difference": diff,
        "validation_status": status,
        "parser_used": parser_used,
    }


def extract_bill_from_text(ocr_text: str) -> Dict[str, Any]:
    """Convert raw OCR text into validated structured bill JSON."""
    provider = config.detect_llm_provider()
    if provider != "fallback":
        prompt = f"""You are a receipt data extractor.
Convert the following OCR text from a restaurant/store receipt into strict JSON.
Ignore header/footer noise (address, phone, GST number, thank-you notes, payment method).
If CGST and SGST both appear, add them together into "tax".
If no service charge or tip is shown, set "service_charge" to 0.
Return ONLY a JSON object with this exact schema:
{{
  "items": [
    {{"name": "string", "qty": 1, "unit_price": 0.0, "line_total": 0.0}}
  ],
  "subtotal": 0.0,
  "tax": 0.0,
  "service_charge": 0.0,
  "total": 0.0
}}

OCR TEXT:
\"\"\"
{ocr_text}
\"\"\"
"""
        llm_data = call_llm_json(prompt)
        if isinstance(llm_data, dict) and llm_data.get("items"):
            return _normalize_bill_json(llm_data, parser_used=f"llm:{provider}")

    fallback_data = _fallback_parse_ocr(ocr_text)
    return _normalize_bill_json(fallback_data, parser_used="fallback_regex")


def save_ocr_debug_text(ocr_text: str, image_path: str, output_dir: str = config.OUTPUT_DIR) -> str:
    """Save raw OCR text for inspection or presentation screenshots."""
    os.makedirs(output_dir, exist_ok=True)
    stem = os.path.splitext(os.path.basename(image_path))[0]
    out_path = os.path.join(output_dir, f"{stem}_ocr.txt")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(ocr_text)
    return out_path
