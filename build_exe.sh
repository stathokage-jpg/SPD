#!/bin/bash

SCRIPT_NAME="laser_app.py"
EXE_NAME="LaserSpectrumApp"

# Install dependencies if not already installed
pip install -r requirements_desktop.txt

# Build the executable using PyInstaller
pyinstaller --noconfirm --onefile --windowed --name "${EXE_NAME}" "${SCRIPT_NAME}"

# Move the executable to a more accessible location (optional)
if [ -f "dist/${EXE_NAME}" ]; then
    mv "dist/${EXE_NAME}" .
    echo "Executable moved to current directory."
fi

# Clean up build files (optional)
rm -rf build
rm -rf dist
rm -f "${EXE_NAME}.spec"

echo "Build process completed."
