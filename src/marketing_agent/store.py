"""Keeps each business in its own folder, `<root>/<slug>/`, and refuses any path that leaves it."""

import json
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any

from marketing_agent.resources import product_file
from marketing_agent.validate import config_problems

BRAIN_FILES = tuple(
    f"brand-brain/{name}.md"
    for name in (
        "profile",
        "offers",
        "icp",
        "voice",
        "channels",
        "goals",
        "competitors",
        "compliance",
        "customer-language",
        "content-pillars",
        "learnings",
    )
)
CONFIG = "config.json"
# The same rule as business.slug in config.schema.json
SLUG = re.compile(r"(?=.{1,40}\Z)[a-z0-9]+(-[a-z0-9]+)*")


class StoreError(Exception):
    """Something the owner can fix. The message never repeats a file's contents."""


class Business:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.slug = self.root.name

    def path(self, name: str) -> Path:
        """The real location of a file of this business, with every link followed."""
        try:
            target = (self.root / name).resolve()
        except (OSError, RuntimeError, ValueError):  # a link to itself, or a null byte
            raise StoreError(f"{self.slug}: that path cannot be used") from None
        if Path(name).is_absolute() or ".." in Path(name).parts or self.root not in target.parents:
            raise StoreError(f"{self.slug}: that path is outside the business's folder")
        return target

    def read(self, name: str) -> str:
        target = self.path(name)
        try:
            return target.read_bytes().decode("utf-8")
        except FileNotFoundError:
            raise StoreError(f"{self.slug}: {name}: does not exist") from None
        except (OSError, UnicodeDecodeError):
            raise StoreError(f"{self.slug}: {name}: cannot be read as text") from None

    def write(self, name: str, text: str) -> None:
        """Replaces the whole file in one step, so a reader never sees half of it."""
        target = self.path(name)
        # Any spelling counts: macOS treats CONFIG.JSON as the same file.
        if target.relative_to(self.root).as_posix().casefold() == CONFIG:
            self._parse_config(text)
        target.parent.mkdir(parents=True, exist_ok=True)
        handle, temporary = tempfile.mkstemp(prefix=".new-", dir=target.parent)
        try:
            with os.fdopen(handle, "wb") as file:
                file.write(text.encode("utf-8"))
                file.flush()
                os.fsync(file.fileno())
            os.replace(temporary, target)
        except BaseException:
            os.unlink(temporary)
            raise

    def config(self) -> dict[str, Any]:
        return self._parse_config(self.read(CONFIG))

    def _parse_config(self, text: str) -> dict[str, Any]:
        try:
            config: dict[str, Any] = json.loads(text)
        except (ValueError, RecursionError):
            raise StoreError(f"{self.slug}: {CONFIG}: is not valid JSON") from None
        if problems := config_problems(config, slug=self.slug):
            raise StoreError("\n".join(f"{self.slug}: {CONFIG}: {problem}" for problem in problems))
        return config


class Store:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def create(self, slug: str) -> Business:
        """Makes the Brand Brain with every fact unknown. config.json comes later, from the strategy."""
        folder = self._folder(slug)
        if os.path.lexists(folder):
            raise StoreError(f"{slug}: already exists")
        self.root.mkdir(parents=True, exist_ok=True)
        # Built under a name that is never listed, then renamed, so a half-made business is never visible.
        temporary = Path(tempfile.mkdtemp(prefix=".new-", dir=self.root))
        try:
            (temporary / "brand-brain").mkdir()
            for name in BRAIN_FILES:
                shutil.copyfile(product_file("brand-brain-template") / Path(name).name, temporary / name)
            os.rename(temporary, folder)
        except BaseException as error:
            shutil.rmtree(temporary, ignore_errors=True)
            if isinstance(error, OSError) and os.path.lexists(folder):  # someone else was faster
                raise StoreError(f"{slug}: already exists") from None
            raise
        return Business(folder)

    def names(self) -> list[str]:
        """The valid businesses. `open` says what is wrong with any other."""
        found = [entry.name for entry in self.root.iterdir()] if self.root.is_dir() else []
        return sorted(name for name in found if self._is_valid(name))

    def open(self, slug: str) -> Business:
        """Valid means a real folder with the 11 Brand Brain files, and a correct config.json if there is one."""
        folder = self._folder(slug)
        if folder.is_symlink() or not folder.is_dir():
            raise StoreError(f"{slug}: does not exist, or is not a real folder")
        business = Business(folder)
        for name in BRAIN_FILES:
            business.read(name)
        if os.path.lexists(folder / CONFIG):
            business.config()
        return business

    def _is_valid(self, name: str) -> bool:
        try:
            self.open(name)
        except StoreError:
            return False
        return True

    def _folder(self, slug: str) -> Path:
        if not SLUG.fullmatch(slug):
            raise StoreError("a business name uses a-z, 0-9 and single hyphens, with at most 40 characters")
        return self.root / slug
