@echo off
rem Harness2 Windows build: CMake configure, build, then CTest.
rem   build.cmd                      normal build (prints ASAN=off)
rem   set RL_CHECK=asan && build.cmd  ASan build (prints ASAN=on)
rem   build.cmd --selftest           checks that CMake older than 3.25 is rejected
setlocal EnableExtensions EnableDelayedExpansion

rem UTF-8 console so the Chinese messages print correctly. Original code page is restored on exit.
for /f "tokens=2 delims=:." %%c in ('chcp') do set "OLDCP=%%c"
chcp 65001 >nul

if /i "%~1"=="--selftest" goto selftest

set "ROOT=%~dp0"
set "CMAKE=cmake"
if defined HARNESS2_CMAKE set "CMAKE=%HARNESS2_CMAKE%"

rem ---- Find Visual Studio with vswhere and load the x64 MSVC environment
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
goto fail
:vsok

rem ---- Check CMake version (need 3.25 or newer)
set "CMVER="
for /f "tokens=3" %%v in ('"%CMAKE%" --version 2^>nul') do if not defined CMVER set "CMVER=%%v"
if not defined CMVER goto oldcm
for /f "tokens=1,2 delims=." %%a in ("%CMVER%") do (
  set "CMMAJ=%%a"
  set "CMMIN=%%b"
)
if not defined CMMAJ goto oldcm
if %CMMAJ% GTR 3 goto cmok
if %CMMAJ% LSS 3 goto oldcm
if %CMMIN% LSS 25 goto oldcm
goto cmok
:oldcm
echo 需要 CMake 3.25+，目前讀到的版本是 %CMVER%
goto fail
:cmok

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

rem ---- Generator: Ninja if present, otherwise NMake Makefiles
set "GEN=NMake Makefiles"
where ninja >nul 2>nul && set "GEN=Ninja"

echo [configure] generator=%GEN% mode=%MODE%
"%CMAKE%" -S "%ROOT%." -B "%BDIR%" -G "%GEN%" -DCMAKE_BUILD_TYPE=Debug -DHARNESS2_ASAN=%ASAN%
if errorlevel 1 goto fail

echo [build]
"%CMAKE%" --build "%BDIR%"
if errorlevel 1 goto fail

echo [ctest]
pushd "%BDIR%"
ctest --output-on-failure
set "RC=!errorlevel!"
popd
if not "!RC!"=="0" goto fail

echo ASAN=%ASANTXT%
chcp %OLDCP%>nul
exit /b 0

:fail
chcp %OLDCP%>nul
exit /b 1

rem ---- Self test: a fake CMake 3.10.0 must make build.cmd fail with the right message
:selftest
set "TMPD=%TEMP%\h2selftest_%RANDOM%%RANDOM%"
mkdir "%TMPD%" 2>nul
> "%TMPD%\fake_cmake.cmd" echo @echo cmake version 3.10.0
set "HARNESS2_CMAKE=%TMPD%\fake_cmake.cmd"
call "%~f0" > "%TMPD%\out.txt" 2>&1
set "RC=!errorlevel!"
set "BAD=0"
if "!RC!"=="0" set "BAD=1"
rem findstr cannot match Chinese text through a UTF-8 argument, so match the ASCII part of the message.
findstr /c:"CMake 3.25+" "%TMPD%\out.txt" >nul || set "BAD=1"
if "!BAD!"=="1" goto selffail
echo test_build_rejects_old_cmake PASS
rmdir /s /q "%TMPD%" 2>nul
chcp %OLDCP%>nul
exit /b 0
:selffail
echo test_build_rejects_old_cmake FAIL, exit code !RC!
type "%TMPD%\out.txt"
chcp %OLDCP%>nul
exit /b 1
