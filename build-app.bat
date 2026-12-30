@echo off
rem Builds FlowDict.exe (PyInstaller onedir) and installs it to
rem %LOCALAPPDATA%\Programs\FlowDict with Start Menu + Desktop shortcuts.
cd /d "%~dp0"

echo [1/5] Generating icon...
".venv\Scripts\python.exe" make_icon.py || goto :error

echo [2/5] Building FlowDict.exe (this takes a few minutes)...
".venv\Scripts\python.exe" -m PyInstaller --noconfirm FlowDict.spec || goto :error

echo [3/5] Installing to %LOCALAPPDATA%\Programs\FlowDict...
set "TARGET=%LOCALAPPDATA%\Programs\FlowDict"
if exist "%TARGET%" rmdir /s /q "%TARGET%"
xcopy /e /i /q "dist\FlowDict" "%TARGET%" >nul || goto :error

echo [4/5] Creating shortcuts...
powershell -NoProfile -Command ^
  "$ws = New-Object -ComObject WScript.Shell;" ^
  "$sm = [Environment]::GetFolderPath('Programs');" ^
  "$s = $ws.CreateShortcut(\"$sm\FlowDict.lnk\"); $s.TargetPath = \"%TARGET%\FlowDict.exe\"; $s.Save();" ^
  "$d = $ws.CreateShortcut(\"$env:USERPROFILE\Desktop\FlowDict.lnk\"); $d.TargetPath = \"%TARGET%\FlowDict.exe\"; $d.Save();" || goto :error

echo [5/5] Running self-test of the packaged app...
"%TARGET%\FlowDict.exe" --selftest
timeout /t 6 /nobreak >nul
if exist "%TEMP%\flowdict_selftest.txt" (
  type "%TEMP%\flowdict_selftest.txt"
) else (
  echo WARNING: self-test report not found.
)

echo.
echo Done. Start it from the Start Menu or Desktop shortcut.
goto :eof

:error
echo BUILD FAILED
exit /b 1
