#!/usr/bin/env bash
set -euo pipefail
export SRC="$PWD" HOME="$(mktemp -d)/test home"
mkdir -p "$HOME/bin"
export PATH="$HOME/bin:$PATH"
unset DOCKER_HOST DOCKER_CONTEXT
cat > "$HOME/bin/docker" <<'MOCK'
#!/usr/bin/env bash
set -eu
case "$1 $2" in
"context show") echo default;;
"info --format") echo "$HOME";;
"compose version") exit "${NO_PLUGIN:-0}";;
"compose --env-file")
  [[ $4 == -p && $5 == btb-demo-* && $7 == compose.yaml ]]
  case "$8" in
    config) test -f compose.yaml;;
    run)
      [[ $9 == --rm && ${10} == --no-deps ]]
      cd app
      if [[ ${11} == -T ]]; then
        shift 12
        "$@"
      else
        python3 -B -X utf8 bot.py
      fi;;
    *) exit 2;;
  esac;;
*) exit 2;;
esac
MOCK
cat > "$HOME/bin/curl" <<'MOCK'
#!/usr/bin/env bash
dest=${!#}
if [[ -n ${BAD:-} ]]; then echo bad > "$dest"; else cp "$SRC/${dest##*/}" "$dest"; fi
MOCK
printf '#!/bin/sh\necho "disk 0 0 ${SPACE:-2000000}"\n' > "$HOME/bin/df"
chmod +x "$HOME/bin/"*
if NO_PLUGIN=1 bash install-demo.sh; then exit 1; fi
if SPACE=1 bash install-demo.sh; then exit 1; fi
! compgen -G "$HOME/btb-demo-*" || exit 1
if BAD=1 bash install-demo.sh; then exit 1; fi
for round in 1 2; do
  printf '2\nبله\n0\n' | bash install-demo.sh | grep DEMO-A1
done
