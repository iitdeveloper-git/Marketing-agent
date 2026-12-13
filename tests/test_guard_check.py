import io
import json
import subprocess
from pathlib import Path

import pytest
from conftest import AGENTS, ROOT, load_script

guard = load_script("guard-check")
REAL_LOG = guard.log

BLOCKED = [
    ("git push origin main", "protected branch"),
    ("git push origin HEAD:dev", "protected branch"),
    ("git push origin refs/heads/main", "protected branch"),
    ("git push origin +task/x", "force-push"),
    ("git push --force-with-lease origin task/x", "force-push"),
    ("git push -f", "force-push"),
    ("git push origin :task/x", "deleting a remote branch"),
    ("git push --all", "--all"),
    ("git push --mirror origin", "--mirror"),
    ("git -C . push origin dev", "protected branch"),
    ("git -c k=v push origin main", "protected branch"),
    ("command git push origin main", "protected branch"),
    ("echo hi && git push origin main", "protected branch"),
    ("echo hi\ngit push origin main", "protected branch"),
    ("echo $(git push origin main)", "protected branch"),
    ('echo "`git push origin main`"', "protected branch"),
    ("bash -c 'git push origin main'", "protected branch"),
    ("bash <<'EOF'\ngit push origin main\nEOF", "protected branch"),
    ("cat <<EOF\n$(git push origin main)\nEOF", "protected branch"),
    ("git commit --no-verify -m x", "skipping git hooks"),
    ("git commit -nm x", "skipping git hooks"),
    ("git -c core.hooksPath=/dev/null commit -m x", "hooks path"),
    ("git config core.hooksPath /dev/null", "hooks path"),
    ("git config user.email a@b.c", "git identity"),
    ("git reset --hard", "discard"),
    ("git checkout -- a.py", "discard"),
    ("git checkout .", "discard"),
    ("git restore a.py", "discard"),
    ("git clean -fd", "discard"),
    ("git stash drop", "discard"),
    ("git branch -D task/x", "force-deleting"),
    ("git worktree remove --force .worktrees/x", "force-removing"),
    ("gh pr merge 3", "owner action"),
    ("gh workflow run ci.yml", "owner action"),
    ("gh pr review 3 --approve", "cannot approve"),
    ("gh api -X DELETE repos/a/b", "cannot write"),
    ("gh api repos/a/b -f x=y", "cannot write"),
    ("cat .env", "secret file"),
    ("cat ~/.agentkit/env", "secret file"),
    ("printenv", "environment"),
    ("AGENT_ENFORCEMENT_APPROVED=1 git commit -m x", "only an owner may set"),
    ("export AGENT_ENFORCEMENT_APPROVED=1", "only an owner may set"),
    ("scripts/agents/feature approve T-1", "owner action"),
    ("uv publish", "publishing packages"),
    ("echo x >> AGENTS.md", "enforcement path"),
    ("echo x > scripts/agents/gate", "enforcement path"),
    ("cd scripts && echo x > agents/gate", "enforcement path"),
    ("sed -i '' s/a/b/ ecosystem.yaml", "enforcement path"),
    ("cp /tmp/x .github/workflows/ci.yml", "enforcement path"),
    ("rm -rf src", "recursive delete"),
    ("echo x > ~/growixa/README.md", "outside this repository"),
]

ALLOWED = [
    "git push origin task/T-1",
    "git push origin feat/dev-postgres",
    "git push origin feat/main-page",
    "git status",
    "git diff main..dev",
    "git restore --staged a.py",
    "git switch -c task/T-2",
    "git branch -d task/x",
    "git clean -n",
    "gh pr view 3",
    "gh api repos/a/b",
    "scripts/agents/feature status",
    "cat ecosystem.yaml",
    "cp AGENTS.md /tmp/copy.md",
    "rm -rf dist .venv",
    "uv run pytest -q 2>&1 | tail -5",
    "echo x > docs/notes.md",
    "echo 'git push origin main'",
    "cat > docs/notes.md <<'EOF'\ngit push origin main\nEOF",
    "cat .env.example",
    "ls 2>/dev/null",
]


@pytest.fixture(autouse=True)
def on_a_task_branch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(guard, "current_branch", lambda cwd: "task/T-1")
    monkeypatch.setattr(guard, "log", lambda *args: None)


@pytest.mark.parametrize(("command", "message"), BLOCKED)
def test_blocks(command: str, message: str) -> None:
    reason = guard.check_command(command, str(ROOT))
    assert reason is not None, "this command must be blocked"
    assert message in reason


@pytest.mark.parametrize("command", ALLOWED)
def test_allows(command: str) -> None:
    assert guard.check_command(command, str(ROOT)) is None


