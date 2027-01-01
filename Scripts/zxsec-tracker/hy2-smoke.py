#!/usr/bin/env python3
"""Local-only HY2 transport smoke test, no real nodes or credentials."""
import http.server
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import threading

def free_port(socktype):
    with socket.socket(socket.AF_INET, socktype) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]

class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ZXSEC-HY2-LOOPBACK-OK")

binary = str(Path(sys.argv[1]).resolve())
with tempfile.TemporaryDirectory() as d:
    root = Path(d)
    cert, key = root / "cert.pem", root / "key.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                    "-keyout", str(key), "-out", str(cert), "-subj", "/CN=localhost",
                    "-days", "1"], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        for mode in ("0", "tx"):
            server_port = free_port(socket.SOCK_DGRAM)
            client_port = free_port(socket.SOCK_STREAM)
            password = secrets.token_hex(16)
            server = {"log": {"level": "info"}, "inbounds": [
                {"type": "hysteria2", "tag": "hy2-server", "listen": "127.0.0.1",
                 "listen_port": server_port, "users": [{"name": "test", "password": password}],
                 "tls": {"enabled": True, "certificate_path": str(cert), "key_path": str(key)}}
            ], "outbounds": [{"type": "direct", "tag": "direct"}], "route": {"final": "direct"}}
            client = {"log": {"level": "info"}, "inbounds": [
                {"type": "mixed", "tag": "mixed", "listen": "127.0.0.1", "listen_port": client_port}
            ], "outbounds": [
                {"type": "hysteria2", "tag": "hy2", "server": "127.0.0.1",
                 "server_port": server_port, "password": password,
                 "tls": {"enabled": True, "server_name": "localhost", "insecure": True}}
            ], "route": {"final": "hy2"}}
            env = dict(os.environ, SINGBOX_QUIC_ZXSEC=mode, SINGBOX_NO_DIRECT_OFFLOAD="1")
            processes = []
            try:
                for name, config in (("server", server), ("client", client)):
                    path = root / f"{name}.json"
                    path.write_text(json.dumps(config))
                    subprocess.run([binary, "check", "-c", str(path)], env=env, check=True)
                    with (root / f"{name}.log").open("w") as log:
                        processes.append(subprocess.Popen([binary, "run", "-c", str(path)],
                            env=env, stdout=log, stderr=subprocess.STDOUT))
                out = subprocess.check_output(["curl", "--silent", "--show-error", "--fail",
                    "--retry", "5", "--retry-all-errors", "--retry-delay", "1", "--max-time", "10",
                    "--noproxy", "", "--proxy", f"socks5h://127.0.0.1:{client_port}",
                    f"http://127.0.0.1:{httpd.server_port}/"], timeout=70)
                if out != b"ZXSEC-HY2-LOOPBACK-OK":
                    raise RuntimeError("HY2 response mismatch")
                if any(p.poll() is not None for p in processes):
                    raise RuntimeError("HY2 process terminated")
                print(f"HY2 loopback passed: mode={mode}", flush=True)
            except BaseException:
                for name in ("server", "client"):
                    log = root / f"{name}.log"
                    if log.exists():
                        print(f"--- {name} ---\n{log.read_text()}", file=sys.stderr)
                raise
            finally:
                for p in processes:
                    if p.poll() is None:
                        p.terminate()
                for p in processes:
                    try:
                        p.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        p.kill()
                        p.wait()
    finally:
        httpd.shutdown()
        httpd.server_close()
