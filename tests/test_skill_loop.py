"""Tests for the shared SkillLoop base class."""
import importlib
import sys
from unittest.mock import MagicMock, patch

import pytest


@pytest.fixture
def loop():
    """A SkillLoop whose capture, health and sleep are mocked."""
    for name in ("winsound", "keyboard", "pynput", "pynput.mouse", "pynput.keyboard"):
        sys.modules.setdefault(name, MagicMock(name=name))
    module = importlib.import_module("bot.skills.loop")

    class DemoLoop(module.SkillLoop):
        def __init__(self):
            super().__init__("demo", (0, 0, 100, 50), config={}, corrective_action=MagicMock())
            self.health_monitor = MagicMock()
            self.health_monitor.is_stuck.return_value = False
            self.checkpoint_logger = MagicMock()
            self.calls = []

        def perform_action(self, chat_text, click_counter):
            self.calls.append((chat_text, click_counter))
            return click_counter + 1

    keys = MagicMock()
    keys.is_pressed.return_value = False
    capture = MagicMock(return_value=("chat text", "image", True))
    with (
        patch.object(module, "keyboard", keys),
        patch.object(module, "winsound", MagicMock()),
        patch.object(module, "capture_screen", MagicMock(return_value=object())),
        patch.object(module, "capture_and_process_chat", capture),
        patch.object(module.time, "sleep", MagicMock()),
    ):
        demo = DemoLoop()
        demo.keys, demo.capture = keys, capture
        yield demo


def test_one_iteration_performs_one_action(loop):
    loop._main_iteration()
    assert loop.calls == [("chat text", 0)]
    assert loop.click_counter == 1
    loop.checkpoint_logger.record_action.assert_called_once_with("demo")
    loop.health_monitor.record_activity.assert_called_once_with(verified=False)


def test_paused_loop_does_nothing_until_f1(loop):
    loop.paused = True
    loop._main_iteration()
    assert loop.calls == []
    loop.health_monitor.record_activity.assert_called_once_with()
    loop.keys.is_pressed.return_value = True
    loop._main_iteration()
    assert loop.paused is False


def test_pausing_stops_the_same_iteration(loop):
    loop.keys.is_pressed.return_value = True
    loop._main_iteration()
    assert loop.paused is True
    assert loop.calls == []


def test_stuck_loop_recovers_instead_of_acting(loop):
    loop.health_monitor.is_stuck.return_value = True
    loop._main_iteration()
    loop.health_monitor.recover.assert_called_once_with(corrective_action=loop.corrective_action)
    assert loop.calls == []


def test_failed_capture_is_recorded(loop):
    loop.capture.return_value = ("", None, False)
    loop._main_iteration()
    loop.health_monitor.record_capture_failure.assert_called_once_with()
    assert loop.calls == []


def test_question_prompt_is_answered_before_acting(loop):
    loop.capture.return_value = ("Teleported: what is 2+2?", "image", True)
    thieving = MagicMock()
    with patch.dict(sys.modules, {"bot.skills.thieving": thieving}):
        loop._main_iteration()
    thieving.respond_to_question.assert_called_once_with("what is 2+2?", "image")
    # An answer is only an attempt: the same prompt again must still count as stale.
    loop.health_monitor.record_activity.assert_called_once_with(verified=False)
    assert loop.calls == []


def test_run_logs_a_failure_and_raises(loop):
    loop.perform_action = MagicMock(side_effect=RuntimeError("boom"))
    with pytest.raises(RuntimeError):
        loop.run()
    loop.checkpoint_logger.summarize_failure.assert_called_once()
