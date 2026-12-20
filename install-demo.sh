#!/usr/bin/env bash
set -euo pipefail
fail() { echo "Demo: $*" >&2; exit 1; }
for tool in docker curl sha256sum df awk mktemp; do
  command -v "$tool" >/dev/null || fail "Missing $tool. Nothing installed."
done
[[ -n ${HOME:-} && -d $HOME ]] || fail 'Missing home directory.'
[[ -z ${DOCKER_HOST:-} && -z ${DOCKER_CONTEXT:-} ]] || fail 'Use the local default Docker context.'
[[ $(docker context show) == default ]] || fail 'Expected default Docker context.'
unset COMPOSE_FILE COMPOSE_PROFILES COMPOSE_ENV_FILES COMPOSE_PROJECT_NAME
export COMPOSE_DISABLE_ENV_FILE=1
docker compose version >/dev/null || fail 'Docker Compose plugin required.'
root=$(docker info --format '{{.DockerRootDir}}') || fail 'Local Docker unavailable.'
space() {
  local free
  free=$(df -Pk "$1" | awk 'END {print $4}') || fail "Cannot inspect disk at $1"
  [[ $free =~ ^[0-9]+$ && $free -ge 1048576 ]] || fail "Need 1 GiB free at $1"
}
[[ $root == /* ]] || fail 'Cannot locate Docker storage.'
space "$root"
space "$HOME"
umask 077
dir=$(mktemp -d "$HOME/btb-demo-XXXXXXXXXXXX")
cd "$dir"
echo "Demo directory: $dir"
project="btb-demo-${dir##*-}"
project=${project,,}
mkdir app
chmod 755 app
base=https://raw.githubusercontent.com/zhilvanzhinos/botbahatelegram/69791dd392ec66591d456fbb069494b2386e5b07
while read -r digest file; do
  curl -q -fsS --retry 2 --max-time 60 "$base/$file" -o "app/$file"
  printf '%s  %s\n' "$digest" "app/$file" | sha256sum -c - || fail "Invalid $file"
  chmod 644 "app/$file"
done <<'HASHES'
cc33b5cb7632a140b2d74ec5df86e92f6e4c1c6253c9a468542a394e25a083d5  bot.py
7c7d4841258f4e1f251c3d29cf6209f3e0c7be9f6757792e1347aabf2ff8fc1c  shop.py
1c49df6d0e6ef3cf66d96831ae421f8b68f22e4b32b5c13493756935d1465cef  telegram_bot.py
ed918080d808bc9f1f5891336464860442e49574daf820d0869583dd01eabba6  test_shop.py
b5fa56013e942ccf931b8a37466ff674fb518635f9eb2a6c6a950f2940356b3e  test_telegram.py
HASHES
cat > compose.yaml <<'YAML'
services:
  demo:
    image: python@sha256:f184ac0582d6fbb935f7398493e0e2dc0a378afb0ee0ce9fe9cf42529e419f76
    network_mode: none
    user: "65534:65534"
    read_only: true
    cap_drop: [ALL]
    security_opt: ["no-new-privileges:true"]
    mem_limit: 128m
    cpus: 0.5
    pids_limit: 32
    working_dir: /app
    volumes: ["./app:/app:ro"]
    command: ["python", "-B", "-X", "utf8", "bot.py"]
YAML
printf '%s\n' "$project" > project.txt
compose=(docker compose --env-file /dev/null -p "$project" -f compose.yaml)
"${compose[@]}" config -q
"${compose[@]}" run --rm --no-deps -T demo python -B -X utf8 -m unittest -v test_shop test_telegram
"${compose[@]}" run --rm --no-deps demo
