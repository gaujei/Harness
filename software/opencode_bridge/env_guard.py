"""OpenCode 執行環境的強制設定（工單 OPENCODE-BRIDGE-02）。

只負責組出環境變數與 opencode.json 內容，不啟動 OpenCode、不連網路。
依據：docs/worker/OpenCode對接接口規格-2026-12-17.md（OpenCode pin 23fb5e05…）。
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

# 強制設為 "1"：關閉啟動時抓 models.dev、關閉版本檢查與自動更新（會連 opencode.ai）。
# 注意：OPENCODE_DISABLE_DEFAULT_PLUGINS 在 pin 23fb5e05 無效（原始碼只定義、不讀取），
# 不再設定它；背景安裝 @opencode-ai/plugin（config.ts:538）目前無法由環境變數關閉。
FORCED_ENV = {
    "OPENCODE_DISABLE_MODELS_FETCH": "1",
    "OPENCODE_DISABLE_AUTOUPDATE": "1",
}

# 必須移除：OTel 只要設了 endpoint 就會對外送資料；自動分享會上傳 session。
DROPPED_ENV = frozenset(
    {
        "OTEL_EXPORTER_OTLP_ENDPOINT",
        "OTEL_EXPORTER_OTLP_HEADERS",
        "OPENCODE_AUTO_SHARE",
    }
)

# 產生的 opencode.json 不得含這些鍵；若要明確關閉分享，設 share="disabled"。
SHARE_KEYS = ("share", "autoshare")


def build_env(
    base_env: Mapping[str, str],
    *,
    scrub: Iterable[str],
    keep: Iterable[str] = (),
) -> dict[str, str]:
    """回傳新的環境字典。

    - 移除 `scrub` 內的機密名稱，但 `keep`（該模型需要的 provider 金鑰）保留。
    - 移除 DROPPED_ENV（OTel、自動分享）。
    - 強制加入 FORCED_ENV。
    - 不修改 base_env。
    """
    drop = (set(scrub) - set(keep)) | DROPPED_ENV
    env = {k: v for k, v in base_env.items() if k not in drop}
    env.update(FORCED_ENV)
    return env


def build_config(config: Mapping[str, object]) -> dict[str, object]:
    """回傳新的 opencode.json 內容：分享一律關閉。不修改傳入的 dict。"""
    out = {k: v for k, v in config.items() if k not in SHARE_KEYS}
    out["share"] = "disabled"
    return out
