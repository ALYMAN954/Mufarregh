#!/bin/bash
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null 2>&1; then
  echo "لم يتم العثور على Python. ثبّته من https://www.python.org/downloads/ ثم أعد التشغيل."
  read -r; exit 1
fi
if [ ! -d ".venv" ]; then
  echo "أول تشغيل: جارٍ تجهيز البرنامج، قد يستغرق عدة دقائق..."
  python3 -m venv .venv
  source .venv/bin/activate
  pip install --upgrade pip
  pip install -r requirements.txt
else
  source .venv/bin/activate
fi
python app.py --lan
