import re
import shutil
from datetime import date
from pathlib import Path
from PIL import Image, ImageOps
import pytesseract
import cv2
import numpy as np
from .mrz_parser import FULLY_VALID, best_mrz, mrz_score, parse_td3, _MONTH_NAMES

TESSERACT_CANDIDATES = [
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
]
MRZ_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789<"
# Scans arrive in any orientation, so every rotation is tried until the MRZ
# check digits pass. The first entry is what an upright image needs.
ROTATIONS = [
    ("upright", None),
    ("rotated 90° counter-clockwise", cv2.ROTATE_90_COUNTERCLOCKWISE),
    ("rotated 180°", cv2.ROTATE_180),
    ("rotated 90° clockwise", cv2.ROTATE_90_CLOCKWISE),
]
# Printed labels of the fields that are not in the MRZ.
FIELD_LABELS = {
    "date_of_issue": [r"DATE\s+OF\s+ISSUE", r"ISSUE\s+DATE", r"DATE\s+OF\s+ISSUANCE"],
    "date_of_birth": [r"DATE\s+OF\s+BIRTH", r"BIRTH\s+DATE"],
    "date_of_expiry": [r"DATE\s+OF\s+EXPIRY", r"EXPIRY\s+DATE"],
    "place_of_birth": [r"PLACE\s+OF\s+BIRTH", r"BIRTH\s+PLACE"],
    "place_of_issue": [r"PLACE\s+OF\s+ISSUE", r"ISSUING\s+AUTHORITY", r"AUTHORITY"],
    "surname": [r"SURNAME"],
    "given_name": [r"GIVEN\s+NAMES?"],
}
# Any printed label, used to tell labels apart from the values next to them.
LABEL_RE = re.compile("|".join(
    rf"(?:{label})" for label in [
        *(label for labels in FIELD_LABELS.values() for label in labels),
        r"DATE\s+OF\s+EXPIRY", r"EXPIRY\s+DATE", r"SURNAME", r"GIVEN\s+NAMES?",
        r"NATIONALITY", r"\bSEX\b", r"PASSPORT\s+NO\.?", r"PERSONAL\s+NO\.?",
        r"COUNTRY\s+CODE", r"SIGNATURE", r"\bTYPE\b",
    ]))
