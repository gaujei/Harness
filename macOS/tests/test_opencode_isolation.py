"""No OpenCode run may reach the owner's own settings, logins, or another provider."""

import json

import pytest

from harness2.benchmarks import jb_opencode_runner as runner
from harness2.core import proposer as P
from harness2.core import sandbox
from harness2.substrate.opencode import OpencodeSubstrate

URL = "http://127.0.0.1:1234/v1"
STATE = ("HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME")


def _inside(env, root):
    for name in STATE:
        assert env[name].startswith(str(root) + "/"), (name, env.get(name))


def _proposer():
    proposer = P.Proposer.__new__(P.Proposer)
    return proposer


def test_proposer_config_allows_only_the_local_provider(tmp_path):
    cfg = json.loads(sandbox.sandbox_config(tmp_path, URL, ["org/a", "org/b"], model="org/b"))
    assert cfg["enabled_providers"] == ["lmstudio"]
    assert cfg["model"] == cfg["small_model"] == "lmstudio/org/b"


def test_a_config_without_a_chosen_model_still_locks_the_provider(tmp_path):
    cfg = json.loads(sandbox.sandbox_config(tmp_path, URL, ["org/a"]))
    assert cfg["enabled_providers"] == ["lmstudio"]
    assert "model" not in cfg and "small_model" not in cfg


def test_proposer_env_keeps_every_opencode_folder_in_the_run(tmp_path, monkeypatch):
    for name in ("OPENCODE_CONFIG", "OPENCODE_CONFIG_DIR", "OPENCODE_PERMISSION", "OPENCODE_AUTH_CONTENT"):
        monkeypatch.setenv(name, "/from/the/host")
    env = _proposer()._opencode_env(tmp_path, "{}")
    _inside(env, tmp_path)
    assert [k for k in env if k.startswith("OPENCODE_")] == ["OPENCODE_CONFIG_CONTENT"]


@pytest.mark.parametrize("model", ["lmstudio/org/model", "ollama/llama3"])
def test_jobbench_config_allows_only_the_provider_of_the_model(tmp_path, model):
    value = json.loads(runner._opencode_config(tmp_path, model))
    assert value["enabled_providers"] == [model.split("/")[0]]
    assert value["model"] == value["small_model"] == model


def test_jobbench_config_with_the_paid_relay_locks_to_it(tmp_path):
    relay = type("R", (), {"port": 1, "token": "t"})()
    value = json.loads(runner._opencode_config(tmp_path, "openai/some-model", relay))
    assert value["enabled_providers"] == ["openai"]


def test_reference_env_is_isolated_and_locked(tmp_path):
    base = {"PATH": "/bin", "HOME": "/Users/someone", "OPENAI_API_KEY": "k"}
    env = OpencodeSubstrate().run_env(base, tmp_path, model="lmstudio/org/model")
    _inside(env, tmp_path)
    assert "OPENAI_API_KEY" not in env
    cfg = json.loads(env["OPENCODE_CONFIG_CONTENT"])
    assert cfg["enabled_providers"] == ["lmstudio"]
    assert cfg["model"] == cfg["small_model"] == "lmstudio/org/model"


def test_reference_env_without_any_model_allows_no_provider(tmp_path, monkeypatch):
    from harness2.substrate import opencode

    monkeypatch.setattr(opencode, "_SOLVER_MODEL_OC_DEFAULT", "")
    env = OpencodeSubstrate().run_env({"PATH": "/bin"}, tmp_path)
    assert json.loads(env["OPENCODE_CONFIG_CONTENT"])["enabled_providers"] == []
