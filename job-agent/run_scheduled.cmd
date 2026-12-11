@echo off
rem Launched (hidden, via run_hidden.vbs) by the "JobAgent Daily" scheduled task.
rem Appends each attempt's output and exit code to scheduled.log. If an attempt fails (for example the
rem PC just woke up and has no network yet), it waits and tries again, up to 5 attempts in all.
rem Exit code 2 means Google sign-in expired: retrying can't fix that, so it stops at once and
rem run_hidden.vbs shows an alert.
cd /d "%~dp0"
set JOBAGENT_UNATTENDED=1
if not defined JOBAGENT_PY set "JOBAGENT_PY=%USERPROFILE%\.venvs\job-agent\Scripts\python.exe"
if not defined RETRY_WAIT set RETRY_WAIT=60
set /a ping_count=%RETRY_WAIT%+1
set tries=0
:again
set /a tries+=1
echo ==== %date% %time% (attempt %tries% of 5) >> scheduled.log
call "%JOBAGENT_PY%" agent.py run --email >> scheduled.log 2>&1
set code=%errorlevel%
echo exit code %code% >> scheduled.log
if %code%==0 exit /b 0
if %code%==2 exit /b 2
if %tries% GEQ 5 exit /b %code%
echo retrying in %RETRY_WAIT% seconds >> scheduled.log
ping -n %ping_count% 127.0.0.1 >nul
goto again
