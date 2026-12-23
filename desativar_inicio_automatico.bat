@echo off
chcp 65001 >nul
cd /d "%~dp0"
".\.venv\Scripts\python.exe" -c "from app.system_utils import set_autostart; r = set_autostart(False); print(r['message'])"
pause
