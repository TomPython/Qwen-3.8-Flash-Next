# 推荐操作手册

## 0. 校验服务包

在 `service/` 目录执行：

```bash
sha256sum -c SHA256SUMS
```

校验清单不包含运行时 `.env.runtime`、日志、模型或 cache。

## 1. 启动前门禁

不要在已有推理、训练、模型下载或未知 GPU 任务时启动。

```bash
date -u +%Y-%m-%dT%H:%M:%SZ
hostname
free -h
swapon --show --bytes
nvidia-smi
docker ps
ss -ltnp
df -hT /path/to/model/storage
```

期望条件：

- 两张 RTX 4090 可见，compute capability 为 8.9；
- GPU compute process 为空；
- host 可用内存建议至少 256GiB，实测峰值约 197GiB；
- 模型盘在服务运行期间保持安全余量；
- 目标端口 19886 空闲；
- swap 没有持续增长；
- 没有近期 Xid、AER、MCE 或 OOM。

本服务不会替你停止冲突任务。

## 2. 准备本地配置

```bash
cd service
cp service.env.example .env.runtime
docker image inspect qwen38-flash-next-sm89:pr2751-acb0dc1 \
  --format '{{.Id}}'
```

编辑 `.env.runtime`：

- `Q38_IMAGE_TAG`：本地最终 image tag；
- `Q38_IMAGE_ID`：上一条命令得到的完整 `sha256:...`；
- `Q38_MODEL_DIR`：固定 revision 模型目录；
- `Q38_PROJECT_NAME`：必填且每个 context 档唯一；不要从不含该字段的旧环境文件直接
  派生新实例；
- 其他默认值先不要改。`servicectl.sh` 会显式使用该 project 名，并拒绝缺失字段或
  同名容器实际 project 不匹配的配置。

严禁把真实环境文件提交到 Git。

## 3. Verify

```bash
./servicectl.sh verify
```

通过标准：

- image tag 解析到填写的精确 ID；
- `config.json` 和 safetensors index 存在；
- index 引用的 206 个 shard 全部存在且非空；
- 容器内打印 lsglang 1.4.13、lk_moe 2.4.0、torch/CUDA；
- Compose 配置可展开；
- 同名容器若存在，必须带本项目 ownership label。
- 同名容器若存在，其 Compose project 必须精确匹配 `Q38_PROJECT_NAME`。

## 4. Start

持续 SSH/本地终端：

```bash
./servicectl.sh start
```

首次启动会读取约 126GiB 模型并捕获 CUDA graph。热 page cache 实测约
4 分钟；冷 cache 可能更久。默认 `Q38_READINESS_SECONDS=1800`。只有 `/health`
返回 200 后才自动运行 smoke；超时会保存最近日志并返回非零，但保留容器运行，供你
继续观察或明确执行 `stop`，不会把一个可能仍在健康加载的服务自动停掉。

如果执行环境会在 60 秒左右中断长命令，使用后台模式：

```bash
nohup ./servicectl.sh start > start.log 2>&1 < /dev/null &
echo $! > start.pid
tail -f start.log
```

不要因为 SSH 前端超时就判定服务失败；以容器状态、完整日志、health 和 smoke
为准。Compose healthcheck 使用容器内 Python 标准库，不假定 image 安装了
`curl`。

## 5. Readiness 与个人测试

```bash
./servicectl.sh status
./servicectl.sh smoke
curl -fsS http://127.0.0.1:19886/health
```

OpenAI-compatible 测试：

```bash
curl -sS http://127.0.0.1:19886/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{
    "model": "Qwen3.8-Flash-Next-NVFP4",
    "messages": [{"role": "user", "content": "请用中文解释 NUMA 为什么会影响混合推理。"}],
    "temperature": 0,
    "max_tokens": 256,
    "stream": false,
    "chat_template_kwargs": {"enable_thinking": false}
  }'
```

从另一台电脑测试时，先建立 SSH local forwarding，再访问本机 19886。不要修改
Compose 的 loopback bind。

## 6. 观测

```bash
set -a
source .env.runtime
set +a
./servicectl.sh logs 200
watch -n 1 nvidia-smi
docker stats "$Q38_CONTAINER_NAME"
free -h
numastat -p "$(docker inspect -f '{{.State.Pid}}' "$Q38_CONTAINER_NAME")"
```

已知的非致命告警包括 custom allreduce fallback、部分无关多模态 import、
mrope key、FA4 aux_data 和 Triton deprecation。只有 API 200 不足以证明正确；
必须检查生成内容。

若出现 swap 快速增长、Xid、AER、MCE、host OOM 或不可恢复 CUDA fault，保存日志
并停止当前路线。

## 7. Stop 与 Down

```bash
./servicectl.sh stop
```

`stop` 正常停止服务并保留退出容器供检查。确认不再需要容器元数据后：

```bash
./servicectl.sh down
```

`down` 只移除本 Compose 项目的容器和网络，不删除模型或 image。不要运行全局
`docker system prune` 作为常规步骤。

