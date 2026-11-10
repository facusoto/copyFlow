@echo off
cd /d "%~dp0"
title copyFlow - Simular tarjeta
rem Arrastra una carpeta sobre este .bat y aparece como una unidad nueva,
rem igual que si conectaras una tarjeta. copyFlow la detecta sola.
rem Ojo: la carpeta no puede estar en un disco marcado como ignorado (ej. D: o G:).

if "%~1"=="" (
  echo.
  echo   Arrastra una carpeta sobre este archivo para simular una tarjeta.
  echo   Tip: una carpeta con DCIM\DJI_001\... se reconoce como dron.
  echo.
  pause
  exit /b
)
if not exist "%~1\" (
  echo "%~1" no es una carpeta.
  pause
  exit /b
)

set "LETRA="
for %%L in (T U V W X Y) do if not defined LETRA if not exist %%L:\ set "LETRA=%%L:"
if not defined LETRA (
  echo No quedan letras libres entre T: e Y:.
  pause
  exit /b
)

subst %LETRA% "%~1"
echo.
echo   Tarjeta simulada en %LETRA%  ^>  %~1
echo.
echo   Cuando termines, volve a esta ventana y apreta una tecla para "sacarla".
echo   (Si cerras la ventana con la X, sacala a mano con:  subst %LETRA% /d)
echo.
pause >nul
subst %LETRA% /d
echo   Tarjeta %LETRA% retirada.
timeout /t 2 >nul
