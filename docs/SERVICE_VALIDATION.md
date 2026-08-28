# 服务包可靠性验证

## 2026-08-28 复测

测试对象：

- 2 × RTX 4090 / SM89；
- `RadixArk/Qwen3.8-Flash-Next-NVFP4` revision
  `7b719225242aacd3dbd3f9407468c2ee9a9d2594`；
- image ID
  `sha256:046401175e161187f8325069d5b6b469eefb17fb25b35b566769e65b511d93e4`；
- lsglang 1.4.13、lk_moe 2.4.0、torch 2.13.0+cu130、CUDA 13.0；
- LK32、OMP1、TP2、8192 context。
- 容器名 `qwen38-flash-next-sm89-public-candidate`。

按 `service/OPERATIONS.md` 的 `verify -> start -> status -> smoke` 顺序复测：

1. image ID、容器版本和 206 个模型 shard 全部通过 verify；
2. 权重加载约 134 秒，完整 scheduler readiness 约 237 秒；
3. Uvicorn 启动后，Triton serving-time compile 期间 `/health` 会短暂返回 503；
4. 编译结束后 Docker 状态转为 `healthy`，连续三次 host probe 均为 HTTP 200；
5. 自动 smoke 返回“服务正常。”，completion 4 tokens，reasoning 0，finish reason
   `stop`；
6. 服务只绑定 host loopback、`privileged=false`、restart policy 为 `no`，模型挂载
   为只读。

## 构建证据边界

上述复测使用的是既有固定 image ID，不是从本公开仓库重新执行三层 Dockerfile 后
得到的新 image ID。公开构建链与既有构建证据的对应关系如下：

- 层 1 `Dockerfile.runtime-base`：既有流程用命令式构建生成 runtime base。基础
  digest、Lsglang wheel SHA256 与 lk_moe wheel SHA256 逐字相同；公开 Dockerfile
  的单层 pip 安装机制尚未做端到端构建验证，这是当前真正未验证的构建面。
- 层 2 `Dockerfile.fa4-b28`：与既有等价构建层使用同一 wheel 和安装命令，公开版
  额外增加 wheel SHA256 前置门禁，证据上等价且更严格。
- 层 3 `Dockerfile.sm89-pr2751`：与产出上述 image ID 的既有最终层仅有 ARG、空格、
  临时文件清理和 label 命名空间差异；三个固定 SHA 完全一致。

上述段落记录第一次服务复测当时的证据边界：那次不能表述为公开三层构建链已经
端到端通过。后续已对公开链另行执行真实 build、gate 和 serve，结果见本文末尾；保留
本段是为了说明两个 image ID 的证据来源，不把既有镜像复测倒写成公开重建。

## 已修复的服务包问题

首版 Compose healthcheck 调用了 `curl`，但被测 runtime image 没有安装该工具，
因此 API 已可用时 Docker 仍会错误显示 `unhealthy`。当前包改用 image 已有的
Python 标准库 `urllib.request`，并保留加载期 `start_period` 和重试窗口。

健康状态只是服务门槛，不等于生成质量。公开前仍建议按操作手册连续运行至少三个
个人 prompt，并检查输出、GPU、RAM、swap 和硬件错误。

## 后续安全门禁复测

重建脚本的 `--dry-run` 已限制为 recording Docker stub 专用：无
`STUB_DOCKER_LOG` 或 PATH 上不是对应 stub 时，`build_runtime.sh` 和
`run_kernel_gate.sh` 都必须以 78 拒绝。kernel gate 的 GPU 占用检查在 dry-run 下
同样无条件执行。可执行测试覆盖完整 Docker argv、无 stub 拒绝、仓库无 `.build`
残留和 `port_fa4_b28_sm89.py` 三处 SHA 一致性。

在准备停止态 200k 候选时还发现了一个 Compose 隔离风险：从旧环境文件派生配置时，
旧文件没有 `Q38_PROJECT_NAME`，而脚本当时允许使用默认 project，导致 `create` 把正在
运行的 8192 service 识别为同一 Compose service 并重建。原 8192 服务随后按相同
image/model/参数恢复到 `healthy`，确定性 smoke 再次返回“服务正常。”、reasoning 0。

该风险现在有三道硬门禁：

1. `Q38_PROJECT_NAME` 必填，缺失时在 Docker 操作前失败；
2. `servicectl.sh` 把该值显式传给 `docker compose --project-name`；
3. 同名容器若存在，其 Compose project label 必须精确匹配，否则 verify 失败。

