@echo off
rem Memes controles que plugins.qgis.org avant de construire le zip :
rem Flake8 (sans E501), Bandit, detect-secrets, enumerations Qt6/QGIS.
rem Usage : scripts\check_release.bat [python_avec_outils] [python-qgis-ltr.bat]
setlocal
set "PY=%~1"
if "%PY%"=="" set "PY=C:\Python314\python.exe"
set "QGISPY=%~2"
if "%QGISPY%"=="" set "QGISPY=C:\Program Files\QGIS 3.44.15\bin\python-qgis-ltr.bat"
cd /d "%~dp0.."
set FAIL=0

echo == Flake8
"%PY%" -m flake8 --extend-ignore=E501 koboconnector || set FAIL=1

echo == Bandit
"%PY%" -m bandit -q -r koboconnector || set FAIL=1

echo == detect-secrets
"%PY%" -m detect_secrets scan --all-files koboconnector > "%TEMP%\kc_secrets.json" || set FAIL=1
"%PY%" -c "import json,sys; r=json.load(open(sys.argv[1]))['results']; [print(f, x['line_number'], x['type']) for f,v in r.items() for x in v]; sys.exit(1 if r else 0)" "%TEMP%\kc_secrets.json" || set FAIL=1

echo == Enumerations Qt6
set QT_QPA_PLATFORM=offscreen
call "%QGISPY%" -W ignore scripts\check_qt6_enums.py koboconnector || set FAIL=1

if "%FAIL%"=="1" (
  echo ECHEC : corriger avant de construire le zip.
  exit /b 1
)
echo OK : les quatre controles passent.
endlocal
