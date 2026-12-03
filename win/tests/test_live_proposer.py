# Copyright 2026 Harness² Windows Adaptation Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""End-to-end check against a running LM Studio server (PR-10).

Run with:  pytest -q -m live
Skipped when LM Studio is unreachable or the configured model is not served.
"""

import pytest

from harness2 import config
from harness2.core.proposer import Proposer
from harness2.core.spec import ChannelSpec
from harness2.platform import lmstudio

FALLBACK_MODEL = "lmstudio-community/qwen3.6-35b-a3b-mlx"


@pytest.mark.live
def test_proposer_call_writes_hello(tmp_path):
    served = lmstudio.list_model_ids()
    if not served:
        pytest.skip("LM Studio not reachable")

    model = config.IMPROVER_MODEL or FALLBACK_MODEL
    if model not in served:
        pytest.skip(f"model {model!r} not served by LM Studio")

    proposer = Proposer(
        ChannelSpec(kind="opencode", model=model, timeout=300),
        audit_dir=tmp_path / "audit",
        attempts=1,
    )
    reply = proposer.call(
        "Create hello.txt with exactly the word ok",
        None,
        "live.hello",
        timeout=300,
        max_attempts=1,
    )
    assert reply.ok is True
    assert reply.text.strip()
    # Guard against a CLI help screen being taken as the model's answer.
    assert "opencode run [flags]" not in reply.text
