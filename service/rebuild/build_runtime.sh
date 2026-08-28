#!/usr/bin/env bash
set -euo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
build_root=${BUILD_ROOT:-}
runtime_tag=${RUNTIME_BASE_TAG:-qwen38-lsglang:1.4.13}
fa4_tag=${FA4_B28_TAG:-qwen38-lsglang-fa4:4.0.0b28}
final_tag=${FINAL_IMAGE_TAG:-qwen38-flash-next-sm89:pr2751-acb0dc1}
dry_run=0

if [[ ${1:-} == --dry-run ]]; then
  dry_run=1
  shift
fi
if (( $# != 0 )); then
  printf 'usage: %s [--dry-run]\n' "$0" >&2
  exit 64
fi

assert_dry_run_stub() {
  (( dry_run )) || return 0
  if [[ -z ${STUB_DOCKER_LOG:-} ]]; then
    printf '%s\n' '--dry-run is only supported by the recording Docker stub; refusing real Docker' >&2
    exit 78
  fi
  local actual expected stub_root
  actual=$(command -v docker 2>/dev/null || true)
  stub_root=$(cd "$(dirname "$STUB_DOCKER_LOG")" 2>/dev/null && pwd -P) || stub_root=
  expected="$stub_root/bin/docker"
  if [[ -z "$actual" || -z "$stub_root" ]]; then
    printf '%s\n' '--dry-run recording Docker stub is unavailable' >&2
    exit 78
  fi
  actual="$(cd "$(dirname "$actual")" && pwd -P)/$(basename "$actual")"
  if [[ "$actual" != "$expected" ]]; then
    printf 'dry-run Docker mismatch: expected=%s actual=%s; refusing real Docker\n' \
      "$expected" "$actual" >&2
    exit 78
  fi
}

assert_dry_run_stub

dry_run_build_root=
if [[ -z "$build_root" ]]; then
  if (( dry_run )); then
    dry_run_build_root=$(mktemp -d -t q38-build-dry-run-XXXXXX)
    build_root=$dry_run_build_root
    trap 'rm -rf -- "$dry_run_build_root"' EXIT
  else
    build_root="$here/.build"
  fi
fi

lsglang_url=https://github.com/guqiong96/Lsglang/releases/download/lsglang-v1.4.12/lsglang-1.4.13-py3-none-any.whl
lsglang_sha=2ccc92f9d242bd13636f60a60ec822fb8ede8f255d3d4d51faf27da53de54e52
lk_moe_sha=25946ad22644fd0c741bcd5da6db540bff06ece251f42f08aa553a3dbf5da0d6
fa4_url=https://github.com/Dao-AILab/flash-attention/releases/download/fa4-v4.0.0.beta28/flash_attn_4-4.0.0b28-py3-none-any.whl
fa4_sha=b6fc43864488b97becee5c123536bc7d0de98bfac0754973aa6c00521eced9cf

for command in curl docker python3 sha256sum; do
  command -v "$command" >/dev/null || {
    printf 'missing command: %s\n' "$command" >&2
    exit 64
  }
done

mkdir -p "$build_root/runtime/wheels" "$build_root/fa4" "$build_root/final"

download_checked() {
  if (( $# != 3 )); then
    printf 'download_checked expects 3 arguments, got %s\n' "$#" >&2
    exit 64
  fi
  local url=$1 output=$2 expected=$3 actual
  if (( dry_run )); then
    : > "$output"
    return 0
  fi
  if [[ ! -f "$output" ]]; then
    curl -fL --retry 5 --connect-timeout 20 "$url" -o "$output"
  fi
  actual=$(sha256sum "$output" | awk '{print $1}')
  if [[ "$actual" != "$expected" ]]; then
    printf 'sha256 mismatch: %s expected=%s actual=%s\n' "$output" "$expected" "$actual" >&2
    exit 65
  fi
}

download_checked "$lsglang_url" \
  "$build_root/runtime/wheels/lsglang-1.4.13-py3-none-any.whl" "$lsglang_sha"

if (( dry_run )); then
  lk_moe_url=https://files.example.invalid/lk_moe-2.4.0-py3-none-any.whl
else
  pypi_json="$build_root/runtime/lk_moe-2.4.0.json"
  curl -fsSL https://pypi.org/pypi/lk-moe/2.4.0/json -o "$pypi_json"
  lk_moe_url=$(python3 -c 'import json,sys; data=json.load(open(sys.argv[1],encoding="utf-8")); target=sys.argv[2]; print(next(x["url"] for x in data["urls"] if x.get("digests",{}).get("sha256")==target))' "$pypi_json" "$lk_moe_sha")
fi
lk_moe_file="$build_root/runtime/wheels/$(basename "$lk_moe_url")"
download_checked "$lk_moe_url" "$lk_moe_file" "$lk_moe_sha"

cp "$here/Dockerfile.runtime-base" "$build_root/runtime/Dockerfile"
docker build --pull=false --network=none --tag "$runtime_tag" "$build_root/runtime"

download_checked "$fa4_url" \
  "$build_root/fa4/flash_attn_4-4.0.0b28-py3-none-any.whl" "$fa4_sha"
cp "$here/Dockerfile.fa4-b28" "$build_root/fa4/Dockerfile"
docker build --pull=false --network=none --build-arg "RUNTIME_BASE=$runtime_tag" \
  --tag "$fa4_tag" "$build_root/fa4"

cp "$here/Dockerfile.sm89-pr2751" "$build_root/final/Dockerfile"
cp "$here/port_fa4_b28_sm89.py" "$build_root/final/"
docker build --pull=false --network=none --build-arg "FA4_BASE=$fa4_tag" \
  --tag "$final_tag" "$build_root/final"

docker run --rm \
  --volume "$here/runtime_meta.py:/tmp/runtime_meta.py:ro" \
  --entrypoint /root/miniconda3/bin/python \
  "$final_tag" /tmp/runtime_meta.py
docker image inspect "$final_tag" \
  --format 'tag={{index .RepoTags 0}} id={{.Id}} size={{.Size}} labels={{json .Config.Labels}}'

printf '\nCopy the final image ID above into service/.env.runtime as Q38_IMAGE_ID.\n'
