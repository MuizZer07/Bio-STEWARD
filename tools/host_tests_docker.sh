#!/usr/bin/env bash
# Run the VS Code extension's host tests (`npm run test:host`) in a Linux container with a virtual display (Xvfb),
# so no VS Code window opens or takes focus on the developer's screen.
#
#   tools/host_tests_docker.sh [CHECKOUT [LABEL...]]
#     CHECKOUT: the repository or a worktree of it (default: this one)
#     LABEL:    run only these host-test profiles (e.g. trusted-cockpit); default: all of them
#
# Needs Docker. The checkout is copied into the container (node_modules, .cli and .vscode-test are rebuilt there for
# Linux); the checkout itself is not changed. A git worktree's link to its repository is resolved by mounting the
# repository's .git read-only at the same path. VS Code's download and the npm cache live in Docker volumes, so
# later runs start faster. The PDF viewer suite and the two offline profiles (networking blocked) do not work in the
# container; they run on the host OS before each tag. The pinned CLI is installed as `npm run cli:install` does (from the local tag).
set -euo pipefail

here="$(cd "$(dirname "$0")/.." && pwd)"
src="$(cd "${1:-$here}" && pwd)"
shift || true
labels=""
for l in "$@"; do labels="$labels --label $l"; done
image="bio-steward-host-tests:1"

docker image inspect "$image" >/dev/null 2>&1 \
  || docker build -q -t "$image" -f "$here/tools/host-tests.Dockerfile" "$here/tools" >/dev/null

# The repository's .git (a worktree's .git file names a folder inside it).
gitdir="$(git -C "$src" rev-parse --git-common-dir)"
gitdir="$(cd "$src" && cd "$gitdir" && pwd)"

docker run --rm \
  -v "$src":/src:ro \
  -v "$gitdir":"$gitdir":ro \
  -v bio-steward-vscode-test:/cache/vscode \
  -v bio-steward-npm:/root/.npm \
  -e BIOSTEWARD_VSCODE_TEST_CACHE=/cache/vscode \
  -e BIO_STEWARD_HOST_SERIAL=off \
  -e BIO_STEWARD_HOST_SKIP_PDF=1 \
  -e LABELS="$labels" \
  "$image" bash -c '
    set -euo pipefail
    mkdir -p "'"$src"'"
    rsync -a --exclude node_modules --exclude .cli --exclude .vscode-test --exclude out --exclude dist \
      --exclude .venv --exclude "/.git/" /src/ "'"$src"'"/
    git config --global --add safe.directory "*"
    cd "'"$src"'"/editors/vscode
    npm ci --ignore-scripts --no-audit --no-fund >/dev/null
    npm run cli:install
    if [ -n "$LABELS" ]; then
      npm run build && npm run compile:tests
      xvfb-run -a --server-args="-screen 0 1280x1024x24" npx vscode-test $LABELS
    else
      xvfb-run -a --server-args="-screen 0 1280x1024x24" npm run test:host
    fi
  '
