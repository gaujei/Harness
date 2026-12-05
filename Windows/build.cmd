@echo off
rem Harness2 Windows build: CMake configure, build, then CTest.
rem   build.cmd                      normal build (prints ASAN=off)
rem   set RL_CHECK=asan && build.cmd  ASan build (prints ASAN=on)
rem   build.cmd --selftest           checks build and case-count guards
setlocal EnableExtensions DisableDelayedExpansion

rem UTF-8 console so the Chinese messages print correctly. Original code page is restored on exit.
for /f "tokens=2 delims=:." %%c in ('chcp') do set "OLDCP=%%c"
chcp 65001 >nul

if /i "%~1"=="--selftest" if /i not "%HARNESS2_SELFTEST_CHILD%"=="1" goto selftest
if /i "%~1"=="--selftest-child" shift

call :run_build
set "RC=%ERRORLEVEL%"
chcp %OLDCP%>nul
exit /b %RC%

:run_build
set "ROOT=%~dp0"
set "CMAKE=cmake"
if defined HARNESS2_CMAKE set "CMAKE=%HARNESS2_CMAKE%"
set "CTEST=ctest"
if defined HARNESS2_CTEST set "CTEST=%HARNESS2_CTEST%"

rem ---- Find Visual Studio with vswhere and load the x64 MSVC environment
if /i "%HARNESS2_SELFTEST%"=="1" goto vsok
set "VSWHERE=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe"
set "VSPATH="
if not exist "%VSWHERE%" goto novs
for /f "usebackq delims=" %%i in (`"%VSWHERE%" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do set "VSPATH=%%i"
if not defined VSPATH goto novs
set "VSDEV=%VSPATH%\Common7\Tools\VsDevCmd.bat"
if not exist "%VSDEV%" goto novs
call "%VSDEV%" -arch=x64 -host_arch=x64 >nul
goto vsok
:novs
echo 找不到 Visual Studio 的 C++ 工具，請先安裝 Build Tools
exit /b 1
:vsok

rem ---- Check CMake version (need 3.25 or newer)
set "CMVER="
for /f "tokens=3" %%v in ('call "%CMAKE%" --version 2^>nul') do if not defined CMVER set "CMVER=%%v"
if not defined CMVER (
  echo 需要 CMake 3.25+，目前讀到的版本是 %CMVER%
  exit /b 1
)
for /f "tokens=1,2 delims=." %%a in ("%CMVER%") do (
  set "CMMAJ=%%a"
  set "CMMIN=%%b"
)
if not defined CMMAJ (
  echo 需要 CMake 3.25+，目前讀到的版本是 %CMVER%
  exit /b 1
)
if %CMMAJ% LSS 3 (
  echo 需要 CMake 3.25+，目前讀到的版本是 %CMVER%
  exit /b 1
)
if %CMMAJ% EQU 3 if %CMMIN% LSS 25 (
  echo 需要 CMake 3.25+，目前讀到的版本是 %CMVER%
  exit /b 1
)

rem ---- Pick mode: RL_CHECK=asan turns on AddressSanitizer
set "MODE=normal"
set "ASAN=OFF"
set "ASANTXT=off"
if /i "%RL_CHECK: =%"=="asan" (
  set "MODE=asan"
  set "ASAN=ON"
  set "ASANTXT=on"
)
set "BDIR=%ROOT%build\%MODE%"
if defined HARNESS2_BUILD_DIR set "BDIR=%HARNESS2_BUILD_DIR%"

rem ---- Generator: Ninja if present, otherwise NMake Makefiles
set "GEN=NMake Makefiles"
where ninja >nul 2>nul && set "GEN=Ninja"

echo [configure] generator=%GEN% mode=%MODE%
call "%CMAKE%" -S "%ROOT%." -B "%BDIR%" -G "%GEN%" -DCMAKE_BUILD_TYPE=Debug -DHARNESS2_ASAN=%ASAN%
if errorlevel 1 exit /b 1

echo [build]
call "%CMAKE%" --build "%BDIR%"
if errorlevel 1 exit /b 1

echo [ctest]
pushd "%BDIR%"
call "%CTEST%" --output-on-failure
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" (
  popd
  exit /b 1
)

rem ---- Read the CTest case count from its documented summary line.
set "CASE_COUNT="
for /f "tokens=1,2,3,*" %%a in ('call "%CTEST%" -N') do (
  if /i "%%a %%b"=="Total Tests:" if not defined CASE_COUNT set "CASE_COUNT=%%c"
)
popd
if not defined CASE_COUNT (
  echo CASE_COUNT error: ctest -N 找不到 Total Tests: 數字
  exit /b 1
)

set "CASE_COUNT_BAD="
for /f "delims=0123456789" %%z in ("%CASE_COUNT%") do set "CASE_COUNT_BAD=1"
if defined CASE_COUNT_BAD (
  echo CASE_COUNT error: ctest -N 的 Total Tests 不是正整數 "%CASE_COUNT%"
  exit /b 1
)
if "%CASE_COUNT:~0,1%"=="0" (
  echo CASE_COUNT error: ctest -N 的 Total Tests 不是正整數 "%CASE_COUNT%"
  exit /b 1
)

rem ---- The checked-in marker may be overridden only for self tests.
set "CASEFILE=%ROOT%tests\case_count.txt"
if defined HARNESS2_CASE_FILE set "CASEFILE=%HARNESS2_CASE_FILE%"
if not exist "%CASEFILE%" (
  echo CASE_COUNT file error: 案例數檔案不存在 "%CASEFILE%"
  exit /b 1
)
set "CASE_LINES=0"
set "CASE_RAW="
for /f "usebackq delims=" %%n in ("%CASEFILE%") do (
  set /a CASE_LINES+=1
  set "CASE_RAW=%%n"
)
if not "%CASE_LINES%"=="1" (
  echo CASE_COUNT file error: 案例數檔案必須只有一個正整數 "%CASEFILE%"
  exit /b 1
)
call :validate_case_file
if errorlevel 1 (
  echo CASE_COUNT file error: 案例數檔案不是正整數 "%CASEFILE%"
  exit /b 1
)

echo CASE_COUNT=%CASE_COUNT%
if %CASE_COUNT% LSS %CASE_EXPECTED% (
  echo 案例數減少: 實際 %CASE_COUNT%，檔案 %CASE_EXPECTED%
  echo CASE_COUNT_DECREASED actual=%CASE_COUNT% expected=%CASE_EXPECTED%
  exit /b 1
)
if %CASE_COUNT% GTR %CASE_EXPECTED% (
  echo 請更新 case_count.txt 為 %CASE_COUNT%
  echo CASE_COUNT_UPDATE_REQUIRED value=%CASE_COUNT%
)
if not %CASE_COUNT% GTR %CASE_EXPECTED% echo CASE_COUNT marker check passed
echo ASAN=%ASANTXT%
chcp %OLDCP%>nul
exit /b 0

:validate_case_file
setlocal DisableDelayedExpansion
set "CASE_TRIMMED="
for /f "tokens=*" %%n in ("%CASE_RAW%") do set "CASE_TRIMMED=%%n"
if not defined CASE_TRIMMED goto validate_case_file_fail
for /f "delims=0123456789" %%z in ("%CASE_TRIMMED%") do goto validate_case_file_fail
if "%CASE_TRIMMED:~0,1%"=="0" goto validate_case_file_fail
endlocal & set "CASE_EXPECTED=%CASE_TRIMMED%"
exit /b 0

:validate_case_file_fail
endlocal
exit /b 1

:fail
chcp %OLDCP%>nul
exit /b 1

rem ---- Self tests use temporary marker files and do not change tracked files.
:selftest
set "HARNESS2_SELFTEST_CHILD=1"
set "TMPD=%TEMP%\h2selftest_!_%RANDOM%%RANDOM%"
mkdir "%TMPD%" 2>nul
if not exist "%TMPD%" goto selffail_setup
set "SELFTEST_PATH=%PATH%"
rem Write independent UTF-8 expectations before run_build can restore the code page.
rem /g reads pattern bytes from files; /l /x requires the complete literal line.
> "%TMPD%\case_guard.expected" echo 案例數減少: 實際 1，檔案 2
if errorlevel 1 goto selftest_fail
> "%TMPD%\case_more.expected" echo 請更新 case_count.txt 為 2
if errorlevel 1 goto selftest_fail
> "%TMPD%\fake_cmake_ok.cmd" (
  echo @echo off
  echo if /i "%%~1"=="--version" echo cmake version 3.25.0
  echo if /i "%%~1"=="-S" if not exist "%%~4" mkdir "%%~4"
  echo cmd /d /c exit 0
  echo goto :eof
)
> "%TMPD%\ctest.cmd" (
  echo @echo off
  echo if /i "%%~1"=="-N" echo Total Tests: 1
  echo cmd /d /c exit 0
  echo goto :eof
)

rem Each test begins with clean overrides so no test pollutes another.
set "HARNESS2_CMAKE="
set "HARNESS2_CASE_FILE="
set "HARNESS2_CTEST="
set "HARNESS2_SELFTEST="
set "HARNESS2_BUILD_DIR="
set "RL_CHECK="
> "%TMPD%\fake_cmake.cmd" echo @echo cmake version 3.10.0
set "HARNESS2_CMAKE=%TMPD%\fake_cmake.cmd"
set "HARNESS2_CTEST=%TMPD%\ctest.cmd"
set "HARNESS2_SELFTEST=1"
call :run_build > "%TMPD%\old_cmake.txt" 2>&1
set "RC=%ERRORLEVEL%"
set "BAD=0"
if "%RC%"=="0" set "BAD=1"
"%SystemRoot%\System32\findstr.exe" /c:"CMake 3.25+" "%TMPD%\old_cmake.txt" >nul || set "BAD=1"
if "%BAD%"=="1" (
  echo test_build_rejects_old_cmake FAIL, exit code %RC%
  type "%TMPD%\old_cmake.txt"
  goto selftest_fail
)
echo test_build_rejects_old_cmake PASS

set "HARNESS2_CMAKE="
set "HARNESS2_CASE_FILE="
set "HARNESS2_CTEST="
set "HARNESS2_SELFTEST="
set "HARNESS2_BUILD_DIR="
set "RL_CHECK="
> "%TMPD%\case_guard.txt" echo 2
set "HARNESS2_CMAKE=%TMPD%\fake_cmake_ok.cmd"
set "HARNESS2_CTEST=%TMPD%\ctest.cmd"
set "HARNESS2_CASE_FILE=%TMPD%\case_guard.txt"
set "HARNESS2_SELFTEST=1"
set "HARNESS2_BUILD_DIR=%TMPD%\build_guard"
set "PATH=%TMPD%;%SELFTEST_PATH%"
call :run_build > "%TMPD%\case_guard.out" 2>&1
set "RC=%ERRORLEVEL%"
set "BAD=0"
if "%RC%"=="0" set "BAD=1"
"%SystemRoot%\System32\findstr.exe" /x /c:"CASE_COUNT=1" "%TMPD%\case_guard.out" >nul || set "BAD=1"
"%SystemRoot%\System32\findstr.exe" /x /c:"CASE_COUNT_DECREASED actual=1 expected=2" "%TMPD%\case_guard.out" >nul || set "BAD=1"
"%SystemRoot%\System32\findstr.exe" /l /x /g:"%TMPD%\case_guard.expected" "%TMPD%\case_guard.out" >nul || set "BAD=1"
if "%BAD%"=="1" (
  echo test_case_count_guard FAIL, exit code %RC%
  type "%TMPD%\case_guard.out"
  goto selftest_fail
)
echo test_case_count_guard PASS

set "HARNESS2_CMAKE="
set "HARNESS2_CASE_FILE="
set "HARNESS2_CTEST="
set "HARNESS2_SELFTEST="
set "HARNESS2_BUILD_DIR="
set "RL_CHECK="
set "HARNESS2_CMAKE=%TMPD%\fake_cmake_ok.cmd"
set "HARNESS2_CTEST=%TMPD%\ctest.cmd"
set "HARNESS2_CASE_FILE=%TMPD%\missing_case_count.txt"
set "HARNESS2_SELFTEST=1"
set "HARNESS2_BUILD_DIR=%TMPD%\build_missing"
set "PATH=%TMPD%;%SELFTEST_PATH%"
call :run_build > "%TMPD%\case_missing.out" 2>&1
set "RC=%ERRORLEVEL%"
set "BAD=0"
if "%RC%"=="0" set "BAD=1"
"%SystemRoot%\System32\findstr.exe" /c:"CASE_COUNT file error:" "%TMPD%\case_missing.out" >nul || set "BAD=1"
if "%BAD%"=="1" (
  echo test_case_count_bad_file FAIL, missing-file exit code %RC%
  type "%TMPD%\case_missing.out"
  goto selftest_fail
)

set "HARNESS2_CMAKE="
set "HARNESS2_CASE_FILE="
set "HARNESS2_CTEST="
set "HARNESS2_SELFTEST="
set "HARNESS2_BUILD_DIR="
set "RL_CHECK="
> "%TMPD%\case_bad.txt" echo 1!
set "HARNESS2_CMAKE=%TMPD%\fake_cmake_ok.cmd"
set "HARNESS2_CTEST=%TMPD%\ctest.cmd"
set "HARNESS2_CASE_FILE=%TMPD%\case_bad.txt"
set "HARNESS2_SELFTEST=1"
set "HARNESS2_BUILD_DIR=%TMPD%\build_bad"
set "PATH=%TMPD%;%SELFTEST_PATH%"
call :run_build > "%TMPD%\case_bad.out" 2>&1
set "RC=%ERRORLEVEL%"
set "BAD=0"
if "%RC%"=="0" set "BAD=1"
"%SystemRoot%\System32\findstr.exe" /c:"CASE_COUNT file error:" "%TMPD%\case_bad.out" >nul || set "BAD=1"
if "%BAD%"=="1" (
  echo test_case_count_bad_file FAIL, trailing-bang exit code %RC%
  type "%TMPD%\case_bad.out"
  goto selftest_fail
)

> "%TMPD%\case_bad.txt" echo !1
call :run_build > "%TMPD%\case_bad_leading.out" 2>&1
set "RC=%ERRORLEVEL%"
set "BAD=0"
if "%RC%"=="0" set "BAD=1"
"%SystemRoot%\System32\findstr.exe" /c:"CASE_COUNT file error:" "%TMPD%\case_bad_leading.out" >nul || set "BAD=1"
if "%BAD%"=="1" (
  echo test_case_count_bad_file FAIL, leading-bang exit code %RC%
  type "%TMPD%\case_bad_leading.out"
  goto selftest_fail
)

set "HARNESS2_CMAKE="
set "HARNESS2_CASE_FILE="
set "HARNESS2_CTEST="
set "HARNESS2_SELFTEST="
set "HARNESS2_BUILD_DIR="
set "RL_CHECK="
> "%TMPD%\case_two_lines.txt" (
  echo 1
  echo 2
)
set "HARNESS2_CMAKE=%TMPD%\fake_cmake_ok.cmd"
set "HARNESS2_CTEST=%TMPD%\ctest.cmd"
set "HARNESS2_CASE_FILE=%TMPD%\case_two_lines.txt"
set "HARNESS2_SELFTEST=1"
set "HARNESS2_BUILD_DIR=%TMPD%\build_two_lines"
set "PATH=%TMPD%;%SELFTEST_PATH%"
call :run_build > "%TMPD%\case_two_lines.out" 2>&1
set "RC=%ERRORLEVEL%"
set "BAD=0"
if "%RC%"=="0" set "BAD=1"
"%SystemRoot%\System32\findstr.exe" /c:"CASE_COUNT file error:" "%TMPD%\case_two_lines.out" >nul || set "BAD=1"
if "%BAD%"=="1" (
  echo test_case_count_bad_file FAIL, two-line exit code %RC%
  type "%TMPD%\case_two_lines.out"
  goto selftest_fail
)
echo test_case_count_bad_file PASS

set "HARNESS2_CMAKE="
set "HARNESS2_CASE_FILE="
set "HARNESS2_CTEST="
set "HARNESS2_SELFTEST="
set "HARNESS2_BUILD_DIR="
set "RL_CHECK="
set "PATH=%SELFTEST_PATH%"
> "%TMPD%\case_more.txt" echo 1
copy /y "%TMPD%\case_more.txt" "%TMPD%\case_more.before" >nul
set "HARNESS2_CMAKE=%TMPD%\fake_cmake_ok.cmd"
> "%TMPD%\ctest.cmd" (
  echo @echo off
  echo if /i "%%~1"=="-N" echo Total Tests: 2
  echo cmd /d /c exit 0
  echo goto :eof
)
set "HARNESS2_CASE_FILE=%TMPD%\case_more.txt"
set "HARNESS2_CTEST=%TMPD%\ctest.cmd"
set "HARNESS2_SELFTEST=1"
set "HARNESS2_BUILD_DIR=%TMPD%\build_more"
set "PATH=%TMPD%;%SELFTEST_PATH%"
call :run_build > "%TMPD%\case_more.out" 2>&1
set "RC=%ERRORLEVEL%"
set "BAD=0"
if not "%RC%"=="0" set "BAD=1"
"%SystemRoot%\System32\findstr.exe" /x /c:"CASE_COUNT=2" "%TMPD%\case_more.out" >nul || set "BAD=1"
"%SystemRoot%\System32\findstr.exe" /x /c:"CASE_COUNT_UPDATE_REQUIRED value=2" "%TMPD%\case_more.out" >nul || set "BAD=1"
"%SystemRoot%\System32\findstr.exe" /l /x /g:"%TMPD%\case_more.expected" "%TMPD%\case_more.out" >nul || set "BAD=1"
"%SystemRoot%\System32\fc.exe" /b "%TMPD%\case_more.before" "%TMPD%\case_more.txt" >nul || set "BAD=1"
if "%BAD%"=="1" (
  echo test_case_count_more_prints_hint FAIL, exit code %RC%
  type "%TMPD%\case_more.out"
  goto selftest_fail
)
echo test_case_count_more_prints_hint PASS

set "PATH=%SELFTEST_PATH%"
rmdir /s /q "%TMPD%" 2>nul
chcp %OLDCP%>nul
exit /b 0

:selftest_fail
set "PATH=%SELFTEST_PATH%"
rmdir /s /q "%TMPD%" 2>nul
chcp %OLDCP%>nul
exit /b 1

:selffail_setup
echo selftest FAIL: 無法建立暫存目錄 "%TMPD%"
chcp %OLDCP%>nul
exit /b 1
