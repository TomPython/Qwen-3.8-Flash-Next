# Qwen3.8-Flash-Next on dual RTX 4090

一份面向双 RTX 4090（SM89）与大容量双路 NUMA 主机的、可审计的
Qwen3.8-Flash-Next-NVFP4 混合推理指南。

> [!WARNING]
> 这是社区实验复现，不是 Qwen、SGLang、FlashAttention 或模型发布者的官方支持方案。
> 本指南使用尚未合并的 FlashAttention PR #2751 固定提交；请勿把成功结果表述为
> “SM89 已获上游正式支持”。

## 已验证组合

| 层 | 固定身份 |
| --- | --- |
| 模型 | `RadixArk/Qwen3.8-Flash-Next-NVFP4` |
| 模型 revision | `7b719225242aacd3dbd3f9407468c2ee9a9d2594` |
| SGLang 分支映射 | `lovedheart/sglang@d720c77b8cd3c855e23ed5bc78f6909e3890c411` |
| Lsglang wheel | 1.4.13，SHA256 `2ccc92f9d242bd13636f60a60ec822fb8ede8f255d3d4d51faf27da53de54e52` |
| lk_moe | 2.4.0 |
| FlashAttention | FA4 beta28 + PR #2751 head `acb0dc1372873c8aef1e92dd0a28f3735929c70c` 的最小端口 |
| 容器内 | torch 2.13.0+cu130；CUDA runtime 13.0 |
| 公开三层重建实测 image ID | `sha256:47a22428bdc4ed06b45961a93e4240d5a9be5ce4509f455c5a13ccd40ee51f2f` |
| GPU | 2 × RTX 4090 / compute capability 8.9 |

截至 2026-08-28，PR #2751 仍为 open、未合并。Lsglang 1.4.13 仍是
`lsglang-v1.4.12` tag 下同一 Release 的 wheel，并非独立 tag。

## 为什么需要补丁

原始 FA4 beta28 在 SM89、BF16、`head_dim=256` 路径上选择固定
`128×64` tile，需要的 shared memory 超过 RTX 4090 上限，engine 会在 QSA
forward 阶段失败。固定 PR #2751 的运行时 tile-selection 逻辑后，该路径改为
`128×32`。我们先用 fixed/varlen、2:2/GQA 24:2 的独立 PyTorch reference
gate 验证，再启动完整模型。

“原始 runtime 兼容失败”和“补丁 runtime 成功”是两个不同、都成立的结论。

## 实测摘要

测试主机为双路 64C/128T、1TiB DDR4-2666、双 RTX 4090；模型 experts 与
PLE/embedding 走 CPU/host memory，两个 scheduler 分别偏向两个 NUMA 节点。

| 路线 | TTFT | apparent prefill | decode | 容器 RAM 峰值 | swap |
| --- | ---: | ---: | ---: | ---: | ---: |
| LK32/OMP1，8192，forced | 0.2656s | 267.2801 tok/s | 34.4636 tok/s | 196.7GiB | 0 |
| LK32/OMP1，8192，中文 | 0.5857s | 81.9546 tok/s | 34.8468 tok/s | 196.7GiB | 0 |

`LK_THREADS=44` 会被本机 runtime 钳制到 32，因此推荐显式 LK32。

### 能力边界（Level B）

| context | TTFT | apparent prefill | decode | 容器 RAM 观测值 | swap |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 32768 | 31.5434s | 1030.7063 tok/s | 18.2443 tok/s | 196.8GiB | 0 |
| 200000 | 173.7177s | 1149.8194 tok/s | 12.8484 tok/s | 136.6GiB | 0 |

32768 是 32512 prompt + 163 completion 的一次能力边界；200000 是停机维护窗口内的
199744 prompt + 170 completion 单次验证。两者都不与 8192 主结果混排；262144 与
1M YaRN 未测试。

详见 [实测基线](docs/BASELINE.md) 和 [兼容性说明](docs/TROUBLESHOOTING.md)。

## 推荐工作流

1. 阅读 [完整复现](docs/REPRODUCTION.md)。
2. 固定 revision 下载约 126GiB 模型；不要制造第二份 cache。
3. 运行 [三层 runtime 构建](service/rebuild/README.md)。
4. 复制 `service/service.env.example` 为 `service/.env.runtime`，填写模型目录、
   最终 image tag 和本机实测 image ID。
5. 按 [推荐操作手册](service/OPERATIONS.md) 执行：

```bash
cd service
cp service.env.example .env.runtime
# 必须填写真实模型目录、image tag 和 docker image inspect 得到的完整 image ID。
"${EDITOR:-vi}" .env.runtime
./servicectl.sh verify
./servicectl.sh start
./servicectl.sh status
./servicectl.sh smoke
```

服务只发布 `127.0.0.1:19886`，不使用 `--privileged`，不会自动重启。
`start` 会在端口占用或检测到其他 GPU compute process 时拒绝运行。

仓库另附 `service/service.env.32768.example`，这是本硬件已验证的最大档，使用独立
Compose project、容器名和 host port，便于与默认档分开 stage/回滚；它不是模型原生
262144 上下文已经获验证的声明。两档实例都占用同一对 GPU，不能同时启动。请求的
prompt tokens 与 `max_tokens` 之和必须不超过 32768；要求生成 1000 行时，客户端还须
显式提高 `max_tokens`，仅扩大服务上下文不会自动扩大输出上限。

`service/service.env.200k.experimental.example` 另提供原生上下文范围内的 200k
实验配置：独立 project/container/19888、`max_running_requests=1`。该模板已完成一次
停机窗口验证：engine ready、smoke、32k/64k/128k/200k 阶梯均成功，200k 请求实际为
199744 prompt + 170 completion tokens。它仍是单次 Level B 能力证据，不是默认基线或
容量保证。使用它必须先停止 8192/32768 实例并取得双卡维护窗口。模型声明的原生上限
262144 不等于这套 SM89 混合 runtime 已验证。截图中的长输出被截断时，也应先检查
客户端 `max_tokens`，因为增大服务上下文不会自动扩大
输出上限。

远程客户端请使用 SSH 本地转发：

```bash
ssh -L 19886:127.0.0.1:19886 user@your-server
```

不要直接把服务绑定到 `0.0.0.0` 或暴露到公网。

## 重要限制

- 仓库不分发模型、wheel、Docker image、原始日志或私有环境信息。
- 模型页面当前标注为 `License: other`；使用前请核对源模型及量化模型条款。
- 公开构建会产生新的 image ID；必须填写实际 ID，不能照抄实测主机 ID。
- `apparent prefill tok/s` 是客户端计时口径，不等同于服务内部 profiler。
- 发布者双 5060 Ti 的 35 tok/s 与这里的结果只能作背景参考。
- 最小 vision smoke 通过不代表全面多模态质量。

## 文档

- [完整复现](docs/REPRODUCTION.md)
- [推荐服务操作](service/OPERATIONS.md)
- [实测基线](docs/BASELINE.md)
- [服务包可靠性复测](docs/SERVICE_VALIDATION.md)
- [来源与版本关系](docs/PROVENANCE.md)
- [SM89 排障](docs/TROUBLESHOOTING.md)
- [公开发布检查](docs/PUBLISHING_CHECKLIST.md)
- [安全策略](SECURITY.md)

## License

原创文档和脚本使用 Apache-2.0。FlashAttention 补丁/端口逻辑仍受其上游
许可证约束，见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
