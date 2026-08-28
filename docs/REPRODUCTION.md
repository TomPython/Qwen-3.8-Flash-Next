# 完整复现

## 1. 建议硬件

已验证主机：

- 2 × RTX 4090 24GiB，SM89；
- 64 个物理 CPU 核；
- 1TiB 双路 NUMA 内存；
- 16 通道 DDR4-2666；
- 模型和容器盘至少预留约 200GiB，另考虑既有资产。

最低 host RAM 未做边界搜索。已测服务容器峰值约 197GiB，因此 256GiB 只能作为
有风险的下限建议，不能视为保证。不要启用 swap 作为容量替代品。

## 2. 软件前提

- Linux；
- NVIDIA driver 可运行 CUDA 13.0 runtime；
- Docker + NVIDIA Container Toolkit；
- Docker Compose v2；
- 服务侧需要 `python3`、`sha256sum`、`nvidia-smi`、`ss`；health/readiness 不依赖
  host `curl`；
- runtime 构建侧另需 `curl` 下载固定 wheel；
- host 不需要安装 SGLang、CUDA toolkit 或 Python package。

先验证：

```bash
docker version
docker compose version
docker run --rm --gpus all nvidia/cuda:13.0.0-base-ubuntu24.04 nvidia-smi
```

不要为了本指南升级 host driver、内核或 Docker；先确认现有环境是否足够。

## 3. 模型

模型约 126GiB。下载前检查磁盘，并使用固定 revision 和最终目录，避免 cache 一份、
local-dir 再复制一份。

```bash
export HF_HOME=/path/to/project-local-hf-cache
hf download RadixArk/Qwen3.8-Flash-Next-NVFP4 \
  --revision 7b719225242aacd3dbd3f9407468c2ee9a9d2594 \
  --local-dir /path/to/RadixArk--Qwen3.8-Flash-Next-NVFP4
```

完成后至少检查：

```bash
find /path/to/RadixArk--Qwen3.8-Flash-Next-NVFP4 \
  -maxdepth 1 -type f -name '*.safetensors' | wc -l
python3 service/verify_model_index.py \
  /path/to/RadixArk--Qwen3.8-Flash-Next-NVFP4 --expected-shards 206
```

预期为 206 shards。下载工具完成性检查优先于再次全量读取 126GiB 做重复 hash。

## 4. Runtime

执行：

```bash
cd service/rebuild
./build_runtime.sh
./run_kernel_gate.sh
```

CI 先把记录 argv 的 stub `docker` 放入 PATH，再执行两个脚本的 `--dry-run`，验证
shell 命令语义。`--dry-run` 只允许在这套 recording stub 环境中运行；没有 stub 时
脚本必须拒绝执行，不能把该 flag 当作真实主机上的安全预览。请勿在部署主机手工运行
`--dry-run`。这套 stub 测试不会下载、build 或使用 GPU，也不能替代真实三层 build
或 kernel/reference gate。

构建步骤、下载成本和严格 SHA 门禁见
[rebuild/README.md](../service/rebuild/README.md)。kernel gate 未通过时不要尝试完整
模型；保存完整输出和最终 image ID。

## 5. 服务配置与启动

```bash
cd ../
cp service.env.example .env.runtime
```

把模型绝对路径、本地 image tag 和 `docker image inspect` 得到的实际 image ID
写入环境文件。然后严格按：

```bash
./servicectl.sh verify
./servicectl.sh start
./servicectl.sh smoke
```

完整步骤见 [OPERATIONS.md](../service/OPERATIONS.md)。

## 6. 成功定义

服务成功不是“容器在运行”或“API 返回 200”，而是同时满足：

- image/model/runtime 身份匹配；
- 独立 SM89 kernel/reference gate 通过；
- engine readiness；
- health HTTP 200；
- 确定性 smoke 内容正确；
- 实际中文 prompt 可读、无乱码；
- RAM/swap/GPU 状态安全；
- 无 Xid/AER/MCE/OOM。

## 7. 不在默认范围

- 单 GPU；
- FP8、BF16、GGUF 或第二量化；
- speculative/MTP；
- 262144 或 1M YaRN；200k 仅完成一次停机切换 Level B 能力验证，不属于已验证默认
  路线或容量保证；
- LAN/公网服务；
- privileged container；
- host 系统软件升级。
