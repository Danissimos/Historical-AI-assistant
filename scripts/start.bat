@echo off
setlocal
chcp 65001 > nul
title Historical AI Assistant

for %%I in ("%~dp0..") do set "PROJECT_ROOT=%%~fI"
cd /d "%PROJECT_ROOT%"

if not exist "%PROJECT_ROOT%\logs" mkdir "%PROJECT_ROOT%\logs"

echo.
echo ==========================================
echo       HISTORICAL AI ASSISTANT
echo ==========================================
echo.

echo [1/3] Starting infrastructure...
call "%PROJECT_ROOT%\scripts\start_infrastructure.bat"
if errorlevel 1 goto error

echo.
echo [2/3] Starting LLM...
call "%PROJECT_ROOT%\scripts\start_llm.bat"
if errorlevel 1 goto error

echo.
echo [3/3] Starting UI...
call "%PROJECT_ROOT%\scripts\start_ui.bat"
if errorlevel 1 goto error

echo.
echo ==========================================
echo   Historical AI Assistant is ready!
echo ==========================================
echo.
echo UI: http://localhost:8501
echo.
pause
exit /b 0

:error
echo.
echo ==========================================
echo   STARTUP FAILED
echo ==========================================
echo.
echo Проверь сообщения об ошибках и файлы в logs/.
pause
exit /b 1