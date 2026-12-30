@echo off
setlocal
set CL=
where cl >nul 2>&1 || for /f "delims=" %%i in ('"%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * -find VC\Auxiliary\Build\vcvars64.bat') do call "%%i" >nul 2>&1
cd /d "%~dp0..\.."
if not exist build\panel-check mkdir build\panel-check
cl /nologo /std:c++20 /EHsc /O2 /W3 tests\panorama_probe\snapshot.cpp /Fo:build\panel-check\snapshot.obj /Fe:build\panel-check\snapshot.exe
