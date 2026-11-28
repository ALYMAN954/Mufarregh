@echo off
chcp 65001 >nul
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  echo لم يتم العثور على Python. ثبّته من https://www.python.org/downloads/ وفعّل خيار "Add Python to PATH" ثم أعد التشغيل.
  pause
  exit /b
)
if not exist ".venv" (
  echo أول تشغيل: جارٍ تجهيز البرنامج، قد يستغرق عدة دقائق...
  python -m venv .venv
  call .venv\Scripts\activate.bat
  python -m pip install --upgrade pip
  pip install -r requirements.txt
) else (
  call .venv\Scripts\activate.bat
)
python app.py --lan
pause
