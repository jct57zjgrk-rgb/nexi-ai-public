@echo off
setlocal
cd /d "%~dp0"
title NEXI PUBLIC - helyi fejlesztoi inditas
if not exist ".env" (
  copy ".env.example" ".env" >nul
  echo Letrehoztam a .env fajlt.
  echo Nyisd meg, add meg a Supabase/OpenAI adatokat, majd inditsd ujra ezt a fajlt.
  notepad .env
  pause
  exit /b 0
)
py -m pip install -r requirements.txt
if errorlevel 1 goto error
py -m uvicorn main:app --host 127.0.0.1 --port 8000
exit /b 0
:error
echo A telepites nem sikerult.
pause
