@echo off
setlocal
cd /d "%~dp0"
title NEXI PUBLIC - Windows alkalmazas

echo ==============================================
echo       NEXI PUBLIC - WINDOWS BUILD
echo ==============================================
echo.
py -m pip install -U pyinstaller pywebview
if errorlevel 1 goto error
py -m PyInstaller --noconfirm --clean --onefile --windowed --name "NEXI PUBLIC" --icon "%CD%\static\dani_ai.ico" --collect-all webview --collect-all pythonnet --collect-all clr_loader --distpath "%CD%\NEXI_PUBLIC_DESKTOP" --workpath "%CD%\build_nexi_public" --specpath "%CD%\build_nexi_public" desktop_public.py
if errorlevel 1 goto error
copy /Y "nexi_public_url.txt.example" "%CD%\NEXI_PUBLIC_DESKTOP\nexi_public_url.txt" >nul
if exist "%CD%\NEXI_PUBLIC_DESKTOP\NEXI PUBLIC.exe" (
  echo.
  echo KESZ: NEXI_PUBLIC_DESKTOP\NEXI PUBLIC.exe
  echo Elso inditaskor add meg a publikus URL-t.
  start "" "%CD%\NEXI_PUBLIC_DESKTOP"
  goto done
)
:error
echo.
echo A Windows build nem sikerult. Nezd meg a fenti hibat.
:done
pause
