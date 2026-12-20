"""Starting an OpenCode server of our own, on a port the sandbox is told about.

`run --standalone` listens on a random port, which a sandbox without open networking refuses.
"""

from __future__ import annotations

import random
import socket
from urllib.parse import urlsplit

# The ports scripts/jb-pf.conf blocks from outside this machine.
SERVE_PORTS = range(47800, 47900)
_LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1", "0.0.0.0")

# Starts OpenCode's server, waits for it, runs the prompt against it. Both are inside the
# sandbox. $1 = opencode, $2 = port, $3 = model, $4 = prompt, $5 = one more `run` flag or none.
#
# Ready means our own server says it listens on that port. That something answers on the port
# is not enough: another program may have taken it after `free_port` released it, and would
# be sent the prompt and the password.
LAUNCH = """
"$1" serve --hostname 127.0.0.1 --port "$2" > server.log 2>&1 &
server=$!
tries=0
until kill -0 $server 2>/dev/null &&
    /usr/bin/grep -qxF "server listening on http://127.0.0.1:$2" server.log; do
  tries=$((tries + 1))
  if [ $tries -ge 150 ] || ! kill -0 $server 2>/dev/null; then
    echo "opencode server did not start:" >&2
    cat server.log >&2
    exit 1
  fi
  sleep 0.2
done
"$1" run --server "http://127.0.0.1:$2" ${5:+"$5"} --model "$3" --format json "$4"
status=$?
kill $server 2>/dev/null
exit $status
"""


def free_port(ports: range = SERVE_PORTS) -> int:
    """A port in `ports` that is free now, picked at random so runs rarely collide."""
    for port in random.sample(ports, len(ports)):
        with socket.socket() as probe:
            try:
                probe.bind(("127.0.0.1", port))
            except OSError:
                continue
        return port
    raise RuntimeError(f"no free port in {ports.start}-{ports.stop - 1}")


def local_port(url: str, default: int | None = None) -> int:
    """The port of a model server on this machine; refuses a server anywhere else."""
    parts = urlsplit(url if "://" in url else f"http://{url}")
    if parts.scheme not in ("http", "https"):
        raise ValueError(f"the model server must use HTTP or HTTPS: {url!r}")
    if parts.hostname not in _LOCAL_HOSTS:
        raise ValueError(f"the model server must be on this machine: {url!r}")
    return parts.port or default or (443 if parts.scheme == "https" else 80)
