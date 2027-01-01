# 打包與安裝檔現況（2026-12-27）

目前版本 0.1.3，對應 `main` 的 `1873bdd`。**沒有任何正式發布**，也沒有簽章、公證或 tag 之外的 Release（重發由擁有者決定）。

## 產物

| 產物 | 現況 |
|---|---|
| wheel `harness2-0.1.3-py3-none-any.whl` | 已核對與 `main` 的 87 個檔相同；已在拋棄式虛擬環境離線試裝、`--help` 正常 |
| 單一執行檔壓縮包 `harness2-0.1.3-macos-arm64.tar.gz`（第六版，sha256 開頭 `4a51dda9`；暫存資料夾裡有多份同名但雜湊不同的檔，只認這個雜湊） | 擁有者宣布 (a) 通過（附兩項不涵蓋）；未簽署、未公證；內含 `說明.txt` |
| 含 `wheelhouse/` 的最小原始碼壓縮包 `harness2-0.1.3-min-wheelhouse-lic6.tar.gz` | 暫存、未散布；離線建置安裝通過；含官方 `LICENSE`、`NOTICE`、`install.sh`、`SHA256SUMS`；**加這四個檔之後未重審**（Opus 審過的是沒有它們的版本；`install.sh` 另經 35B 與 Opus 審查並已修正三輪，第四輪修正未再送審，見清單 3q、3r） |
| Homebrew Formula `harness2.rb` | **草稿**：沒有發布、沒有真實網址與雜湊、沒有 `brew install` 試過 |

詳細的大小、雜湊、對應 commit 與審查紀錄見 `產物清單-0.1.3.md`。

## Formula 草稿要補的東西

- 擁有者提供散布位置（私有網址或私有 tap），填入 `url` 與 `sha256`；草稿的佔位 `url` 檔名是 `harness2-0.1.3.tar.gz`，現行候選檔是 `harness2-0.1.3-min-wheelhouse-lic12.tar.gz`（暫存、未散布，見產物清單 3ae），填的時候要一致。
- `wheelhouse/` 要含 `setuptools`、`wheel`、`packaging` 三個 wheel（缺 `packaging` 離線建置會失敗，已實測）。
- `bridge` 在 macOS 版只是樁：`harness2-bridge --help` 能執行，`test do` 只測 `harness2 --help`，兩者不衝突；剩下的是要不要把一個樁連結到 `bin`。
- 一次實際的 `brew install`（屬安裝，須擁有者同意）。

草稿由本機 35B 寫、Codex 審並更正（沒有 `Language::Python::Virtualenv`、命令沒連結到 `bin`、`--no-deps` 仍需建置依賴，已改用離線 `wheelhouse/`）。原始碼庫是私有的，檔內不含真實網址、擁有者、金鑰或雜湊值。

## 安裝腳本 `install.sh`

`install.sh` 放在原始碼壓縮包最上層（旁邊有 `SHA256SUMS`）。預設只預演；`--yes` 才安裝；`--prefix`、`--python` 必須是絕對路徑且沒有預設值；核對 `SHA256SUMS`、拒絕 root、系統與 Homebrew 目錄、非空資料夾；不改 `PATH`、不用 `sudo`、不開埠、不連網、不替你刪任何東西。規格與計畫見 `docs/安裝程式-規格與計畫-2026-12-27.md`，測試見 `tests/test_install_script.py`。`SHA256SUMS` 由打包時產生：`find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 shasum -a 256 > SHA256SUMS`。腳本要求資料夾內的檔案與 `SHA256SUMS` **完全一致**（多出、缺少、符號連結都停）。**限制：** `SHA256SUMS` 與壓縮包同源，只能防損壞或誤改，不能防惡意替換；要防，需另行核對你取得壓縮包時公布的 sha256。

## 離線建置（和 Formula 同一條指令）

```bash
tar xzf harness2-0.1.3-min-wheelhouse-lic6.tar.gz
cd harness2-0.1.3
python3.13 -m venv <你的虛擬環境>
<你的虛擬環境>/bin/pip install --no-deps --no-index --find-links wheelhouse .
```

## 版本標籤

`v0.1.0`、`v0.1.1`、`v0.1.2` 已推送；`v0.1.3` 在本機指向 `1873bdd`（`main`）；遠端推送狀態以主計畫與接手計畫的紀錄為準，本文未連網重驗。標籤與 Release 的新增或重發由擁有者決定。

## 沒有移植的東西

上游的 `install.py`、`preflight.py` 沒有移植：上游版本綁 Vertex／ADC、docker、`wb`、`lab` 與 git clone 安裝，這些在 macOS 版刻意不支援；macOS 已有 `check` 與 `setup`（`demo`、`jb`）。所以沒有**上游那種**安裝程式；macOS 版的安裝腳本是上面的 `install.sh`（只裝到你指定的資料夾，不替你改系統）。
