@echo off
title DingTalk API Service
color 0A

echo ==================================================
echo          DingTalk API Service v1.0
echo ==================================================
echo.

echo [%date% %time%] Starting API Service...
echo.

REM 激活虚拟环境（如果有）
if exist "..\venv\Scripts\activate.bat" (
    echo Activating virtual environment...
    call ..\venv\Scripts\activate.bat
)

REM 启动API服务
python api_server.py

if errorlevel 1 (
    echo.
    echo [ERROR] Service failed to start!
    echo Please check the error messages above.
) else (
    echo.
    echo [INFO] Service stopped normally.
)

echo.
pause