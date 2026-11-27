@echo off
cd /d "%~dp0"
echo Starting SafetyCash Dev Server on http://127.0.0.1:8100 ...
python -m uvicorn server:app --host 127.0.0.1 --port 8100 --reload --reload-dir core --reload-dir exporter --reload-dir ai --reload-dir photoboard --reload-dir web
