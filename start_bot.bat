@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul

cd /d "%~dp0"

set "VENV_DIR=bot_gateway\.venv"
set "VENV_PY=%VENV_DIR%\Scripts\python.exe"
set "REQ_FILE=bot_gateway\requirements.txt"
set "MARKER_FILE=%VENV_DIR%\.deps_installed"

set "SYS_PY="
where python >nul 2>&1
if %errorlevel%==0 (
    set "SYS_PY=python"
) else (
    where py >nul 2>&1
    if %errorlevel%==0 (
        set "SYS_PY=py -3"
    )
)

if "%SYS_PY%"=="" (
    echo 未找到 Python，请先安装 Python 3.11 或更高版本。
    exit /b 1
)

%SYS_PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)"
if %errorlevel% neq 0 (
    echo 当前 Python 版本过低，请使用 Python 3.11 或更高版本。
    exit /b 1
)

if not exist "%VENV_PY%" (
    echo 首次运行，正在创建虚拟环境 ^(%VENV_DIR%^)...
    %SYS_PY% -m venv "%VENV_DIR%"
    if %errorlevel% neq 0 exit /b 1
)

set "NEED_INSTALL=0"
if not exist "%MARKER_FILE%" set "NEED_INSTALL=1"

if "%NEED_INSTALL%"=="1" (
    echo 正在安装/更新依赖...
    "%VENV_PY%" -m pip install --upgrade pip -q
    "%VENV_PY%" -m pip install -r "%REQ_FILE%"
    if %errorlevel% neq 0 exit /b 1
    type nul > "%MARKER_FILE%"
)

"%VENV_PY%" -m bot_gateway.main %*
exit /b %errorlevel%
