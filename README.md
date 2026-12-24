# Harness

Google Harness²（Recursive Agent Harnessing for an Open World，Apache-2.0）的研究、安全核實與平台移植專案。

## 這個倉庫有什麼

| 目錄 | 內容 | 狀態 |
|------|------|------|
| `docs/` | 研究報告 01～06 章、受控存取介面計畫書（task-1.4） | 持續更新 |
| [`docs/主計畫.md`](docs/主計畫.md) | Harness² 共用及 macOS、Windows 平台整合的正式主計畫；[共用子計畫](docs/子計畫/COM-H2-SKILLS-001.md)、[Windows 子計畫](docs/子計畫/WIN-H2-SKILLS-001.md) | 整合已獲授權，待獨立審查後派工 |
| `macOS/` | macOS 適應版（Python）：platform／cli／core／substrate 已移植，tests 待建 | 開發中 |
| `win/` | Windows 適應版（Python，由 macOS 衍生）：core／substrate／platform／tests | 開發中（目前在 `main`，待合進 develop） |
| `Windows/` | 早先的 C++ 改寫案，老闆 2026-12-03 決定保留 `win/`，此案**暫停**；只留計畫書作紀錄 | 暫停 |
| `AGENTS.md` | AI 接手規則、分支與審查流程 | — |

## 上游原始碼（唯讀）

- 本機參考副本：`D:\workspace\Haniess2\harness2C++`（GitHub google-research/harness2 的 clone，commit 6868817）。
- **只讀不改。** 任何移植都在本倉庫 `macOS/`、`Windows/` 下做，並保留原始版權宣告。

## 分支

- `develop`：平常開發。
- `main`：正式發布，推送一律問老闆。

## 怎麼開始

1. 讀 `AGENTS.md`。
2. 看 `docs/06-結論與下一步.md` 的子計畫表，找自己的任務。
3. 平台版：`macOS/docs/開發計畫書.md`；Windows 版見 `win/README.md`。
