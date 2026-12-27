@echo off
setlocal
cd /d "%~dp0"
set "QT_QPA_PLATFORM=offscreen"
set "RESULT=%TEMP%\Omega-Studio-Tests-%RANDOM%.txt"
python.exe -m unittest -v tests pro_tests studio_tests upgrade_tests > "%RESULT%" 2>&1
set "STATUS=%ERRORLEVEL%"
type "%RESULT%"
echo Results saved to "%RESULT%"
pause
exit /b %STATUS%
