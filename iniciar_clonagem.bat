@echo off
setlocal

where py >nul 2>nul
if %errorlevel%==0 (
    py -3 "%~dp0clonar_pdv.py"
    goto :fim
)

where python >nul 2>nul
if %errorlevel%==0 (
    python "%~dp0clonar_pdv.py"
    goto :fim
)

echo Python nao foi encontrado no PATH.
echo Instale o Python e tente novamente.
exit /b 1

:fim
endlocal
pause
