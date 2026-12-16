@echo off
setlocal
chcp 65001 > nul
title Stop Historical AI Assistant

for %%I in ("%~dp0..") do set "PROJECT_ROOT=%%~fI"
cd /d "%PROJECT_ROOT%"

echo.
echo ==========================================
echo       STOP HISTORICAL AI ASSISTANT
echo ==========================================
echo.

echo [1/3] Stopping Streamlit...

set "PID_FILE=%PROJECT_ROOT%\logs\streamlit.pid"

if exist "%PID_FILE%" (
    powershell -NoProfile -ExecutionPolicy Bypass -Command ^
        "$id = [int](Get-Content '%PID_FILE%'); $p = Get-CimInstance Win32_Process -Filter \"ProcessId = $id\"; if ($p -and $p.Name -eq 'python.exe') { taskkill /PID $id /T /F | Out-Null }; Remove-Item '%PID_FILE%' -Force -ErrorAction SilentlyContinue"

    echo [OK] Streamlit process stopped.
) else (
    echo [INFO] PID-файл не найден. Streamlit не запускался этим скриптом.
)

echo.
echo [2/3] Unloading LLM...

call "%PROJECT_ROOT%\scripts\stop_llm.bat"

echo.
echo [3/3] Stopping Docker containers...

docker compose stop

if errorlevel 1 (
    echo [WARNING] Не удалось штатно остановить контейнеры через Compose.
) else (
    echo [OK] Контейнеры остановлены.
)

echo.
echo ==========================================
echo   Historical AI Assistant stopped.
echo ==========================================
echo.
echo Docker volumes сохранены.
echo.
pause
exit /b 0