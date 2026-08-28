#!/usr/bin/env python3
"""Deterministic OpenAI-compatible smoke test."""

from __future__ import annotations

import argparse
import json
import urllib.request


def main() -> int:
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=19886)
    parser.add_argument("--model", default="Qwen3.8-Flash-Next-NVFP4")
    args = parser.parse_args()
    payload = {
        "model": args.model,
        "messages": [{"role": "user", "content": "请只回复：服务正常。"}],
        "max_tokens": 32,
        "temperature": 0.0,
        "stream": False,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    request = urllib.request.Request(
        f"http://{args.host}:{args.port}/v1/chat/completions",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8"},
    )
    with urllib.request.urlopen(request, timeout=900) as response:
        result = json.load(response)
    message = result["choices"][0]["message"]
    text = message.get("content") or ""
    usage = result.get("usage") or {}
    report = {
        "text": text,
        "prompt_tokens": usage.get("prompt_tokens"),
        "completion_tokens": usage.get("completion_tokens"),
        "reasoning_tokens": usage.get("reasoning_tokens"),
        "finish_reason": result["choices"][0].get("finish_reason"),
    }
    print(json.dumps(report, ensure_ascii=False))
    no_reasoning = not message.get("reasoning_content") and not usage.get("reasoning_tokens")
    return 0 if "服务正常" in text and no_reasoning else 2


if __name__ == "__main__":
    raise SystemExit(main())
