# Security policy

## Scope

This repository is an experimental inference guide, not a hardened inference
gateway. The included service binds to loopback and has no authentication,
authorization, rate limiting, TLS termination, or tenant isolation.

## Safe defaults

- Keep the API on `127.0.0.1`.
- Use SSH local forwarding for remote access.
- Do not run the container with `--privileged`.
- Do not mount Docker socket, credentials, home directories, or unrelated model
  storage.
- Verify image ID and model revision before every deployment.
- Treat model output as untrusted.

## Reporting

Please open a private GitHub security advisory for vulnerabilities. Do not post
credentials, private network data, crash dumps containing paths, or proprietary
model content in a public issue.

Upstream vulnerabilities in Qwen, SGLang, FlashAttention, Docker, NVIDIA drivers
or the model checkpoint should also be reported to the respective upstream.
