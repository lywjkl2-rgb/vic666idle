@echo off
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
chcp 65001 >nul
for %%F in (launcher.py experiments.py journal.py journal_extract.py sample_journal.txt mod\VIC666Journal\VIC666Journal.modinfo collector.py scout.py src\c03_adapter.py src\evaluator.py src\site_tracker.py src\g08.py sample.txt mod\VIC666Collector\VIC666Collector.modinfo mod\VIC666Scout\VIC666Scout.modinfo) do (
  if not exist "%%F" (
    echo [T07.4-RC1] Missing %%F
    echo ZIP 전체를 압축 해제한 후 그 폴더 안의 START.cmd를 실행하세요.
    popd
    pause
    exit /b 1
  )
)
set "PYEXE=%LOCALAPPDATA%\vic666\py31312\python.exe"
if exist "%PYEXE%" goto run
set "FRAMEWORK="
set "SELECTED=%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\selected-framework"
if exist "%SELECTED%" set /p "FRAMEWORK="<"%SELECTED%"
if defined FRAMEWORK if exist "%FRAMEWORK%\dependencies\python\python.exe" (
  set "PYEXE=%FRAMEWORK%\dependencies\python\python.exe"
  goto run
)
if /i "%~1"=="check" goto missing
echo Python 3.13.12 x64 - www.python.org - 10.4 MB
echo Local folder: "%LOCALAPPDATA%\vic666\py31312"
choice /C YN /M "Download and verify the private runtime"
if errorlevel 2 goto done
powershell.exe -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; $dir=Split-Path -Parent $env:PYEXE; $tmp=Join-Path $env:TEMP ([guid]::NewGuid().ToString()+'.zip'); try { [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -UseBasicParsing -Uri 'https://www.python.org/ftp/python/3.13.12/python-3.13.12-embed-amd64.zip' -OutFile $tmp; if ((Get-FileHash -LiteralPath $tmp -Algorithm SHA256).Hash -ne '76f238f606250c87c6beac75dccd35ee99070a13490555936abb6cb64ecce3d0') { throw 'SHA256 mismatch' }; $stage=$dir+'-'+[guid]::NewGuid().ToString(); Expand-Archive -LiteralPath $tmp -DestinationPath $stage; if (Test-Path -LiteralPath $dir) { throw 'Destination exists' }; Move-Item -LiteralPath $stage -Destination $dir } finally { if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp } }"
if errorlevel 1 goto missing
:run
if /i "%~1"=="check" (
  "%PYEXE%" -I -X utf8 launcher.py --check
  if errorlevel 1 goto failed
  popd
  exit /b 0
)
"%PYEXE%" -I -X utf8 launcher.py
if errorlevel 1 goto failed
:done
popd
pause
exit /b 0
:missing
echo Runtime unavailable. Check internet access and restart START.cmd.
:failed
popd
if /i not "%~1"=="check" pause
exit /b 1
