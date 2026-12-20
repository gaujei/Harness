# Copyright 2026 Harness² macOS Adaptation Contributors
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

"""Local LM Studio / Ollama endpoint client.

This module provides pure helper functions used by ``Proposer`` for
pre-flight checks and OpenCode configuration injection.

No third-party dependencies are introduced; only the Python standard
library is used.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Optional


# Module-level opener: no proxy, and redirects are rejected (return None).
class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[override]
        return None


_opener = urllib.request.build_opener(
    urllib.request.ProxyHandler({}),
    _NoRedirectHandler,
)


def list_model_ids(
    base_url: str | None = None, timeout: float = 5
) -> list[str]:
    """Return a deduplicated list of model IDs from a local endpoint.

    Sends ``GET {base_url}/models`` and parses ``data[*].id`` from the
    JSON response.  Connection failures (``URLError``, ``TimeoutError``,
    ``OSError``) return ``[]`` without raising.

    Args:
        base_url: The base URL of the local endpoint (e.g.
            ``"http://127.0.0.1:1234/v1"``).  Defaults to
            ``config.LOCAL_BASE_URL`` when ``None``.
        timeout: Seconds to wait before giving up (default 5).

    Returns:
        A list of unique model ID strings, or ``[]`` on failure.
    """
    import harness2.config as config

    url = (base_url or config.LOCAL_BASE_URL) + "/models"
    if urllib.parse.urlsplit(url).scheme not in ("http", "https"):
        return []
    try:
        req = urllib.request.Request(url)
        with _opener.open(req, timeout=timeout) as resp:
            body = json.loads(resp.read())
        return list(dict.fromkeys(d["id"] for d in body.get("data", [])))
    except (urllib.error.URLError, TimeoutError, OSError):
        return []


def split_provider(model: str) -> tuple[str, str]:
    """Split ``provider/model_id`` into ``(provider, model_id)``.

    Splits on the **first** ``/`` only.  Raises ``ValueError`` when
    there is no slash in *model*.

    Args:
        model: A string like ``"lmstudio/qwen3.6-35b-a3b-mlx"``.

    Returns:
        A ``(provider, model_id)`` tuple.

    Raises:
        ValueError: When *model* contains no ``/``.
    """
    idx = model.find("/")
    if idx < 0:
        raise ValueError(f"model must contain a '/': {model!r}")
    return model[:idx], model[idx + 1:]


def opencode_config(
    model_ids: list[str], base_url: str | None = None
) -> str:
    """Build an OpenCode provider JSON string for injection.

    The returned JSON matches the schema expected by OpenCode when
    ``OPENCODE_CONFIG_CONTENT`` is set (see §2.6.3 of the development
    plan).

    Args:
        model_ids: Non-empty list of model IDs to register.
        base_url: The local endpoint URL.  Defaults to
            ``config.LOCAL_BASE_URL`` when ``None``.

    Returns:
        A JSON-encoded string ready to be passed via
        ``OPENCODE_CONFIG_CONTENT``.

    Raises:
        ValueError: When *model_ids* is empty.
    """
    import harness2.config as config

    if not model_ids:
        raise ValueError("model_ids must not be empty")

    return json.dumps(
        {
            "$schema": "https://opencode.ai/config.json",
            "provider": {
                "lmstudio": {
                    "npm": "@ai-sdk/openai-compatible",
                    "name": "LM Studio (local)",
                    "options": {"baseURL": base_url or config.LOCAL_BASE_URL},
                    "models": {
                        model_id: {"name": model_id} for model_id in model_ids
                    },
                }
            },
        },
        ensure_ascii=False,
    )


def server_origin(base_url: str | None = None) -> str:
    """The server root for LM Studio's native API: the OpenAI-compatible base minus `/v1`."""
    import harness2.config as config

    url = (base_url or config.LOCAL_BASE_URL).rstrip("/")
    return url[: -len("/v1")] if url.endswith("/v1") else url


def model_states(base_url: str | None = None, timeout: float = 5) -> dict[str, str] | None:
    """Map model id -> state ("loaded", "not-loaded", ...) from LM Studio's native API.

    `/v1/models` lists every model LM Studio knows about, loaded or not; the native
    `/api/v0/models` reports whether each one is actually loaded. Returns None when the server
    cannot be reached, so callers can tell "no server" from "server with nothing loaded".
    """
    url = server_origin(base_url) + "/api/v0/models"
    try:
        with urllib.request.urlopen(urllib.request.Request(url), timeout=timeout) as resp:
            body = json.loads(resp.read())
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return None
    out: dict[str, str] = {}
    for d in body.get("data", []):
        if isinstance(d, dict) and d.get("id"):
            out[str(d["id"])] = str(d.get("state") or "unknown")
    return out
