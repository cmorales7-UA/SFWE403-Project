@echo off
cd /d "%~dp0"

title UA-GDAS Email Server

REM Check if aiosmtpd is installed
python -m pip show aiosmtpd >nul 2>&1
if errorlevel 1 (
    python -m pip install aiosmtpd
    if errorlevel 1 (
        echo SMTP installation failed.
        pause
        exit /b 1
    )
)

echo Starting UA-GDAS SMTP Server...
echo Host: 127.0.0.1
echo Port: 1025
echo Keep this window open to receive test emails.
echo.

python -m aiosmtpd -n -l 127.0.0.1:1025

pause