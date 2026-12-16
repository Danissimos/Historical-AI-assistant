@echo off
setlocal
chcp 65001 > nul

for %%I in ("%~dp0..") do set "PROJECT_ROOT=%%~fI"
cd /d "%PROJECT_ROOT%"

set "COMPOSE=docker compose -f "%PROJECT_ROOT%\docker-compose.yml""

echo.
echo ==========================================
echo   Starting PostgreSQL infrastructure
echo ==========================================
echo.

where docker > nul 2>&1
if errorlevel 1 (
    echo [ERROR] Docker не найден.
    exit /b 1
)

REM ============================================================
REM Запуск Docker Desktop, если Docker Engine недоступен
REM ============================================================

docker info >nul 2>&1

if not errorlevel 1 (
    echo [OK] Docker Desktop уже запущен.
    goto DOCKER_READY
)

echo [INFO] Docker Desktop не запущен. Запускаю...

set "DOCKER_DESKTOP=%LOCALAPPDATA%\Programs\DockerDesktop\Docker Desktop.exe"

if not exist "%DOCKER_DESKTOP%" (
    set "DOCKER_DESKTOP=%ProgramFiles%\Docker\Docker\Docker Desktop.exe"
)

if not exist "%DOCKER_DESKTOP%" (
    echo [ERROR] Docker Desktop.exe не найден.
    echo Проверьте установку Docker Desktop.
    exit /b 1
)

echo [INFO] Путь к Docker Desktop найден.
start "" "%DOCKER_DESKTOP%"

echo [INFO] Ожидаю запуска Docker Engine...

for /L %%i in (1,1,90) do (
    docker info >nul 2>&1

    if not errorlevel 1 (
        echo [OK] Docker Engine успешно запущен.
        goto DOCKER_READY
    )

    timeout /t 2 /nobreak >nul
)

echo [ERROR] Docker Engine не запустился за 180 секунд.
exit /b 1

:DOCKER_READY

if not exist "%PROJECT_ROOT%\docker-compose.yml" (
    echo [ERROR] docker-compose.yml не найден.
    exit /b 1
)

docker compose -f "%PROJECT_ROOT%\docker-compose.yml" config -q
if errorlevel 1 (
    echo [ERROR] Ошибка docker-compose.yml.
    exit /b 1
)

call :ensure_container age17 age
if errorlevel 1 exit /b 1

call :ensure_container vector17 vector
if errorlevel 1 exit /b 1

echo.
echo [INFO] Ожидаю готовности PostgreSQL...

for /L %%i in (1,1,60) do (
    docker exec age17 pg_isready -U postgres -d knowledge_graph_ai_assistant >nul 2>&1
    if not errorlevel 1 (
        docker exec vector17 pg_isready -U postgres -d knowledge_graph_ai_assistant >nul 2>&1
        if not errorlevel 1 (
            echo [OK] AGE и pgvector доступны.
            exit /b 0
        )
    )
    timeout /t 2 /nobreak > nul
)

echo [ERROR] PostgreSQL не отвечает за 120 секунд.
docker ps -a
exit /b 1


:ensure_container
set "CONTAINER=%~1"
set "SERVICE=%~2"

docker inspect "%CONTAINER%" > nul 2>&1

if errorlevel 1 (
    echo [INFO] Контейнер %CONTAINER% не существует. Создаю...
    docker compose -f "%PROJECT_ROOT%\docker-compose.yml" up -d "%SERVICE%"
    if errorlevel 1 exit /b 1
    exit /b 0
)

for /f %%S in ('docker inspect --format="{{.State.Status}}" "%CONTAINER%"') do set "STATUS=%%S"

if /i "%STATUS%"=="running" (
    echo [OK] Контейнер %CONTAINER% уже запущен.
    exit /b 0
)

echo [INFO] Запускаю существующий контейнер %CONTAINER%...
docker start "%CONTAINER%"
if errorlevel 1 exit /b 1

exit /b 0