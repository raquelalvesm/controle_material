@echo off
setlocal EnableExtensions

title PatrimonioOS - Controle de Material Permanente (Ver_002)

set "PORTA=8003"
set "URL=http://127.0.0.1:%PORTA%"

pushd "%~dp0"

if not exist "app\main.py" (
    echo [ERRO] Arquivo app\main.py nao encontrado em %CD%
    pause
    popd
    exit /b 1
)

rem Verifica se o servidor ja esta em execucao na porta configurada
netstat -ano | findstr ":%PORTA% " | findstr "LISTENING" >nul 2>&1
if %errorlevel%==0 (
    echo [INFO] Servidor ja esta em execucao em %URL%.
    echo [INFO] Abrindo o navegador...
    start "" "%URL%"
    popd
    exit /b 0
)

rem Seleciona o interpretador Python (prioridade: venv local -> Python portatil E:\DevApps -> PATH)
set "PYTHON_EXE="
if exist "venv\Scripts\python.exe" (
    set "PYTHON_EXE=%CD%\venv\Scripts\python.exe"
) else if exist "E:\DevApps\python_core\python.exe" (
    set "PYTHON_EXE=E:\DevApps\python_core\python.exe"
) else (
    where python >nul 2>&1
    if %errorlevel%==0 (
        set "PYTHON_EXE=python"
    )
)

if "%PYTHON_EXE%"=="" (
    echo [ERRO] Python nao encontrado.
    echo Verifique se o ambiente virtual ^(venv^) ou E:\DevApps\python_core\python.exe esta disponivel.
    pause
    popd
    exit /b 1
)

rem Verifica dependencias essenciais e instala automaticamente se faltarem
"%PYTHON_EXE%" -c "import uvicorn, fastapi, sqlalchemy, jose, pwdlib, jinja2, multipart, pydantic_settings" >nul 2>&1
if not %errorlevel%==0 (
    echo [INFO] Instalando dependencias do Ver_002 via requirements.txt...
    "%PYTHON_EXE%" -m pip install -r requirements.txt
    if not %errorlevel%==0 (
        echo [ERRO] Falha ao instalar dependencias.
        pause
        popd
        exit /b 1
    )
)

echo ============================================================
echo   PatrimonioOS - Controle de Material Permanente ^(Ver_002^)
echo   Python : %PYTHON_EXE%
echo   URL    : %URL%
echo ============================================================
echo.
echo [INFO] Iniciando servidor e abrindo o navegador em instantes...
echo [INFO] Pressione CTRL+C nesta janela para encerrar o servidor.
echo.

start "" /b cmd /c "ping -n 3 127.0.0.1 >nul && start %URL%"

set "PYTHONPATH=%CD%"
"%PYTHON_EXE%" -m uvicorn app.main:app --host 127.0.0.1 --port %PORTA%

if not %errorlevel%==0 (
    echo.
    echo [ERRO] O servidor foi encerrado com erro ^(codigo %errorlevel%^).
    pause
)

popd
endlocal
