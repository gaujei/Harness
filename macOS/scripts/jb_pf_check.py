#!/usr/bin/env python3
"""Check from another device that scripts/jb-pf.conf is in force.

Listens on one port inside the blocked range and one just outside it. Open both addresses from
a phone or another computer on the same network: only the second one may answer. If neither
answers, the network is in the way and the check says nothing. Stop with Ctrl-C.
"""

import socket
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

BLOCKED, OPEN = 47800, 47900


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        port = self.server.server_address[1]
        body = f"reached port {port}\n".encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        print(f"  {self.client_address[0]} reached port {port}", flush=True)

    def log_message(self, *args):
        pass


def lan_address() -> str:
    # Connecting a UDP socket sends nothing; it only picks the outgoing interface.
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))
            return s.getsockname()[0]
    except OSError:
        for name in ("en0", "en1"):
            found = subprocess.run(
                ["/usr/sbin/ipconfig", "getifaddr", name], capture_output=True, text=True
            )
            if found.returncode == 0:
                return found.stdout.strip()
    raise SystemExit("this machine has no network address")


def main() -> None:
    address = lan_address()
    servers = [HTTPServer(("0.0.0.0", port), Handler) for port in (BLOCKED, OPEN)]
    for server in servers:
        threading.Thread(target=server.serve_forever, daemon=True).start()
    print("From the other device, open:")
    print(f"  http://{address}:{BLOCKED}   must NOT load")
    print(f"  http://{address}:{OPEN}   must load")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
