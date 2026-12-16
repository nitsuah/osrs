"""Tests for bot.core module."""
import runpy
import sys
from unittest.mock import MagicMock, patch

import pytest


@pytest.fixture(autouse=True)
def stub_platform_modules():
    """Stub winsound, keyboard, and pynput modules before importing bot.core."""
    for name in ("winsound", "keyboard", "pynput", "pynput.mouse", "pynput.keyboard"):
        sys.modules.setdefault(name, MagicMock(name=name))


def test_load_config_is_same_as_bot_config_load_config(stub_platform_modules):
    """bot.core.load_config is the same function object as bot.config.load_config."""
    import bot.config
    import bot.core

    assert bot.core.load_config is bot.config.load_config


def test_load_config_returns_shipped_sections(stub_platform_modules):
    """load_config returns the shipped config sections (coordinates, constants, etc.)."""
    import bot.core

    config = bot.core.load_config("config.ini")

    assert "coordinates" in config
    assert "constants" in config
    assert "logger" in config
    assert "tesseract" in config


def test_main_flow_calls_expected_functions(stub_platform_modules):
    """__main__ flow calls click_compass, check_and_zoom_in, and Theft with correct args."""
    mock_click_compass = MagicMock()
    mock_check_and_zoom_in = MagicMock()
    mock_theft_class = MagicMock()

    with patch.dict(
        "sys.modules",
        {
            "bot.compass": MagicMock(click_compass=mock_click_compass),
            "bot.camera": MagicMock(check_and_zoom_in=mock_check_and_zoom_in),
            "bot.skills.thieving": MagicMock(Theft=mock_theft_class),
        },
    ):
        for name in ("bot.core", "bot.config"):
            sys.modules.pop(name, None)

        runpy.run_module("bot.core", run_name="__main__")

    mock_click_compass.assert_called_once()
    args, _ = mock_click_compass.call_args
    assert args[0] == (1725, 44)

    mock_check_and_zoom_in.assert_called_once_with(50)

    mock_theft_class.assert_called_once()


def test_main_flow_swallows_theft_runtime_error(stub_platform_modules, caplog):
    """If Theft raises RuntimeError, __main__ logs and does not raise."""
    mock_click_compass = MagicMock()
    mock_check_and_zoom_in = MagicMock()
    mock_theft_class = MagicMock(side_effect=RuntimeError("theft failed"))

    with patch.dict(
        "sys.modules",
        {
            "bot.compass": MagicMock(click_compass=mock_click_compass),
            "bot.camera": MagicMock(check_and_zoom_in=mock_check_and_zoom_in),
            "bot.skills.thieving": MagicMock(Theft=mock_theft_class),
        },
    ):
        for name in ("bot.core", "bot.config"):
            sys.modules.pop(name, None)

        with caplog.at_level("INFO"):
            runpy.run_module("bot.core", run_name="__main__")

    assert "Error: theft failed" in caplog.text