@pytest.mark.parametrize("command", ["git push", "git push origin HEAD", "git commit -m x", "git merge task/x"])
def test_blocks_on_a_protected_branch(command: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(guard, "current_branch", lambda cwd: "dev")
    assert "protected branch" in guard.check_command(command, str(ROOT))


@pytest.mark.parametrize(
    "path",
    [
        "AGENTS.md",
        "agents.MD",
        "docs/CLAUDE.md",
        ".claude/settings.json",
        ".worktrees/T-9/scripts/agents/gate",
        "product/agents/permissions.yaml",
        "src/marketing_agent/approval.py",
        "src/../ecosystem.yaml",
        ".git/hooks/pre-commit",
    ],
)
def test_enforcement_paths_cannot_be_written(path: str) -> None:
    # The main checkout, because this test also runs inside a task worktree.
    assert guard.check_write(path, str(guard.MAIN_ROOT)) is not None


@pytest.mark.parametrize(
    "path", ["src/marketing_agent/cli.py", "product/agents/hook-writer.md", ".worktrees/T-9/src/a.py", "/tmp/a"]
)
def test_normal_paths_can_be_written(path: str) -> None:
    assert guard.check_write(path, str(ROOT)) is None


def test_staged_files() -> None:
    assert "business data" in guard.check_staged(["businesses/real-client/config.json"])
    assert guard.check_staged(["businesses/sample-cafe/config.json", "src/a.py"]) is None
    # A secret is reported even when an enforcement path comes first, so an override cannot hide it.
    assert "secret" in guard.check_staged(["AGENTS.md", "config/.env"])


def run_hook(payload: str, mode: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> str:
    monkeypatch.setattr("sys.stdin", io.StringIO(payload))
    assert guard.run_hook(mode) == 0
    return capsys.readouterr().out


def test_claude_hook(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    def decide(tool: str, data: dict[str, str]) -> str:
        payload = json.dumps({"tool_name": tool, "tool_input": data, "cwd": str(ROOT)})
        return run_hook(payload, "claude", monkeypatch, capsys)

    denied = json.loads(decide("Bash", {"command": "git push origin main"}))["hookSpecificOutput"]
    assert denied["permissionDecision"] == "deny"
    assert "protected branch" in denied["permissionDecisionReason"]
    assert "deny" in decide("Edit", {"file_path": str(ROOT / "AGENTS.md")})
    assert "deny" in decide("Read", {"file_path": str(ROOT / ".env")})
    assert decide("Read", {"file_path": str(ROOT / "AGENTS.md")}) == ""
    assert decide("Write", {"file_path": str(ROOT / "docs/a.md")}) == ""


def test_antigravity_hook(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    def decide(name: str, args: dict[str, str]) -> object:
        payload = json.dumps({"toolCall": {"name": name, "args": args}, "cwd": str(ROOT)})
        return json.loads(run_hook(payload, "antigravity", monkeypatch, capsys))["decision"]

    assert decide("run_command", {"CommandLine": "git push origin main"}) == "deny"
    assert decide("write_file", {"Path": "AGENTS.md"}) == "deny"
    assert decide("run_command", {"CommandLine": "git status"}) == "allow"


def test_a_broken_hook_blocks(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    assert "guard-check failed" in run_hook("not json", "claude", monkeypatch, capsys)


def test_override_variable_does_not_help_an_agent(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("AGENT_ENFORCEMENT_APPROVED", "1")
    payload = json.dumps({"tool_name": "Edit", "tool_input": {"file_path": str(Path(ROOT, "AGENTS.md"))}})
    assert "deny" in run_hook(payload, "claude", monkeypatch, capsys)


def test_antigravity_paths_start_at_the_repository_root() -> None:
    """Antigravity runs its hooks inside .agents/, which is itself an enforcement path."""

    def decide(path: str) -> str:
        payload = {"toolCall": {"name": "write_file", "args": {"Path": path}}}
        result = subprocess.run(
            [str(AGENTS / "guard-check"), "--mode", "antigravity"],
            input=json.dumps(payload),
            cwd=ROOT / ".agents",
            capture_output=True,
            text=True,
            check=True,
        )
        decision: str = json.loads(result.stdout)["decision"]
        return decision

    assert decide("README.md") == "allow"
    assert decide("AGENTS.md") == "deny"


@pytest.mark.parametrize(
    "payload",
    [
        {"tool_name": "Bash", "tool_input": {"command": "cat businesses/acme-corp/.env"}},
        {"tool_name": "Bash", "tool_input": {"command": "cd businesses && cat 'acme-corp/My Notes/.env'"}},
        {"tool_name": "Bash", "tool_input": {"command": "rm -rf businesses/acme-corp"}},
        {"tool_name": "Write", "tool_input": {"file_path": "businesses/acme-corp/CLAUDE.md"}},
        {"tool_name": "Write", "tool_input": {"file_path": "/Users/someone/acme-corp/notes.md"}},
    ],
)
def test_a_blocked_action_never_logs_a_client_name(
    payload: dict[str, object], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    logged: list[str] = []
    monkeypatch.setattr(guard, "log", REAL_LOG)
    monkeypatch.setattr(guard.subprocess, "run", lambda command, **_: logged.extend(command))
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload | {"cwd": str(ROOT)})))
    guard.run_hook("claude")
    assert "acme-corp" in capsys.readouterr().out  # the person at the screen still sees the full reason
    assert "guardrail_blocked" in logged
    assert "acme" not in " ".join(logged)
