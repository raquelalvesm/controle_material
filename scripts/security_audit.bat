@echo off
setlocal EnableExtensions

pushd "%~dp0.."

set "PYTHON_EXE=E:\DevApps\python_core\python.exe"
if exist "venv\Scripts\python.exe" set "PYTHON_EXE=%CD%\venv\Scripts\python.exe"
set "PYTHONPATH=%CD%"

echo ============================================================
echo   Auditoria DevSecOps - PatrimonioOS (Ver_002)
echo ============================================================
echo.

echo [1/3] Executando testes automatizados (pytest)...
"%PYTHON_EXE%" -m pytest -v
echo.

echo [2/3] Verificando vulnerabilidades de dependencias (pip-audit)...
"%PYTHON_EXE%" -m pip_audit -r requirements.txt 2>nul
if not %errorlevel%==0 (
    echo [INFO] pip-audit nao instalado ou encontrou alertas. Para instalar: pip install pip-audit
)
echo.

echo [3/3] Analise estatica de seguranca SAST (bandit)...
"%PYTHON_EXE%" -m bandit -r app -ll 2>nul
if not %errorlevel%==0 (
    echo [INFO] bandit nao instalado ou encontrou alertas. Para instalar: pip install bandit
)
echo.

pause
popd
endlocal
