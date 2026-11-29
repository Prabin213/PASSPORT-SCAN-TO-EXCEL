@echo off
cd /d "%~dp0"
if not exist venv (
  echo Creating Python virtual environment...
  py -3.11 -m venv venv
)
call venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
echo.
echo Starting Passport OCR application...
echo Open http://127.0.0.1:8000 in your browser.
echo Press CTRL+C to stop the server.
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
pause