MONTHS = {"JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6, "JUL": 7, "AUG": 8,
          "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12}

def configure_tesseract():
    if shutil.which("tesseract"):
        return
    for candidate in TESSERACT_CANDIDATES:
        if Path(candidate).exists():
            pytesseract.pytesseract.tesseract_cmd = candidate
            return
    raise RuntimeError(
        "Tesseract was not found. Install it and/or set its path in app/ocr_engine.py."
    )

def _grayscale(image: Image.Image) -> np.ndarray:
    # The plain scan works best: heavy filtering smears the small MRZ print.
    image = ImageOps.exif_transpose(image).convert("RGB")
    return cv2.cvtColor(np.array(image), cv2.COLOR_RGB2GRAY)

def _ocr_text(arr: np.ndarray, config: str) -> str:
    return pytesseract.image_to_string(Image.fromarray(arr), config=config)

def _mrz_line_bands(crop: np.ndarray) -> list[tuple]:
    """
    Locate MRZ lines in the lower part of a page: thin bands of print that
    stretch across most of the width. Returns (top, bottom, left, right) boxes.
    """
    height, width = crop.shape
    threshold, _ = cv2.threshold(crop, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    ink = crop < threshold
    ink[:, ink.mean(axis=0) > 0.8] = False  # page edges and dark borders
    rows = ink.mean(axis=1) > 0.06
    bands, start = [], None
    for y, filled in enumerate(rows):
        if filled and start is None:
            start = y
        elif not filled and start is not None:
            bands.append((start, y))
            start = None
    if start is not None:
        bands.append((start, height))
    merged = []
    for band in bands:
        if merged and band[0] - merged[-1][1] <= max(2, int(height * 0.004)):
            merged[-1] = (merged[-1][0], band[1])
        else:
            merged.append(band)
    boxes = []
    for y0, y1 in merged:
        if not height * 0.015 <= y1 - y0 <= height * 0.12:
            continue
        columns = np.flatnonzero(ink[y0:y1].any(axis=0))
        if columns.size and columns.size / (columns[-1] - columns[0] + 1) >= 0.5:
            boxes.append((y0, y1, int(columns[0]), int(columns[-1]) + 1))
    return boxes

def _ocr_line(crop: np.ndarray, box: tuple, interpolation, factor: float) -> str:
    y0, y1, x0, x1 = box
    pad = max(4, (y1 - y0) * 2 // 5)
    line = crop[max(0, y0 - pad): y1 + pad, max(0, x0 - pad): x1 + pad]
    # Enlarge the line so each of the 44 characters is roughly 80 px wide.
    scale = min(8.0, max(3600 / line.shape[1], 90 / (y1 - y0), 1.0)) * factor
    line = cv2.resize(line, None, fx=scale, fy=scale, interpolation=interpolation)
    return _ocr_text(line, f"--oem 3 --psm 7 -c tessedit_char_whitelist={MRZ_CHARS}")

def _read_mrz(page: np.ndarray, thorough: bool) -> tuple[list[dict], str]:
    """
    Read the MRZ of a page whose print is upright. Returns the parsed readings
    and, when the lines could not be read, the OCR text of the lower page.
    """
    crop = page[int(page.shape[0] * 0.6):, :]
    readings = []
    boxes = _mrz_line_bands(crop)
    if len(boxes) >= 2:
        variants = (("LANCZOS4", 1.0),) if not thorough else (("CUBIC", 1.0), ("LANCZOS4", 1.35))
        for name, factor in variants:
            text = "\n".join(_ocr_line(crop, box, getattr(cv2, f"INTER_{name}"), factor)
                             for box in boxes[-2:])
            readings.append(parse_td3(text))
    text = ""
    if max(map(mrz_score, readings), default=0) < FULLY_VALID:
        # Skewed or unusual pages: let Tesseract find the lines itself.
        text = _ocr_text(cv2.resize(crop, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC),
                         f"--oem 3 --psm 6 -c tessedit_char_whitelist={MRZ_CHARS}")
        readings.append(parse_td3(text))
    return [r for r in readings if r], text

def _ocr_lines(page: np.ndarray) -> list[dict]:
    # OCR the whole page into lines of words with their positions, so a value
    # can be located relative to its label.
    scale = min(max(2400 / page.shape[1], 0.5), 3.0)
    up = cv2.resize(page, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    data = pytesseract.image_to_data(Image.fromarray(up), config="--oem 3 --psm 11",
                                     output_type=pytesseract.Output.DATAFRAME)
    groups = {}
    for word in data.to_dict("records"):
        text = str(word["text"]).strip()
        if int(word["conf"]) < 30 or not text:
            continue
        groups.setdefault((word["block_num"], word["par_num"], word["line_num"]), []).append(
            {"text": text.upper(), "left": word["left"], "right": word["left"] + word["width"],
             "top": word["top"], "bottom": word["top"] + word["height"], "conf": word["conf"]})
    lines = []
    for words in groups.values():
        words.sort(key=lambda word: word["left"])
        lines.append({"words": words, "text": " ".join(word["text"] for word in words),
                      "left": words[0]["left"], "right": max(w["right"] for w in words),
                      "top": min(w["top"] for w in words), "bottom": max(w["bottom"] for w in words)})
    return sorted(lines, key=lambda line: (line["top"], line["left"]))

def _label_spans(line: dict) -> list[tuple]:
    # (text start, text end, first word, last word) of every label on a line.
    starts, offset = [], 0
    for word in line["words"]:
        starts.append(offset)
        offset += len(word["text"]) + 1
    spans = []
    for match in LABEL_RE.finditer(line["text"]):
        words = [i for i, start in enumerate(starts)
                 if start < match.end() and start + len(line["words"][i]["text"]) > match.start()]
        if words:
            spans.append((match.start(), match.end(), words[0], words[-1]))
    return spans

def _is_value_word(word: dict) -> bool:
    # 40 keeps short values such as "DC" that score just under Tesseract's
    # usual confidence for small words.
    return word["conf"] >= 40 and len(re.findall(r"[A-Z0-9]", word["text"])) >= 2

def _clean_value(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip(" :;,.|~-/*_'\"")[:50]

def _value_below(lines: list[dict], label: dict, left: int, limit: int) -> str:
    # Closest line underneath the label that prints something in its column.
    # The column window anchors the first word only; further words on the same
    # line are chained by the gap rule, so values wider than their label
    # (e.g. "WASHINGTON DC" under "PLACE OF ISSUE") are kept whole.
    height = label["bottom"] - label["top"]
    margin = (limit - left) * 0.25
    candidates = [line for line in lines
                  if label["bottom"] - height * 0.3 <= line["top"] <= label["bottom"] + height * 1.5
                  and line is not label and not LABEL_RE.search(line["text"])]
    for line in sorted(candidates, key=lambda line: line["top"]):
        words = []
        for word in line["words"]:
            if not _is_value_word(word):
                continue
            if not words:
                if not left - margin <= (word["left"] + word["right"]) / 2 <= limit + margin:
                    continue
                words.append(word)
            elif word["left"] - words[-1]["right"] > (word["bottom"] - word["top"]) * 1.5:
                break
            else:
                words.append(word)
        if words:
            return _clean_value(" ".join(w["text"] for w in words))
    return ""

def _value_right(line: dict, label_end: int, limit: int) -> str:
    # Value printed after the label on the same line, up to the next label.
    height = line["bottom"] - line["top"]
    words = []
    for word in line["words"][label_end + 1:]:
        if word["left"] >= limit or not _is_value_word(word):
            break
        if not words and word["left"] - line["words"][label_end]["right"] > height * 2:
            break
        if words and word["left"] - words[-1]["right"] > (word["bottom"] - word["top"]) * 1.5:
            break
        words.append(word)
    return _clean_value(" ".join(w["text"] for w in words)) if words else ""

def _find_label_value(lines: list[dict], field: str) -> str:
    pattern = re.compile("|".join(FIELD_LABELS[field]))
    for line in lines:
        spans = _label_spans(line)
        for index, (start, end, _, last) in enumerate(spans):
            if not pattern.fullmatch(line["text"][start:end]):
                continue
            # Labels can carry a local-language prefix, so the value is looked
            # for under everything printed between the neighbouring labels.
            left = line["words"][spans[index - 1][3] + 1]["left"] if index else line["left"]
            limit = line["words"][spans[index + 1][2]]["left"] if index + 1 < len(spans) else line["right"]
            value = _value_below(lines, line, left, limit) or _value_right(line, last, limit)
            if value:
                return value
    return ""

def _normalize_date(text: str) -> str:
    text = text.replace("/", " ").replace("-", " ").replace(".", " ").strip()
    parts = text.split()
    if len(parts) != 3:
        return text
    
    try:
        # Try to parse based on format: YYYY MM DD or DD MM YYYY
        if len(parts[0]) == 4:
            year, month, day = int(parts[0]), parts[1], int(parts[2])
        else:
            day, month, year = int(parts[0]), parts[1], int(parts[2])
        
        # Month parsing
        if isinstance(month, str):
            # Try name
            m = next((m for m, name in _MONTH_NAMES.items() if name.lower() == month.lower()[:3]), None)
            if m is None:
                # Try digit
                month = int(month)
            else:
                month = m
        
        return f"{day:02d} {_MONTH_NAMES[month]} {year}"
    except (ValueError, TypeError, KeyError):
        return text

def extract_passport(image: Image.Image) -> dict:
    configure_tesseract()
    gray = _grayscale(image)
    best_page, rotation, best_readings, best_score = gray, ROTATIONS[0][0], [], 0
    for name, code in ROTATIONS:
        page = cv2.rotate(gray, code) if code is not None else gray
        readings, fallback_text = _read_mrz(page, thorough=False)
        score = max(map(mrz_score, readings), default=0)
        if score < FULLY_VALID and fallback_text:
            # Without an MRZ, printed labels are the only clue to the orientation.
            score += min(len(re.findall(r"PASSPORT|SURNAME|NATIONALITY|BIRTH|ISSUE|SIGNATURE", fallback_text)), 4)
        if score > best_score:
            best_page, rotation, best_readings, best_score = page, name, readings, score
        if score >= FULLY_VALID:
            break
    lines = _ocr_lines(best_page)
    mrz_readings = best_readings + _read_mrz(best_page, thorough=True)[0]
    # The full-page OCR text may capture MRZ lines that band-based reading
    # misses (e.g. when no MRZ bands are detected or the psm-6 crop read is
    # garbled), so always try parsing it as a fallback.
    full_mrz = parse_td3("\n".join(line["text"] for line in lines)[:12000])
    if full_mrz:
        mrz_readings.append(full_mrz)
    parsed = best_mrz(mrz_readings) if mrz_readings else {}
    return {
        "passport_number": parsed.get("passport_number", ""),
        "surname": parsed.get("surname") or _find_label_value(lines, "surname"),
        "given_name": parsed.get("given_name") or _find_label_value(lines, "given_name"),
        "full_name": parsed.get("full_name") or " ".join(
            x for x in [
                parsed.get("given_name") or _find_label_value(lines, "given_name"),
                parsed.get("surname") or _find_label_value(lines, "surname"),
            ] if x
        ),
        "nationality": parsed.get("nationality", ""),
        "date_of_birth": parsed.get("date_of_birth") or _normalize_date(_find_label_value(lines, "date_of_birth")),
        "gender": parsed.get("gender", ""),
        "date_of_issue": _normalize_date(_find_label_value(lines, "date_of_issue")),
        "date_of_expiry": parsed.get("date_of_expiry") or _normalize_date(_find_label_value(lines, "date_of_expiry")),
        "place_of_birth": _find_label_value(lines, "place_of_birth"),
        "place_of_issue": _find_label_value(lines, "place_of_issue"),
        "personal_number": parsed.get("personal_number", ""),
        "mrz_valid": parsed.get("mrz_valid", False),
        "mrz_checks": parsed.get("mrz_checks", {}),
        "rotation": rotation,
        "raw_ocr_text": "\n".join(line["text"] for line in lines)[:12000],
        "mrz_text": "\n".join(parsed.get(key, "") for key in ("mrz_line_1", "mrz_line_2"))[:3000],
    }
