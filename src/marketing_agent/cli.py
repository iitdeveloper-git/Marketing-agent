"""The `mat` command. Product commands are added by the Milestone 1 tasks."""

import argparse
from collections.abc import Sequence

from marketing_agent import __version__


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="mat", description="Marketing Agent", epilog="New here? See the README for getting started."
    )
    parser.add_argument("--version", action="version", version=f"mat {__version__}")
    parser.parse_args(argv)
    parser.print_help()
    return 0
