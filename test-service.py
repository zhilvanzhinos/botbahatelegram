"""Offline installer harness. Requires pexpect, Linux and a non-root account."""
import os
import tempfile
from pathlib import Path
import pexpect
import secrets

assert os.getuid() != 0
with tempfile.TemporaryDirectory(prefix="demo test ") as home:
    root = Path(home)
    for name, script in {
        "curl": 'target=${!#}; cp "$SRC/${target##*/}" "$target"',
        "df": "echo 'disk 0 0 2000000'",
        "docker": """
echo "$*" >> "$HOME/calls"
case $1 in
context) echo default;;
info) echo "$HOME";;
ps|network) exit 0;;
image) test -f "$HOME/available" && grep -Fxq "$3" "$HOME/available";;
pull)
  if [[ $2 != public.ecr.aws/* || -f "$HOME/block" ]]; then
    echo "403 Forbidden" >&2
    exit 1
  fi
  echo "$2" > "$HOME/available";;
run)
  if [[ $2 == -d ]]; then exit 0; fi
  cd app
  if [[ ${!#} == check ]]; then
    sed 's@/run/bot-key@../key@' service.py > check.py
    python3 -B check.py check
  else
    python3 -B -m unittest -v test_shop test_telegram
  fi;;
*) exit 1;;
esac"""
    }.items():
        path = root / name
        path.write_text("#!/bin/bash\nset -eu\n" + script)
        path.chmod(0o700)
    env = dict(os.environ, PATH=home + ":" + os.environ["PATH"],
               HOME=home, SRC=os.getcwd(), DOCKER_HOST="", DOCKER_CONTEXT="")

    def start():
        return pexpect.spawn("bash", ["telegram-service.sh"], env=env,
                             encoding="utf8", timeout=10)

    p = start()
    p.expect("Type START:")
    p.sendline("no")
    p.expect("Cancelled")
    p = start()
    p.expect("Type START:")
    p.sendline("START")

    p.expect("Numeric Telegram")
    assert "Ran 6 tests" in p.before
    p.sendline("9")
    p.expect("hidden")
    dummy = "1:" + secrets.token_hex(20)
    p.sendline(dummy)
    p.expect(pexpect.EOF)
    assert dummy not in p.before and "Check polling" in p.before
    calls = (root / "calls").read_text()
    assert calls.count("pull ") == 3
    for line in calls.splitlines():
        assert line.split()[0] in {"context","info","ps","network","image","pull","run"}
        if line.startswith("network "):
            assert line.startswith("network ls ") or line == "network create --driver bridge btb-telegram-demo-v1-egress"
        if line.startswith("run "):
            assert "--pull=never" in line and "public.ecr.aws/docker/library/python@sha256:" in line
            assert "pasarguard" not in line.lower()
    assert dummy not in calls and "--restart unless-stopped" in calls
    key = root / ".btb-telegram-demo-v1/key"
    assert key.stat().st_mode & 0o777 == 0o400
    p = start()
    p.expect("Already installed")
    assert key.read_text().splitlines() == [dummy, "9"]
    print("Offline service checks passed")
    import subprocess
    code = """
import check
import sys
from unittest.mock import MagicMock
from pathlib import Path
client = MagicMock()
check.build_opener = lambda *args: client
response = client.open.return_value.__enter__.return_value
response.read.side_effect = [b'{"ok":true,"result":{}}',
                             b'{"ok":true,"result":[]}',
                             b'{"ok":true,"result":true}']
def fake_run(api, admin):
    assert admin == 9
    assert api("getUpdates") == []
    api("sendMessage", chat_id=1, text="test")
    assert Path("poll").exists()
    assert b"test" in client.open.call_args.args[0].data
check.run = fake_run
check.main()
"""
    app = key.parent / "app"
    check = app / "check.py"
    check.write_text(check.read_text().replace("/tmp/poll", "poll"))
    subprocess.run(["python3", "-B", "-c", code], cwd=app, check=True)
