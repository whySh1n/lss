"""Output-size cap, even dimensions and CLI window selection."""

from unittest import mock

import pytest

from linuxshare_cli import capture as cap
from linuxshare_cli import main as cli
from linuxshare_cli.portal import pipeline

FOUR_K = cap.Display("DP-1", 3840, 2160, primary=True)


def _vf(cmd):
    return cmd[cmd.index("-vf") + 1]


def test_x11_caps_height_and_keeps_dimensions_even():
    cmd = cap.build_x11_command("/dev/video9", FOUR_K, 30, ":0")
    assert _vf(cmd) == "scale=-2:trunc(min(ih\\,1080)/2)*2"
    # Filters must come after the input and before the output device.
    assert cmd.index("-i") < cmd.index("-vf") < cmd.index("/dev/video9")


def test_x11_native_size_still_rounds_odd_windows_to_even():
    cmd = cap.build_x11_command("/dev/video9", None, 30, ":0", "77", max_height=0)
    assert _vf(cmd) == "scale=-2:trunc(ih/2)*2"


@pytest.mark.parametrize("height", [-1, 1, 143, 4321, "1080", 1080.0])
def test_invalid_max_height_rejected(height):
    with pytest.raises(cap.CaptureError):
        cap.build_x11_command("/dev/video9", FOUR_K, 30, ":0", max_height=height)


def test_wayland_pipeline_downscales_only_when_capped():
    capped = pipeline("/dev/video9", 30, 3, 42, None, 720)
    assert "videoscale" in capped
    assert any("pixel-aspect-ratio=1/1,height=[1,720]" in a for a in capped)
    native = pipeline("/dev/video9", 30, 3, 42, None, 0)
    assert not any("height=" in a for a in native)


def test_wayland_rejects_window_id():
    with pytest.raises(cap.CaptureError):
        cap.build_capture_command("wayland", "/dev/video9", window_id="5")


def _run_cli(argv, session_type="x11"):
    with (
        mock.patch.object(cli.cap, "detect_session_type", return_value=session_type),
        mock.patch.object(cli.deps, "check_dependencies", return_value=[]),
        mock.patch.object(cli.deps, "missing_required", return_value=[]),
        mock.patch.object(cli.v4l2, "is_module_loaded", return_value=True),
        mock.patch.object(cli.v4l2, "pick_device", return_value="/dev/video9"),
        mock.patch.object(cli.cap, "list_displays_x11", return_value=[FOUR_K]),
        mock.patch.object(cli.cap, "CaptureSession") as session,
    ):
        session.return_value.start.side_effect = cap.CaptureError("stop here")
        code = cli.run(argv)
    return code, session


def test_cli_passes_window_and_max_height():
    _, session = _run_cli(["--window", "4242", "--max-height", "720"])
    kwargs = session.call_args.kwargs
    assert kwargs["window_id"] == "4242" and kwargs["max_height"] == 720
    assert kwargs["display"] is None


def test_cli_window_requires_x11():
    code, session = _run_cli(["--window", "4242"], session_type="wayland")
    assert code == 1
    session.assert_not_called()


@pytest.mark.parametrize(
    "argv", [["--max-height", "50"], ["--window", "1", "--display", "DP-1"]]
)
def test_cli_rejects_bad_combinations(argv):
    with pytest.raises(SystemExit):
        cli.run(argv)
