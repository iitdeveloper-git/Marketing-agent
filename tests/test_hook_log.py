import json

import pytest
from conftest import Repo


def send(repo: Repo, payload: object) -> str:
    import subprocess

    text = payload if isinstance(payload, str) else json.dumps(payload)
    subprocess.run(
        [str(repo.path / "scripts/agents/hook-log")], input=text, text=True, check=True, cwd=repo.path, timeout=30
    )
    log = repo.path / "logs/events.jsonl"
    return log.read_text(encoding="utf-8") if log.exists() else ""


def test_build_work_is_logged(repo: Repo) -> None:
    payload = {
        "tool_name": "Bash",
        "tool_input": {"command": "ls"},
        "session_id": "s",
        "hook_event_name": "PostToolUse",
    }
    assert "hook_posttooluse" in send(repo, payload)


@pytest.mark.parametrize(
    "payload",
    [
        {"tool_name": "Write", "tool_input": {"file_path": "/x/businesses/secret-client/profile.md"}},
        {"tool_name": "Bash", "tool_input": {"command": "uv run mat run secret-client"}},
        {"tool_name": "Bash", "tool_input": {"command": "mat run secret-client"}},
        {"tool_name": "MultiEdit", "tool_input": {"edits": [{"file_path": "businesses/secret-client/a.md"}]}},
        {"tool_name": "Read", "tool_input": {"file_path": "a"}, "agent_type": "hook-writer"},
        "secret-client, but not JSON",
    ],
)
def test_marketing_work_is_never_logged(repo: Repo, payload: object) -> None:
    repo.write("product/agents/hook-writer.md")
    assert send(repo, payload) == ""
