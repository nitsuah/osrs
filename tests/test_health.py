"""Tests for runtime health monitoring and stuck-state recovery."""
from unittest.mock import patch

from bot.health import HealthConfig, StuckStateMonitor


class TestStuckStateMonitorFrames:
    """Test stale-OCR-frame detection."""

    def test_not_stuck_initially(self):
        monitor = StuckStateMonitor("test")
        assert monitor.is_stuck() is False

    def test_repeated_identical_frames_trigger_stuck(self):
        config = HealthConfig(stale_frame_limit=3, capture_failure_limit=100, max_idle_seconds=1000)
        monitor = StuckStateMonitor("test", config)

        for _ in range(2):
            monitor.record_frame("same text")
            assert monitor.is_stuck() is False

        monitor.record_frame("same text")
        assert monitor.is_stuck() is True

    def test_changing_frames_do_not_trigger_stuck(self):
        config = HealthConfig(stale_frame_limit=3, capture_failure_limit=100, max_idle_seconds=1000)
        monitor = StuckStateMonitor("test", config)

        for i in range(10):
            monitor.record_frame(f"frame {i}")
            assert monitor.is_stuck() is False

    def test_empty_frames_do_not_count_as_stale(self):
        config = HealthConfig(stale_frame_limit=2, capture_failure_limit=100, max_idle_seconds=1000)
        monitor = StuckStateMonitor("test", config)

        for _ in range(10):
            monitor.record_frame("")
            assert monitor.is_stuck() is False

    def test_activity_resets_stale_frame_count(self):
        config = HealthConfig(stale_frame_limit=3, capture_failure_limit=100, max_idle_seconds=1000)
        monitor = StuckStateMonitor("test", config)

        monitor.record_frame("same text")
        monitor.record_frame("same text")
        monitor.record_activity(verified=True)
        monitor.record_frame("same text")
        assert monitor.is_stuck() is False

    def test_unverified_activity_does_not_reset_stale_frame_count(self):
        config = HealthConfig(stale_frame_limit=3, capture_failure_limit=100, max_idle_seconds=1000)
        monitor = StuckStateMonitor("test", config)

        monitor.record_frame("same text")
        monitor.record_frame("same text")
        monitor.record_activity(verified=False)
        monitor.record_frame("same text")
        assert monitor.is_stuck() is True

    def test_empty_frame_resets_both_counters_after_stale_and_capture_failure(self):
        """Regression test: empty frame should reset stale-frame and capture-failure counters."""
        config = HealthConfig(stale_frame_limit=5, capture_failure_limit=3, max_idle_seconds=1000)
        monitor = StuckStateMonitor("test", config)

        # Build up stale frame count with repeated identical non-empty frames
        for _ in range(4):
            monitor.record_frame("stale text")
        assert monitor.stale_frame_count == 4
        assert monitor.is_stuck() is False

        # Add capture failures
        monitor.record_capture_failure()
        monitor.record_capture_failure()
        assert monitor.capture_failure_count == 2
        assert monitor.is_stuck() is False

        # Record an empty frame - should reset BOTH counters
        monitor.record_frame("")

        assert monitor.stale_frame_count == 0, "stale_frame_count should reset on empty frame"
        assert monitor.capture_failure_count == 0, "capture_failure_count should reset on empty frame"
        assert monitor.is_stuck() is False, "monitor should not be stuck after empty frame resets counters"

    def test_recover_with_corrective_action(self):
        config = HealthConfig(stale_frame_limit=1, capture_failure_limit=1, max_idle_seconds=1000)
        monitor = StuckStateMonitor("test", config)

        corrective_called = []

        def action():
            corrective_called.append(True)

        monitor.record_capture_failure()
        assert monitor.is_stuck() is True

        monitor.recover(corrective_action=action)

        assert monitor.is_stuck() is False
        assert monitor.recovery_count == 1
        assert corrective_called == [True]

    def test_recover_without_corrective_action(self):
        config = HealthConfig(stale_frame_limit=1, capture_failure_limit=1, max_idle_seconds=1000)
        monitor = StuckStateMonitor("test", config)

        monitor.record_capture_failure()
        assert monitor.is_stuck() is True

        monitor.recover()

        assert monitor.is_stuck() is False
        assert monitor.recovery_count == 1


