import json
import os
import shutil
import signal
import socket
import stat
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from conftest import ROOT

from marketing_agent.store import BRAIN_FILES, SLUG, Business, Store, StoreError

SPEC_FILES = ["profile", "offers", "icp", "voice", "channels", "goals", "competitors", "compliance"]
SPEC_FILES += ["customer-language", "content-pillars", "learnings"]


needs_permissions = pytest.mark.skipif(os.geteuid() == 0, reason="root may read everything")


@pytest.fixture(autouse=True)
def time_limit() -> Iterator[None]:
    """A test that hangs fails. Not with TimeoutError: that is an OSError, which the store would convert."""

    def stop(*_: object) -> None:
        pytest.fail("took too long")

    before = signal.signal(signal.SIGALRM, stop)
    signal.alarm(10)
    yield
    signal.alarm(0)
    signal.signal(signal.SIGALRM, before)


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


@pytest.mark.parametrize(
    ("error", "expected"), [(OSError("disk full"), StoreError), (KeyboardInterrupt(), KeyboardInterrupt)]
)
def test_a_failed_creation_leaves_nothing(
    store: Store, monkeypatch: pytest.MonkeyPatch, error: BaseException, expected: type[BaseException]
) -> None:
    real, copied = shutil.copyfile, []

    def fail_halfway(source: Any, target: Any) -> Any:
        copied.append(target)
        if len(copied) == 5:
            raise error
        return real(source, target)

    monkeypatch.setattr(shutil, "copyfile", fail_halfway)
    with pytest.raises(expected):
        store.create("sample-cafe")
    assert len(copied) == 5
    assert everything_in(store.root) == []
    monkeypatch.undo()
    assert store.create("sample-cafe").root.is_dir()


def test_a_failed_last_step_leaves_nothing(store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*_: object) -> None:
        raise PermissionError("no")

    monkeypatch.setattr(os, "rename", fail)
    with pytest.raises(StoreError, match="^sample-cafe: cannot be created: "):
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
    with pytest.raises(StoreError, match="brand-brain/voice.md: cannot be saved: "):
        cafe.write("brand-brain/voice.md", "new")
    assert cafe.read("brand-brain/voice.md") == "old"
    assert everything_in(cafe.root) == before


# ---------------------------------------------------------------- unusual files

VOICE = "brand-brain/voice.md"


def make_socket(path: Path) -> None:
    before = Path.cwd()
    os.chdir(path.parent)  # the full path is too long for a socket
    try:
        with socket.socket(socket.AF_UNIX) as made:
            made.bind(path.name)
    finally:
        os.chdir(before)


def make_linked_pipe(path: Path) -> None:
    os.mkfifo(path.with_name("pipe"))
    path.symlink_to("pipe")


@pytest.mark.parametrize("name", [VOICE, "config.json"])
@pytest.mark.parametrize("make", [os.mkfifo, make_linked_pipe, Path.mkdir, make_socket])
def test_a_file_that_is_not_regular_is_refused_at_once(store: Store, name: str, make: Callable[[Path], object]) -> None:
    store.create("good")
    target = store.create("odd").root / name
    target.unlink(missing_ok=True)
    make(target)
    with pytest.raises(StoreError, match=f"^odd: {name}: is not a regular file; "):
        store.open("odd")
    assert store.names() == ["good"]


