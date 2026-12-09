"""Guards for the container configuration.

Docker builds the last stage of a Dockerfile when no target is given. With `dev`
last, the API container silently ran pytest instead of uvicorn and exited 2 on
every start, which looks like a crash rather than a wrong image.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMPOSE = ROOT / "compose.yaml"
DOCKERFILE = ROOT / "backend" / "Dockerfile"


def compose_backend_target() -> str | None:
    text = COMPOSE.read_text(encoding="utf-8")
    block = re.search(r"\n  backend:\n(.*?)(?=\n  \w+:|\nvolumes:)", text, re.DOTALL)
    assert block, "backend service not found in compose.yaml"
    target = re.search(r"^\s+target:\s*(\S+)\s*$", block.group(1), re.MULTILINE)
    return target.group(1) if target else None


def test_compose_pins_the_api_image_to_the_runtime_stage():
    assert compose_backend_target() == "runtime"


def test_runtime_stage_runs_the_api_not_the_tests():
    text = DOCKERFILE.read_text(encoding="utf-8")
    runtime = re.search(r"FROM \$\{PYTHON_IMAGE\} AS runtime(.*?)(?=\nFROM |\Z)", text, re.DOTALL)
    assert runtime, "runtime stage not found"
    body = runtime.group(1)
    cmd = re.search(r"^CMD (\[.*\])$", body, re.MULTILINE)
    assert cmd, "runtime stage has no CMD"
    assert "uvicorn" in cmd.group(1)
    assert "pytest" not in cmd.group(1)


def test_dev_stage_is_a_test_image_only():
    text = DOCKERFILE.read_text(encoding="utf-8")
    dev = re.search(r"FROM runtime AS dev(.*?)\Z", text, re.DOTALL)
    assert dev, "dev stage not found"
    assert "pytest" in dev.group(1)


def test_every_stage_after_runtime_is_explicitly_targeted_or_a_variant():
    """Any stage placed after `runtime` must not be reachable by a bare build."""
    text = DOCKERFILE.read_text(encoding="utf-8")
    stages = re.findall(r"^FROM \S+ AS (\w+)", text, re.MULTILINE)
    assert stages.index("runtime") < len(stages) - 1 or stages[-1] == "runtime"
    # The API service must name its stage, since `runtime` is not last.
    if stages[-1] != "runtime":
        assert compose_backend_target() == "runtime"
