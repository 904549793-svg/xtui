@echo off
rem Launch xtui from any directory (does not rely on Scripts being in PATH)
setlocal
set "PYTHONPATH=%~dp0;%PYTHONPATH%"
python -m xtui %*
endlocal
