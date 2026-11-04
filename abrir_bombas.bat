@echo off
rem Abre el digitalizador de curvas de bombas en el navegador (http://127.0.0.1:8080).
rem Para cerrarlo, cierra esta ventana o pulsa Ctrl + C en ella.
cd /d "%~dp0"
title Digitalizador de curvas de bombas
".venv\Scripts\python.exe" -m bombas
if errorlevel 1 pause
