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

echo [INFO] Выгружаю модель Ollama...

"%PYTHON%" "%PROJECT_ROOT%\scripts\load_llm.py" --stop

if errorlevel 1 (
    echo [WARNING] Не удалось выгрузить модель.
    exit /b 1
)

echo [OK] Модель выгружена.
echo [INFO] Сам Ollama server оставлен работать.

exit /b 0