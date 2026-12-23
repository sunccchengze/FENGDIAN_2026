@echo off
REM ASME V&V 7-case one-click start / checkpoint resume / auto-accept (lab Windows workstation).
REM Zero repository modification: set FLUENT_EXE if not already on PATH, then double-click.
setlocal
cd /d "%~dp0.."
if "%ASME_VV_OUT%"=="" set "ASME_VV_OUT=%~dp0..\materials\田铭雨\20261222_VV拆解\run"
if not "%FLUENT_EXE%"=="" set "PATH=%FLUENT_EXE%\..;%PATH%"
echo [1/3] Starting or resuming 7-case ASME V^&V batch: %ASME_VV_OUT%
python tools\asme_vv_batch.py --root "%ASME_VV_OUT%" --resume
if errorlevel 1 (
  echo [STOP] Batch not finished or gate failed. Re-run this .bat to resume from the last completed case.
  exit /b %errorlevel%
)
echo [2/3] Running independent acceptance
python tools\asme_vv_batch.py --root "%ASME_VV_OUT%" --accept
if errorlevel 1 (
  echo [FAIL] Acceptance failed; see acceptance.json
  exit /b %errorlevel%
)
echo [3/3] DONE. Deliverables: %ASME_VV_OUT%\acceptance.json and gci_three_grids.csv
endlocal
