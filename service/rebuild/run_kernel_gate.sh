#!/usr/bin/env bash
set -euo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
image_tag=${FINAL_IMAGE_TAG:-qwen38-flash-next-sm89:pr2751-acb0dc1}
output_dir=${GATE_OUTPUT_DIR:-"$here/.build/kernel-gate"}
dry_run=0

if [[ ${1:-} == --dry-run ]]; then
  dry_run=1
  shift
fi
if (( $# != 0 )); then
  printf 'usage: %s [--dry-run]\n' "$0" >&2
  exit 64
fi

if nvidia-smi --query-compute-apps=pid --format=csv,noheader | grep -Eq '[0-9]'; then
  printf 'GPU compute process already exists; refusing to interfere\n' >&2
  nvidia-smi >&2
  exit 75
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

mkdir -p "$output_dir"
docker run --rm --gpus 'device=0' \
  --volume "$here/fa4_pr2751_kernel_gate.py:/tmp/kernel_gate.py:ro" \
  --volume "$output_dir:/output" \
  --entrypoint /root/miniconda3/bin/python \
  "$image_tag" /tmp/kernel_gate.py --output /output/result.json
printf 'kernel gate result: %s/result.json\n' "$output_dir"
