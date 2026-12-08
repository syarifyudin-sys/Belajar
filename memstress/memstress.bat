@echo off
rem Launcher for memstress.py on Windows.
rem Put a shortcut to this file on the desktop, or pin it, and assign a hotkey
rem (right-click shortcut > Properties > Shortcut key, e.g. Ctrl+Alt+R).
rem Extra arguments are passed through, e.g.:  memstress.bat --percent 85 --seconds 120
setlocal
set SCRIPT=%~dp0memstress.py
where py >nul 2>nul && (py -3 "%SCRIPT%" %* & goto :end)
where python >nul 2>nul && (python "%SCRIPT%" %* & goto :end)
echo Python 3 not found. Install it from https://www.python.org/downloads/
:end
echo.
pause
endlocal
