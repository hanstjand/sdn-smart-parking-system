@echo off
REM Closes port 9000 again (removes the "ParkSmart 9000" rule). Asks for administrator rights.
net session >nul 2>&1
if errorlevel 1 (
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)
netsh advfirewall firewall delete rule name="ParkSmart 9000"
echo.
echo Port 9000 is closed again. Press a key to close.
pause >nul
