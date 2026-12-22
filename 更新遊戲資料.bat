@echo off
chcp 65001 >nul
cd /d "%~dp0"

if exist "LangrisserUpdater.exe" (
  start "" "LangrisserUpdater.exe" %*
  exit /b 0
)

set "GAME_DIR=%USERPROFILE%\Desktop\LangrisserPc"
if not "%~1"=="" set "GAME_DIR=%~1"

echo 正在從遊戲目錄更新拆包資料：%GAME_DIR%
python extract_game_data.py "%GAME_DIR%"
if errorlevel 1 (
  echo.
  echo 更新失敗，請確認已安裝 Python 3 且遊戲路徑正確；
  echo 或直接從 GitHub Releases 下載免安裝 Python 的 LangrisserUpdater.exe 放到此資料夾。
  pause
  exit /b 1
)
echo.
echo 更新完成！現在可以直接雙擊開啟 langrisser_damage_calc.html。
pause
