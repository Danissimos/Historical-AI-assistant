@echo off
setlocal
chcp 65001 > nul

for %%I in ("%~dp0..") do set "PROJECT_ROOT=%%~fI"
cd /d "%PROJECT_ROOT%"

set "PYTHON=%PROJECT_ROOT%\.venv\Scripts\python.exe"
set "LOG_DIR=%PROJECT_ROOT%\logs"
set "PID_FILE=%LOG_DIR%\streamlit.pid"

echo.
echo ==========================================
echo   Starting Streamlit UI
echo ==========================================
echo.

if not exist "%PYTHON%" (
    echo [ERROR] Python не найден: %PYTHON%
    exit /b 1
)

if not exist "%PROJECT_ROOT%\app.py" (
    echo [ERROR] app.py не найден в корне проекта.
    exit /b 1
)

if not exist "%LOG_DIR%" mkdir "%LOG_DIR%"

REM Проверяем, не запущен ли уже Streamlit
powershell -NoProfile -Command ^
    "try { $r = Invoke-WebRequest 'http://127.0.0.1:8501/_stcore/health' -TimeoutSec 2 -UseBasicParsing; if ($r.StatusCode -eq 200) { exit 0 } } catch {}; exit 1" >nul 2>&1

if not errorlevel 1 (
    echo [OK] Streamlit уже запущен.
    start "" "http://localhost:8501"
    exit /b 0
)

echo [INFO] Запускаю Streamlit через виртуальное окружение...

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
    "$p = Start-Process -FilePath '%PYTHON%' -ArgumentList '-m streamlit run app.py' -WorkingDirectory '%PROJECT_ROOT%' -RedirectStandardOutput '%LOG_DIR%\streamlit.out.log' -RedirectStandardError '%LOG_DIR%\streamlit.err.log' -PassThru; Set-Content -LiteralPath '%PID_FILE%' -Value $p.Id"

if errorlevel 1 (
    echo [ERROR] Не удалось создать процесс Streamlit.
    exit /b 1
)

echo [INFO] Ожидаю запуска приложения...

for /L %%i in (1,1,30) do (
    powershell -NoProfile -Command ^
        "try { $r = Invoke-WebRequest 'http://127.0.0.1:8501/_stcore/health' -TimeoutSec 2 -UseBasicParsing; if ($r.StatusCode -eq 200) { exit 0 } } catch {}; exit 1" >nul 2>&1

    if not errorlevel 1 (
        echo [OK] Streamlit успешно запущен.
        start "" "http://localhost:8501"
        exit /b 0
    )

    timeout /t 2 /nobreak >nul
)

echo.
echo [ERROR] Streamlit не запустился за 60 секунд.
echo.
echo ========== STDOUT ==========
type "%LOG_DIR%\streamlit.out.log"
echo.
echo ========== STDERR ==========
type "%LOG_DIR%\streamlit.err.log"

exit /b 1