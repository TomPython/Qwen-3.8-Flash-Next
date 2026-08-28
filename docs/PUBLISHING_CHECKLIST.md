# GitHub 发布检查

## 内容

- [ ] README 明确这是社区实验，不冒充官方支持。
- [ ] PR #2751 状态、commit 和核验日期准确。
- [ ] 模型、wheel、image/source hashes 完整。
- [ ] Level A/B/C 没有混算。
- [ ] 未把 image load 写成推理成功。
- [ ] 未把最小 vision smoke 写成全面多模态质量。
- [ ] 未把 32768 外推到 262144/1M。
- [ ] 200k 只标为一次 Level B 实验边界，没有把单次成功写成默认档、容量保证、
  262144/1M 证明或 Level A 性能基线。

## 隐私

- [ ] 没有内网 IP、主机名、MAC、用户名或私有绝对路径。
- [ ] 没有密码、token、私钥、cookie、凭据文件名或完整认证命令。
- [ ] 没有 homelab inventory、其他 Activity 名称或远端 evidence 路径。
- [ ] `.env.runtime`、日志、模型和 cache 均被忽略。
- [ ] 三份 `service.env*.example` 与 shell 脚本均为 LF，可安全被 `source`。

## 许可证

- [ ] LICENSE、NOTICE、THIRD_PARTY_NOTICES 存在。
- [ ] 没有重新分发模型权重或未授权 image。
- [ ] FlashAttention 派生内容标明上游 PR 与许可证边界。
- [ ] 模型条款由使用者自行确认。

## 技术校验

```bash
python3 scripts/public_tree_check.py
python3 -m compileall -q service scripts
bash -n service/servicectl.sh
bash -n service/rebuild/build_runtime.sh
bash -n service/rebuild/run_kernel_gate.sh
python3 scripts/test_shell_workflows.py
(cd service && sha256sum -c SHA256SUMS)
if command -v shellcheck >/dev/null 2>&1; then
  shellcheck service/servicectl.sh service/rebuild/*.sh
fi
docker compose --env-file service/service.env.example \
  -f service/compose.yaml config --quiet
docker compose --env-file service/service.env.32768.example \
  -f service/compose.yaml config --quiet
docker compose --env-file service/service.env.200k.experimental.example \
  -f service/compose.yaml config --quiet
```

Compose 使用 example env 时，image ID/path 是占位符；这里只验证结构，不会启动。
`test_shell_workflows.py` 会用 stub `docker` 真正走到两个脚本的 Docker 调用，扫描全库
文本中的可疑孤立 `+` token，并核对 `port_fa4_b28_sm89.py` 实算 SHA 与 Dockerfile
两处常量；它还会在没有 recording stub 的环境调用 `--dry-run`，确认两个脚本以 78
拒绝且不会落到真实 Docker。发布前应在所有代码和文档修改完成后最后重算
`service/SHA256SUMS`，再执行
上述校验；`service.env.example`、`service.env.32768.example`、
`service.env.200k.experimental.example` 与长输出请求样例都必须在清单中。
