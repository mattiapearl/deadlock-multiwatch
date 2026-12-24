@echo off
rem build.bat               compiles multiwatch.c to multiwatch.obj, which patcher.py links into client.dll. Only needed after a change to multiwatch.c.
rem build.bat test <folder> compiles tests\native_test.c to <folder>\native_test.exe
setlocal
set CL=
where cl >nul 2>&1 || for /f "delims=" %%i in ('"%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * -find VC\Auxiliary\Build\vcvars64.bat') do call "%%i" >nul 2>&1
cd /d "%~dp0"
if "%1"=="test" (
  cl -nologo -O2 -TC ..\tests\native_test.c "-Fo%~2\\" "-Fe%~2\native_test.exe"
) else (
  cl -nologo -c -O2 -GS- -Zl -GR- -Gs999999 -fp:fast -W4 -TC multiwatch.c -Fomultiwatch.obj
)
