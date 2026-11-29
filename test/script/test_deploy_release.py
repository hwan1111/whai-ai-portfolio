"""Execute the release controller with fake commands; never deploy containers."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
SHA = "a" * 40


@pytest.fixture
def release(tmp_path):
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    (checkout / ".env").write_text("# synthetic config\n")
    for name in ("backend", "frontend", "airflow"):
        (checkout / name).mkdir()
    binaries = tmp_path / "bin"
    binaries.mkdir()
    stub = """import json, os, sys
from pathlib import Path
name = Path(sys.argv[0]).name
args = sys.argv[1:]
with open(os.environ["CALL_LOG"], "a") as file:
    file.write(json.dumps({"name": name, "args": args, "cwd": os.getcwd(),
        "images": [os.getenv(k) for k in ("BACKEND_IMAGE", "FRONTEND_IMAGE", "AIRFLOW_IMAGE")]}) + "\\n")
if name == "git":
    if args[:2] == ["remote", "get-url"]:
        print(os.getenv("TEST_REMOTE", "https://github.com/hwan1111/whai-ai-portfolio.git"))
    elif args[0] == "status":
        print(os.getenv("TEST_DIRTY", ""), end="")
    elif args[0] == "rev-parse":
        print(os.environ["RELEASE_SHA"])
if os.getenv("TEST_FAIL") == name or os.getenv("TEST_FAIL") in [name + ":" + a for a in args]:
    sys.exit(9)
"""
    for name in ("git", "docker", "curl"):
        path = binaries / name
        path.write_text(f"#!{sys.executable}\n" + stub)
        path.chmod(0o755)
    env = {**os.environ, "PATH": str(binaries) + os.pathsep + os.environ["PATH"],
           "CALL_LOG": str(tmp_path / "calls"), "DEPLOY_ROOT": str(checkout),
           "RELEASE_SHA": SHA, "EXPECTED_REPOSITORY": "hwan1111/whai-ai-portfolio",
           "REGISTRY": "registry.example", "COMPONENTS": "app"}

    def run(**overrides):
        result = subprocess.run(["bash", str(ROOT / "script/deploy_release.sh")],
                                env={**env, **overrides}, capture_output=True, text=True)
        log = Path(env["CALL_LOG"])
        calls = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
        return result, calls
    return run


@pytest.mark.parametrize("components,targets", [
    ("app", ["backend", "frontend"]), ("all", ["backend", "frontend", "airflow"]),
    ("backend", ["backend"]), ("frontend", ["frontend"]), ("airflow", ["airflow"]),
])
def test_selected_release_is_pulled_before_start_and_health_checked(release, components, targets):
    result, calls = release(COMPONENTS=components)
    assert result.returncode == 0, result.stderr
    git_calls = [c["args"] for c in calls if c["name"] == "git"]
    assert ["checkout", "--detach", SHA] in git_calls
    docker = [c for c in calls if c["name"] == "docker"]
    assert [Path(c["cwd"]).name for c in docker if "up" in c["args"]] == targets
    pulls = [i for i, c in enumerate(docker) if "pull" in c["args"]]
    starts = [i for i, c in enumerate(docker) if "up" in c["args"]]
    assert max(pulls) < min(starts)
    for c in docker:
        assert c["images"] == [f"registry.example/whai-{name}:{SHA}" for name in ("backend", "frontend", "airflow")]
        if "up" in c["args"]:
            assert "--wait" in c["args"] and "--no-build" in c["args"]
    assert len([c for c in calls if c["name"] == "curl"]) == len(targets)


@pytest.mark.parametrize("failure", ["git:fetch", "git:checkout", "docker:config", "docker:pull", "docker:up", "curl"])
def test_failures_propagate(release, failure):
    result, calls = release(TEST_FAIL=failure)
    assert result.returncode != 0
    assert "Verified selected" not in result.stdout
    if failure in {"git:fetch", "git:checkout", "docker:config", "docker:pull"}:
        assert not any(c["name"] == "docker" and "up" in c["args"] for c in calls)


@pytest.mark.parametrize("overrides", [
    {"TEST_REMOTE": "https://github.com/hwan1111/whai.git"},
    {"TEST_DIRTY": " M local.py"}, {"RELEASE_SHA": "latest"}, {"COMPONENTS": "unknown"},
    {"DEPLOY_ROOT": ""},
])
def test_invalid_target_never_reaches_docker(release, overrides):
    result, calls = release(**overrides)
    assert result.returncode != 0
    assert not any(c["name"] == "docker" for c in calls)


def test_workflow_target_selection_matches_dispatch_choices(tmp_path):
    workflow = yaml.safe_load((ROOT / ".github/workflows/deploy.yml").read_text())
    select = workflow["jobs"]["targets"]["steps"][0]["run"]
    for component, expected in [("app", ["backend", "frontend"]), ("all", ["backend", "frontend", "airflow"]), ("airflow", ["airflow"])]:
        output = tmp_path / component
        subprocess.run(["bash", "-e", "-c", select], check=True,
                       env={**os.environ, "COMPONENTS": component, "GITHUB_OUTPUT": str(output)})
        assert json.loads(output.read_text().split("=", 1)[1])["component"] == expected


def test_actual_compose_resolves_release_images(tmp_path):
    if shutil.which("docker") is None:
        pytest.skip("Docker Compose CLI unavailable")
    (tmp_path / ".env").write_text("AIRFLOW_DB_USER=test\nAIRFLOW_DB_PASSWORD=synthetic\nAIRFLOW_UID=50000\n")
    env = {**os.environ, "AIRFLOW__API_AUTH__JWT_SECRET": "synthetic-test-key",
           **{f"{name.upper()}_IMAGE": f"registry.example/whai-{name}:{SHA}" for name in ("backend", "frontend", "airflow")}}
    for name in ("backend", "frontend", "airflow"):
        directory = tmp_path / name
        directory.mkdir()
        shutil.copy(ROOT / name / "docker-compose.yaml", directory)
        result = subprocess.run(["docker", "compose", "--env-file", "../.env", "config", "--format", "json"],
                                cwd=directory, env=env, capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
        services = json.loads(result.stdout)["services"]
        selected = [v for k, v in services.items() if k.startswith("airflow-")] if name == "airflow" else [services[name]]
        assert all(s["image"] == f"registry.example/whai-{name}:{SHA}" for s in selected)
