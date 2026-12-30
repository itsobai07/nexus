@echo off
cd /d "%~dp0"
title NEXUS demo
python -E -s -B demo.py
if errorlevel 1 pause
