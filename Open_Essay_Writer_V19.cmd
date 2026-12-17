@echo off
cd /d "%~dp0"
where pyw.exe >nul 2>nul
if not errorlevel 1 (
    start "" pyw.exe "%~dp0Essay_Writer_V19.py"
    exit /b
)
where py.exe >nul 2>nul
if not errorlevel 1 (
    py.exe "%~dp0Essay_Writer_V19.py"
    if errorlevel 1 pause
    exit /b
)
where python.exe >nul 2>nul
if not errorlevel 1 (
    python.exe "%~dp0Essay_Writer_V19.py"
    if errorlevel 1 pause
    exit /b
)
echo Python was not found. Install Python for Windows to use Essay Writer.
pause
exit /b 1
