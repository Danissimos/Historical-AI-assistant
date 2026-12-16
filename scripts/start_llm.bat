@echo off
setlocal
chcp 65001 > nul

for %%I in ("%~dp0..") do set "PROJECT_ROOT=%%~fI"
cd /d "%PROJECT_ROOT%"

set "PYTHON=%PROJECT_ROOT%\.venv\Scripts\python.exe"

if not exist "%PYTHON%" (
    echo [ERROR] Не найден Python в .venv.
    exit /b 1
)

echo.
echo ==========================================
echo   Starting Ollama LLM
echo ==========================================
echo.

"%PYTHON%" "%PROJECT_ROOT%\scripts\load_llm.py"

if errorlevel 1 (
    echo [ERROR] Не удалось подготовить LLM.
    exit /b 1
)

exit /b 0