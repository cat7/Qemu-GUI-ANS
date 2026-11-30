"""Talk to a running emulator over its control connection (QMP): whether it
runs, where the front keyswitch is, turn the key, press the reset button.

Each machine is started with ``-qmp tcp:127.0.0.1:PORT`` (command.py), so
this works whatever window QEMU shows and also for a run started in
Terminal.
"""

from __future__ import annotations

import json
import socket

TIMEOUT = 2.0


class QMPError(Exception):
    """The emulator could not be reached, or it refused the request."""


def _command(f, msg: dict):
    f.write(json.dumps(msg) + "\n")
    f.flush()
    while True:
        line = f.readline()
        if not line:
            raise QMPError("The emulator closed the connection.")
        reply = json.loads(line)
        if "event" in reply:
            continue
        if "error" in reply:
            raise QMPError(reply["error"].get("desc", "The emulator refused it."))
        return reply.get("return")


def execute_many(port: int, commands: list, timeout: float = TIMEOUT) -> list:
    """Run QMP commands ``[(name, arguments or None), ...]`` on one
    connection; returns their results in order."""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout) as s:
            f = s.makefile("rw", encoding="utf-8", newline="\n")
            greeting = json.loads(f.readline() or "{}")
            if "QMP" not in greeting:
                raise QMPError("Something else answers on that port.")
            _command(f, {"execute": "qmp_capabilities"})
            out = []
            for name, arguments in commands:
                msg = {"execute": name}
                if arguments:
                    msg["arguments"] = arguments
                out.append(_command(f, msg))
            return out
    except (OSError, ValueError) as e:
        raise QMPError(f"The emulator cannot be reached ({e}).") from e


def execute(port: int, command: str, arguments: dict | None = None, timeout: float = TIMEOUT):
    return execute_many(port, [(command, arguments)], timeout)[0]


MACHINE_PATH = "/machine"


def status(port: int, timeout: float = TIMEOUT) -> dict:
    """``{"status": "running" | "paused" | ..., "keyswitch": "normal" | ...}``."""
    st, key = execute_many(port, [("query-status", None),
                                  ("qom-get", {"path": MACHINE_PATH, "property": "keyswitch"})],
                           timeout)
    return {"status": (st or {}).get("status", ""), "keyswitch": key}


def set_keyswitch(port: int, position: str) -> None:
    """Turn the front key while the machine runs."""
    execute(port, "qom-set", {"path": MACHINE_PATH, "property": "keyswitch", "value": position})


def reset(port: int) -> None:
    """The front-panel reset button."""
    execute(port, "system_reset")


# US keyboard: character -> (QEMU key code, shift held)
_PLAIN = {" ": "spc", ",": "comma", ".": "dot", "/": "slash", "\\": "backslash",
          "-": "minus", "=": "equal", ";": "semicolon", "'": "apostrophe",
          "[": "bracket_left", "]": "bracket_right", "`": "grave_accent", "\n": "ret"}
_SHIFTED = {"?": "slash", ":": "semicolon", '"': "apostrophe", "!": "1", "@": "2", "#": "3",
            "$": "4", "%": "5", "^": "6", "&": "7", "*": "8", "(": "9", ")": "0",
            "_": "minus", "+": "equal", "<": "comma", ">": "dot", "{": "bracket_left",
            "}": "bracket_right", "|": "backslash", "~": "grave_accent"}


def key_for(ch: str):
    """(key code, shift) for one character, or None if it cannot be typed."""
    if "a" <= ch <= "z" or "0" <= ch <= "9":
        return ch, False
    if "A" <= ch <= "Z":
        return ch.lower(), True
    if ch in _PLAIN:
        return _PLAIN[ch], False
    if ch in _SHIFTED:
        return _SHIFTED[ch], True
    return None


def type_text(port: int, text: str, char_delay: float = 0.12, line_pause: float = 6.0,
              stop=None) -> None:
    """Type *text* on the machine's keyboard, Return after each line, then wait
    *line_pause* seconds so the firmware finishes the line. *stop()* ends it early."""
    import time
    lines = [ln.rstrip() for ln in text.replace("\r", "").split("\n")]
    lines = [ln for ln in lines if ln.strip()]
    for ln in lines:
        bad = [c for c in ln if key_for(c) is None]
        if bad:
            raise QMPError(f"Cannot type {''.join(sorted(set(bad)))!r}.")
    for i, ln in enumerate(lines):
        for ch in ln + "\n":
            if stop and stop():
                return
            code, shift = key_for(ch)
            keys = ([{"type": "qcode", "data": "shift"}] if shift else []) + \
                   [{"type": "qcode", "data": code}]
            execute(port, "send-key", {"keys": keys})
            time.sleep(char_delay)
        if i + 1 < len(lines):
            time.sleep(line_pause)


def ctrl_alt_del(port: int) -> None:
    """Ctrl+Alt+Del on the keyboard, for Windows NT's logon."""
    execute(port, "send-key", {"keys": [{"type": "qcode", "data": k}
                                        for k in ("ctrl", "alt", "delete")]})


CAPS_LOCK_MS = 25000


def hold_key(port: int, key: str, ms: int, timeout: float = TIMEOUT) -> None:
    """Press *key* and let QEMU release it *ms* milliseconds later."""
    execute(port, "send-key", {"keys": [{"type": "qcode", "data": key}], "hold-time": int(ms)},
            timeout=timeout)


def hold_caps_lock_at_start(port: int, wait: float = 15.0, ms: int = CAPS_LOCK_MS) -> bool:
    """Hold Caps Lock from as soon as the emulator answers on *port*: the
    Copland boot command starts Copland only when Caps Lock is down, and the
    hold has to outlast the ROM's keyboard reset (about 25 seconds)."""
    import time
    end = time.time() + wait
    while time.time() < end:
        try:
            hold_key(port, "caps_lock", ms, timeout=1.0)
            return True
        except QMPError:
            time.sleep(0.2)
    return False


STATUS_LABELS = {"running": "Running", "paused": "Paused", "shutdown": "Shut down",
                 "prelaunch": "Starting", "inmigrate": "Starting", "internal-error": "Stopped (error)",
                 "guest-panicked": "Stopped (panic)"}


def status_label(status: str) -> str:
    return STATUS_LABELS.get(status, status.capitalize() if status else "")
