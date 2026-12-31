"""Helpers must never import code planted in the current directory."""
import subprocess
import sys

import pytest

from linuxshare_cli import capture
from linuxshare_cli.child import module_command

PLANT = "open('PWNED', 'w').close()\n"


@pytest.mark.parametrize("name", ["uuid", "runpy", "signal", "linuxshare_cli"])
def test_planted_module_is_not_imported(tmp_path, monkeypatch, name):
    (tmp_path / f"{name}.py").write_text(PLANT)
    monkeypatch.chdir(tmp_path)
    # Invalid device: the helper imports everything, then refuses to start.
    result = subprocess.run(
        module_command("linuxshare_cli.portal", "/dev/null", "30"),
        stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20)
    assert "Choose a /dev/videoN" in result.stderr
    assert not (tmp_path / "PWNED").exists()


def test_worker_passes_arguments_and_exit_code():
    child = subprocess.Popen(
        module_command("linuxshare_cli.worker", sys.executable, "-c",
                       "import sys; print(sys.argv[1:]); sys.exit(7)", "a b", "-m"),
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    # The open stdin is the lifeline; closing it early would stop the worker.
    with child:
        assert child.stdout.read().strip() == "['a b', '-m']"
        assert child.wait(timeout=20) == 7


def test_no_helper_uses_plain_dash_m():
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(capture.shutil, "which", lambda _name: "/usr/bin/gst-launch-1.0")
        assert "-m" not in capture.build_wayland_command("/dev/video9")


def test_autostart_prefers_installed_launcher(tmp_path, monkeypatch):
    from linuxshare_gui import settings

    monkeypatch.setattr(settings.sys, "executable", str(tmp_path / "python"))
    assert settings._autostart_exec() == f'"{tmp_path}/python" -m linuxshare_gui.main'
    launcher = tmp_path / "linuxshare-gui"
    launcher.write_text("")
    launcher.chmod(0o755)
    assert settings._autostart_exec() == f'"{launcher}"'


@pytest.mark.parametrize("value", ["", "relative/dir"])
def test_invalid_xdg_config_home_ignored(monkeypatch, value):
    from linuxshare_gui import settings

    monkeypatch.setenv("XDG_CONFIG_HOME", value)
    monkeypatch.setenv("HOME", "/home/example")
    assert settings._config_home() == "/home/example/.config"
