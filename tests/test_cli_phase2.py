from typer.testing import CliRunner
from sc401_pipeline.cli import app

runner = CliRunner()


def test_cli_help_includes_phase2_commands() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "build-scale" in result.stdout
    assert "train-baseline" in result.stdout
