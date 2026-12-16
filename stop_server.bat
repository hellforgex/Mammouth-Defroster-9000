@echo off
title Stop Defrostr MCP Server
echo Stopping Defrostr MCP Server and Tailscale Funnel...
taskkill /F /IM Defrostr.exe 2>nul
taskkill /F /IM Defrostr-server.exe 2>nul
taskkill /F /IM MammouthDefroster9000.exe 2>nul
taskkill /F /IM MammouthDefroster9000-server.exe 2>nul
taskkill /F /IM python.exe /FI "WINDOWTITLE eq Defrostr*" 2>nul
"C:\Program Files\Tailscale\tailscale.exe" funnel --https=443 off
echo.
echo Server and Funnel stopped successfully.
pause
