@echo off
cd /d "%~dp0"
echo ============================================================
echo   PHASE-0 LIVE DEMO (Ananiah Biju Jacob - 2362031)
echo ============================================================
echo.
python demo_phase0.py
echo.
echo Running fast unit tests...
python -m pytest -v -k "not compaction_benchmark"
echo.
echo Opening Phase-0 visual HTML report in your browser...
start "" "results\phase0_report.html"
echo.
pause
