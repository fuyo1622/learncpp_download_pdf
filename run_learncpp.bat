@echo off
setlocal enabledelayedexpansion

:: 1. Resolve Python Interpreter
if defined LEARNCPP_PYTHON (
    set "PYTHON_EXE=%LEARNCPP_PYTHON%"
) else if defined CONDA_PREFIX (
    set "PYTHON_EXE=%CONDA_PREFIX%\python.exe"
) else if defined VIRTUAL_ENV (
    set "PYTHON_EXE=%VIRTUAL_ENV%\Scripts\python.exe"
) else (
    where python >nul 2>nul
    if !ERRORLEVEL! EQU 0 (
        set "PYTHON_EXE=python"
    ) else (
        where py >nul 2>nul
        if !ERRORLEVEL! EQU 0 (
            set "PYTHON_EXE=py -3"
        ) else (
            echo ERROR: Python not found. Please set LEARNCPP_PYTHON.
            exit /b 1
        )
    )
)

:: 2. Set DLL Directories for GTK
if not defined WEASYPRINT_DLL_DIRECTORIES (
    set "WEASYPRINT_DLL_DIRECTORIES=C:\msys64\mingw64\bin"
)

if not exist "%WEASYPRINT_DLL_DIRECTORIES%" (
    echo ERROR: GTK libraries not found at "%WEASYPRINT_DLL_DIRECTORIES%".
    echo Please install MSYS2 GTK3 or set WEASYPRINT_DLL_DIRECTORIES.
    exit /b 1
)

set "PATH=%WEASYPRINT_DLL_DIRECTORIES%;%PATH%"

:: 3. Execute Pipeline
%PYTHON_EXE% main.py %*
