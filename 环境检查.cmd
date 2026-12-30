@echo off
setlocal
python -B -m unittest discover -s "%~dp0." -p test_tool.py -v
pause
