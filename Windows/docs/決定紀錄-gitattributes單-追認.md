一般

# 決定紀錄：.gitattributes 單（`*.cmd text eol=crlf`）追認

日期：2026-12-05
JEV 補定級：JEV-20261205-055（D1）；整合窗紀錄 INT-20261205-071。

## 經過（照實）
- 老闆在本視窗口頭簽開工令（約 17:23），我先派工、後通知整合窗，且當時沒有 JEV 定級與正式工單，違規。
- 作者 gpt-5.6-terra 一次完成，失敗 0。我把檔案換行由 CRLF 改為 LF（內容不變）。
- 全新 gpt-5.6-sol 審查 PASS，結束約 17:26:59（startedAt 當時未記）。
- 合進本地 develop 為 491db11；老闆於同日說「推送 develop」，已推送（4e69e8e..491db11）。
- 老闆於 2026-12-05 明說「追認」。

## 我在沙箱外的實測
`git check-attr -a Windows/build.cmd`：
```
Windows/build.cmd: text: set
Windows/build.cmd: eol: crlf
```
`git diff --stat 4e69e8e 491db11`：只有 `.gitattributes | 1 +`，沒改到其他檔行尾。
`build.cmd --selftest` 4 項 PASS；pytest 344 passed。

## sol 審查報告（原文節錄，驗收三項皆 PASS）
首次 Git 查詢被「dubious ownership」安全檢查擋下。後續使用單次唯讀參數 `-c safe.directory=D:/workspace/Haniess2/Harness-gitlab` 成功完成審查；未修改 Git 設定或任何檔案。
tokens used
29,944
# PASS

審查提交：`eef0c2b0b161d2687ffc9cdf38dad80417c6f038`  
分支：`feat/win-gitattr`

## 驗收證據

1. **PASS — 只新增 `.gitattributes`**

   `git diff-tree --no-commit-id --name-status -r HEAD`：

   ```text
   A  .gitattributes
   ```

   Patch 顯示內容只有：

   ```text
   *.cmd text eol=crlf
   ```

   Blob 大小為 20 bytes，符合 19 個字元加一個換行，確定只有一行。

2. **PASS — 不影響其他檔**

   `git show HEAD --stat --oneline`：

   ```text
   .gitattributes | 1 +
   1 file changed, 1 insertion(+)
   ```

3. **PASS — Git attributes 語法正確**

   `git check-attr text eol -- probe.cmd`：

   ```text
   probe.cmd: text: set
   probe.cmd: eol: crlf
   ```

   Git 能正確解析為文字檔，並指定 CRLF。

## 實際讀取

- `老闆規定總表.md`
- `HEAD` 提交資料
- `HEAD` 完整 patch
