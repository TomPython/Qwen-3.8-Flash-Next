# 32768 长输出请求样例

`long-output-request.json.example` 只是一份不会自动执行的客户端请求。它显式设置
`max_tokens=16384`，用于避免客户端默认输出上限导致 `finish_reason=length`；服务端
必须使用 `service.env.32768.example` 对应的 32768 档并已达到 readiness。

发送前先用 tokenizer 或服务 usage 确认：

```text
prompt_tokens + max_tokens <= 32768
```

样例 prompt 很短，因此为输出预留了 16384 tokens；“1000 行”是内容要求，不等于
token 数。若 prompt 已很长，必须下调 `max_tokens`。不要把它提高到超过剩余上下文，
也不要把一次成功外推成模型原生 262144 上下文已验证。该样例也不是 200k 测试：
200k 实验档必须使用可审计的长输入生成方法和阶梯验证，不能通过单纯增大
`max_tokens` 构造。

在 32768 服务绑定的回环端口上手工发送：

```bash
curl -sS http://127.0.0.1:19887/v1/chat/completions \
  -H 'Content-Type: application/json' \
  --data-binary @cases/long-output-request.json.example
```
