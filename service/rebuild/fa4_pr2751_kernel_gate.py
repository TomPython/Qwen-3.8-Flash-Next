#!/usr/bin/env python3
"""SM89 head_dim=256 correctness gate against a PyTorch reference."""

from __future__ import annotations

import argparse
import json
import math
import platform
import time
from pathlib import Path

import torch
import torch.nn.functional as functional
from flash_attn.cute.interface import (
    _tile_size_fwd_sm80,
    flash_attn_func,
    flash_attn_varlen_func,
)


def reference_attention(q, k, v):
    batch, seqlen, query_heads, head_dim = q.shape
    key_heads = k.shape[2]
    if query_heads % key_heads:
        raise ValueError("query_heads must be divisible by key_heads")
    repeats = query_heads // key_heads
    qf = q.float().permute(0, 2, 1, 3)
    kf = k.float().permute(0, 2, 1, 3).repeat_interleave(repeats, dim=1)
    vf = v.float().permute(0, 2, 1, 3).repeat_interleave(repeats, dim=1)
    scores = torch.matmul(qf, kf.transpose(-2, -1)) / math.sqrt(head_dim)
    causal_mask = torch.triu(
        torch.ones(seqlen, seqlen, device=q.device, dtype=torch.bool), diagonal=1
    )
    scores.masked_fill_(causal_mask, float("-inf"))
    probabilities = torch.softmax(scores, dim=-1)
    return torch.matmul(probabilities, vf).permute(0, 2, 1, 3)


def compare(name, actual, expected):
    actual_float = actual.float()
    expected_float = expected.float()
    delta = (actual_float - expected_float).abs()
    cosine = functional.cosine_similarity(
        actual_float.flatten(), expected_float.flatten(), dim=0
    ).item()
    result = {
        "name": name,
        "shape": list(actual.shape),
        "finite": bool(torch.isfinite(actual_float).all().item()),
        "cosine_similarity": cosine,
        "max_abs_error": delta.max().item(),
        "mean_abs_error": delta.mean().item(),
    }
    result["passed"] = bool(
        result["finite"]
        and result["cosine_similarity"] >= 0.999
        and result["mean_abs_error"] <= 0.02
        and result["max_abs_error"] <= 0.15
    )
    return result


def run_case(query_heads, key_heads, seqlen, varlen):
    head_dim = 256
    q = torch.randn(
        1, seqlen, query_heads, head_dim, device="cuda", dtype=torch.bfloat16
    )
    k = torch.randn(
        1, seqlen, key_heads, head_dim, device="cuda", dtype=torch.bfloat16
    )
    v = torch.randn(
        1, seqlen, key_heads, head_dim, device="cuda", dtype=torch.bfloat16
    )
    expected = reference_attention(q, k, v)
    torch.cuda.synchronize()
    started = time.perf_counter()
    if varlen:
        cumulative = torch.tensor([0, seqlen], device="cuda", dtype=torch.int32)
        actual = flash_attn_varlen_func(
            q.reshape(seqlen, query_heads, head_dim),
            k.reshape(seqlen, key_heads, head_dim),
            v.reshape(seqlen, key_heads, head_dim),
            cu_seqlens_q=cumulative,
            cu_seqlens_k=cumulative,
            max_seqlen_q=seqlen,
            max_seqlen_k=seqlen,
            causal=True,
        )
        if isinstance(actual, tuple):
            actual = actual[0]
        actual = actual.reshape(1, seqlen, query_heads, head_dim)
        name = f"varlen_gqa_{query_heads}_{key_heads}"
    else:
        actual = flash_attn_func(q, k, v, causal=True)
        name = f"fixed_gqa_{query_heads}_{key_heads}"
    if isinstance(actual, tuple):
        actual = actual[0]
    torch.cuda.synchronize()
    result = compare(name, actual, expected)
    result["kernel_seconds"] = time.perf_counter() - started
    return result


def main() -> int:
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    torch.manual_seed(2751)
    torch.cuda.manual_seed_all(2751)
    capability = torch.cuda.get_device_capability(0)
    if capability != (8, 9):
        raise RuntimeError(f"expected SM89, got {capability}")

    torch.cuda.reset_peak_memory_stats(0)
    cases = [
        run_case(2, 2, 256, False),
        run_case(24, 2, 256, False),
        run_case(24, 2, 256, True),
    ]
    result = {
        "schema": "qwen38-fa4-pr2751-sm89-kernel-gate-v1",
        "python": platform.python_version(),
        "torch": torch.__version__,
        "torch_cuda": torch.version.cuda,
        "device": torch.cuda.get_device_name(0),
        "compute_capability": list(capability),
        "torch_arch_list": torch.cuda.get_arch_list(),
        "tile_head_dim_256": str(_tile_size_fwd_sm80(256, 256)),
        "peak_allocated_bytes": torch.cuda.max_memory_allocated(0),
        "cases": cases,
        "passed": all(case["passed"] for case in cases),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with open(args.output, "w", encoding="utf-8", newline="") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
