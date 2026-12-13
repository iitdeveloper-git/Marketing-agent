import pytest

from marketing_agent import __version__
from marketing_agent.cli import main


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as stopped:
        main(["--version"])
    assert stopped.value.code == 0
    assert __version__ in capsys.readouterr().out


def test_help_is_shown_without_arguments(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 0
    assert "usage: mat" in capsys.readouterr().out


@pytest.mark.parametrize("arguments", [[], ["--help"]])
def test_help_ends_by_pointing_to_the_readme(
    arguments: list[str], capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("COLUMNS", "80")
    code: str | int | None
    try:
        code = main(arguments)
    except SystemExit as stopped:  # argparse exits by itself for --help
        code = stopped.code
    assert code == 0
    assert capsys.readouterr().out.strip().splitlines()[-1] == "New here? See the README for getting started."
