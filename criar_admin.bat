@echo off
setlocal EnableExtensions

pushd "%~dp0"

set "PYTHON_EXE="
if exist "venv\Scripts\python.exe" (
    set "PYTHON_EXE=%CD%\venv\Scripts\python.exe"
) else if exist "E:\DevApps\python_core\python.exe" (
    set "PYTHON_EXE=E:\DevApps\python_core\python.exe"
) else (
    where python >nul 2>&1
    if %errorlevel%==0 set "PYTHON_EXE=python"
)

if "%PYTHON_EXE%"=="" (
    echo [ERRO] Python nao encontrado.
    pause
    popd
    exit /b 1
)

"%PYTHON_EXE%" criar_usuario.py --nome "Administrador" --login "admin" --senha "12345678" --perfil "admin" --atualizar
echo.
pause
popd
endlocal
