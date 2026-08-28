# SM89 排障

## 原始失败

症状：

- import、GPU 枚举和模型 loading 能完成；
- engine 在 QSA forward/CUDA graph 路径失败；
- 异常表现为 CUDA invalid value / shared-memory 相关 fault；
- 加 RAM、减 KV 或重复启动不能解决。

根因：

- 模型 QSA `head_dim=256`；
- FA4 beta28 在 `arch // 10 == 8` 固定选择 `128×64`；
- 该配置需要 131072B shared memory；
- RTX 4090 / SM89 上限为 101376B；
- 与 FlashAttention Issue #2750 匹配。

实测 wheel 的 `torch.cuda.get_arch_list()` 为 `sm_75, sm_80, sm_86, sm_90, sm_100,
sm_120`，没有独立 `sm_89` cubin。RTX 4090 因而走 SM8x 兼容路径，命中
`arch // 10 == 8` 分支；这正是 PR #2751 修改并由真实 kernel gate 验证的代码路径。

这不是 host RAM、swap 或显存容量问题。

## 修复后的成功

PR #2751 对 SM8x 按 head dimension 选择 tile，256 路径变成 `128×32`。仓库
只端口这一段 runtime 逻辑，并固定：

- 输入 interface SHA256：
  `b0af7198dd03d639f549b70ada9e64f2ab7674936c6a508205190b537d8f45f8`；
- 端口脚本 SHA256：
  `1e344aad841b50086e47a08fe1f671628efa00a7261c10d6ab266212ee4053aa`；
- 输出 interface SHA256：
  `5e78458a260727849d4d08ee159461c4c7f697b0d78918705697c1aac05e0c18`。

源码 hash 不符时必须停止并重新审阅，不能删除门禁。

## 先做 kernel gate

不要直接拿 126GiB 模型碰运气。先运行：

```bash
cd service/rebuild
./run_kernel_gate.sh
```

三个 case 都应 `passed=true`。实测 cosine 约 0.999998。

## Readiness 很慢

首次加载约四分钟是正常量级。判断依据：

- 容器仍在运行；
- 日志在 shard load、KV/Mamba cache、CUDA graph 或 warmup 前进；
- RAM/GPU 仍有活动；
- 没有 traceback。

内部 warmup 时 `/health` 可能短暂返回 503。容器 image 不保证安装 `curl`，
因此 Compose healthcheck 使用容器内 Python 标准库。只有稳定 HTTP 200、Docker
`healthy` 和内容正确的 smoke 才算 ready。

## Health 200 但输出乱码

不要只看 HTTP 状态。核对：

- 模型 revision；
- runtime 版本；
- quantization config；
- 是否出现 missing key / scale warning；
- smoke 的实际文本和 reasoning；
- image ID 是否是预期构建。

如果 image tag 指向另一 ID，`servicectl.sh verify` 应拒绝启动。

## OOM

engine load OOM 时，第一顺位只改 `mem_fraction_static`，一次一个变量。不要同时
修改 context、batch、chunk、backend 和线程数。保存完整日志与 GPU/RAM 快照。

## LK44 不生效

在 64 个物理核/2 GPU 的测试机上，每 GPU 只有 32 个物理核，LK44 会被 runtime
钳制为 32。必须从日志读取 effective threads，不要只信环境变量。

## 非致命告警

以下告警在成功组合出现过，但不能一概忽略：

- custom allreduce fallback；
- 无关模型的 multimodal import；
- mrope key；
- FA4 aux_data / CUTLASS DSL；
- Triton deprecation。

如果它们伴随请求错误、乱码或硬件错误，就不再是“非致命”。

## 立即停止条件

- host OOM；
- swap 快速持续增长；
- NVIDIA Xid；
- AER/MCE；
- 不可恢复 kernel fault；
- 同一失败连续两次且没有新证据。