def test_a_device_is_refused(cafe: Business, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(os, "fstat", lambda _: os.stat_result([stat.S_IFCHR, *[0] * 9]))
    with pytest.raises(StoreError, match="is not a regular file; replace it with a normal text file"):
        cafe.read(VOICE)


@pytest.mark.parametrize("swap", ["pipe", "link"])
def test_a_file_swapped_just_before_the_open_is_refused(
    store: Store, cafe: Business, monkeypatch: pytest.MonkeyPatch, swap: str
) -> None:
    other = store.create("other")
    other.write(VOICE, "their secret")
    target, real = cafe.root / VOICE, os.open
    swapped: list[Path] = []

    def swap_first(path: Any, *args: Any, **kwargs: Any) -> int:
        if not swapped:
            swapped.append(path)
            target.unlink()
            os.mkfifo(target) if swap == "pipe" else target.symlink_to(other.root / VOICE)
        return real(path, *args, **kwargs)

    monkeypatch.setattr(os, "open", swap_first)
    with pytest.raises(StoreError) as caught:
        cafe.read(VOICE)
    assert swapped == [target]
    assert "secret" not in str(caught.value)


def test_links_inside_a_business_still_open(store: Store, cafe: Business) -> None:
    cafe.write("notes/real.md", "ours")
    (cafe.root / VOICE).unlink()
    (cafe.root / VOICE).symlink_to("../notes/link.md")
    (cafe.root / "notes/link.md").symlink_to(cafe.root / "notes/real.md")
    assert store.open("sample-cafe").read(VOICE) == "ours"


# ---------------------------------------------------------------- linked config


@pytest.mark.parametrize("chain", [False, True])
def test_a_wrong_config_is_refused_through_a_link(cafe: Business, chain: bool) -> None:
    good = json.dumps(sample())
    cafe.write("real.json", good)
    (cafe.root / "middle.json").symlink_to("real.json")
    (cafe.root / "config.json").symlink_to("middle.json" if chain else "real.json")
    for name in ("config.json", "real.json"):
        with pytest.raises(StoreError, match="status: is missing"):
            cafe.write(name, "{}")
        assert cafe.read("real.json") == good
    cafe.write("config.json", good)
    assert (cafe.root / "config.json").is_symlink()
    assert cafe.read("real.json") == good


@pytest.mark.parametrize("target", ["../elsewhere.json", "config.json"])
def test_a_bad_config_link_does_not_block_other_files(cafe: Business, target: str) -> None:
    (cafe.root / "config.json").symlink_to(target)
    cafe.write(VOICE, "new")
    assert cafe.read(VOICE) == "new"


def test_another_spelling_of_the_config_is_checked_too(cafe: Business) -> None:
    with pytest.raises(StoreError, match="status: is missing"):
        cafe.write("CONFIG.JSON", "{}")


# ---------------------------------------------------------------- clear errors


def test_file_system_errors_are_explained_without_the_path(store: Store, cafe: Business) -> None:
    cases: list[tuple[Callable[[], object], str]] = [
        (lambda: cafe.write("brand-brain", "x"), "^sample-cafe: brand-brain: cannot be saved: "),
        (lambda: cafe.write(f"{VOICE}/x", "x"), "cannot be saved: "),
        (lambda: cafe.read(f"{VOICE}/x"), "cannot be read: Not a directory"),
        (lambda: cafe.write("a" * 300, "x"), "cannot be saved: File name too long"),
        (Store(cafe.root / VOICE).names, "^the folder that holds all businesses cannot be read: Not a dir"),
        (lambda: Store(cafe.root / VOICE).create("x"), "^x: cannot be created: "),
    ]
    before = everything_in(store.root)
    for attempt, message in cases:
        with pytest.raises(StoreError, match=message) as caught:
            attempt()
        assert str(store.root) not in str(caught.value)
    assert everything_in(store.root) == before


def test_an_error_without_a_reason_does_not_show_its_text(cafe: Business, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*_: object) -> None:
        raise OSError("/secret/path")

    monkeypatch.setattr(os, "replace", fail)
    with pytest.raises(StoreError) as caught:
        cafe.write(VOICE, "new")
    assert str(caught.value) == f"sample-cafe: {VOICE}: cannot be saved: the file system refused"


def test_text_that_cannot_be_encoded_is_refused_before_anything_is_made(cafe: Business) -> None:
    before = everything_in(cafe.root)
    with pytest.raises(StoreError, match="characters that are not valid") as caught:
        cafe.write("new/draft.md", "private \ud800")
    assert "private" not in str(caught.value)
    assert everything_in(cafe.root) == before


@pytest.mark.parametrize("finished", [False, True])
def test_ctrl_c_during_a_write_passes_through(cafe: Business, monkeypatch: pytest.MonkeyPatch, finished: bool) -> None:
    real, before = os.replace, everything_in(cafe.root)

    def interrupt(source: Any, target: Any) -> None:
        if finished:
            real(source, target)
        raise KeyboardInterrupt

    monkeypatch.setattr(os, "replace", interrupt)
    with pytest.raises(KeyboardInterrupt):
        cafe.write(VOICE, "new")
    assert everything_in(cafe.root) == before
    assert (cafe.read(VOICE) == "new") == finished


def test_the_text_reaches_the_disk_before_the_old_file_is_replaced(
    cafe: Business, monkeypatch: pytest.MonkeyPatch
) -> None:
    fsync, replace, steps = os.fsync, os.replace, []

    def record_fsync(handle: int) -> None:
        steps.append(("fsync", os.fstat(handle).st_ino, os.fstat(handle).st_size))
        fsync(handle)

    def record_replace(source: Any, target: Any) -> None:
        steps.append(("replace", os.stat(source).st_ino, os.stat(source).st_size))
        replace(source, target)

    monkeypatch.setattr(os, "fsync", record_fsync)
    monkeypatch.setattr(os, "replace", record_replace)
    cafe.write(VOICE, "x" * 100)
    same_file = steps[0][1]
    assert steps == [("fsync", same_file, 100), ("replace", same_file, 100)]


@needs_permissions
@pytest.mark.parametrize("mode", [0o000, 0o400, 0o100])
def test_an_unreadable_store_is_not_an_empty_one(store: Store, cafe: Business, mode: int) -> None:
    attempts: list[Callable[[], object]] = [store.names]
    if mode != 0o100:  # with only permission to enter, one business can still be opened
        attempts.append(lambda: store.open("sample-cafe"))
    store.root.chmod(mode)
    try:
        for attempt in attempts:
            with pytest.raises(StoreError, match="^the folder that holds all businesses cannot be read: ") as caught:
                attempt()
            assert str(store.root) not in str(caught.value)
    finally:
        store.root.chmod(0o700)


@needs_permissions
def test_a_store_that_closes_during_listing_is_not_empty(
    store: Store, cafe: Business, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = os.listdir

    def close_after(folder: Any) -> list[str]:
        found = real(folder)
        store.root.chmod(0)
        return found

    monkeypatch.setattr(os, "listdir", close_after)
    try:
        with pytest.raises(StoreError, match="^the folder that holds all businesses cannot be read: "):
            store.names()
    finally:
        store.root.chmod(0o700)


@needs_permissions
def test_one_unreadable_business_is_only_skipped(store: Store, cafe: Business) -> None:
    closed = store.create("closed").root
    closed.chmod(0)
    try:
        assert store.names() == ["sample-cafe"]
    finally:
        closed.chmod(0o700)


def test_a_file_name_cannot_fake_a_message(cafe: Business) -> None:
    with pytest.raises(StoreError) as caught:
        cafe.read("x\nfake\x1b[2J/आवाज़.md")
    assert str(caught.value) == "sample-cafe: x\\nfake\\x1b[2J/आवाज़.md: does not exist"
