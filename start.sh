#!/bin/sh
[ -d venv ] || { python3 -m venv venv && . venv/bin/activate && pip install -r requirements.txt && playwright install chromium; }
. venv/bin/activate; uvicorn main:app
