@echo off
setlocal
rem Build the standalone host library. No game installation or Steam session is used.
set "OUT=%~dp0..\build\observer"
if not "%~1"=="" set "OUT=%~f1"
if not exist "%OUT%" mkdir "%OUT%"
if errorlevel 1 exit /b 1
where cl >nul 2>&1 || for /f "delims=" %%i in ('"%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * -find VC\Auxiliary\Build\vcvars64.bat') do call "%%i" >nul
where cl >nul 2>&1 || (echo Install the Visual Studio C++ x64 build tools. & exit /b 2)
pushd "%OUT%" || exit /b 1
cl /nologo /std:c11 /O2 /MT /W4 /WX /LD /DMW_BUILD_DLL "%~dp0observer.c" /link /MACHINE:X64 /OUT:multiwatch_observer.dll /IMPLIB:multiwatch_observer.lib
if errorlevel 1 exit /b 1
copy /y "%~dp0observer.h" "%OUT%\observer.h" >nul || exit /b 1
cl /nologo /std:c11 /O2 /MT /W4 /WX "%~dp0check.c" multiwatch_observer.lib /Fe:observer_check.exe
if errorlevel 1 exit /b 1
.\observer_check.exe || exit /b 1
popd
echo Observer host library ready in "%OUT%"
