from pathlib import Path
from datetime import datetime
import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

BASE_DIR = Path(__file__).resolve().parent.parent
EXCEL_PATH = BASE_DIR / "database" / "passports.xlsx"

COLUMNS = [
    "Serial Number", "Date Scanned", "Passport Number", "Surname",
    "Given Name", "Full Name", "Nationality", "Date of Birth", "Gender",
    "Date of Issue", "Date of Expiry", "Place of Birth", "Place of Issue",
    "Personal Number", "Verification Status", "Remarks"
]
FIELD_MAP = {
    "Passport Number": "passport_number", "Surname": "surname",
    "Given Name": "given_name", "Full Name": "full_name",
    "Nationality": "nationality", "Date of Birth": "date_of_birth",
    "Gender": "gender", "Date of Issue": "date_of_issue",
    "Date of Expiry": "date_of_expiry", "Place of Birth": "place_of_birth",
    "Place of Issue": "place_of_issue", "Personal Number": "personal_number",
}

def ensure_workbook():
    EXCEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not EXCEL_PATH.exists():
        pd.DataFrame(columns=COLUMNS).to_excel(EXCEL_PATH, index=False, engine="openpyxl")
        format_workbook()

def format_workbook():
    wb = load_workbook(EXCEL_PATH)
    ws = wb.active
    ws.title = "Passports"
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="17365D")
        cell.alignment = Alignment(horizontal="center")
    widths = [12, 21, 20, 20, 25, 35, 16, 16, 12, 16, 16, 22, 22, 20, 20, 30]
    for i, width in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = width
    wb.save(EXCEL_PATH)

def save_passport(data: dict, verification_status: str, remarks: str = ""):
    ensure_workbook()
    passport_no = str(data.get("passport_number", "")).strip().upper()
    if not passport_no:
        raise ValueError("Passport number is required before saving.")
    df = pd.read_excel(EXCEL_PATH, dtype=str).fillna("")
    if not df.empty and (df["Passport Number"].str.upper() == passport_no).any():
        raise ValueError(f"Passport number {passport_no} already exists in the Excel file.")
    row = {
        "Serial Number": len(df) + 1,
        "Date Scanned": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "Verification Status": verification_status,
        "Remarks": remarks.strip(),
    }
    for column, key in FIELD_MAP.items():
        row[column] = str(data.get(key, "")).strip()
    updated = pd.concat([df, pd.DataFrame([row], columns=COLUMNS)], ignore_index=True)
    updated.to_excel(EXCEL_PATH, index=False, engine="openpyxl")
    format_workbook()
    return row

def list_passports():
    ensure_workbook()
    df = pd.read_excel(EXCEL_PATH, dtype=str).fillna("")
    return df.to_dict(orient="records")

def get_excel_path():
    ensure_workbook()
    return EXCEL_PATH
