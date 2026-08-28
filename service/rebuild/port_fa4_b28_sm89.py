#!/usr/bin/env python3
"""Port the runtime tile-selection hunk from upstream PR 2751 to FA4 b28."""

from __future__ import annotations

import argparse
import hashlib
import pathlib


EXPECTED_SOURCE_SHA256 = "b0af7198dd03d639f549b70ada9e64f2ab7674936c6a508205190b537d8f45f8"
UPSTREAM_PR = "Dao-AILab/flash-attention#2751"
UPSTREAM_HEAD = "acb0dc1372873c8aef1e92dd0a28f3735929c70c"

HELPER_ANCHOR = """    else:  # hdim 256
        tile_n = 64 if is_local else 80
        return FwdConfig(128, tile_n, True, True)

@dataclass(frozen=True)
class BwdConfig:
"""

HELPER_REPLACEMENT = """    else:  # hdim 256
        tile_n = 64 if is_local else 80
        return FwdConfig(128, tile_n, True, True)


def _tile_size_fwd_sm80(head_dim, head_dim_v):
    d = max(head_dim, head_dim_v)
    if d <= 192:
        return FwdConfig(128, 64, True, True)
    elif d <= 224:
        return FwdConfig(128, 48, True, True)
    else:
        return FwdConfig(128, 32, True, True)


@dataclass(frozen=True)
class BwdConfig:
"""

DISPATCH_OLD = "            cfg = FwdConfig(128, 64, True, True)  # SM80, should tune"
DISPATCH_NEW = "            cfg = _tile_size_fwd_sm80(head_dim, head_dim_v)"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--source", type=pathlib.Path, required=True)
    parser.add_argument("--output", type=pathlib.Path, required=True)
    args = parser.parse_args()

    source_bytes = args.source.read_bytes()
    source_sha256 = sha256_bytes(source_bytes)
    if source_sha256 != EXPECTED_SOURCE_SHA256:
        raise SystemExit(
            f"source sha256 mismatch: expected={EXPECTED_SOURCE_SHA256} actual={source_sha256}"
        )
    source = source_bytes.decode("utf-8")
    if source.count(HELPER_ANCHOR) != 1:
        raise SystemExit(f"helper anchor count={source.count(HELPER_ANCHOR)} expected=1")
    if source.count(DISPATCH_OLD) != 1:
        raise SystemExit(f"old dispatch count={source.count(DISPATCH_OLD)} expected=1")

    patched = source.replace(HELPER_ANCHOR, HELPER_REPLACEMENT, 1)
    patched = patched.replace(DISPATCH_OLD, DISPATCH_NEW, 1)
    if patched.count(HELPER_ANCHOR) != 0:
        raise SystemExit("helper anchor residual count is not zero")
    if patched.count(DISPATCH_OLD) != 0:
        raise SystemExit("old dispatch residual count is not zero")
    if patched.count("def _tile_size_fwd_sm80(head_dim, head_dim_v):") != 1:
        raise SystemExit("new helper count is not one")
    if patched.count(DISPATCH_NEW) != 1:
        raise SystemExit("new dispatch count is not one")

    with open(args.output, "w", encoding="utf-8", newline="") as handle:
        handle.write(patched)
    output_sha256 = sha256_bytes(patched.encode("utf-8"))
    print(f"upstream_pr={UPSTREAM_PR}")
    print(f"upstream_head={UPSTREAM_HEAD}")
    print(f"source_sha256={source_sha256}")
    print(f"output_sha256={output_sha256}")
    print("old_dispatch_residual_count=0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
