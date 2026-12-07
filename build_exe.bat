@echo off
title Build PC Tool - PyInstaller
echo ===================================================
echo             Compilation de timop.py                
echo ===================================================
echo.

:: 1. Nettoyage des anciens fichiers de build
echo [1/3] Nettoyage...
if exist "dist" rmdir /s /q "dist"
if exist "build" rmdir /s /q "build"
if exist "*.spec" del /q "*.spec"

:: 2. Definition du chemin des modules Python
set PYTHONPATH=E:\Lib\site-packages

:: 3. Compilation de l'application
echo [2/3] Compilation du fichier .exe...
E:\Scripts\pyinstaller.exe --onefile --noconsole --icon=icon.ico timop.py

:: 4. Verification du resultat
echo.
echo [3/3] Verification...
if exist "dist\timop.exe" (
    echo.
    echo ===================================================
    echo  SUCCES ! Votre fichier timop.exe est prêt dans :
    echo  %CD%\dist\timop.exe
    echo ===================================================
) else (
    echo.
    echo ERREUR : La création du fichier .exe a échoué.
)

echo.
pause