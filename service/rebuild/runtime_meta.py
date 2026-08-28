#!/usr/bin/env python3
"""Print the runtime identities that matter to this guide."""

import importlib.metadata as metadata
import inspect

import flash_attn
import torch
from flash_attn.cute import interface


for name in ("lsglang", "lk-moe", "torch"):
    try:
        print(f"{name}={metadata.version(name)}")
    except metadata.PackageNotFoundError:
        print(f"{name}=NOT_FOUND")
print(f"torch_cuda={torch.version.cuda}")
try:
    flash_attn_version = metadata.version("flash-attn-4")
except metadata.PackageNotFoundError:
    flash_attn_version = getattr(flash_attn, "__version__", "package-metadata-absent")
print(f"flash_attn={flash_attn_version}")
print(f"func={inspect.signature(interface.flash_attn_func)}")
print(f"varlen={inspect.signature(interface.flash_attn_varlen_func)}")
print(f"tile256={interface._tile_size_fwd_sm80(256, 256)}")
