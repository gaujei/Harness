# Harness² Windows Adaptation

與 `../macOS/` 平行的 Windows 適應專案。目前只有目錄骨架與計畫書草稿，程式尚未開工。

- 計畫書：`docs/計畫書-Windows版.md`（待老闆核可、待獨立審查）
- 上游：Google Harness²（Apache-2.0），本機參考副本在 `D:\workspace\Haniess2\harness2C++`
- 姊妹專案：`../macOS/`（Python，platform／cli／core／substrate 已大致移植）

## 預定結構（照 macOS 對齊，開工後才建）

```
Windows/
  README.md
  docs/計畫書-Windows版.md
  CMakeLists.txt           # C++ 改寫，CMake 建置
  harness2/
    platform/              # Windows 環境偵測、本地模型管理（LM Studio／Ollama）
    cli/
    core/
    substrate/
    benchmarks/
  tests/
```
