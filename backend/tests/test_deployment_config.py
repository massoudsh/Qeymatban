"""Guards for the container configuration.

Docker builds the LAST stage of a Dockerfile when no target is given. With `dev`
last, the API container silently ran pytest instead of uvicorn and exited 2 on
every start, which looks like a crash rather than a wrong image.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMPOSE = ROOT / "compose.yaml"
DOCKERFILE = ROOT / "backend" / "Dockerfile"


def dockerfile_text() -> str:
    return DOCKERFILE.read_text(encoding="utf-8")


def stages() -> list[str]:
    return re.findall(r"^FROM \S+ AS (\w+)", dockerfile_text(), re.MULTILINE)


def stage_body(name: str) -> str:
    match = re.search(rf"^FROM \S+ AS {name}\n(.*?)(?=^FROM |\Z)", dockerfile_text(), re.DOTALL | re.MULTILINE)
    assert match, f"stage {name} not found"
    return match.group(1)


def compose_backend_target() -> str | None:
    text = COMPOSE.read_text(encoding="utf-8")
    block = re.search(r"\n  backend:\n(.*?)(?=\n  \w+:|\nvolumes:)", text, re.DOTALL)
    assert block, "backend service not found in compose.yaml"
    target = re.search(r"^\s+target:\s*(\S+)\s*$", block.group(1), re.MULTILINE)
    return target.group(1) if target else None


def test_runtime_is_the_last_stage_so_a_bare_build_produces_the_api():
    """The core guarantee: an untargeted `docker build` must yield the API image."""
    assert stages()[-1] == "runtime"


def test_compose_pins_the_api_image_to_the_runtime_stage():
    assert compose_backend_target() == "runtime"


def test_runtime_stage_runs_the_api_not_the_tests():
    body = stage_body("runtime")
    cmd = re.search(r"^CMD (\[.*\])$", body, re.MULTILINE)
    assert cmd, "runtime stage has no CMD"
    assert "uvicorn" in cmd.group(1)
    assert "pytest" not in cmd.group(1)


def test_runtime_stage_has_a_healthcheck():
    assert "HEALTHCHECK" in stage_body("runtime")


def test_dev_stage_is_a_test_image_only():
    body = stage_body("dev")
    assert "pytest" in body
    assert "uvicorn" not in body.split("CMD")[-1]


def test_benchmark_stage_installs_libgomp_for_lightgbm():
    """LightGBM does not vendor libgomp, unlike the XGBoost wheel."""
    assert "libgomp1" in stage_body("benchmark")


def test_variants_do_not_leak_into_the_api_image():
    runtime = stage_body("runtime")
    for leaked in ("pytest", "requirements-dev.txt", "libgomp1", "benchmark_models"):
        assert leaked not in runtime
