@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

python --version >nul 2>&1
if errorlevel 1 (
  echo 找不到 Python 3，請先安裝：https://www.python.org/downloads/
  echo 不想安裝 Python 的話，可改用 GitHub Releases 的 LangrisserUpdater.exe。
  pause
  exit /b 1
)

python -c "import PIL" >nul 2>&1
if errorlevel 1 (
  echo 更新圖示需要 Pillow 套件，目前尚未安裝。
  choice /c YN /m "要現在安裝嗎？選 N 則只更新資料"
  if not errorlevel 2 python -m pip install pillow
)

set "ICONS=1"
python -c "import PIL" >nul 2>&1
if errorlevel 1 set "ICONS="

if defined ICONS python updater_app.py --cli %1
if not defined ICONS python extract_game_data.py %1
if errorlevel 1 (
  echo.
  echo 更新失敗，請確認遊戲路徑正確，也可以把 LangrisserPc 資料夾拖曳到這個 .bat 上再試一次。
  pause
  exit /b 1
)

echo.
if defined ICONS echo 資料與圖示更新完成！
if not defined ICONS echo 資料更新完成，圖示未更新（缺少 Pillow）。
echo 現在可以直接雙擊開啟 langrisser_damage_calc.html。
pause