修复后，200k 候选以独立 project、容器名和 loopback 19888 重新创建，最终状态为
`created/running=false`；8192 服务在创建前后均为 `healthy`。候选的实测展开参数是
context 200000、max-total-tokens 200512、max-running-requests 1、TP2、LK32/OMP1、
`privileged=false`、restart `no`。这只是停止态预部署和身份验证，不是 200k engine
readiness、长请求正确性或性能证据。

## 真实 kernel gate 与 200k 维护窗口

在明确维护窗口内，先停止 8192 服务并确认端口释放、双卡 compute process 为空，再对
上述固定 image ID 执行真实（非 dry-run）kernel/reference gate。三个 case 全部通过：

| case | cosine | max abs | mean abs | kernel time | tile |
| --- | ---: | ---: | ---: | ---: | --- |
| fixed GQA 2:2 | 0.99999821 | 0.00834131 | 0.00027183 | 6.6723s | 128x32 |
| fixed GQA 24:2 | 0.99999815 | 0.00938463 | 0.00027263 | 6.4105s | 128x32 |
| varlen GQA 24:2 | 0.99999827 | 0.00819993 | 0.00027277 | 7.1294s | 128x32 |

随后启动独立 200k 实例。固定身份仍为同一 model revision/image ID，参数为 context
200000、max-total-tokens 200512、max-running-requests 1、TP2、LK32/OMP1。
engine readiness 成功，确定性 smoke 返回“服务正常。”、reasoning 0。长输入阶梯结果：

| 阶梯 | prompt | completion | TTFT | decode | finish |
| --- | ---: | ---: | ---: | ---: | --- |
| 32k | 32512 | 159 | 31.4146s | 18.1486 tok/s | stop |
| 64k | 65280 | 154 | 34.9346s | 18.1389 tok/s | stop |
| 128k | 130816 | 130 | 111.4275s | 14.4536 tok/s | stop |
| 200k | 199744 | 170 | 173.7177s | 12.8484 tok/s | stop |

32k/64k 共享长前缀，64k 的 TTFT/prefill 受 Radix cache 污染；128k/200k 使用独立
前缀。200k 请求阶段双卡显存峰值 22452/21974MiB，容器内存约 136.6GiB，swap 为 0，
未发现新增 Xid/MCE/AER。该结果定级为一次 Level B 能力验证，不进入默认性能基线。

测试完成后停止 200k，确认 GPU idle，再使用窗口前保存的 8192 配置恢复。最终 8192
容器为 `running/healthy`，host health 连续三次 HTTP 200，确定性 smoke 返回
“服务正常。”；200k 容器保持 stopped。全程未执行 Compose `down` 或 Docker prune。

这次维护窗口验证了既有固定最终镜像的真实 gate 和 200k 边界；它仍不等于公开层 1
Dockerfile 已真实构建，也不证明 262144、1M YaRN、多并发或其他主机容量可用。

## 公开三层链端到端验证

2026-08-28 使用仓库原样的 `build_runtime.sh` 和三层 Dockerfile 真实构建。层 1 从固定
base digest 安装固定 SHA 的 lsglang 1.4.13 与 lk_moe 2.4.0；层 2 安装固定 FA4 beta28
wheel；层 3 端口并校验 PR #2751 最小修改。新最终 image：

```text
sha256:47a22428bdc4ed06b45961a93e4240d5a9be5ce4509f455c5a13ccd40ee51f2f
```

镜像实测大小 12779701172 bytes，容器内版本为 lsglang 1.4.13、lk_moe 2.4.0、
torch 2.13.0+cu130、CUDA 13.0、flash-attn 4.0.0b28。真实 RTX 4090 kernel gate
再次 3/3 通过，tile 为 `128x32`；三个 cosine 均约 0.999998。

随后以新 image ID 启动单并发 200k 档：206 shards verify 通过、Docker `healthy`、
host health 连续三次 HTTP 200、两次确定性 smoke 均返回“服务正常。”且 reasoning 0。
服务只绑定 loopback，`privileged=false`、restart `no`、swap 使用 0，启动前后
Xid/MCE/AER/OOM 过滤结果无新增。原 8192 容器只执行 `stop` 并保留为回滚状态。

真实部署还暴露出三份 `service.env*.example` 使用 CRLF 时会被 `source` 解析出字面
`\r` 的问题。三份文件现已统一为 LF，`public_tree_check.py` 对所有 shell 脚本和
这些可 source 的 env 文件增加原始字节 CRLF 门禁，防止回归。
