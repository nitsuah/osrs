"""Shared main loop for skill bots: pausing, stuck recovery, chat capture and question prompts."""
import logging
import random
import time
from abc import ABC, abstractmethod
from collections.abc import Callable

import keyboard
import winsound

from bot.checkpoint import CheckpointLogger
from bot.health import StuckStateMonitor
from bot.skills.screen_processing import capture_and_process_chat, capture_screen


class SkillLoop(ABC):
    """Runs one skill. Subclasses only implement `perform_action`."""

    action_delay = 60.0  # seconds to wait after each action

    def __init__(
        self,
        name: str,
        chat_region: tuple[int, ...],
        config,
        corrective_action: Callable[[], None] | None = None,
    ) -> None:
        self.name = name
        self.chat_region = chat_region
        self.config = config
        self.corrective_action = corrective_action
        self.running = True
        self.paused = False
        self.click_counter = 0
        self.health_monitor = StuckStateMonitor(name)
        self.checkpoint_logger = CheckpointLogger(name)

    @abstractmethod
    def perform_action(self, chat_text: str, click_counter: int) -> int:
        """Do one skill action and return the new click counter."""

    def handle_user_input(self) -> None:
        """F1 toggles the pause."""
        if keyboard.is_pressed("f1"):
            winsound.Beep(1000, 500)
            self.paused = not self.paused
            time.sleep(1)

    def answer_question(self, chat_text: str, chat_image) -> None:
        # Imported here because the thieving module will itself use this loop.
        from bot.skills.thieving import respond_to_question

        question = chat_text.split(":", 1)[1] if ":" in chat_text else chat_text
        respond_to_question(question.strip(), chat_image)

    def run(self) -> None:
        logging.info("Starting the %s bot...", self.name)
        try:
            while self.running:
                self._main_iteration()
        except Exception as exc:
            self.checkpoint_logger.summarize_failure(exc, self.health_monitor)
            raise

    def _main_iteration(self) -> None:
        self.checkpoint_logger.checkpoint(self.health_monitor)
        if self.paused:
            time.sleep(1)
            self.health_monitor.record_activity()  # paused time is not idle time
            self.handle_user_input()
            return
        self.handle_user_input()
        if self.paused:
            return

        if self.health_monitor.is_stuck():
            self.health_monitor.recover(corrective_action=self.corrective_action)
            time.sleep(1)  # let the screen settle before capturing again
            return

        screen = capture_screen()
        chat_text, chat_image, ocr_ok = ("", None, False)
        if screen is not None:
            chat_text, chat_image, ocr_ok = capture_and_process_chat(screen, self.chat_region)
        if not ocr_ok:
            self.health_monitor.record_capture_failure()
            time.sleep(0.5)
            return
        self.health_monitor.record_frame(chat_text)

        if "teleported" in chat_text.lower():
            self.answer_question(chat_text, chat_image)
            self.checkpoint_logger.record_action("respond_to_question")
            self.health_monitor.record_activity(verified=False)
            time.sleep(random.uniform(0.5, 0.8))
            return

        self.click_counter = self.perform_action(chat_text, self.click_counter)
        self.checkpoint_logger.record_action(self.name)
        self.health_monitor.record_activity(verified=False)
        time.sleep(self.action_delay)
