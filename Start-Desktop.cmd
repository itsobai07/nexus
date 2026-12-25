@echo off
cd /d "%~dp0"
title NEXUS desktop
python -E -s -B server.py --open --desk
if errorlevel 1 pause
