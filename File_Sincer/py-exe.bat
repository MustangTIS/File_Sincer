@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ==================================================
echo File_Sincer EXE ビルドを開始します...
echo ==================================================

pyinstaller --noconsole --onefile --hidden-import=pystray._win32 --icon=File_Sincer.ico File_Sincer.py

echo.
echo ==================================================
echo ビルド処理が終了しました。（dist\File_Sincer.exe を確認してください）
echo ==================================================
pause