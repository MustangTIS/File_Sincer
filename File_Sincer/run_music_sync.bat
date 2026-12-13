@echo off
chcp 65001 >nul
setlocal

cd /d "%~dp0"
python "File_Sincer.py"

if errorlevel 1 (
    echo.
    echo 起動または実行中にエラーが発生しました。
    pause
)
exit /b %ERRORLEVEL%
