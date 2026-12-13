import json
from collections.abc import Callable
from typing import Any

import pytest
from conftest import ROOT
from jsonschema import Draft202012Validator

Config = dict[str, Any]
PRODUCT = ROOT / "docs" / "product"
validator = Draft202012Validator(json.loads((PRODUCT / "config.schema.json").read_text(encoding="utf-8")))


def sample(name: str) -> Config:
    data: Config = json.loads((PRODUCT / "examples" / f"{name}.config.json").read_text(encoding="utf-8"))
    return data


def enable_ads(config: Config) -> None:
    config["departments"]["paid_ads"] = {"enabled": True, "agents": ["budget-guard"]}


@pytest.mark.parametrize("name", ["sample-cafe", "sample-saas"])
def test_samples_are_valid(name: str) -> None:
    assert list(validator.iter_errors(sample(name))) == []


def test_ads_are_allowed_with_a_budget() -> None:
    config = sample("sample-cafe")
    enable_ads(config)
    config["budget"]["ads_monthly_cap"] = 100
    assert validator.is_valid(config)


BROKEN: list[tuple[str, Callable[[Config], object]]] = [
    ("ads without a budget", enable_ads),
    ("path in the slug", lambda c: c["business"].update(slug="../other")),
    ("unknown key", lambda c: c.update(api_key="x")),
    ("secret instead of a variable name", lambda c: c["channels"][0].update(credential_env="sk-live-123")),
    ("connected without credentials", lambda c: c["channels"][0].update(mode="connected")),
    ("agent in the wrong department", lambda c: c["departments"]["research"]["agents"].append("copywriter")),
    ("agent in a disabled department", lambda c: c["departments"]["reputation"]["agents"].append("review-responder")),
    ("no approver", lambda c: c["approvals"].update(approvers=[])),
]


@pytest.mark.parametrize(("name", "damage"), BROKEN, ids=[name for name, _ in BROKEN])
def test_broken_configs_are_rejected(name: str, damage: Callable[[Config], object]) -> None:
    config = sample("sample-cafe")
    damage(config)
    assert not validator.is_valid(config)
