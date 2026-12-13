import json
import os
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from conftest import ROOT

from marketing_agent.store import BRAIN_FILES, SLUG, Business, Store, StoreError

SPEC_FILES = ["profile", "offers", "icp", "voice", "channels", "goals", "competitors", "compliance"]
SPEC_FILES += ["customer-language", "content-pillars", "learnings"]


def sample() -> dict[str, Any]:
    text = (ROOT / "docs/product/examples/sample-cafe.config.json").read_text(encoding="utf-8")
    data: dict[str, Any] = json.loads(text)
    return data


@pytest.fixture
def store(tmp_path: Path) -> Store:
    return Store(tmp_path / "businesses")


@pytest.fixture
def cafe(store: Store) -> Business:
    return store.create("sample-cafe")


def everything_in(folder: Path) -> list[str]:
    return sorted(str(path.relative_to(folder)) for path in folder.rglob("*"))


# ---------------------------------------------------------------- missing fields


@pytest.mark.parametrize("field", ["status", "business.name", "budget.ads_monthly_cap", "approvals.approvers"])
def test_a_missing_field_is_named(cafe: Business, field: str) -> None:
    config = sample()
    *parents, last = field.split(".")
    part = config
    for key in parents:
        part = part[key]
    del part[last]
    (cafe.root / "config.json").write_text(json.dumps(config), encoding="utf-8")
    with pytest.raises(StoreError, match=f"config.json: {field}: is missing"):
        cafe.config()


def test_a_config_with_a_missing_field_is_not_saved(cafe: Business) -> None:
    cafe.write("config.json", json.dumps(sample()))
    broken = sample()
    del broken["status"]
    with pytest.raises(StoreError, match="status: is missing"):
        cafe.write("config.json", json.dumps(broken))
    assert cafe.config() == sample()


def test_the_config_must_belong_to_this_business(store: Store) -> None:
    with pytest.raises(StoreError, match="business.slug: must be 'other'"):
        store.create("other").write("config.json", json.dumps(sample()))


@pytest.mark.parametrize("text", ['{"key": sk-live-123}', "", "[" * 100_000])
def test_a_config_that_is_not_json_is_explained_without_its_text(cafe: Business, text: str) -> None:
    (cafe.root / "config.json").write_text(text, encoding="utf-8")
    with pytest.raises(StoreError, match="config.json: is not valid JSON") as caught:
        cafe.config()
    assert "sk-live" not in str(caught.value)


def test_a_business_without_a_config_yet_says_so(cafe: Business) -> None:
    with pytest.raises(StoreError, match="config.json: does not exist"):
        cafe.config()


# ---------------------------------------------------------------- symlinks and paths


@pytest.mark.parametrize(
    "name", ["/etc/hosts", "..", "../other/brand-brain/voice.md", "brand-brain/../../other/x", "", ".", "a\0b"]
)
def test_paths_cannot_leave_the_business(store: Store, cafe: Business, name: str) -> None:
    other = store.create("other")
    before = everything_in(store.root)
    for attempt in (cafe.path, cafe.read, lambda n: cafe.write(n, "x")):
        with pytest.raises(StoreError):
            attempt(name)
    with pytest.raises(StoreError):
        cafe.path(str(other.root / "brand-brain/voice.md"))
    assert everything_in(store.root) == before


def test_a_linked_file_cannot_reach_another_business(store: Store, cafe: Business) -> None:
    secret = store.create("other").root / "brand-brain/voice.md"
    before = secret.read_text(encoding="utf-8")
    (cafe.root / "link.md").symlink_to(secret)
    with pytest.raises(StoreError, match="outside"):
        cafe.read("link.md")
    with pytest.raises(StoreError, match="outside"):
        cafe.write("link.md", "changed")
    assert secret.read_text(encoding="utf-8") == before


def test_a_linked_folder_cannot_reach_outside(tmp_path: Path, cafe: Business) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (cafe.root / "reports").symlink_to(outside)
    with pytest.raises(StoreError, match="outside"):
        cafe.write("reports/new/brief.md", "x")
    assert everything_in(outside) == []


def test_a_link_that_points_to_itself_is_refused(cafe: Business) -> None:
    (cafe.root / "loop").symlink_to("loop")
    with pytest.raises(StoreError):
        cafe.read("loop")


def test_a_linked_business_is_not_opened_listed_or_created_over(store: Store, cafe: Business, tmp_path: Path) -> None:
    elsewhere = tmp_path / "elsewhere"
    shutil.copytree(cafe.root, elsewhere)
    (store.root / "linked").symlink_to(elsewhere)
    (store.root / "dangling").symlink_to(tmp_path / "nowhere")
    for slug in ("linked", "dangling"):
        with pytest.raises(StoreError):
            store.open(slug)
        with pytest.raises(StoreError, match="already exists"):
            store.create(slug)
    assert store.names() == ["sample-cafe"]
    assert not (tmp_path / "nowhere").exists()


# ---------------------------------------------------------------- unfinished creation


