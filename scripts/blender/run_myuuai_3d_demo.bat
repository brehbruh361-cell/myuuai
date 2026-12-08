@echo off
setlocal
set "BLENDER="
for %%P in (blender.exe) do set "BLENDER=%%~$PATH:P"
if not defined BLENDER (
  for %%V in (5.3 5.2 5.1 5.0 4.5 4.4 4.3 4.2) do (
    if exist "%ProgramFiles%\Blender Foundation\Blender %%V\blender.exe" set "BLENDER=%ProgramFiles%\Blender Foundation\Blender %%V\blender.exe"
  )
)
if not defined BLENDER (
  echo Blender tidak ditemukan. Install Blender atau tambahkan blender.exe ke PATH.
  pause
  exit /b 1
)
"%BLENDER%" -b --python "%~dp0myuuai_3d_demo.py"
echo.
echo Selesai. Cek folder MYUU_RENDER di folder user Windows.
pause
