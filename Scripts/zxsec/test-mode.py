#!/usr/bin/env python3
"""Exercise mode switching in a fake filesystem, never a live router."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

source = Path(sys.argv[1]).read_text()
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    for p in ("etc/momo/run", "etc/init.d", "usr/bin", "var/lock", "var/run", "var/log", "mockbin"):
        (root / p).mkdir(parents=True)
    for prefix in ("/etc/momo", "/etc/init.d", "/usr/bin", "/var/"):
        source = source.replace(prefix, tmp + prefix)
    script = root / "updater"
    script.write_text(source)
    script.chmod(0o755)
    mode = root / "etc/momo/zxsec-mode"
    live = root / "live"
    fail = root / "fail"
    (root / "etc/momo/run/config.json").write_text("{}")
    env = dict(os.environ, PATH=str(root / "mockbin") + ":" + os.environ["PATH"], MOCK_ROOT=tmp)
    def mock(path, contents):
        file = root / path
        file.write_text("#!/bin/sh\n" + contents)
        file.chmod(0o755)
    mock("usr/bin/sing-box", 'if [ "$1" = version ]; then echo "sing-box version test"; fi\nexit 0\n')
    mock("mockbin/ubus", 'if [ -e "$MOCK_ROOT/live" ]; then echo \'{"momo":{"instances":{"momo":{"running":true,"pid":123}}}}\'; else echo \'{"momo":{"instances":{}}}\'; fi\n')
    mock("mockbin/pidof", 'test -e "$MOCK_ROOT/live"\n')
    mock("mockbin/sleep", 'exit 0\n')
    mock("etc/init.d/momo", '''
case "$1" in
 stop) rm -f "$MOCK_ROOT/live";;
 start)
   if [ -e "$MOCK_ROOT/fail" ] && [ "$(cat "$MOCK_ROOT/etc/momo/zxsec-mode")" = 1 ]; then exit 1; fi
   touch "$MOCK_ROOT/live";;
 *) exit 1;;
esac
''')
    def call(*args, ok=True):
        result = subprocess.run([str(script), *args], env=env, text=True, capture_output=True)
        if (result.returncode == 0) != ok:
            raise AssertionError((args, result.returncode, result.stdout, result.stderr))
        return result
    def status():
        return json.loads(call("status").stdout)
    assert status()["mode"] == "1"
    call("start", "mode", "invalid", ok=False)
    assert not mode.exists()
    call("worker", "mode", "tx")
    assert mode.read_text().strip() == "tx" and not live.exists()
    assert status()["state"] == "success"
    live.touch()
    call("worker", "mode", "0")
    assert mode.read_text().strip() == "0" and live.exists()
    fail.touch()
    call("worker", "mode", "1", ok=False)
    assert mode.read_text().strip() == "0" and live.exists()
    assert status()["state"] == "error"
    fail.unlink()
    call("worker", "mode", "1")
    assert mode.read_text().strip() == "1" and live.exists()
    assert status()["mode"] == "1" and status()["state"] == "success"
print("Mode tests passed: default, strict input validation, stopped service, running service, startup rollback, all 3 modes.")
