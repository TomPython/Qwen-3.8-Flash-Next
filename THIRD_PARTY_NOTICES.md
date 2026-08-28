# Third-party notices

This repository does not redistribute model weights or prebuilt container images.

The compatibility patch and strict porting script under `service/rebuild/`
implement the tile-selection change proposed in
[Dao-AILab/flash-attention PR #2751](https://github.com/Dao-AILab/flash-attention/pull/2751).
FlashAttention is distributed under its upstream license; review that license
before redistributing derived code.

Referenced projects and models retain their own licenses and trademarks:

- [Qwen3.8-Flash-Next](https://huggingface.co/Qwen/Qwen3.8-Flash-Next)
- [RadixArk/Qwen3.8-Flash-Next-NVFP4](https://huggingface.co/RadixArk/Qwen3.8-Flash-Next-NVFP4)
- [SGLang](https://github.com/sgl-project/sglang)
- [lovedheart/sglang](https://github.com/lovedheart/sglang/tree/feat/qwen38-flash-next)
- [guqiong96/Lsglang](https://github.com/guqiong96/Lsglang)
- [lk_moe](https://pypi.org/project/lk-moe/)

Model licenses are not replaced by this repository's Apache-2.0 license.
