#!/usr/bin/env bash
set +x
set -euo pipefail
umask 077
name=btb-telegram-demo-v1
net=$name-egress
dir=$HOME/.$name
digest=sha256:f184ac0582d6fbb935f7398493e0e2dc0a378afb0ee0ce9fe9cf42529e419f76
fail() { echo "Demo: $*" >&2; exit 1; }
[[ -z ${DOCKER_HOST:-} && -z ${DOCKER_CONTEXT:-} && $(docker context show) == default ]] || fail 'Local default Docker required'
root=$(docker info --format '{{.DockerRootDir}}') || fail 'Cannot access Docker'
[[ $HOME == /* && $HOME != *,* && $root == /* ]] || fail 'Unsupported path'
[[ ! -e $dir && ! -L $dir ]] || fail "Already installed or incomplete: $dir. Inspect first. No changes."
containers=$(docker ps -a --format '{{.Names}}')
networks=$(docker network ls --format '{{.Name}}')
if grep -Fxq "$name" <<< "$containers" || grep -Fxq "$net" <<< "$networks"; then
  fail 'Container or network name already taken'
fi
for path in "$HOME" "$root"; do
  free=$(df -Pk "$path" | awk 'END {print $4}')
  [[ $free =~ ^[0-9]+$ && $free -ge 1048576 ]] || fail "Need 1 GiB free at $path"
done
[[ -t 0 ]] || fail 'Interactive Bash terminal required'
read -rp 'Start a persistent Telegram DEMO with internet access? Type START: ' answer
[[ $answer == START ]] || fail 'Cancelled'
refs=("docker.io/library/python@$digest" "mirror.gcr.io/library/python@$digest" "public.ecr.aws/docker/library/python@$digest")
image=
for ref in "${refs[@]}"; do
  if docker image inspect "$ref" >/dev/null 2>&1; then
    image=$ref
    break
  fi
done
if [[ -z $image ]]; then
  for ref in "${refs[@]}"; do
    echo "Checking $ref"
    if docker pull "$ref" && docker image inspect "$ref" >/dev/null; then
      image=$ref
      break
    fi
  done
fi
[[ -n $image ]] || fail 'No verified Python image available. No token requested. Retry later.'
echo "Using $image"
stage=$(mktemp -d "$HOME/.btb-stage-XXXXXXXX")
cd "$stage"
mkdir app
chmod 755 app
base=https://raw.githubusercontent.com/zhilvanzhinos/botbahatelegram/69791dd392ec66591d456fbb069494b2386e5b07
while read -r digest file; do
  curl -q -fsS --retry 2 --max-time 60 "$base/$file" -o "app/$file"
  printf '%s  %s\n' "$digest" "app/$file" | sha256sum -c -
  chmod 644 "app/$file"
done <<'HASHES'
cc33b5cb7632a140b2d74ec5df86e92f6e4c1c6253c9a468542a394e25a083d5  bot.py
7c7d4841258f4e1f251c3d29cf6209f3e0c7be9f6757792e1347aabf2ff8fc1c  shop.py
1c49df6d0e6ef3cf66d96831ae421f8b68f22e4b32b5c13493756935d1465cef  telegram_bot.py
ed918080d808bc9f1f5891336464860442e49574daf820d0869583dd01eabba6  test_shop.py
b5fa56013e942ccf931b8a37466ff674fb518635f9eb2a6c6a950f2940356b3e  test_telegram.py
HASHES
cat > app/service.py <<'PY'
import json
import os
import re
import sys
import time
from pathlib import Path
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from telegram_bot import run


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def main():
    key = Path("/run/bot-key")
    if not os.getuid() or key.stat().st_mode & 0o077 or os.access(key, os.W_OK):
        raise PermissionError
    token, admin = key.read_text().splitlines()
    if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]{30,}", token) or not int(admin):
        raise ValueError
    if sys.argv[1:] == ["check"]:
        return
    client = build_opener(ProxyHandler({}), NoRedirect())

    def api(method, **params):
        if method == "sendMessage":
            params["text"] = "نسخه آزمایشی | بدون پرداخت واقعی\n" + params["text"]
        request = Request(f"https://api.telegram.org/bot{token}/{method}",
                          data=json.dumps(params).encode(),
                          headers={"Content-Type": "application/json"})
        with client.open(request, timeout=40) as response:
            data = json.load(response)
        if not data.get("ok"):
            raise RuntimeError
        if method == "getUpdates":
            Path("/tmp/poll").touch()
        return data["result"]

    api("getMe")
    run(api, int(admin))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        print("Demo stopped. Check credentials, webhook and connectivity.", flush=True)
        time.sleep(3)
        sys.exit(1)
PY
chmod 644 app/service.py
uid=$(id -u)
[[ $uid != 0 ]] || uid=65532
opts=(--pull=never --user "$uid:65534" --read-only --cap-drop ALL --security-opt no-new-privileges --memory 128m --cpus 0.5 --pids-limit 32 --workdir /app --tmpfs /tmp:rw,noexec,nosuid,size=4m,mode=1777)
docker run --rm --network none "${opts[@]}" --mount "type=bind,src=$stage/app,dst=/app,readonly" "$image" python -B -X utf8 -m unittest -v test_shop test_telegram
read -rp 'Numeric Telegram admin ID: ' admin
[[ $admin =~ ^[1-9][0-9]{0,17}$ ]] || fail 'Invalid ID'
unset botkey
read -rsp 'Telegram DEMO token (hidden): ' botkey
echo
[[ $botkey =~ ^[0-9]+:[A-Za-z0-9_-]{30,}$ ]] || fail 'Invalid token format'
trap 'rm -f -- "$stage/key"' EXIT
builtin printf '%s\n%s\n' "$botkey" "$admin" > key
unset botkey BASH_REMATCH
chmod 400 key
if [[ $(id -u) == 0 ]]; then chown "$uid" key; fi
mounts() {
  bindings=(--mount "type=bind,src=$1/app,dst=/app,readonly" --mount "type=bind,src=$1/key,dst=/run/bot-key,readonly")
}
mounts "$stage"
docker run --rm --network none "${opts[@]}" "${bindings[@]}" "$image" python -B service.py check
mv -Tn "$stage" "$dir"
[[ ! -e $stage ]] || fail 'Destination occupied'
trap - EXIT
mounts "$dir"
echo "Private installation: $dir"
docker network create --driver bridge "$net"
docker run -d --name "$name" --network "$net" --restart unless-stopped --log-driver none \
  --health-cmd="python -c 'import os,time,sys;sys.exit(time.time()-os.stat(\"/tmp/poll\").st_mtime>90)'" \
  --health-interval=30s --health-start-period=45s \
  "${opts[@]}" "${bindings[@]}" "$image" python -B -X utf8 service.py
echo "Check polling after 60s: docker inspect --format '{{.State.Health.Status}}' $name"