## 8. 32768 边界

完成 8192 smoke 后，才可把：

```text
Q38_CONTEXT_LENGTH=32768
Q38_MAX_TOTAL_TOKENS=36000
```

写入 `.env.runtime` 并重启。输入 prompt 与最大输出之和必须不超过 context。
也可从 `service.env.32768.example` 创建单独的 `.env.runtime.32768`，再以
`Q38_ENV_FILE=$PWD/.env.runtime.32768 ./servicectl.sh ...` 操作。该档使用独立 project、
容器名和 19887 端口，但仍独占同一对 GPU；绝不能与 8192 实例并行运行。

32768 是本硬件已验证最大档，不代表模型原生 262144 或 1M YaRN 已获验证。请求的
prompt tokens 与 `max_tokens` 之和必须不超过 32768。若要生成 1000 行，客户端必须
显式给出足够大的 `max_tokens`；上下文增大不会改变客户端默认输出上限。

仓库提供不会自动执行的 `cases/long-output-request.json.example`，显式使用
`max_tokens=16384` 且关闭 thinking。发送前按 `cases/README.md` 核对
`prompt_tokens + max_tokens <= 32768`。

## 9. 200k 实验档

模型配置声明的原生上下文上限为 262144，因此 200000 不需要启用 YaRN。当前 SM89、
NVFP4、FA4 PR #2751 和 CPU-GPU 混合路线已经完成一次 200k 停机窗口边界验证，但这
只是单次 Level B 能力证据，不是默认服务档、性能承诺或容量保证。262144 与 1M YaRN
仍未测试。

从 `service.env.200k.experimental.example` 创建独立环境文件：

```bash
cp service.env.200k.experimental.example .env.runtime.200k
# 填写真实模型目录、image tag 和完整 image ID。
Q38_ENV_FILE=$PWD/.env.runtime.200k ./servicectl.sh verify
```

该档固定：

```text
Q38_CONTEXT_LENGTH=200000
Q38_MAX_TOTAL_TOKENS=200512
Q38_MAX_RUNNING_REQUESTS=1
Q38_HOST_PORT=19888
```

它仍然独占同一对 GPU，绝不能与 8192 或 32768 实例并行启动。先取得维护窗口，停止
现有实例并确认双卡 compute process 为空，再启动 200k。建议按 smoke、32k、64k、
128k、200k 输入阶梯验证；每一级都同时记录 TTFT、输出正确性、GPU 显存、host RAM、
page cache、swap 和硬件错误。一次实测结果如下；32k/64k 共享长前缀，64k 的 TTFT 与
apparent prefill 受到 Radix cache 污染，不应用于冷启动性能比较：

| 阶梯 | prompt | completion | TTFT | apparent prefill | decode | 结果 |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 32k | 32512 | 159 | 31.4146s | 1034.9327 tok/s | 18.1486 tok/s | `stop` |
| 64k | 65280 | 154 | 34.9346s | 1868.6343 tok/s | 18.1389 tok/s | `stop`，cache 污染 |
| 128k | 130816 | 130 | 111.4275s | 1174.0011 tok/s | 14.4536 tok/s | `stop`，独立前缀 |
| 200k | 199744 | 170 | 173.7177s | 1149.8194 tok/s | 12.8484 tok/s | `stop`，独立前缀 |

200k 请求阶段双卡显存峰值为 22452/21974MiB，容器内存约 136.6GiB，swap 为 0；
结果证明该固定组合在这台 1TiB 主机上能完成一次 200k 请求，不证明更小内存主机也
安全。实际 engine load 或长请求仍可能因主机差异、碎片或并发 OOM。出现 swap 快速
持续增长、
host OOM、CUDA Xid/AER/MCE、不可恢复 kernel fault，或资源无活动且日志不再推进时，
保存证据并停止该路线。

截图中的长回答被 `finish_reason=length` 截断时，应先核对客户端 `max_tokens` 和
`prompt_tokens + max_tokens`；扩大服务上下文不会自动提高客户端输出上限。短 prompt
生成 1000 行通常不需要 200k，仓库现有 32768/16384-token 样例应先作为诊断基线。

## 10. 可靠性验收清单

Compose healthcheck 的 `start_period` 为 900 秒。冷加载期间 Docker health 尚为
`starting`，或窗口边界附近短暂出现 `unhealthy`，属于预期过渡状态，不能单独作为
失败结论；应结合加载日志和资源活动，最终仍须达到下列全部条件：

- [ ] verify 全部通过；
- [ ] health 为 HTTP 200；
- [ ] Docker health 为 `healthy`；
- [ ] smoke 返回“服务正常。”且 reasoning tokens 为 0；
- [ ] 连续三次个人 prompt 输出可读、无乱码；
- [ ] 双卡显存和负载合理；
- [ ] host RAM 仍有余量、swap 为 0；
- [ ] 没有 Xid/AER/MCE/OOM；
- [ ] stop 后端口释放、GPU 回到 idle。
