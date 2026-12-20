#!/bin/sh
set -eu
cd "$(dirname "$0")"
volume=$(docker volume create)
trap 'docker volume rm "$volume" >/dev/null' EXIT
run() {
  docker run --rm --platform linux/amd64 --memory=5632m --memory-swap=5632m \
    --cpus=2 -v "$volume:/app" -w /app "$@"
}
image=node:22-bookworm-slim
run "$image" sh -ec 'npm init -y >/dev/null
  npm install --no-audit --no-fund --legacy-peer-deps expo@58.0.14 react-native@0.88.0 react@19'
run --network none -v "$PWD:/tools:ro" "$image" sh /tools/smoke.sh
