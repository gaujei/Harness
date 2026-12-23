"""env_guard 單元測試（OPENCODE-BRIDGE-02）。"""

from env_guard import DROPPED_ENV, FORCED_ENV, build_config, build_env

SCRUB = {"OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY"}


def test_forced_env_present_and_values_are_one():
    env = build_env({}, scrub=SCRUB)
    assert env["OPENCODE_DISABLE_MODELS_FETCH"] == "1"
    assert env["OPENCODE_DISABLE_AUTOUPDATE"] == "1"
    assert "OPENCODE_DISABLE_DEFAULT_PLUGINS" not in env
    assert env == FORCED_ENV


def test_otel_and_autoshare_are_dropped():
    base = {
        "OTEL_EXPORTER_OTLP_ENDPOINT": "https://collector.example",
        "OTEL_EXPORTER_OTLP_HEADERS": "x=y",
        "OPENCODE_AUTO_SHARE": "1",
        "PATH": "/bin",
    }
    env = build_env(base, scrub=SCRUB)
    for name in DROPPED_ENV:
        assert name not in env
    assert env["PATH"] == "/bin"


def test_secrets_scrubbed_except_kept_provider_key():
    base = {
        "OPENAI_API_KEY": "sk-test-openai",
        "ANTHROPIC_API_KEY": "sk-test-anthropic",
        "GEMINI_API_KEY": "test-gemini",
    }
    env = build_env(base, scrub=SCRUB, keep={"ANTHROPIC_API_KEY"})
    assert "OPENAI_API_KEY" not in env
    assert "GEMINI_API_KEY" not in env
    assert env["ANTHROPIC_API_KEY"] == "sk-test-anthropic"


def test_base_env_not_mutated():
    base = {"OTEL_EXPORTER_OTLP_ENDPOINT": "x", "OPENAI_API_KEY": "y"}
    snapshot = dict(base)
    build_env(base, scrub=SCRUB)
    assert base == snapshot


def test_forced_values_override_caller_values():
    env = build_env({"OPENCODE_DISABLE_AUTOUPDATE": "0"}, scrub=SCRUB)
    assert env["OPENCODE_DISABLE_AUTOUPDATE"] == "1"


def test_config_share_forced_disabled():
    cfg = {"model": "x/y", "share": "auto", "autoshare": True}
    out = build_config(cfg)
    assert out["share"] == "disabled"
    assert "autoshare" not in out
    assert out["model"] == "x/y"


def test_config_without_share_gets_disabled():
    assert build_config({"model": "m"}) == {"model": "m", "share": "disabled"}


def test_config_input_not_mutated():
    cfg = {"share": "auto"}
    build_config(cfg)
    assert cfg == {"share": "auto"}
