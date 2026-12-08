@echo off
rem Runs all tests (unit + QGIS integration) with the QGIS Python interpreter.
rem Usage: run_tests.bat [path\to\python-qgis-ltr.bat]
setlocal
set "QGISPY=%~1"
if "%QGISPY%"=="" set "QGISPY=C:\Program Files\QGIS 3.44.15\bin\python-qgis-ltr.bat"
set QT_QPA_PLATFORM=offscreen
cd /d "%~dp0tests"
call "%QGISPY%" -W ignore -m unittest discover -s . -p "test_*.py" -v
endlocal
