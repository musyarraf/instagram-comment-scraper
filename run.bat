@echo off
title Instagram Comment Scraper
cd /d %~dp0
echo Menyiapkan kebutuhan, tunggu sebentar...
python -m pip install -r requirements.txt --quiet
python main.py
echo.
pause
