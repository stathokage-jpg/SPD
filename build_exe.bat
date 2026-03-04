@echo off
echo ============================================
echo  Building LaserSpectrumApp
echo ============================================
echo.

set "SCRIPT_NAME=laser_app.py"
set "EXE_NAME=LaserSpectrumApp"

rem Check Python
where py >nul 2>nul
if %errorlevel% neq 0 (
    echo ERROR: Python not found!
    echo Install Python 3.8+ from https://www.python.org
    pause
    exit /b 1
)

echo Python found:
py --version
echo.

rem Install dependencies
echo [1/3] Installing dependencies...
py -m pip install --upgrade pip
py -m pip install PyQt5 pyqtgraph numpy scipy pyinstaller
if %errorlevel% neq 0 (
    echo ERROR: Failed to install dependencies!
    pause
    exit /b 1
)
echo Dependencies installed.
echo.

rem Check app file
if not exist %SCRIPT_NAME% (
    echo ERROR: File %SCRIPT_NAME% not found in current folder!
    echo Make sure build_exe.bat and laser_app.py are in the same folder.
    pause
    exit /b 1
)

rem Build exe
echo [2/3] Building executable...
py -m PyInstaller --noconfirm --onefile --windowed --name %EXE_NAME% %SCRIPT_NAME%
if %errorlevel% neq 0 (
    echo ERROR: Build failed!
    pause
    exit /b 1
)
echo Build complete.
echo.

rem Move exe to current folder
echo [3/3] Moving file...
if exist dist\%EXE_NAME%.exe (
    copy /y dist\%EXE_NAME%.exe . >nul
    echo File %EXE_NAME%.exe created in current folder.
) else (
    echo ERROR: exe file not found after build!
    pause
    exit /b 1
)

rem Cleanup
rmdir /s /q build 2>nul
rmdir /s /q dist 2>nul
del %EXE_NAME%.spec 2>nul

echo.
echo ============================================
echo  DONE! Run %EXE_NAME%.exe
echo ============================================
pause
