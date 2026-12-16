"""Tests for the bot.skills.thieving loop (Theft) and its pause key handler."""
import configparser
import importlib
import sys
from unittest.mock import MagicMock, patch

import pytest

CHAT_IMAGE = object()


def _config() -> configparser.ConfigParser:
    cfg = configparser.ConfigParser(inline_comment_prefixes=None)
    cfg.read_dict(
        {
            "coordinates": {
                "chat_region": "0,0,100,50 # comment",
                "inventory_slot_1": "10,20",
                "inventory_slot_2": "30,40",
                "stall_position": "100,200",
                "fish_spot_1": "300,400",
            }
        }
    )
    return cfg


@pytest.fixture
def thieving():
    """Import bot.skills.thieving with platform modules stubbed and collaborators mocked."""
    for name in ("winsound", "keyboard", "pynput", "pynput.mouse", "pynput.keyboard"):
        sys.modules.setdefault(name, MagicMock(name=name))
    for name in ("bot.skills.thieving", "bot.skills.actions"):
        sys.modules.pop(name, None)
    with patch("bot.config.load_config", return_value=_config()):
        module = importlib.import_module("bot.skills.thieving")

    module.real_handle_user_input = module.handle_user_input
    saved = (module.RUNNING, module.PAUSE_THIEVING, module.CLICK_COUNTER)

    module.health_monitor = MagicMock(name="health_monitor")
    module.health_monitor.is_stuck.return_value = False
    module.checkpoint_logger = MagicMock(name="checkpoint_logger")
    module.capture_screen = MagicMock(name="capture_screen", return_value=object())
    module.capture_and_process_chat = MagicMock(
        name="capture_and_process_chat", return_value=("chat text", CHAT_IMAGE, True)
    )
    module.thieve_from_stall = MagicMock(name="thieve_from_stall", return_value=7)
    module.respond_to_question = MagicMock(name="respond_to_question")
    module.handle_user_input = MagicMock(name="handle_user_input")

    module.RUNNING = True
    module.PAUSE_THIEVING = False
    module.CLICK_COUNTER = 0

    def stop_after_one_iteration(_seconds):
        module.RUNNING = False

    sleep = MagicMock(side_effect=stop_after_one_iteration)
    with patch.object(module.time, "sleep", sleep):
        module.sleep_mock = sleep
        yield module

    module.RUNNING, module.PAUSE_THIEVING, module.CLICK_COUNTER = saved
    for name in ("bot.skills.thieving", "bot.skills.actions"):
        sys.modules.pop(name, None)


def test_stuck_monitor_recovers_and_skips_capture(thieving):
    thieving.health_monitor.is_stuck.return_value = True
    thieving.Theft()
    thieving.health_monitor.recover.assert_called_once_with(corrective_action=thieving._recenter_camera)
    thieving.capture_screen.assert_not_called()


def test_missing_screen_records_capture_failure(thieving):
    thieving.capture_screen.return_value = None
    thieving.Theft()
    thieving.health_monitor.record_capture_failure.assert_called_once_with()
    thieving.thieve_from_stall.assert_not_called()


def test_failed_ocr_records_capture_failure(thieving):
    thieving.capture_and_process_chat.return_value = ("text", CHAT_IMAGE, False)
    thieving.Theft()
    thieving.health_monitor.record_capture_failure.assert_called_once_with()
    thieving.thieve_from_stall.assert_not_called()


def test_normal_chat_thieves_and_sleeps_random(thieving):
    thieving.capture_and_process_chat.return_value = ("You steal from the stall", CHAT_IMAGE, True)
    thieving.Theft()
    thieving.thieve_from_stall.assert_called_once_with("You steal from the stall", 0)
    assert thieving.CLICK_COUNTER == 7
    thieving.checkpoint_logger.record_action.assert_called_once_with("thieve_from_stall")
    thieving.health_monitor.record_activity.assert_called_once_with(verified=False)


def test_teleport_question_is_answered_with_text_after_colon(thieving):
    thieving.capture_and_process_chat.return_value = (
        "You have been teleported: What is 2+2?",
        CHAT_IMAGE,
        True,
    )
    thieving.Theft()
    thieving.respond_to_question.assert_called_once_with("What is 2+2?", CHAT_IMAGE)
    thieving.health_monitor.record_activity.assert_called_once_with(verified=True)
    thieving.thieve_from_stall.assert_not_called()


def test_teleport_without_colon_passes_whole_stripped_text(thieving):
    thieving.capture_and_process_chat.return_value = ("  You were teleported  ", CHAT_IMAGE, True)
    thieving.Theft()
    thieving.respond_to_question.assert_called_once_with("You were teleported", CHAT_IMAGE)
    thieving.thieve_from_stall.assert_not_called()


def test_paused_loop_sleeps_and_never_captures(thieving):
    thieving.PAUSE_THIEVING = True
    thieving.Theft()
    thieving.sleep_mock.assert_called_once_with(1)
    thieving.handle_user_input.assert_called_once_with()
    thieving.capture_screen.assert_not_called()


def test_capture_exception_is_summarized_and_reraised(thieving):
    boom = RuntimeError("capture exploded")
    thieving.capture_screen.side_effect = boom
    with pytest.raises(RuntimeError, match="capture exploded"):
        thieving.Theft()
    thieving.checkpoint_logger.summarize_failure.assert_called_once_with(boom, thieving.health_monitor)
