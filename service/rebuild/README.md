# Runtime rebuild

本目录从公开、固定来源构建三层镜像：

1. 发布者镜像 digest + Lsglang 1.4.13 / lk_moe 2.4.0；
2. FA4 beta28 wheel；
3. PR #2751 固定 head commit 的 b28 最小端口。

## 成本

- 发布者基础镜像压缩下载约 11.8GiB，展开后更大；
- 三层 image 大量共享 layer，但 Docker 必须预留足够空间；
- wheel 下载较小；
- kernel gate 会短暂使用一张 RTX 4090；
- 完整模型另需约 126GiB。

先执行磁盘和 GPU 门禁，不要为了腾空间删除别的项目资产。

## 构建

```bash
cd service/rebuild
./build_runtime.sh
```

脚本会：

- 固定基础 digest；
- 下载并逐一校验 wheel SHA256；
- 在 build 阶段关闭网络；
- 严格验证 FA4 b28 `interface.py` 输入 SHA；
- 确认 head_dim=256 选择 `128×32`；
- 打印最终 image ID。

将最终 ID 写入 `../.env.runtime` 的 `Q38_IMAGE_ID`。

默认 tags 可通过环境变量覆盖：

```bash
RUNTIME_BASE_TAG=my/qwen38-lsglang:1.4.13 \
FA4_B28_TAG=my/qwen38-lsglang-fa4:4.0.0b28 \
FINAL_IMAGE_TAG=my/qwen38-sm89:pr2751-acb0dc1 \
./build_runtime.sh
```

`--dry-run` 仅供 CI 的 recording stub `docker` 测试使用：测试框架先设置专用环境并
把 stub 放到 PATH，脚本再把完整 Docker argv 交给它。没有匹配的 stub 时两个脚本
都会 exit 78；不要在真实主机手工运行该 flag，也不要把它当作阻止 Docker/GPU 操作
的通用沙箱。这是命令语义测试，不是镜像构建证据。真实构建
结束后，`runtime_meta.py` 通过只读 volume 挂入最终 image 执行，不 COPY 进 image，
用于打印运行时身份和 tile 选择。

`fa4_b28_pr2751_sm89_port.patch` 仅供人工审阅端口语义；支持路径由
`port_fa4_b28_sm89.py` 严格校验源码 SHA 后执行。不要手工 `git apply` 该参考 patch，
也不要把两条路径叠加。

## 独立正确性门禁

确认 GPU 空闲后：

```bash
FINAL_IMAGE_TAG=qwen38-flash-next-sm89:pr2751-acb0dc1 \
./run_kernel_gate.sh
```

门禁覆盖：

- fixed 2:2；
- fixed GQA 24:2；
- varlen GQA 24:2；
- BF16、causal、head_dim=256；
- 与 PyTorch reference 的 cosine/max/mean error。

只有 `passed=true` 才进入完整 engine 测试。

## 严格失败是设计目标

`port_fa4_b28_sm89.py` 只接受 SHA256
`b0af7198dd03d639f549b70ada9e64f2ab7674936c6a508205190b537d8f45f8`
的 b28 interface。上游源码一旦变化，脚本会拒绝 patch；请重新审阅 diff，而不是
放宽 hash 或做模糊替换。
