import os
import shutil
import subprocess
import sys
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
AGENTS = ROOT / "scripts" / "agents"
OWNER = "owner@example.com"


def load_script(name: str, folder: Path = AGENTS) -> ModuleType:
    sys.dont_write_bytecode = True
    module_name = name.replace("-", "_")
    loader = SourceFileLoader(module_name, str(folder / name))
    spec = spec_from_loader(module_name, loader)
    assert spec is not None
    module = module_from_spec(spec)
    loader.exec_module(module)
    return module


class Repo:
    """A throwaway git repository with this project's scripts and hooks."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def run(
        self, *args: str, cwd: Path | None = None, env: dict[str, str] | None = None
    ) -> "subprocess.CompletedProcess[str]":
        base = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "AGENT"))}
        return subprocess.run(
            args,
            cwd=cwd or self.path,
            env=base | {"AGENTKIT_DISABLE_BG": "1"} | (env or {}),
            capture_output=True,
            text=True,
            check=False,
        )

    def git(self, *args: str) -> str:
        result = self.run("git", *args)
        assert result.returncode == 0, result.stderr
        return result.stdout.strip()

    def write(self, name: str, text: str = "x\n") -> None:
        target = self.path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")


@pytest.fixture
def repo(tmp_path: Path) -> Repo:
    made = Repo(tmp_path / "repo")
    shutil.copytree(AGENTS, made.path / "scripts" / "agents", ignore=shutil.ignore_patterns("__pycache__"))
    config = (ROOT / "ecosystem.yaml").read_text(encoding="utf-8").splitlines()
    config = [f'  owner_emails: ["{OWNER}"]' if "owner_emails" in line else line for line in config]
    made.write("ecosystem.yaml", "\n".join(config) + "\n")
    # The real gate needs the whole project; here only the guard is under test.
    made.write("scripts/agents/gate", "#!/usr/bin/env bash\necho gate-ran\n")
    (made.path / "scripts/agents/gate").chmod(0o755)
    shutil.copy(ROOT / ".gitignore", made.path / ".gitignore")
    made.git("init", "-q", "-b", "dev")
    made.git("config", "user.name", "Owner")
    made.git("config", "user.email", OWNER)
    made.git("add", "-A")
    made.git("commit", "-q", "-m", "chore: base")
    made.git("switch", "-q", "-c", "task/T-1")
    return made
