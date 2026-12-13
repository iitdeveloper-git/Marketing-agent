"""Keeps each business in its own folder, `<root>/<slug>/`, and refuses any path that leaves it."""

import contextlib
import errno
import json
import os
import re
import shutil
import stat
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
    """Something the owner can fix. The message never repeats a file's contents or a full path."""


class _StoreUnreadable(StoreError):
    """No business can be read. `names` must not take this for one bad business."""


def _reason(error: OSError) -> str:
    return error.strerror or "the file system refused"  # never str(error): it can hold the full path


def _shown(name: str) -> str:
    """Line breaks and terminal codes are escaped, so a file name cannot fake a message."""
    return "".join(c if c.isprintable() else c.encode("unicode_escape").decode("ascii") for c in name)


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
        target, label = self.path(name), f"{self.slug}: {_shown(name)}"
        irregular = StoreError(f"{label}: is not a regular file; replace it with a normal text file")
        try:
            # The file may have been swapped since path() looked: never wait for a pipe, never follow a new link.
            handle = os.open(target, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_NOCTTY)
            try:
                if not stat.S_ISREG(os.fstat(handle).st_mode):
                    raise irregular
                with open(handle, "rb", closefd=False) as file:
                    return file.read().decode("utf-8")
            finally:
                os.close(handle)
        except FileNotFoundError:
            raise StoreError(f"{label}: does not exist") from None
        except OSError as error:
            if error.errno in (errno.ENXIO, errno.EOPNOTSUPP):  # a socket cannot even be opened
                raise irregular from None
            raise StoreError(f"{label}: cannot be read: {_reason(error)}") from None
        except UnicodeDecodeError:
            raise StoreError(f"{label}: cannot be read as text; save it as UTF-8 text") from None

    def write(self, name: str, text: str) -> None:
        """Replaces the whole file in one step, so a reader never sees half of it."""
        target, label = self.path(name), f"{self.slug}: {_shown(name)}"
        # Also when config.json links to this file. Any spelling counts: macOS treats CONFIG.JSON as the same file.
        if str(target).casefold() == os.path.realpath(self.root / CONFIG).casefold():
            self._parse_config(text)
        try:
            data = text.encode("utf-8")
        except UnicodeEncodeError:
            problem = "the text has characters that are not valid; remove them and try again"
            raise StoreError(f"{label}: cannot be saved: {problem}") from None
        temporary = None
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            handle, temporary = tempfile.mkstemp(prefix=".new-", dir=target.parent)
            with os.fdopen(handle, "wb") as file:
                file.write(data)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temporary, target)
        except BaseException as error:
            if temporary:
                with contextlib.suppress(OSError):  # already renamed, or the disk fails here too
                    os.unlink(temporary)
            if isinstance(error, OSError):
                raise StoreError(f"{label}: cannot be saved: {_reason(error)}") from None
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
        temporary = None
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            # Built under a name that is never listed, then renamed, so a half-made business is never visible.
            temporary = Path(tempfile.mkdtemp(prefix=".new-", dir=self.root))
            (temporary / "brand-brain").mkdir()
            for name in BRAIN_FILES:
                shutil.copyfile(product_file("brand-brain-template") / Path(name).name, temporary / name)
            os.rename(temporary, folder)
        except BaseException as error:
            if temporary:
                shutil.rmtree(temporary, ignore_errors=True)
            if not isinstance(error, OSError):
                raise
            if os.path.lexists(folder):  # someone else was faster
                raise StoreError(f"{slug}: already exists") from None
            raise StoreError(f"{slug}: cannot be created: {_reason(error)}") from None
        return Business(folder)

    def names(self) -> list[str]:
        """The valid businesses. `open` says what is wrong with any other."""
        self._check_readable()  # first, because an unreadable store must not look like an empty one
        try:
            found = os.listdir(self.root)
        except FileNotFoundError:
            return []
        except OSError as error:
            raise self._unreadable(error) from None
        return sorted(name for name in found if self._is_valid(name))

    def open(self, slug: str) -> Business:
        """Valid means a real folder with the 11 Brand Brain files, and a correct config.json if there is one."""
        folder = self._folder(slug)
        self._check_readable()
        if folder.is_symlink() or not folder.is_dir():
            raise StoreError(f"{slug}: does not exist, or is not a real folder")
        business = Business(folder)
        for name in BRAIN_FILES:
            business.read(name)
        if os.path.lexists(folder / CONFIG):
            business.config()
        return business

    def _check_readable(self) -> None:
        try:
            os.stat(os.path.join(self.root, "."))  # the dot needs permission to enter, not only to see the folder
        except FileNotFoundError:
            pass
        except OSError as error:
            raise self._unreadable(error) from None

    def _unreadable(self, error: OSError) -> StoreError:
        return _StoreUnreadable(f"the folder that holds all businesses cannot be read: {_reason(error)}")

    def _is_valid(self, name: str) -> bool:
        try:
            self.open(name)
        except _StoreUnreadable:
            raise
        except StoreError:
            return False
        return True

    def _folder(self, slug: str) -> Path:
        if not SLUG.fullmatch(slug):
            raise StoreError("a business name uses a-z, 0-9 and single hyphens, with at most 40 characters")
        return self.root / slug
