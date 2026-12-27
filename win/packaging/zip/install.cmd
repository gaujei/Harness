@echo off
rem Harness2 (Windows) 0.1.1 安裝腳本：用 Python 3.12 安裝同目錄的 wheel。
py -3.12 -m pip install --user "%~dp0harness2_windows-0.1.1-py3-none-any.whl"
if errorlevel 1 (
  echo 安裝失敗。請確認已安裝 Python 3.12。
  exit /b 1
)
echo 安裝完成。執行 harness2 --help 確認。
