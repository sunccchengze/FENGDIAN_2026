@echo off
REM Workstation one-click resumable ASME V&V 20 v2 runner (7 Fluent runs)
REM Usage: run_vv_pipeline.bat C:\meshes_3d_v2 C:\vv_runs_v2 32 fluent.exe
set MESH_DIR=%1
if "%MESH_DIR%"=="" set MESH_DIR=.\meshes_3d_v2
set WORK_DIR=%2
if "%WORK_DIR%"=="" set WORK_DIR=.\vv_runs_v2
set THREADS=%3
if "%THREADS%"=="" set THREADS=32
set FLUENT_BIN=%4
if "%FLUENT_BIN%"=="" set FLUENT_BIN=fluent.exe
python "%~dp0run_vv_pipeline.py" --fluent "%FLUENT_BIN%" --mesh-dir "%MESH_DIR%" --work-dir "%WORK_DIR%" --threads %THREADS%
