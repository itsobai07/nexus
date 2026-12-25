@echo off
cd /d "%~dp0"
title NEXUS 05 - phase verification
python -E -s -B check_phase.py %*
set "checkResult=%errorlevel%"
if not defined NYX_NONINTERACTIVE pause
exit /b %checkResult%
