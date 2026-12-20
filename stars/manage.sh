#!/usr/bin/env bash
set +x
set -euo pipefail
umask 077
cd "$(dirname "$0")"
fail() { echo "$*" >&2; exit 1; }
name=btb-stars-v1
base=$HOME/.btb-stars-v1
[[ -z ${DOCKER_HOST:-} && -z ${DOCKER_CONTEXT:-} && $(docker context show) == default ]] || exit 1
case ${1:-} in
status) docker inspect --format '{{.State.Status}} {{.State.Health.Status}}' "$name"; exit;;
stop) docker stop "$name"; exit;;
stock|audit|backup) docker exec -it "$name" python -B store.py "$@"; exit;;
setup)
  mkdir "$base"
  mkdir "$base/settings" "$base/data"
  read -rp 'Numeric admin ID: ' admin
  unset secret
  read -rsp 'Private bot token: ' secret
  builtin printf '%s\n%s\n' "$secret" "$admin" > "$base/settings/key"
  unset secret
  echo off > "$base/settings/mode"
  touch "$base/settings/terms" "$base/settings/support"
  chmod 400 "$base/settings/key"
  if [[ $EUID == 0 ]]; then chown -R 65532 "$base/settings" "$base/data"; fi
  exit;;
start|restore|test) ;;
*) exit 2;;
esac
digest=sha256:f184ac0582d6fbb935f7398493e0e2dc0a378afb0ee0ce9fe9cf42529e419f76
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
[[ -n $image ]] || exit 1
echo "Using $image"
uid=$EUID
if [[ $uid == 0 ]]; then uid=65532; fi
opts=(--pull=never --user "$uid:65534" --read-only --cap-drop ALL --security-opt no-new-privileges --memory 128m --cpus 0.5 --pids-limit 32 --workdir /app --tmpfs /tmp:rw,noexec,nosuid,size=16m,mode=1777 --mount "type=bind,src=$PWD,dst=/app,readonly")
docker run --rm --network none "${opts[@]}" "$image" python -B -m unittest -v test_store
[[ $1 != test ]] || exit 0
running=$(docker ps --format '{{.Names}}')
if grep -Exq 'btb-telegram-demo-v1|btb-stars-v1' <<< "$running"; then echo 'Stop previous bot first'; exit 1; fi
opts+=(--mount "type=bind,src=$base/data,dst=/data" --mount "type=bind,src=$base/settings,dst=/settings,readonly")
if [[ $1 == restore ]]; then
  docker run --rm --network none "${opts[@]}" "$image" python -B store.py restore "$2"
  exit
fi
docker run --rm --network none "${opts[@]}" "$image" python -B store.py check
if docker container inspect "$name" >/dev/null 2>&1; then
  echo 'Container exists. Use docker start btb-stars-v1'
  exit 1
fi
if ! docker network inspect "$name-net" >/dev/null 2>&1; then
  docker network create --label btb=stars-v1 "$name-net"
fi
[[ $(docker network inspect --format '{{index .Labels "btb"}}' "$name-net") == stars-v1 ]] || exit 1
docker run -d --restart unless-stopped --name "$name" --network "$name-net" --log-driver none \
 --health-cmd="python -c 'import os,time,sys;sys.exit(time.time()-os.stat(\"/tmp/poll\").st_mtime>90)'" \
 "${opts[@]}" "$image" python -B store.py serve
