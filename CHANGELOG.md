# Changelog

> 🧭 [osrs](./README.md) · [Features](./docs/FEATURES.md) · [Roadmap](./docs/ROADMAP.md) · [Tasks](./docs/TASKS.md) · **Changelog** · [Metrics](./docs/METRICS.md) <!-- nav -->

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

- Docker: the bot service runs with a read-only filesystem; only the project folder and `/tmp` are writable.

- CI: the dependency audit skips one Pillow advisory that only affects `ImageMath`, which this repo doesn't use and which has no fixed release yet. CI fails if `ImageMath` is ever used.
- CI: add PR and weekly full-history Semgrep/Gitleaks scans through the pinned shared security workflow.
- CI: pin GitHub Actions to commit SHAs, add a 7-day Dependabot cooldown, and set `no-new-privileges` on the bot service (SAST findings).

- CI: enforce the risk guard from the trusted base-branch workflow after bootstrap.

### Added

- CI: pull requests now run the shared risk guard check (`.github/workflows/risk-guard.yml`) (#80).
- Tests for `capture_screen` success/failure, `load_question_responses` edge cases, and `lookup_response` squashed-keyword branches (#97).
- Tests for the `bot.skills.fishing` loop and pause key handler (`tests/test_fishing_loop.py`).
- Tests for the `bot.skills.thieving` loop (`tests/test_thieving_loop.py`) (#95).
- `promo/spots.json`, the showcase standard ledger: every shipped feature from `docs/FEATURES.md` is listed, marked `visual: none` because the bot has no frontend.
- Tests for `bot.config`: validates shipped config sections, coordinate parsing, `load_config` missing-file behavior, and tmp-path relative loading (`tests/test_config.py`).
- Tests for `bot.core`: dedupes `load_config` import, verifies `__main__` flow calls `click_compass`, `check_and_zoom_in`, `Theft`, and swallows `RuntimeError` from `Theft` (`tests/test_core.py`) (#96).

### Security

- Pin `tqdm==4.70.1` (pulled in by `nltk`, which sets no lower bound) so installs and the dependency scanner get a patched version (#65).

### Added

- `StuckStateMonitor.recover()` takes a skill-specific `corrective_action` (fishing and thieving re-center the camera), and `record_activity(verified=...)` resets the stale-frame count only on a verified state change (#47). Live-game verification is still to be done by hand.
- `bot/health.py` `StuckStateMonitor`: tracks stale OCR chat frames, consecutive screen-capture failures, and loop idle time for `fishing.py`/`thieving.py`, and performs deterministic, logged recovery when a loop looks stuck.
- Tests for the above: `tests/test_health.py`, `tests/test_question_handler.py`, `tests/test_screen_processing.py` (including noisy-OCR-input fixtures).
- `bot/checkpoint.py` `CheckpointLogger`: periodic (default 60s) structured checkpoint log line for `fishing.py`/`thieving.py` (elapsed runtime, last action, idle time, `StuckStateMonitor` counters), plus a capped recent-action ring buffer that `summarize_failure()` dumps to an error-level log when an unhandled exception ends the loop. Covered by `tests/test_checkpoint.py`.

### Changed

- CI: repo-health shared kit pinned to `nitsuah/.github@a0df883` (was `7d3c243`), which no longer ships the stale `msgpack` advisory row.
- `pytest -c config/pytest.ini` now collects headless: `tests/conftest.py` stubs `pyautogui` when its import fails (it needs `DISPLAY` at import time). With a display (CI's `xvfb-run`, the Docker image) the real module is used. `flake8` is now in `requirements-dev.txt` so `make lint` works after a dev install.
- Agent instructions (`.github/copilot-instructions.md`) now require closing tracked work in the same PR: update `docs/TASKS.md`, `docs/ROADMAP.md` and this changelog before the last push, and confirm `git diff origin/main...HEAD --stat` includes them before merge; added `.github/pull_request_template.md` with a "Closes TASKS item(s)" checklist.
- **Python 3.12 everywhere** (P0 fix, #44): both Dockerfile stages, CI (#42) and `pyproject.toml` (`py312`) now use 3.12, restoring the Docker build that numpy 2.5.3 (#41, requires ≥3.12) had broken while Docker was still on 3.10 (flagged in #43). Supersedes the 3.10 pin below.
- Python dependencies pinned with a `pip-audit` CI signal (#38).
- Planning docs reset for 2027 (`pmo-ff`): completed roadmap/TASKS items condensed into FEATURES/CHANGELOG, open 2026 Q3/Q4 items carried into 2027 Q1, breadcrumb navigation + README docs index added.
- *(superseded by #44)* `Dockerfile` app stage pinned to `python:3.10-slim-bookworm` (was `3.11`), matching the deps stage, CI, and `pyproject.toml`; README now documents one supported Python version instead of two.
- `question_handler.py`: `lookup_response` now normalizes (lower-case, whitespace-collapsed) OCR text before comparing, and corrects the *cleaned* question instead of the raw OCR string, fixing a case-sensitivity bug that silently defeated exact-match lookups. `clean_question` now strips the "click here to continue" prompt boilerplate case- and whitespace-insensitively (was an exact string match) and `lookup_response` no longer raises if `questions.json` has a malformed `questions` value or entry.
- `screen_processing.py`: `capture_and_process_chat` no longer raises on Tesseract/OCR failures; it logs and returns an empty chat string so a transient OCR error can't crash a long-running loop. It now also returns an explicit `ocr_ok` flag (2026-09-09) so callers can distinguish an actual OCR failure from a legitimately empty chat region — both previously collapsed into `record_frame("")`, which reset the stuck-state monitor's capture-failure counter on every call and meant a persistent Tesseract failure could never trip `capture_failure_limit`.
- `fishing.py` / `thieving.py`: route an OCR failure to `health_monitor.record_capture_failure()` instead of `record_frame("")`; back off 1s and skip the rest of the loop iteration after `health_monitor.recover()` instead of immediately retrying the same capture path that was just declared stuck.
- `actions.py`: removed a redundant `time.sleep(60)` inside `fish_from_spot`'s normal-fishing path — it stacked with `Fish()`'s own loop-level `time.sleep(60)`, so each attempt actually waited ~120s instead of the intended ~60s.
- `question_handler.py`: `lookup_response` now validates that each entry's `question`/`keyword`/`answer` fields are actually strings before matching, instead of assuming so — a non-string value (a hand-edited `questions.json` can have one) would otherwise raise inside `normalize_for_match` and crash the loop. `lookup_response` also now guards against a `questions.json` whose root isn't a dict at all (a truthy list or string), not just against a missing/malformed `questions` key. New `squash_for_match` helper (whitespace fully removed, not just collapsed) is tried as a fallback so an OCR line break that splits a single word in two ("Runes\ncape") can still match the keyword "runescape".
- `screen_processing.py`: added explicit type hints (`Tuple[str, np.ndarray, bool]`) to `capture_and_process_chat`'s signature matching its actual 3-value return contract.

### Added (from initial release)

- Fishing automation loop (`fishing.py`): F1 pause/resume, 60-second poll interval, inventory-full detection via OCR chat parsing.
- Thieving automation loop (`thieving.py`): F1 pause/resume, coin-pouch flush, Onyx rare-item halt, randomized action delay (0.5–0.8 s).
- `click_with_variance` in `actions.py`: ±5-pixel random offset on every click to mimic human interaction.
- `screen_processing.py`: full-screen PIL `ImageGrab` capture, NumPy conversion, Tesseract OCR chat-region extraction, timestamped screenshot save.
- `question_handler.py`: JSON knowledge base loader, `clean_question`, `correct_text` (TextBlob spell-check, in development), exact-match and keyword-match `lookup_response`.
- `compass.py` / `click_compass`: clicks the in-game compass to reset camera to North.
- `camera.py` / `check_and_zoom_in` + `hold_up_arrow`: scroll-based zoom and up-arrow camera tilt.
- `recorder.py`: pynput-based mouse-click recorder that saves coordinates to CSV for config setup.
- INI-based configuration (`bot/config.ini`) for coordinates, constants, Tesseract path, and logging.
- Docker-based test and coverage workflow; CI pipeline (lint → xvfb pytest → pyinstaller artifact).
- Anti-bot Q&A knowledge base (`questions.json`, 131 entries).
- 100% test coverage across `camera.py`, `compass.py`, `utils.py` (4 test files, 25 test cases).

### Fixed

- `Dockerfile` CMD changed from `python main.py` to `python -m bot.core` to match the actual entrypoint.

## [0.1.0] - 2026-01-01

### Added

- Project initialization with core bot structure.
