#!/bin/sh
# EuropeTravel AI service (FastAPI). Run this in a SECOND terminal, next to ./run.sh.
set -e
cd "$(dirname "$0")"
PY=python3
command -v python3 >/dev/null 2>&1 || PY=python
if [ ! -x venv/bin/python ]; then
  echo "Setting up for the first time. This takes a minute..."
  "$PY" -m venv venv
fi
venv/bin/python -m pip install --quiet --disable-pip-version-check -r requirements.txt
echo
echo "EuropeTravel AI service is starting at http://127.0.0.1:8000  (API docs: /docs)"
echo "Press Ctrl+C here to stop it."
echo
exec venv/bin/python -m uvicorn ai_service.main:app --port 8000
