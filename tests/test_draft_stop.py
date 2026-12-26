"""How `scout draft` stops: signals become exceptions, and a `claude` that won't stop is killed."""

import os
import signal
import sys
import threading
import time
from pathlib import Path

import pytest

from scout_amador.core.config import DraftConfig

SIGNALS = (signal.SIGTERM, signal.SIGHUP)
# A `claude` that ignores SIGTERM.
STUBBORN = """#!PYTHON
import os, pathlib, signal, time
signal.signal(signal.SIGTERM, signal.SIG_IGN)
pathlib.Path("pid.tmp").write_text(str(os.getpid()))
os.replace("pid.tmp", "pid.txt")
time.sleep(60)
"""


@pytest.fixture(autouse=True)
def default_signals():
    """Whatever runs pytest may ignore signals, and pytest inherits that."""
    before = {s: signal.getsignal(s) for s in (signal.SIGINT, *SIGNALS)}
    signal.signal(signal.SIGINT, signal.default_int_handler)
    for s in SIGNALS:
        signal.signal(s, signal.SIG_DFL)
    yield
    for s, handler in before.items():
        signal.signal(s, handler)


@pytest.mark.parametrize("sig", SIGNALS)
def test_a_signal_raises_once_and_the_handlers_come_back(sig):
    from scout_amador.pipeline.draft import exit_on_signals

    cleaned = False
    with pytest.raises(SystemExit) as stop, exit_on_signals():
        try:
            signal.raise_signal(sig)
        finally:
            for again in SIGNALS:  # none of these may cut the cleaning short
                signal.raise_signal(again)
            cleaned = True

    assert cleaned
    assert stop.value.code == 128 + sig
    assert [signal.getsignal(s) for s in SIGNALS] == [signal.SIG_DFL] * 2


def test_an_ignored_signal_stays_ignored():
    from scout_amador.pipeline.draft import exit_on_signals

    signal.signal(signal.SIGHUP, signal.SIG_IGN)  # as nohup does
    with exit_on_signals():
        signal.raise_signal(signal.SIGHUP)
    assert signal.getsignal(signal.SIGHUP) is signal.SIG_IGN


def test_held_signals_wait_for_the_end_and_the_first_one_decides():
    from scout_amador.pipeline.draft import exit_on_signals, hold_signals

    signal.signal(signal.SIGHUP, signal.SIG_IGN)  # as nohup does
    finished = False
    with pytest.raises(KeyboardInterrupt), exit_on_signals(), hold_signals():
        for s in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM):
            signal.raise_signal(s)
        finished = True

    assert finished
    assert signal.getsignal(signal.SIGINT) is signal.default_int_handler
    assert signal.getsignal(signal.SIGTERM) is signal.SIG_DFL
    assert signal.getsignal(signal.SIGHUP) is signal.SIG_IGN


def test_outside_the_main_thread_no_handler_is_set():
    from scout_amador.pipeline.draft import exit_on_signals

    seen = []

    def work():
        with exit_on_signals():
            seen.append(signal.getsignal(signal.SIGTERM))

    thread = threading.Thread(target=work)
    thread.start()
    thread.join()
    assert seen == [signal.SIG_DFL]


@pytest.mark.parametrize(("wait", "presses"), [(0.3, 1), (60, 2)], ids=["after-the-wait", "second-ctrl-c"])
def test_a_claude_that_ignores_sigterm_is_killed(tmp_path: Path, monkeypatch, wait, presses):
    from scout_amador.labels import drafting

    monkeypatch.setattr(drafting, "STOP_SECONDS", wait)
    script = tmp_path / "claude"
    script.write_text(STUBBORN.replace("PYTHON", sys.executable))
    script.chmod(0o755)
    pid_file = tmp_path / "pid.txt"
    config = DraftConfig(name="x", model="some-model", effort="low", max_budget_usd=1)

    def press_ctrl_c():
        deadline = time.monotonic() + 20
        while not pid_file.exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        for _ in range(presses):
            os.kill(os.getpid(), signal.SIGINT)
            time.sleep(1)  # past the quarter of a second that Popen itself waits after Ctrl+C

    presser = threading.Thread(target=press_ctrl_c)
    started = time.monotonic()
    presser.start()
    try:
        with pytest.raises(KeyboardInterrupt):
            drafting.run_claude(str(script), tmp_path, "text", config)
    finally:
        presser.join()

    assert time.monotonic() - started < 30
    with pytest.raises(ProcessLookupError):
        os.kill(int(pid_file.read_text()), 0)
