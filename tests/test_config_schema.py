import copy
import json
import subprocess
import sys
import zipfile
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from conftest import ROOT

from marketing_agent.validate import config_problems

Config = dict[str, Any]
PRODUCT = ROOT / "docs" / "product"


def sample(name: str) -> Config:
    data: Config = json.loads((PRODUCT / "examples" / f"{name}.config.json").read_text(encoding="utf-8"))
    return data


def enable_ads(config: Config) -> None:
    config["departments"]["paid_ads"] = {"enabled": True, "agents": ["budget-guard"]}


@pytest.mark.parametrize("name", ["sample-cafe", "sample-saas"])
def test_samples_are_valid(name: str) -> None:
    assert config_problems(sample(name), slug=name) == []


def test_ads_are_allowed_with_a_budget() -> None:
    config = sample("sample-cafe")
    enable_ads(config)
    config["budget"]["ads_monthly_cap"] = 100
    assert config_problems(config) == []


BROKEN: list[tuple[str, Callable[[Config], object]]] = [
    ("budget.ads_monthly_cap", enable_ads),
    ("business.slug", lambda c: c["business"].update(slug="../other")),  # path in the slug
    ("config", lambda c: c.update(api_key="x")),  # unknown key
    ("channels.0.credential_env", lambda c: c["channels"][0].update(credential_env="sk-live-123")),
    ("channels.0.credential_env", lambda c: c["channels"][0].update(mode="connected")),  # connected without credentials
    ("departments.research.agents.2", lambda c: c["departments"]["research"]["agents"].append("copywriter")),
    ("departments.reputation.agents", lambda c: c["departments"]["reputation"]["agents"].append("review-responder")),
    ("approvals.approvers", lambda c: c["approvals"].update(approvers=[])),  # no approver
]


@pytest.mark.parametrize(("field", "damage"), BROKEN)
def test_broken_configs_name_the_field(field: str, damage: Callable[[Config], object]) -> None:
    config = sample("sample-cafe")
    damage(config)
    problems = config_problems(config)
    assert len(problems) == 1
    assert problems[0].startswith(f"{field}: ")


def test_a_missing_or_mistyped_switch_gives_one_message() -> None:
    """Rules that depend on a field must stay quiet while that field itself is wrong."""
    cases: list[tuple[str, Callable[[Config], object]]] = [
        ("departments: ", lambda c: c.pop("departments")),
        ("departments.paid_ads: ", lambda c: c["departments"].pop("paid_ads")),
        ("departments.paid_ads.enabled: ", lambda c: c["departments"]["paid_ads"].pop("enabled")),
        ("departments.research.enabled: ", lambda c: c["departments"]["research"].update(enabled="yes")),
        ("channels.0.mode: ", lambda c: c["channels"][0].pop("mode")),
    ]
    for start, damage in cases:
        config = sample("sample-cafe")
        damage(config)
        problems = config_problems(config)
        assert [line[: len(start)] for line in problems] == [start]


def places(node: object, path: tuple[str | int, ...] = ()) -> Iterator[tuple[str | int, ...]]:
    """The path of every setting in a config, at every depth."""
    pairs = node.items() if isinstance(node, dict) else enumerate(node) if isinstance(node, list) else ()
    for key, value in pairs:
        yield (*path, key)
        yield from places(value, (*path, key))


@pytest.mark.parametrize("name", ["sample-cafe", "sample-saas"])
def test_breaking_any_setting_only_blames_that_setting(name: str) -> None:
    removed = object()
    for path in places(sample(name)):
        for bad in (removed, None, False, "?", [], {}, -1, 10**400, float("inf"), float("nan")):
            config = copy.deepcopy(sample(name))
            parent: Any = config
            for key in path[:-1]:
                parent = parent[key]
            if bad is removed:
                del parent[path[-1]]
            else:
                parent[path[-1]] = bad
            field = ".".join(map(str, path))
            problems = config_problems(config)
            blamed = [line for line in problems if line.startswith((f"{field}: ", f"{field}."))]
            if blamed:  # otherwise the value is allowed here, or the list simply became shorter
                assert problems == blamed, (field, bad)
                assert sum(line.startswith(f"{field}: ") for line in problems) <= 1, (field, bad)


@pytest.mark.parametrize("cap", [float("nan"), float("inf"), True])
def test_a_budget_must_be_a_real_number(cap: object) -> None:
    config = sample("sample-cafe")
    config["budget"]["ads_monthly_cap"] = cap
    assert config_problems(config) == ["budget.ads_monthly_cap: must be of type number"]


def test_a_trailing_line_break_is_refused() -> None:
    config = sample("sample-cafe")
    config["business"]["slug"] += "\n"
    assert config_problems(config) == ["business.slug: has the wrong format"]


def test_the_slug_must_match_the_folder() -> None:
    assert config_problems(sample("sample-cafe"), slug="other") == [
        "business.slug: must be 'other', the name of the business's folder"
    ]


@pytest.mark.parametrize("zone", ["Mars/Base", "Asia", "../etc/passwd", "", "Factory", "posixrules", "asia/kolkata"])
def test_unknown_time_zones_are_refused(zone: str) -> None:
    config = sample("sample-cafe")
    config["business"]["timezone"] = zone
    assert any(line.startswith("business.timezone: ") for line in config_problems(config))


def test_rejected_values_are_never_repeated() -> None:
    config = sample("sample-cafe")
    config["channels"][0]["credential_env"] = "sk-live-123"
    config["business"]["timezone"] = "sk-live-123"
    config["business"]["slug"] = "sk-live-123!"
    config["status"] = "sk-live-123"
    config["sk-live-123"] = "sk-live-123"
    problems = config_problems(config, slug="sample-cafe")
    assert len(problems) >= 5
    assert "sk-live" not in " ".join(problems)


@pytest.mark.parametrize("config", [None, [], "text", {}, {"business": 3}])
def test_any_input_gives_messages_and_no_crash(config: object) -> None:
    assert config_problems(config, slug="x")


def test_the_built_package_carries_its_product_files(tmp_path: Path) -> None:
    """Uses the wheel's own files from another folder, so the repository cannot help."""
    subprocess.run(["uv", "build", "--quiet", "--wheel", "--out-dir", str(tmp_path), str(ROOT)], check=True)
    package = tmp_path / "unpacked"
    zipfile.ZipFile(next(tmp_path.glob("*.whl"))).extractall(package)
    code = (
        "from pathlib import Path; from marketing_agent import store, validate;"
        "print(validate.__file__, validate.config_problems({}));"
        "print(store.Store(Path('businesses')).create('x').read('brand-brain/voice.md'))"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=tmp_path, env={"PYTHONPATH": str(package)}, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith(str(package.resolve()))
    assert "business: is missing" in result.stdout
    assert "# Voice" in result.stdout
