# Changelog

## 0.1.0 - 2026-08-28

- 固化双 RTX 4090 / SM89 的 Qwen3.8-Flash-Next-NVFP4 复现路线。
- 提供固定来源、三层 runtime 构建、PR #2751 最小端口和 kernel gate。
- 提供 loopback-only、非 privileged 的 Compose 服务包与操作手册。
- 将容器 healthcheck 从缺失的 `curl` 改为 Python 标准库探针。
- 完成 image/model/version verify、Docker healthy、三次 HTTP 200 和 smoke 复测。
- 修复 rebuild 命令参数污染，并用 recording Docker stub 验证完整 argv。
- 将 `--dry-run` 限制为测试 stub 专用，真实主机无 stub 时必须拒绝执行。
- 增加单并发 200k 停机切换实验模板；完成一次 smoke、32k、64k、128k、200k 阶梯
  能力验证，保持 Level B/非默认档边界。
- 将 `Q38_PROJECT_NAME` 改为必填并显式传给 Compose；拒绝旧环境缺字段或同名容器
  project 不匹配，防止不同 context 档互相重建。
- 对既有固定最终镜像执行真实 kernel/reference gate，三个 fixed/varlen GQA case
  全部通过。
- 完成公开三层链真实 build，并用新 image ID 再次通过 kernel gate、200k serve、
  health 与 smoke，关闭最后一个发布阻断项。
- 修复三份可被 shell `source` 的 env 示例 CRLF 问题，并增加 CI 原始字节门禁。
