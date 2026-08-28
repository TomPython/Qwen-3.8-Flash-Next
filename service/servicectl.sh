#!/usr/bin/env bash
set -euo pipefail

service_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
compose_file="$service_dir/compose.yaml"
env_file=${Q38_ENV_FILE:-"$service_dir/.env.runtime"}
action=${1:-status}

if [[ ! -f "$env_file" ]]; then
  printf 'missing runtime env: %s\ncopy service.env.example to .env.runtime and review it\n' "$env_file" >&2
  exit 66
fi

set -a
# shellcheck disable=SC1090
source "$env_file"
set +a

: "${Q38_IMAGE_TAG:?}"
: "${Q38_IMAGE_ID:?}"
: "${Q38_MODEL_DIR:?}"
: "${Q38_MODEL_REVISION:?}"
: "${Q38_EXPECTED_SHARDS:?}"
: "${Q38_PROJECT_NAME:?}"
: "${Q38_CONTAINER_NAME:?}"
: "${Q38_HOST_PORT:?}"
: "${Q38_READINESS_SECONDS:=1800}"
: "${Q38_RUNTIME_PYTHON:=/root/miniconda3/bin/python}"

compose() {
  docker compose --project-name "$Q38_PROJECT_NAME" --env-file "$env_file" -f "$compose_file" "$@"
}

verify() {
  local actual_image owner project shard_count
  command -v docker >/dev/null
  command -v nvidia-smi >/dev/null
  command -v ss >/dev/null
  command -v python3 >/dev/null
  docker compose version >/dev/null
  if [[ "$Q38_IMAGE_ID" == *REPLACE* || "$Q38_MODEL_DIR" == /path/to/* ]]; then
    printf 'replace placeholders in %s before use\n' "$env_file" >&2
    return 69
  fi
  actual_image=$(docker image inspect "$Q38_IMAGE_TAG" --format '{{.Id}}' 2>/dev/null || true)
  if [[ "$actual_image" != "$Q38_IMAGE_ID" ]]; then
    printf 'image identity mismatch: expected=%s actual=%s\n' "$Q38_IMAGE_ID" "$actual_image" >&2
    return 70
  fi
  [[ -f "$Q38_MODEL_DIR/config.json" && -f "$Q38_MODEL_DIR/model.safetensors.index.json" ]] || {
    printf 'model config/index missing under %s\n' "$Q38_MODEL_DIR" >&2
    return 71
  }
  shard_count=$(find "$Q38_MODEL_DIR" -maxdepth 1 -type f -name '*.safetensors' | wc -l)
  if [[ "$shard_count" -ne "$Q38_EXPECTED_SHARDS" ]]; then
    printf 'model shard count mismatch: expected=%s actual=%s\n' "$Q38_EXPECTED_SHARDS" "$shard_count" >&2
    return 72
  fi
  python3 "$service_dir/verify_model_index.py" "$Q38_MODEL_DIR" \
    --expected-shards "$Q38_EXPECTED_SHARDS"
  docker run --rm --entrypoint "$Q38_RUNTIME_PYTHON" "$Q38_IMAGE_TAG" -c \
    'import importlib.metadata as m, torch; print("lsglang="+m.version("lsglang")); print("lk_moe="+m.version("lk_moe")); print("torch="+torch.__version__); print("cuda="+str(torch.version.cuda))'
  if docker inspect "$Q38_CONTAINER_NAME" >/dev/null 2>&1; then
    owner=$(docker inspect "$Q38_CONTAINER_NAME" \
      --format '{{index .Config.Labels "io.github.qwen38-flash-next-sm89.guide"}}')
    project=$(docker inspect "$Q38_CONTAINER_NAME" \
      --format '{{index .Config.Labels "com.docker.compose.project"}}')
    [[ "$owner" == true ]] || {
      printf 'container name is not owned by this guide: %s\n' "$Q38_CONTAINER_NAME" >&2
      return 73
    }
    [[ "$project" == "$Q38_PROJECT_NAME" ]] || {
      printf 'container project mismatch: expected=%s actual=%s\n' "$Q38_PROJECT_NAME" "$project" >&2
      return 79
    }
  fi
  compose config --quiet
  printf 'verify=PASS image=%s revision=%s shards=%s\n' \
    "$actual_image" "$Q38_MODEL_REVISION" "$shard_count"
}

prestart_gate() {
  local running
  running=$(docker inspect "$Q38_CONTAINER_NAME" --format '{{.State.Running}}' 2>/dev/null || true)
  if [[ "$running" == true ]]; then
    return 0
  fi
  if ss -H -ltn "sport = :$Q38_HOST_PORT" | grep -q .; then
    printf 'host port is already in use: %s\n' "$Q38_HOST_PORT" >&2
    return 74
  fi
  if nvidia-smi --query-compute-apps=pid --format=csv,noheader | grep -Eq '[0-9]'; then
    printf 'GPU compute process already exists; refusing to interfere\n' >&2
    nvidia-smi >&2
    return 75
  fi
}

health_probe() {
  python3 - "$Q38_HOST_PORT" <<'PY'
import sys
import urllib.request

port = int(sys.argv[1])
with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=15) as response:
    if response.status != 200:
        raise SystemExit(1)
    sys.stdout.buffer.write(response.read())
PY
}

wait_ready() {
  local deadline
  deadline=$((SECONDS + Q38_READINESS_SECONDS))
  while (( SECONDS < deadline )); do
    if health_probe >/dev/null 2>&1; then
      printf 'ready=PASS url=http://127.0.0.1:%s\n' "$Q38_HOST_PORT"
      return 0
    fi
    if [[ "$(docker inspect "$Q38_CONTAINER_NAME" --format '{{.State.Running}}' 2>/dev/null || true)" != true ]]; then
      printf 'service container exited before readiness\n' >&2
      compose logs --tail=200 >&2 || true
      return 76
    fi
    sleep 10
  done
  printf 'readiness timeout after %ss; container left running for inspection\n' "$Q38_READINESS_SECONDS" >&2
  compose logs --tail=200 >&2 || true
  return 77
}

case "$action" in
  verify|doctor)
    verify
    ;;
  start)
    verify
    prestart_gate
    compose up -d --no-build
    wait_ready
    python3 "$service_dir/smoke.py" --port "$Q38_HOST_PORT"
    ;;
  stop)
    compose stop --timeout 60
    ;;
  down)
    compose down --timeout 60
    ;;
  status)
    compose ps
    health_probe 2>/dev/null || true
    nvidia-smi --query-gpu=index,name,memory.used,utilization.gpu,power.draw --format=csv
    ;;
  smoke)
    python3 "$service_dir/smoke.py" --port "$Q38_HOST_PORT"
    ;;
  logs)
    compose logs --tail="${2:-200}"
    ;;
  *)
    printf 'usage: %s {verify|doctor|start|stop|down|status|smoke|logs [N]}\n' "$0" >&2
    exit 64
    ;;
esac
