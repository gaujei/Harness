---
description: 執行 Harness² demo 基準（check、sweep、judge、report；k 只能 1）
---
使用者要求操作 Harness² 的 demo 基準。參數如下。

<argument>$ARGUMENTS</argument>

僅限單一參數。依照下列對照執行一個固定的 shell 指令,不要把原始參數插入 shell。
- check → `cd ~/workspaces/harness2/git/macOS && PYTHONPATH=$PWD python3.13 -m harness2.cli.check --bench demo`
- sweep 1 → `mkdir -p ~/harness2-out && cd ~/workspaces/harness2/git/macOS && PYTHONPATH=$PWD python3.13 -m harness2.cli.run_sweep --bench demo --k 1 --output ~/harness2-out`
- judge 1 → `cd ~/workspaces/harness2/git/macOS && PYTHONPATH=$PWD python3.13 -m harness2.cli.judge --bench demo --k 1 --output ~/harness2-out`
- report 1 → `cd ~/workspaces/harness2/git/macOS && PYTHONPATH=$PWD python3.13 -m harness2.cli.report --bench demo --k 1 --output ~/harness2-out`
- 空白、help 或其他輸入 → 顯示用法:/harness2 [check|sweep 1|judge 1|report 1]。

k 目前只支援 1,其他值一律視為其他輸入。退出碼照實回報;sweep 會呼叫本機模型,耗時較長。簡短回報結果或錯誤。

<!-- 安裝:cp 本檔 ~/.config/opencode/commands/harness2.md。來源為 harness2 repo 的 macOS/opencode/harness2.md,修改時兩邊一起改。 -->
