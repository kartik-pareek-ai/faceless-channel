@echo off
REM Runs one video on the queue and posts it to YouTube + Instagram.
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python -m autopost.main run --count 1
