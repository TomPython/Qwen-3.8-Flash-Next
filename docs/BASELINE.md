# 实测基线

## 测试身份

- 模型：`RadixArk/Qwen3.8-Flash-Next-NVFP4`；
- revision：`7b719225242aacd3dbd3f9407468c2ee9a9d2594`；
- image：本地固定实验构建；
- 容器内：lsglang 1.4.13、lk_moe 2.4.0、torch 2.13.0+cu130；
- GPU：2 × RTX 4090 / SM89；
- host：双路 64C/128T、1TiB、双 NUMA；
- TP2、OMP1、temperature 0、thinking 关闭；
- 每个主 prompt：1 warmup + 3 formal。

## 主结果

| 配置 | prompt | TTFT s | apparent prefill tok/s | decode tok/s | E2E tok/s |
| --- | --- | ---: | ---: | ---: | ---: |
| LK32/8192 | forced | 0.2656 | 267.2801 | 34.4636 | 33.2170 |
| LK32/8192 | 中文 | 0.5857 | 81.9546 | 34.8468 | 32.2738 |
| 请求 LK44/实效32 | forced | 0.2627 | 270.3004 | 34.0358 | 32.8873 |
| 请求 LK44/实效32 | 中文 | 0.5849 | 82.0683 | 34.3243 | 31.8144 |

LK44 两个 rank 都报告超过每 GPU 32 个物理核并钳制为 32，因此这不是有效的
LK32/44 A/B。推荐显式 LK32。

## 输出质量

- forced 请求 256 行，实际达到 256 completion tokens，但只生成 29 行；吞吐有效，
  格式遵从失败。
- 中文 256-token 三次都有中文和三点结构，但 finish reason 为 length。
- 中文 512-token 补充仍为 length。
- 不要用吞吐成功替代质量结论。

## 并发 2

| prompt | 聚合 tok/s | 单请求 decode tok/s | TTFT |
| --- | ---: | ---: | ---: |
| forced | 37.5253 | 约 21.289 | 约 1.618s |
| 中文 | 37.2639 | 约 19.879 | 约 0.861s |

并发 2 提高聚合吞吐，但单请求 latency 变差，不替代单并发主结果。

## 32768 总边界

- prompt：32512 tokens；
- completion：163 tokens；
- total：32675；
- TTFT：31.5434s；
- decode：18.2443 tok/s；
- finish reason：stop；
- 未修改 `max_total_tokens=36000`。

apparent prefill 1030.7063 tok/s 受 chunking/cache/客户端计时影响，不能与 8192
主结果直接混排。

## 200k 实验边界

该档使用 context 200000、`max_total_tokens=200512`、单并发、LK32/OMP1。engine
成功 ready，确定性 smoke 正确；随后按阶梯完成：

| 阶梯 | prompt | completion | TTFT s | apparent prefill tok/s | decode tok/s | E2E tok/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 32k | 32512 | 159 | 31.4146 | 1034.9327 | 18.1486 | 3.9576 |
| 64k | 65280 | 154 | 34.9346 | 1868.6343 | 18.1389 | 3.5464 |
| 128k | 130816 | 130 | 111.4275 | 1174.0011 | 14.4536 | 1.0795 |
| 200k | 199744 | 170 | 173.7177 | 1149.8194 | 12.8484 | 0.9093 |

四级均 `finish_reason=stop`、reasoning tokens 为 0，中文三点回答完整。32k 与 64k
共享长前缀，因此 64k 受 Radix cache 污染；128k 和 200k 使用独立前缀，才是冷长输入
证据。该组只有一次运行，属于 Level B 能力验证，不是 8192 Level A 性能基线。

200k engine 的权重加载约 127.68 秒，scheduler readiness 约 216.29 秒；请求阶段
双卡显存峰值 22452/21974MiB，容器内存约 136.6GiB，host swap 为 0。运行完成后
200k 实例停止，8192 实例恢复到 Docker `healthy`、HTTP 200 和确定性 smoke 通过。

readiness 日志显示每卡 KV cache 为 K 1.15GiB + V 1.15GiB，共 2.30GiB；Mamba cache
则为 conv state 0.12GiB + SSM state 6.33GiB，共 6.45GiB。memory pool 结束时每卡
可用 5.97GiB，CUDA graph 捕获后只剩 4.72GiB。200k 的固定缓存主导项是 Mamba/SSM
state，而不是 KV；因此不能按 KV 大小线性外推 262144，4.72GiB 余量还要覆盖长
prefill 临时工作区、QSA/indexer、碎片和运行波动。

该结果不证明 262144、1M YaRN、多并发或更小 host RAM 可用。

## 资源

8192：

- GPU0 18116MiB、64%、131.34W；
- GPU1 17638MiB、54%、124.69W；
- container RAM 196.7GiB；
- container CPU 峰值约 6754%；
- swap 0。

32768：

- GPU0/GPU1 20372/19894MiB；
- 两卡利用率峰值 100%；
- container RAM 196.8GiB；
- swap 0。

## NUMA

两个主 scheduler 各约 69GiB：

- TP0：node0 51154MiB / node1 17895MiB；
- TP1：node0 18551MiB / node1 50501MiB；
- 全进程页汇总约 50.23% / 49.77%。

两张 GPU 的硬件 affinity 都是 node0，但实际工作集跨双 NUMA。48 层、每层
512 experts 明确 CPU resident；PLE/LKEmbedding 已启用。PLE 的精确字节拆分仍
不确定。

## 对比等级

- 本仓库同配置三次 formal：Level A。
- concurrency=2 与 32768：Level B。
- 200k 单次阶梯能力验证：Level B。
- 发布者双 5060 Ti 35 tok/s：Level C，硬件/prompt/算法未对齐。
- 其他模型或 Ollama 结果：Level C。

禁止把 Level C 差异写成升级或退化百分比。
