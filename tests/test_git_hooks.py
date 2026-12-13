"""Level 2 of the guardrail self-test: plain git, with no AI involved."""

import textwrap

import pytest
from conftest import OWNER, ROOT, Repo, load_script


@pytest.fixture
def hooked(repo: Repo) -> Repo:
    result = repo.run("scripts/agents/install-hooks")
    assert result.returncode == 0, result.stderr
    return repo


def commit(repo: Repo, message: str = "docs: change", **env: str) -> tuple[int, str]:
    repo.git("add", "-A")
    result = repo.run("git", "commit", "-m", message, env=env)
    return result.returncode, result.stdout + result.stderr


def test_normal_commit_runs_the_gate(hooked: Repo) -> None:
    hooked.write("docs/a.md")
    code, output = commit(hooked)
    assert code == 0, output
    assert "gate-ran" in output


def test_enforcement_path_needs_the_owner(hooked: Repo) -> None:
    hooked.write("AGENTS.md")
    code, output = commit(hooked)
    assert code != 0
    assert "enforcement path 'AGENTS.md'" in output
    code, output = commit(hooked, AGENT_ENFORCEMENT_APPROVED="1", AGENT_ENFORCEMENT_REASON="test")
    assert code == 0, output
    events = (hooked.path / "logs/events.jsonl").read_text(encoding="utf-8")
    assert "enforcement_override" in events
    assert "guardrail_blocked" in events


def test_override_does_not_allow_secrets(hooked: Repo) -> None:
    hooked.write("AGENTS.md")
    hooked.write("server.pem")
    hooked.git("add", "-f", "AGENTS.md", "server.pem")
    result = hooked.run("git", "commit", "-m", "docs: x", env={"AGENT_ENFORCEMENT_APPROVED": "1"})
    assert result.returncode != 0
    assert "secret file" in result.stderr


def test_business_data_is_refused(hooked: Repo) -> None:
    hooked.write("businesses/real-client/profile.md")
    assert hooked.git("status", "--porcelain") == ""
    hooked.git("add", "-f", "businesses/real-client/profile.md")
    result = hooked.run("git", "commit", "-m", "docs: x")
    assert result.returncode != 0
    assert "real business data" in result.stderr
    assert "real-client" not in (hooked.path / "logs/events.jsonl").read_text(encoding="utf-8")


def test_protected_branch_and_message_format(hooked: Repo) -> None:
    hooked.write("docs/a.md")
    code, output = commit(hooked, "changed stuff")
    assert code != 0
    assert "commit message" in output
    hooked.git("switch", "-q", "dev")
    code, output = commit(hooked)
    assert code != 0
    assert "protected branch 'dev'" in output


def test_push_rules(hooked: Repo) -> None:
    remote = hooked.path.parent / "remote.git"
    hooked.git("init", "-q", "--bare", str(remote))
    hooked.git("remote", "add", "origin", str(remote))
    blocked = hooked.run("git", "push", "origin", "dev")
    assert blocked.returncode != 0
    assert "protected branch 'dev'" in blocked.stderr
    hooked.write("docs/a.md")
    commit(hooked)
    hooked.git("push", "-q", "origin", "task/T-1")
    hooked.git("commit", "-q", "--amend", "-m", "docs: rewritten")
    forced = hooked.run("git", "push", "--force", "origin", "task/T-1")
    assert forced.returncode != 0
    assert "force-push" in forced.stderr
    deleted = hooked.run("git", "push", "origin", ":task/T-1")
    assert deleted.returncode != 0
    assert "deleting a remote branch" in deleted.stderr


def test_worktree_gets_the_agent_identity_and_main_keeps_its_own(hooked: Repo) -> None:
    hooked.git("worktree", "add", "-q", "-b", "task/WT-ID-TEST", ".worktrees/WT-ID-TEST", "dev")
    worktree = hooked.path / ".worktrees/WT-ID-TEST"
    assert hooked.run("git", "config", "user.email", cwd=worktree).stdout.strip() == "agent@iitdeveloper.com"
    assert hooked.git("config", "user.email") == OWNER
    hooked.git("worktree", "remove", ".worktrees/WT-ID-TEST")
    assert hooked.git("config", "user.email") == OWNER


def test_pr_guard(repo: Repo, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(repo.path)
    guard = load_script("pr-guard", repo.path / "scripts" / "agents")
    agent = ("-c", "user.name=Agent", "-c", "user.email=agent@iitdeveloper.com")

    def commit_as(name: str, *identity: str) -> str:
        repo.write(name)
        repo.git("add", "-A")
        repo.git(*identity, "commit", "-q", "-m", "docs: change")
        return repo.git("rev-parse", "HEAD")

    first = commit_as("docs/a.md", *agent)
    assert guard.check_commits("dev", first, {OWNER}) == ([], False)
    second = commit_as("AGENTS.md")
    assert guard.check_commits("dev", second, {OWNER}) == ([], True)
    third = commit_as("scripts/agents/gate", *agent)
    problems, touches = guard.check_commits("dev", third, {OWNER})
    assert touches
    assert "not an owner's commit" in problems[0]


def test_every_listed_owner_must_agree(repo: Repo) -> None:
    guard = load_script("pr-guard", repo.path / "scripts" / "agents")
    owners = {"cyberRuptor", "second-owner"}

    def review(login: str, state: str = "APPROVED", commit: str = "new") -> dict[str, object]:
        return {"user": {"login": login}, "state": state, "commit_id": commit}

    def missing(author: str, *reviews: dict[str, object]) -> set[str]:
        result: set[str] = guard.missing_owners(owners, author, "new", list(reviews))
        return result

    assert missing("cyberRuptor") == {"second-owner"}
    assert missing("cyberRuptor", review("second-owner")) == set()
    assert missing("cyberRuptor", review("second-owner", commit="old")) == {"second-owner"}
    assert missing("cyberRuptor", review("second-owner"), review("second-owner", "CHANGES_REQUESTED")) == {
        "second-owner"
    }
    assert missing("a-bot", review("second-owner")) == {"cyberRuptor"}
    assert missing("cyberRuptor", review("someone-else")) == {"second-owner"}
    assert guard.missing_owners({"cyberRuptor"}, "cyberRuptor", "new", []) == set()
    assert guard.missing_owners({"cyberRuptor"}, "a-bot", "new", []) == {"cyberRuptor"}


def test_ci_judges_a_pull_request_with_the_base_branch_rules(repo: Repo) -> None:
    """Runs the real step from ci.yml against a pull request that disables its own guard."""
    workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    block = workflow.split("Check guardrail changes and owner approvals", 1)[1].split("run: |\n", 1)[1]
    step = textwrap.dedent(block)
    assert "scripts/agents/pr-guard" in step
    repo.write("scripts/agents/pr-guard", "#!/usr/bin/env bash\nexit 0\n")
    repo.git("add", "-A")
    repo.git("-c", "user.name=Agent", "-c", "user.email=agent@iitdeveloper.com", "commit", "-q", "-m", "ci: loosen")
    env = {
        "BASE": repo.git("rev-parse", "dev"),
        "HEAD": repo.git("rev-parse", "HEAD"),
        "AUTHOR": "a-bot",
        "NUMBER": "0",
        "GITHUB_REPOSITORY": "example/example",
    }
    result = repo.run("bash", "-e", "-c", step, env=env)
    assert result.returncode != 0
    assert "not an owner's commit" in result.stderr
