@echo off
cd /d "%~dp0"
python -m PyInstaller --noconfirm --clean --onefile --windowed --noupx --name TempCleaner --icon assets\icon.ico --version-file src\version.txt --add-data "assets;assets" src\TempCleaner.pyw
