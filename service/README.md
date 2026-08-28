# Service package

这是推荐的最小权限服务包。它固定双 GPU、LK32/OMP1、TP2、8192 context，
只读挂载模型，只把 API 发布到 host 的 `127.0.0.1`。

## 文件

- `compose.yaml`：服务定义。
- `service.env.example`：需要人工确认的 8192 档本地身份配置。
- `service.env.32768.example`：独立 project/container/port 的已验证最大档模板。
- `service.env.200k.experimental.example`：完成过一次边界验证的单并发 200k 停机
  切换实验模板；不是默认档，不能与其他档并行启动。
- `cases/`：不会自动执行的 32768 长输出客户端请求样例。
- `servicectl.sh`：运行前门禁、启动、readiness、smoke、停止。
- `verify_model_index.py`：206-shard 完整性检查。
- `smoke.py`：确定性中文 smoke。
- `rebuild/`：固定 runtime 构建链与独立 kernel gate。
- [OPERATIONS.md](OPERATIONS.md)：推荐操作手册。

## 不做的事

- 不下载模型；
- 不拉取 mutable `latest`；
- 不自动构建大镜像；
- 不停止其他 GPU 任务；
- 不使用 `--privileged`；
- 不向 LAN 或公网开放端口；
- 不随主机重启自动启动。

`Q38_PROJECT_NAME` 是必填隔离身份，`servicectl.sh` 还会把它显式传给 Compose；
旧环境文件缺少该字段时会在任何 Docker 操作前拒绝执行，避免不同 context 档互相重建。

首次使用前必须阅读 [OPERATIONS.md](OPERATIONS.md)，并把
`service.env.example` 复制为不会提交的 `.env.runtime`。
