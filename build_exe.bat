@echo off
echo Construction de l'executable DatlyLoyer...
pyinstaller --noconsole --onefile --name "DatlyLoyer" --collect-all customtkinter main.py
echo.
echo Termine ! L'executable se trouve dans le dossier dist\DatlyLoyer.exe
pause
