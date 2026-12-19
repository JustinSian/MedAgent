@echo off
setlocal
cd /d "%~dp0"
set "MED_MODE=demo"
set "MED_ENABLE_MODEL=0"
set "MED_MODEL_PROFILES=[]"
set "MED_DEFAULT_MODEL="
set "MED_OLLAMA_MODEL="
set "MED_OLLAMA_EMBED="
if /i "%~1"=="agent" (
  set "MED_OLLAMA_MODEL=qwen2.5:1.5b"
  set "MED_OLLAMA_EMBED=nomic-embed-text:latest"
  echo Agent mode - using local Ollama, with automatic offline fallback.
)
set "MED_SECURE_COOKIE=0"
set "LANGSMITH_TRACING=false"
set "LANGCHAIN_TRACING_V2=false"
set "MED_DB=runtime\demo.sqlite3"
if /i "%~1"=="showcase" (
  set "MED_MODE=showcase"
  set "MED_DB=runtime\showcase.sqlite3"
  echo Showcase - preset cases, questions and decisions only.
)
set "PYTHONDONTWRITEBYTECODE=1"
set "PYCMD=py -3.11"
if exist ".venv\Scripts\python.exe" set "PYCMD=.venv\Scripts\python.exe"
%PYCMD% -c "import uvicorn,fastapi,langgraph.graph,numpy,httpx" >nul 2>&1
if errorlevel 1 (
  echo Python 3.11 and requirements-desk.txt are required. See README.md.
  pause
  exit /b 1
)
echo MedAgent - open http://127.0.0.1:8096/ after startup. Press Ctrl+C to stop.
%PYCMD% -m uvicorn app.desk.server:app --host 127.0.0.1 --port 8096 --no-access-log
if errorlevel 1 pause
