#!/usr/bin/env python3
"""Execute shell dry-runs with a recording docker stub and check pinned identities."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
REBUILD = ROOT / "service" / "rebuild"


def check_isolated_plus() -> None:
    findings: list[str] = []
    pattern = re.compile(r"(?<=\s)\+(?=[ \t]{2,})")
    for path in ROOT.rglob("*"):
        if not path.is_file() or ".git" in path.parts or "__pycache__" in path.parts:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for line_number, line in enumerate(text.splitlines(), 1):
            if pattern.search(line):
                findings.append(f"{path.relative_to(ROOT)}:{line_number}:{line}")
    if findings:
        raise AssertionError("suspicious isolated '+' token:\n" + "\n".join(findings))


def check_port_sha() -> None:
    port = REBUILD / "port_fa4_b28_sm89.py"
    actual = hashlib.sha256(port.read_bytes()).hexdigest()
    dockerfile = (REBUILD / "Dockerfile.sm89-pr2751").read_text(encoding="utf-8")
    run_match = re.search(
        r"'([0-9a-f]{64})'\s*\\\s*\n\s*'/tmp/port_fa4_b28_sm89\.py'",
        dockerfile,
    )
    label_match = re.search(r'fa4\.port-sha256="([0-9a-f]{64})"', dockerfile)
    if run_match is None or label_match is None:
        raise AssertionError("port SHA constants are missing from Dockerfile.sm89-pr2751")
    constants = (run_match.group(1), label_match.group(1))
    if constants != (actual, actual):
        raise AssertionError(f"port SHA mismatch: actual={actual} dockerfile={constants}")

    checksum_lines = (ROOT / "service" / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    checksum = next(
        (line.split()[0] for line in checksum_lines if line.endswith("rebuild/port_fa4_b28_sm89.py")),
        None,
    )
    if checksum != actual:
        raise AssertionError(f"port SHA mismatch in SHA256SUMS: actual={actual} listed={checksum}")


def add_wsl_path_exports(env: dict[str, str]) -> None:
    # Legacy Windows bash.exe needs WSLENV for ordinary variables. The build
    # script also falls back to a self-cleaning Linux temp directory so this
    # test cannot pollute service/rebuild/.build if BUILD_ROOT is dropped.
    if os.name != "nt":
        return
    required = ["STUB_DOCKER_LOG/p", "BUILD_ROOT/p", "GATE_OUTPUT_DIR/p", "Q38_ENV_FILE/p"]
    existing = [item for item in env.get("WSLENV", "").split(":") if item]
    for item in required:
        if item not in existing:
            existing.append(item)
    env["WSLENV"] = ":".join(existing)


def run_stub_workflows() -> None:
    repo_build_root = REBUILD / ".build"
    if repo_build_root.exists():
        raise AssertionError(f"dry-run residue exists before test: {repo_build_root}")
    with tempfile.TemporaryDirectory(prefix="q38-shell-test-") as temp_name:
        temp = Path(temp_name)
        bin_dir = temp / "bin"
        bin_dir.mkdir()
        log_path = temp / "docker.jsonl"
        stub = bin_dir / "docker"
        stub.write_text(
            "#!/usr/bin/env python3\n"
            "import json, os, sys\n"
            "with open(os.environ['STUB_DOCKER_LOG'], 'a', encoding='utf-8', newline='') as f:\n"
            "    f.write(json.dumps(sys.argv[1:]) + '\\n')\n"
            "if sys.argv[1:3] == ['image', 'inspect']:\n"
            "    print('tag=stub id=sha256:stub size=0 labels={}')\n",
            encoding="utf-8",
            newline="",
        )
        stub.chmod(0o755)
        env = os.environ.copy()
        env.update(
            {
                "PATH": str(bin_dir) + os.pathsep + env.get("PATH", ""),
                "STUB_DOCKER_LOG": str(log_path),
                "BUILD_ROOT": str(temp / "build"),
                "GATE_OUTPUT_DIR": str(temp / "gate"),
            }
        )
        add_wsl_path_exports(env)
        bash = env.get("Q38_TEST_BASH", "bash")
        subprocess.run(
            [bash, "service/rebuild/build_runtime.sh", "--dry-run"],
            cwd=ROOT,
            env=env,
            check=True,
        )
        subprocess.run(
            [bash, "service/rebuild/run_kernel_gate.sh", "--dry-run"],
            cwd=ROOT,
            env=env,
            check=True,
        )
        calls = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]

    if repo_build_root.exists():
        raise AssertionError(f"dry-run polluted repository: {repo_build_root}")
    if any(token == "+" for call in calls for token in call):
        raise AssertionError(f"docker argv contains isolated '+': {calls}")
    builds = [call for call in calls if call and call[0] == "build"]
    if len(builds) != 3:
        raise AssertionError(f"expected three docker builds, got {builds}")
    runs = [call for call in calls if call and call[0] == "run"]
    if len(runs) != 2:
        raise AssertionError(f"expected metadata and kernel-gate runs, got {runs}")
    if not any(
        "/tmp/runtime_meta.py" in call
        and any(token.endswith("runtime_meta.py:/tmp/runtime_meta.py:ro") for token in call)
        for call in runs
    ):
        raise AssertionError(f"runtime_meta.py was not mounted read-only: {runs}")
    if not any(
        "/tmp/kernel_gate.py" in call
        and any(token.endswith("fa4_pr2751_kernel_gate.py:/tmp/kernel_gate.py:ro") for token in call)
        for call in runs
    ):
        raise AssertionError(f"kernel gate was not mounted read-only: {runs}")


def check_dry_run_rejects_without_stub() -> None:
    with tempfile.TemporaryDirectory(prefix="q38-no-stub-test-") as temp_name:
        temp = Path(temp_name)
        bin_dir = temp / "bin"
        bin_dir.mkdir()
        docker = bin_dir / "docker"
        docker.write_text("#!/bin/sh\nexit 99\n", encoding="utf-8", newline="")
        docker.chmod(0o755)
        nvidia_smi = bin_dir / "nvidia-smi"
        nvidia_smi.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8", newline="")
        nvidia_smi.chmod(0o755)

        env = os.environ.copy()
        env.pop("STUB_DOCKER_LOG", None)
        env.update(
            {
                "PATH": str(bin_dir) + os.pathsep + env.get("PATH", ""),
                "BUILD_ROOT": str(temp / "build"),
                "GATE_OUTPUT_DIR": str(temp / "gate"),
            }
        )
        add_wsl_path_exports(env)
        bash = env.get("Q38_TEST_BASH", "bash")
        for script in (
            "service/rebuild/build_runtime.sh",
            "service/rebuild/run_kernel_gate.sh",
        ):
            result = subprocess.run(
                [bash, script, "--dry-run"],
                cwd=ROOT,
                env=env,
                text=True,
                capture_output=True,
                check=False,
            )
            if result.returncode != 78:
                raise AssertionError(
                    f"dry-run without stub must exit 78: script={script} "
                    f"returncode={result.returncode} stderr={result.stderr!r}"
                )


def check_service_requires_project_name() -> None:
    service = ROOT / "service" / "servicectl.sh"
    text = service.read_text(encoding="utf-8")
    expected = 'docker compose --project-name "$Q38_PROJECT_NAME" --env-file "$env_file"'
    if expected not in text:
        raise AssertionError("servicectl does not bind Compose to the explicit project name")

    with tempfile.TemporaryDirectory(prefix="q38-project-gate-") as temp_name:
        env_file = Path(temp_name) / "missing-project.env"
        env_file.write_text(
            "Q38_IMAGE_TAG=stub:image\n"
            "Q38_IMAGE_ID=sha256:stub\n"
            "Q38_MODEL_DIR=/tmp/stub-model\n"
            "Q38_MODEL_REVISION=stub-revision\n"
            "Q38_EXPECTED_SHARDS=206\n"
            "Q38_CONTAINER_NAME=stub-container\n"
            "Q38_HOST_PORT=19886\n",
            encoding="utf-8",
            newline="",
        )
        env = os.environ.copy()
        env["Q38_ENV_FILE"] = str(env_file)
        add_wsl_path_exports(env)
        bash = env.get("Q38_TEST_BASH", "bash")
        result = subprocess.run(
            [bash, "service/servicectl.sh", "status"],
            cwd=ROOT,
            env=env,
            text=True,
            capture_output=True,
            check=False,
        )
        if result.returncode == 0 or "Q38_PROJECT_NAME" not in result.stderr:
            raise AssertionError(
                "servicectl must reject an env without Q38_PROJECT_NAME before Docker: "
                f"returncode={result.returncode} stderr={result.stderr!r}"
            )


def main() -> None:
    check_isolated_plus()
    check_port_sha()
    run_stub_workflows()
    check_dry_run_rejects_without_stub()
    check_service_requires_project_name()
    print("shell-workflow-check=PASS")


if __name__ == "__main__":
    main()
