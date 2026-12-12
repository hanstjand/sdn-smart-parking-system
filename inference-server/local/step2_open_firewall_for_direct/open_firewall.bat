@echo off
REM One-time: allow the VM to connect to port 9000 on this computer (asks for administrator rights).
net session >nul 2>&1
if errorlevel 1 (
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)
netsh advfirewall firewall delete rule name="ParkSmart 9000" >nul 2>&1
netsh advfirewall firewall add rule name="ParkSmart 9000" dir=in action=allow protocol=TCP localport=9000
echo.
echo Port 9000 is open for ParkSmart. Press a key to close.
pause >nul