class TestStuckStateMonitorCaptureFailures:
    """Test consecutive-capture-failure detection."""

    def test_repeated_capture_failures_trigger_stuck(self):
        config = HealthConfig(stale_frame_limit=1000, capture_failure_limit=3, max_idle_seconds=1000)
        monitor = StuckStateMonitor("test", config)

        for _ in range(2):
            monitor.record_capture_failure()
            assert monitor.is_stuck() is False

        monitor.record_capture_failure()
        assert monitor.is_stuck() is True

    def test_successful_frame_resets_capture_failures(self):
        config = HealthConfig(stale_frame_limit=1000, capture_failure_limit=3, max_idle_seconds=1000)
        monitor = StuckStateMonitor("test", config)

        monitor.record_capture_failure()
        monitor.record_capture_failure()
        monitor.record_frame("some text")
        monitor.record_capture_failure()
        assert monitor.is_stuck() is False


class TestStuckStateMonitorIdle:
    """Test idle-time detection."""

    def test_idle_beyond_limit_triggers_stuck(self):
        config = HealthConfig(stale_frame_limit=1000, capture_failure_limit=1000, max_idle_seconds=10)

        with patch("bot.health.time.monotonic", side_effect=[0.0, 20.0]):
            monitor = StuckStateMonitor("test", config)  # consumes t=0.0 as the initial activity time
            assert monitor.is_stuck() is True  # consumes t=20.0 while computing idle_seconds()

    def test_recent_activity_is_not_stuck(self):
        config = HealthConfig(stale_frame_limit=1000, capture_failure_limit=1000, max_idle_seconds=10)
        monitor = StuckStateMonitor("test", config)
        monitor.record_activity()
        assert monitor.is_stuck() is False


class TestStuckStateMonitorRecover:
    """Test deterministic recovery behavior."""

    def test_recover_resets_counters(self):
        config = HealthConfig(stale_frame_limit=1, capture_failure_limit=1, max_idle_seconds=1000)
        monitor = StuckStateMonitor("test", config)

        monitor.record_capture_failure()
        assert monitor.is_stuck() is True

        monitor.recover()

        assert monitor.is_stuck() is False
        assert monitor.recovery_count == 1

    def test_recover_increments_recovery_count(self):
        monitor = StuckStateMonitor("test")
        assert monitor.recovery_count == 0
        monitor.recover()
        monitor.recover()
        assert monitor.recovery_count == 2

    @patch("bot.health.logging")
    def test_recover_logs_a_warning(self, mock_logging):
        monitor = StuckStateMonitor("test")
        monitor.recover()
        assert mock_logging.warning.called

    @patch("bot.health.logging")
    def test_recover_when_corrective_action_raises(self, mock_logging):
        """A failed corrective action still resets counters and expired idle state."""
        config = HealthConfig(stale_frame_limit=2, capture_failure_limit=2, max_idle_seconds=10)

        # Constructor: t=0; pre-recovery stuck check: t=20; recovery log: t=21;
        # recovery refreshes _last_activity at t=22; post-recovery checks: t=22.5, 23.
        with patch("bot.health.time.monotonic", side_effect=[0.0, 20.0, 21.0, 22.0, 22.5, 23.0]):
            monitor = StuckStateMonitor("test", config)

            monitor.record_frame("stale text")
            monitor.record_frame("stale text")
            monitor.record_capture_failure()
            monitor.record_capture_failure()
            assert monitor.is_stuck() is True
            assert monitor.stale_frame_count == 2
            assert monitor.capture_failure_count == 2
            assert monitor.recovery_count == 0

            def failing_action():
                raise RuntimeError("camera recenter failed")

            monitor.recover(corrective_action=failing_action)

            assert mock_logging.error.called
            error_call = mock_logging.error.call_args[0]
            assert "Corrective action failed" in error_call[0]
            assert "camera recenter failed" in str(error_call[2])

            assert monitor.stale_frame_count == 0
            assert monitor.capture_failure_count == 0
            assert monitor.recovery_count == 1
            assert monitor.idle_seconds() < config.max_idle_seconds
            assert monitor.is_stuck() is False