@pytest.mark.parametrize("error", [OSError("disk full"), KeyboardInterrupt()])
def test_a_failed_creation_leaves_nothing(store: Store, monkeypatch: pytest.MonkeyPatch, error: BaseException) -> None:
    real, copied = shutil.copyfile, []

    def fail_halfway(source: Any, target: Any) -> Any:
        copied.append(target)
        if len(copied) == 5:
            raise error
        return real(source, target)

    monkeypatch.setattr(shutil, "copyfile", fail_halfway)
    with pytest.raises(type(error)):
        store.create("sample-cafe")
    assert len(copied) == 5
    assert everything_in(store.root) == []
    monkeypatch.undo()
    assert store.create("sample-cafe").root.is_dir()


def test_a_failed_last_step_leaves_nothing(store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*_: object) -> None:
        raise PermissionError("no")

    monkeypatch.setattr(os, "rename", fail)
    with pytest.raises(PermissionError):
        store.create("sample-cafe")
    assert everything_in(store.root) == []


def test_a_business_created_at_the_same_moment_is_kept(store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    real = os.rename

    def another_process_first(source: Any, target: Any) -> None:
        Path(target).mkdir()
        (Path(target) / "theirs.md").write_text("theirs", encoding="utf-8")
        real(source, target)

    monkeypatch.setattr(os, "rename", another_process_first)
    with pytest.raises(StoreError, match="already exists"):
        store.create("sample-cafe")
    assert everything_in(store.root) == ["sample-cafe", "sample-cafe/theirs.md"]


def test_an_existing_business_is_never_overwritten(store: Store, cafe: Business) -> None:
    cafe.write("brand-brain/voice.md", "ours")
    with pytest.raises(StoreError, match="already exists"):
        store.create("sample-cafe")
    assert cafe.read("brand-brain/voice.md") == "ours"
    (store.root / "a-file").write_text("ours", encoding="utf-8")
    (store.root / "empty").mkdir()
    for slug in ("a-file", "empty"):
        with pytest.raises(StoreError, match="already exists"):
            store.create(slug)


# ---------------------------------------------------------------- creating, listing, writing


def test_a_new_business_has_the_11_files_with_every_fact_unknown(cafe: Business) -> None:
    assert len(SPEC_FILES) == 11
    assert everything_in(cafe.root) == sorted(["brand-brain", *(f"brand-brain/{name}.md" for name in SPEC_FILES)])
    assert sorted(BRAIN_FILES) == sorted(f"brand-brain/{name}.md" for name in SPEC_FILES)
    for name in BRAIN_FILES:
        title, _, *facts = cafe.read(name).splitlines()
        assert title.startswith("# ")
        assert facts, name
        assert all(line.startswith("- ") and line.endswith(": unknown") for line in facts), name


@pytest.mark.parametrize("slug", ["", "Cafe", "../x", "a/b", "a b", "-a", "a" * 41, "cafe\n", ".", "/tmp/x"])
def test_unsafe_names_are_refused(store: Store, slug: str) -> None:
    for attempt in (store.create, store.open):
        with pytest.raises(StoreError, match="name"):
            attempt(slug)
    assert not store.root.exists()


def test_folder_names_follow_the_schema() -> None:
    schema = json.loads((ROOT / "product/schemas/config.schema.json").read_text(encoding="utf-8"))
    rule = schema["properties"]["business"]["properties"]["slug"]
    assert (rule["pattern"], rule["maxLength"]) == ("^[a-z0-9]+(-[a-z0-9]+)*$", 40)
    assert SLUG.fullmatch("a" * 40)


def test_only_valid_businesses_are_listed(store: Store) -> None:
    assert store.names() == []
    damage: dict[str, Callable[[Business], object]] = {
        "no-voice": lambda b: (b.root / "brand-brain/voice.md").unlink(),
        "bad-config": lambda b: (b.root / "config.json").write_text("{}", encoding="utf-8"),
        "bad-text": lambda b: (b.root / "config.json").write_bytes(b"\xff"),
    }
    for slug in ("zeta", "alpha", *damage):
        store.create(slug)
    for slug, break_it in damage.items():
        break_it(Business(store.root / slug))
        with pytest.raises(StoreError):
            store.open(slug)
    (store.root / "empty").mkdir()
    (store.root / "notes.txt").write_text("x", encoding="utf-8")
    (store.root / "Not-A-Slug").mkdir()
    assert store.names() == ["alpha", "zeta"]
    with pytest.raises(StoreError, match="does not exist"):
        store.open("missing")


def test_text_is_written_and_read_back_unchanged(store: Store, cafe: Business) -> None:
    text = "Chai ☕ नमस्ते\r\nline\n"
    cafe.write("pipeline/runs/1/draft.md", text)
    assert store.open("sample-cafe").read("pipeline/runs/1/draft.md") == text


def test_an_interrupted_write_keeps_the_old_file(cafe: Business, monkeypatch: pytest.MonkeyPatch) -> None:
    cafe.write("brand-brain/voice.md", "old")
    before = everything_in(cafe.root)

    def fail(*_: object) -> None:
        raise OSError("power cut")

    monkeypatch.setattr(os, "replace", fail)
    with pytest.raises(OSError, match="power cut"):
        cafe.write("brand-brain/voice.md", "new")
    assert cafe.read("brand-brain/voice.md") == "old"
    assert everything_in(cafe.root) == before
