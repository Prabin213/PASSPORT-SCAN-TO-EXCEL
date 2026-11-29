# Passport OCR to Excel — Windows 11

## What it does
Local web application for scanning one passport image at a time, extracting passport fields using Tesseract OCR and the ICAO TD3 MRZ format, allowing manual review, and saving approved records to `database/passports.xlsx`.

## Requirements
- Windows 10/11
- Python 3.11 (add Python to PATH)
- Tesseract OCR for Windows
- A modern browser (Edge or Chrome)
- Webcam is optional; image upload works without one.

## Installation
1. Extract the ZIP file to a folder, for example `C:\PassportOCR`.
2. Install Python 3.11 from https://www.python.org/downloads/ and enable **Add python.exe to PATH**.
3. Install Tesseract OCR from https://github.com/UB-Mannheim/tesseract/wiki
4. The default Tesseract path expected by the application is:
   `C:\Program Files\Tesseract-OCR\tesseract.exe`
   If installed elsewhere, edit `TESSERACT_CANDIDATES` in `app/ocr_engine.py`.
5. Double-click `run.bat`. The first run creates a virtual environment and installs Python packages.
6. Open http://127.0.0.1:8000 in Edge or Chrome.

## Use
1. Upload a clear, straight-on image of the passport biodata page, or start the camera and capture it. You can select several images at once; each is scanned in turn.
2. Click **Scan passport**. With several images, each is processed one after another and progress is shown. An image that fails (corrupt file, unreadable) is reported and the rest continue.
3. Check and correct all extracted fields. Place of birth, place of issue and issue date are layout-dependent and may need manual entry.
4. Enter a passport number if OCR missed it.
5. Click **Verify & Save to Excel**. In a batch, the next scanned passport opens automatically; use **Skip this** to move past one without saving.
6. Download the workbook using the Download Excel link, or open `database/passports.xlsx`.

## Stop / restart
- Stop: press `CTRL+C` in the terminal window.
- Restart: double-click `run.bat` again.
- The workbook is stored locally in `database/passports.xlsx`.

## Important limitations
- The parser targets standard two-line ICAO TD3 passport MRZs (typically passport booklets). Other travel documents/layouts may not parse correctly.
- OCR accuracy depends on focus, lighting, glare, angle, resolution, passport print quality and country layout.
- MRZ check digits help detect errors but do not prove the document is genuine or that all personal data is correct.
- Date of issue and place of birth/issue are not reliably standardized across countries; verify them manually.
- Do not use this application as an identity-verification or immigration decision system.
- Close Excel before saving new records. If the workbook is open and locked, close it and retry.
- Duplicate passport numbers are rejected.
- The app binds only to `127.0.0.1` (this computer), not the public internet.

## Privacy and security
Passport data is sensitive. Keep the PC account password-protected, restrict access to the project folder, use disk encryption where available, and do not share the workbook casually. This starter application does not implement user accounts or encryption of the workbook. Uploaded images are processed in memory and are not saved by the server. Avoid scanning real passports on a shared or untrusted computer.

## Troubleshooting
- **Tesseract not found:** install Tesseract and check the path in `app/ocr_engine.py`.
- **Camera unavailable:** allow camera access in the browser; camera access is generally allowed on localhost. Use file upload if needed.
- **No MRZ detected:** use a sharp image showing the complete bottom two MRZ lines, with no glare or cropping. You can still type the missing values in the review form.
- **Port 8000 in use:** stop the other app or change `--port 8000` in `run.bat`.
- **Excel save fails:** close `passports.xlsx` in Excel and try again.
