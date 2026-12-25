@echo off
cd /d "%~dp0"
title NEXUS 05 - Windows companion
python -E -s -B server.py --open
if errorlevel 1 pause
