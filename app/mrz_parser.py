import re
from collections import Counter
from datetime import date

_MONTH_NAMES = {1: "Jan", 2: "Feb", 3: "Mar", 4: "Apr", 5: "May", 6: "Jun",
                7: "Jul", 8: "Aug", 9: "Sep", 10: "Oct", 11: "Nov", 12: "Dec"}

def _clean_line(line: str) -> str:
    # OCR commonly confuses spaces and punctuation in the MRZ.
    return re.sub(r"[^A-Z0-9<]", "", line.upper())

def _date_from_mrz(value: str, kind: str):
    if not re.fullmatch(r"\d{6}", value or ""):
        return ""
    yy, mm, dd = int(value[:2]), int(value[2:4]), int(value[4:6])
    today = date.today()
    if kind == "birth":
        year = 2000 + yy if yy <= today.year % 100 else 1900 + yy
    else:
        # Expiry dates are generally in the current or near future century.
        year = 2000 + yy if yy < 80 else 1900 + yy
    try:
        d = date(year, mm, dd)
    except ValueError:
        return ""
    # Keep all dates in the same human-readable format: DD Mon YYYY (e.g. 01 Jan 2006).
    return f"{dd:02d} {_MONTH_NAMES[mm]} {year}"

def _check_digit(data: str, digit: str) -> bool:
    if not digit.isdigit():
        return False
    weights = (7, 3, 1)
    total = 0
    for i, char in enumerate(data):
        if char == "<":
            value = 0
        elif char.isdigit():
            value = int(char)
        elif "A" <= char <= "Z":
            value = ord(char) - 55
        else:
            return False
        total += value * weights[i % 3]
    return total % 10 == int(digit)

def _cut_filler(text: str, filler: str) -> str:
    # Tesseract often reads the '<' padding as letters (KKK, EEE), so a run of
    # three identical letters ends a value as well as the filler itself.
    value = re.split(rf"{filler}|([A-Z])\1{{2,}}", text, maxsplit=1)[0]
    return value.replace("<", " ").strip()

def _line2_checks(l2: str) -> dict:
    return {
        "passport_number": _check_digit(l2[0:9], l2[9:10]),
        "date_of_birth": _check_digit(l2[13:19], l2[19:20]),
        "date_of_expiry": _check_digit(l2[21:27], l2[27:28]),
    }

def _line2_candidate(line: str):
    """
    Locate the fixed-width TD3 lower line inside an OCR line, skipping a few
    stray characters in front of it. Returns (checks, line) or None.
    """
    best = None
    for start in range(max(0, len(line) - 43)):
        l2 = line[start:start + 44].ljust(44, "<")
        # Check digits are numeric, dates are numeric, sex is M/F/<.
        shape = (l2[9].isdigit() + l2[13:19].isdigit() + l2[19].isdigit()
                 + (l2[20] in "MF<") + l2[21:27].isdigit() + l2[27].isdigit())
        if shape < 4:
            continue
        checks = _line2_checks(l2)
        key = (sum(checks.values()), shape)
        if best is None or key > best[0]:
            best = (key, checks, l2)
    return None if best is None else (best[1], best[2])

def _line1_candidate(line: str) -> str:
    # TD3 line 1: P< issuer surname<<given names<<...
    # Search the whole line since MRZ can be embedded in garbage OCR output.
    for start in range(max(0, len(line) - 43)):
        l1 = line[start:start + 44].ljust(44, "<")
        if l1[0] == "P" and l1[2:5].isalpha():
            return l1
    return ""

def _fields(l1: str, l2: str, checks: dict) -> dict:
    surname = given = ""
    if l1:
        # A lost or gained '<' at the issuer/name boundary is the most common
        # MRZ OCR error, so leading filler is skipped before splitting.
        name_part = l1[5:].lstrip("<")
        surname_part, separator, rest = name_part.partition("<<")
        surname = _cut_filler(surname_part, "<<<")
        given = _cut_filler(rest.split("<<", 1)[0], "<<<") if separator else ""
    nationality = l2[10:13].replace("<", "") if l2 else ""
    # Nationality codes are always alphabetic, so undo the classic digit OCR
    # confusions in this field.
    nationality = nationality.translate(str.maketrans({"0": "O", "1": "I", "8": "B"}))
    return {
        "passport_number": l2[0:9].replace("<", "") if l2 else "",
        "surname": surname,
        "given_name": given,
        "full_name": " ".join(x for x in [given, surname] if x),
        "nationality": nationality,
        "date_of_birth": _date_from_mrz(l2[13:19], "birth") if l2 else "",
        "gender": {"M": "Male", "F": "Female", "<": ""}.get(l2[20], l2[20]) if l2 else "",
        "date_of_expiry": _date_from_mrz(l2[21:27], "expiry") if l2 else "",
        "personal_number": _cut_filler(l2[28:42], "<") if l2 else "",
        "mrz_valid": bool(l1) and bool(checks) and all(checks.values()),
        "mrz_checks": checks,
        "mrz_line_1": l1,
        "mrz_line_2": l2,
    }

def parse_td3(text: str) -> dict:
    """
    Parse the two 44-character lines used by most standard passport booklets
    from OCR text. This is a best-effort parser; always review values against
    the passport image.
    """
    l1, l2, checks = "", "", {}
    for line in text.splitlines():
        line = _clean_line(line)
        if len(line) < 36:
            continue
        # Both MRZ lines can sit on the same OCR line when garbage text is
        # merged with the MRZ, so try each independently and stop early.
        if not l2:
            lower = _line2_candidate(line)
            if lower:
                checks, l2 = lower
        if not l1:
            l1 = _line1_candidate(line)
        if l1 and l2:
            break
    return _fields(l1, l2, checks) if l1 or l2 else {}

FULLY_VALID = 36

def mrz_score(parsed: dict) -> int:
    """How convincing a reading is; FULLY_VALID means both lines were read and
    every check digit passed."""
    if not parsed:
        return 0
    return (10 * sum(parsed["mrz_checks"].values()) + 5 * bool(parsed["mrz_line_1"])
            + bool(parsed["mrz_line_2"]))

def best_mrz(readings: list[dict]) -> dict:
    """
    Combine several OCR readings of the same MRZ: each line is taken from the
    most convincing reading and names are the ones most readings agree on.
    """
    unique = {(r.get("mrz_line_1", ""), r.get("mrz_line_2", "")): r for r in readings if r}
    readings = list(unique.values())
    if not readings:
        return {}
    # Readings with correctly recognised fillers are the most trustworthy.
    by_line1 = sorted(readings, key=lambda r: r["mrz_line_1"].count("<"), reverse=True)
    by_line2 = sorted(readings, key=lambda r: (sum(r["mrz_checks"].values()), r["mrz_line_2"].count("<")), reverse=True)
    result = _fields(by_line1[0]["mrz_line_1"], by_line2[0]["mrz_line_2"], by_line2[0]["mrz_checks"])
    for key in ("surname", "given_name"):
        votes = Counter(r[key] for r in by_line1 if r[key])
        if votes:
            result[key] = votes.most_common(1)[0][0]
    result["full_name"] = " ".join(x for x in [result["given_name"], result["surname"]] if x)
    return result
