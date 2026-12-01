#!/usr/bin/env bash
set -e

cd "$(dirname "$0")"
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip -q
pip install -r requirements.txt -q
streamlit run app.py --browser.gatherUsageStats false

