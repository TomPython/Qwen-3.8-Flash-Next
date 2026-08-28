# 来源与版本关系

核验日期：2026-08-28。这里区分 tag、Release、wheel、source branch、image 和
本地派生层；它们不能互相替代。

## Lsglang

GitHub Release：

- tag：`lsglang-v1.4.12`；
- Release 名：`lsglang-v1.4.12+v1.4.13`；
- published：2026-08-25T15:03:38Z；
- updated：2026-08-27T10:50:31Z。

Assets：

| 文件 | bytes | SHA256 |
| --- | ---: | --- |
| `lsglang-1.4.12-py3-none-any.whl` | 27481487 | `bc77202db408f30b6d1cce8a8e4a748da706482819daf0eea10539c3f0555db2` |
| `lsglang-1.4.13-py3-none-any.whl` | 24510651 | `2ccc92f9d242bd13636f60a60ec822fb8ede8f255d3d4d51faf27da53de54e52` |

结论：1.4.13 是附在 1.4.12 tag 下的 interim wheel，不是独立 tag。

## Qwen3.8 source branch

`lovedheart/sglang:feat/qwen38-flash-next` 在核验时的 head：

`d720c77b8cd3c855e23ed5bc78f6909e3890c411`

分支未 protected。测试 image 的 OCI revision label 固定到该 commit，但安装 wheel
不等于从该分支重新构建所有二进制 kernel；文档因此保留 layer-by-layer 身份。

## 模型

- ID：`RadixArk/Qwen3.8-Flash-Next-NVFP4`；
- revision：`7b719225242aacd3dbd3f9407468c2ee9a9d2594`；
- 公开、非 gated（核验时）；
- config architecture：`Qwen4ExpForConditionalGeneration`；
- 模型目录门禁：419 files、206 safetensors shards、135253622894 bytes；
- 模型页面标记的 license 为 `other`，必须自行核对条款。

## FlashAttention

- 原始问题：[Issue #2750](https://github.com/Dao-AILab/flash-attention/issues/2750)；
- 修复提案：[PR #2751](https://github.com/Dao-AILab/flash-attention/pull/2751)；
- PR head：`acb0dc1372873c8aef1e92dd0a28f3735929c70c`；
- PR base：`c75d019dea9d910312974417bc28f190dfdda6d9`；
- 2026-08-28 状态：open、未合并；
- FA4 beta28 wheel SHA256：
  `b6fc43864488b97becee5c123536bc7d0de98bfac0754973aa6c00521eced9cf`。

官方 PR patch 基于较早 main，不能无审阅地原样应用到 beta28。仓库中的
`port_fa4_b28_sm89.py` 只移植 runtime tile-selection 语义，并严格固定输入/输出
SHA。

## 三层 image

1. `garenleeasa/lsglang@sha256:dbac8e6285a09ece832597502b1db56ae7139fea2d14dc789ae852d0ff988c08`；
2. 安装固定 Lsglang/lk_moe wheels；
3. 安装 FA4 beta28；
4. 对 beta28 interface 应用严格最小端口。

本项目不发布预构建 image。每位用户应记录自己的最终 image ID。

## 主要链接

- [Lsglang Release](https://github.com/guqiong96/Lsglang/releases/tag/lsglang-v1.4.12)
- [Qwen3.8 branch](https://github.com/lovedheart/sglang/tree/feat/qwen38-flash-next)
- [量化模型](https://huggingface.co/RadixArk/Qwen3.8-Flash-Next-NVFP4)
- [官方基础模型](https://huggingface.co/Qwen/Qwen3.8-Flash-Next)
- [FlashAttention Issue #2750](https://github.com/Dao-AILab/flash-attention/issues/2750)
- [FlashAttention PR #2751](https://github.com/Dao-AILab/flash-attention/pull/2751)
