from pathlib import Path
from io import BytesIO
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from PIL import Image, UnidentifiedImageError
from .ocr_engine import extract_passport
from .excel_manager import save_passport, list_passports, get_excel_path, ensure_workbook

BASE_DIR = Path(__file__).resolve().parent.parent
app = FastAPI(title="Passport OCR to Excel", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")

class PassportRecord(BaseModel):
    passport_number: str = Field(min_length=1, max_length=30)
    surname: str = ""
    given_name: str = ""
    full_name: str = ""
    nationality: str = ""
    date_of_birth: str = ""
    gender: str = ""
    date_of_issue: str = ""
    date_of_expiry: str = ""
    place_of_birth: str = ""
    place_of_issue: str = ""
    personal_number: str = ""
    verification_status: str = "Reviewed"
    remarks: str = ""

@app.on_event("startup")
def startup():
    ensure_workbook()

@app.get("/", response_class=HTMLResponse)
def home():
    return (BASE_DIR / "static" / "index.html").read_text(encoding="utf-8")

@app.post("/scan")
async def scan_passport(file: UploadFile = File(...)):
    if file.content_type not in ("image/jpeg", "image/png", "image/webp", "image/bmp"):
        raise HTTPException(400, "Please upload a JPG, PNG, WEBP or BMP image.")
    content = await file.read()
    if len(content) > 12 * 1024 * 1024:
        raise HTTPException(413, "Image is too large. Maximum size is 12 MB.")
    try:
        image = Image.open(BytesIO(content))
        image.verify()
        image = Image.open(BytesIO(content))
        result = extract_passport(image)
        return {"success": True, "data": result}
    except UnidentifiedImageError:
        raise HTTPException(400, "The uploaded file is not a valid image.")
    except RuntimeError as e:
        raise HTTPException(500, str(e))
    except Exception as e:
        raise HTTPException(500, f"OCR processing failed: {e}")

@app.post("/save")
def save_record(record: PassportRecord):
    try:
        payload = record.model_dump()
        status = payload.pop("verification_status")
        remarks = payload.pop("remarks")
        row = save_passport(payload, status, remarks)
        return {"success": True, "message": "Passport saved to Excel.", "record": row}
    except ValueError as e:
        raise HTTPException(400, str(e))
    except PermissionError:
        raise HTTPException(409, "Excel file is open in another program. Close it and try again.")
    except Exception as e:
        raise HTTPException(500, f"Could not save Excel record: {e}")

@app.get("/records")
def records():
    return {"success": True, "records": list_passports()}

@app.get("/download")
def download_excel():
    path = get_excel_path()
    return FileResponse(path, filename="passports.xlsx",
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
