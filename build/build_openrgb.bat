@echo off
rem SPDX-License-Identifier: GPL-2.0-or-later
rem Build OpenRGB (C:\dev\OpenRGB) with Qt 6.8.3 + VS 2022 Community, 64-bit release.
rem Same steps as OpenRGB's scripts\build-windows.bat, adapted to the Community install path.
setlocal
set "PATH=%PATH%;C:\Qt\6.8.3\msvc2022_64\bin;C:\Qt\jom"
call "C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvarsall.bat" x64 >nul
if errorlevel 1 exit /b 1
cd /d C:\dev\OpenRGB
qmake OpenRGB.pro CONFIG-=debug_and_release CONFIG+=release
if errorlevel 1 exit /b 1
jom
if errorlevel 1 exit /b 1
windeployqt --no-patchqt --no-quick-import --no-translations --no-system-d3d-compiler --no-compiler-runtime --no-opengl-sw --no-network .\release\
if errorlevel 1 exit /b 1
copy /y "C:\Qt\6.8.3\msvc2022_64\bin\Qt6Core5Compat.dll" .\release\ >nul
copy /y "C:\Qt\6.8.3\msvc2022_64\bin\Qt6OpenGL.dll" .\release\ >nul
echo BUILD OK
