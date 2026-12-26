@echo off
cd /d "%~dp0"
python -m PyInstaller --noconfirm --clean --onefile --windowed --noupx --name TempCleaner --icon assets\icon.ico --version-file version.txt --add-data "assets;assets" TempCleaner.pyw
