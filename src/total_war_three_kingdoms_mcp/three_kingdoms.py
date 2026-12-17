"""Local file protocol for the single-player Three Kingdoms campaign mod."""

from __future__ import annotations

import json
import os
import re
import secrets
import threading
import time
from pathlib import Path

# Campaign-only defaults. These are issued by the guarded Windows input layer.
COMMANDS: dict[str, tuple[str, ...]] = {
    "faction": ("1",),
    "court": ("2",),
    "diplomacy": ("3",),
    "reforms": ("4",),
    "spies": ("5",),
    "records": ("6",),
    "treasury": ("7",),
    "council": ("8",),
    "missions": ("ctrl+f1",),
    "characters": ("ctrl+f2",),
    "armies": ("ctrl+f3",),
    "territories": ("ctrl+f4",),
    "factions": ("ctrl+f5",),
    "issues": ("n",),
    "settlement_labels": ("ctrl+t",),
    "center_capital": ("home",),
    "back": ("esc",),
}
_STATE = "strategy_3k_state.json"
_MAILBOX = "strategy_3k_request.txt"
_LIMIT = 512 * 1024
_ACK_SECONDS = 5
_KEY = re.compile(r"[a-zA-Z0-9_.-]{1,160}")


def _actions(state: dict) -> dict:
    if state["player_turn"] is not True or state["pending_battle"] is not False:
        return {}
    choices = {"end_turn": {"confirm": True}}
    if state["regions"]:
        choices["focus_region"] = {"region": "key from regions"}
    if state["armies"]:
        choices["focus_army"] = {"cqi": "integer cqi from armies"}
    if state.get("research_idle") is True and state.get("research_cooldown") == 0:
        choices["begin_research"] = {"key": "known technology record key, not a display name"}
    return choices


def _encode_arg(state: dict, name: str, args: dict) -> str:
    spec = _actions(state).get(name)
    if not spec:
        raise ValueError("Unknown or currently unavailable action. Refresh observe().")
    if not isinstance(args, dict) or args.keys() != spec.keys():
        raise ValueError(f"Expected only {list(spec)}")
    if name == "end_turn":
        if args["confirm"] is not True:
            raise ValueError("end_turn requires explicit confirm=true")
        return "yes"
    if name == "focus_army":
        cqi = args["cqi"]
        if type(cqi) is not int or not any(a.get("cqi") == cqi for a in state["armies"]):
            raise ValueError("Use a local army cqi from observe()")
        return str(cqi)
    key = args["region"] if name == "focus_region" else args["key"]
    if not isinstance(key, str) or not _KEY.fullmatch(key):
        raise ValueError("Expected a single internal record key")
    if name == "focus_region" and not any(r.get("key") == key for r in state["regions"]):
        raise ValueError("Use an owned region from observe()")
    return key


class ThreeKingdomsBridge:
    """One outstanding command at a time, tied to one session and visible state."""

    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self._lock = threading.Lock()

    def _read(self) -> dict:
        path = self.folder / _STATE
        if path.is_symlink():
            raise RuntimeError("The Three Kingdoms snapshot must be a regular file")
        # The game replaces the contents in place. A read may catch a short write.
        for attempt in range(5):
            try:
                with path.open("rb") as f:
                    before = os.fstat(f.fileno())
                    data = f.read(_LIMIT + 1)
                    after = os.fstat(f.fileno())
                if len(data) > _LIMIT:
                    raise ValueError("Three Kingdoms snapshot exceeds 512 KiB")
                if (
                    before.st_mtime_ns == after.st_mtime_ns
                    and before.st_size == after.st_size == len(data)
                ):
                    doc = json.loads(data)
                    break
            except FileNotFoundError:
                raise RuntimeError(
                    f"Missing {_STATE}. Enable strategy_3k.pack, enter a single-player "
                    "campaign and set --bridge-dir to the directory containing the game EXE."
                ) from None
            except (json.JSONDecodeError, UnicodeError, PermissionError, RecursionError):
                pass
            if attempt == 4:
                raise RuntimeError("Cannot read a complete Three Kingdoms snapshot")
            time.sleep(0.025)
        try:
            state = doc["state"]
            valid = (
                doc["protocol"] == "sg3k-1"
                and type(doc["revision"]) is int
                and 0 < doc["revision"] < 2**53
                and type(doc["timestamp"]) is int
                and ("heartbeat" not in doc or type(doc["heartbeat"]) is int)
                and re.fullmatch(r"[0-9_]{1,40}", doc["session"])
                and state["single_player"] is True
                and type(state["player_turn"]) is bool
                and type(state["pending_battle"]) is bool
                and isinstance(state["regions"], list)
                and isinstance(state["armies"], list)
                and all(isinstance(x, dict) for x in state["regions"] + state["armies"])
            )
        except (KeyError, TypeError):
            valid = False
        if not valid:
            raise RuntimeError("Invalid or incompatible Three Kingdoms snapshot")
        # Heartbeat-capable packs refresh the file even on an idle map. Use
        # its host write time, keeping the original check for older packs.
        timestamp = after.st_mtime if "heartbeat" in doc else doc["timestamp"]
        if not -1 <= time.time() - timestamp <= 6:
            raise RuntimeError("Stale snapshot. Return to a live single-player campaign and refresh.")
        doc["timestamp"] = int(timestamp)
        return doc

    def observe(self) -> dict:
        doc = self._read()
        doc["actions"] = _actions(doc["state"])
        return doc

    def act(self, name: str, args: dict, revision: int) -> dict:
        with self._lock:
            doc = self._read()
            if type(revision) is not int or revision != doc["revision"]:
                raise ValueError("Stale revision. Refresh observe() before acting.")
            arg = _encode_arg(doc["state"], name, args)
            nonce = secrets.token_hex(12)
            expiry = int(time.time()) + _ACK_SECONDS
            request = (f"sg3k-1 {doc['session']} {revision} {nonce} {expiry} {name} {arg}\n").encode(
                "ascii"
            )
            path = self.folder / _MAILBOX
            try:
                stream = path.open("xb")
            except FileExistsError:
                raise RuntimeError(
                    "Another request exists. Wait for it to expire. If left by a crashed "
                    "client, close that client and the game before clearing the mailbox."
                ) from None
            try:
                with stream:
                    stream.write(request)
                deadline = time.monotonic() + _ACK_SECONDS
                while time.monotonic() < deadline:
                    time.sleep(0.08)
                    latest = self._read()
                    if latest["session"] != doc["session"]:
                        raise RuntimeError(
                            "Campaign changed. Action outcome unknown. Do not retry blindly."
                        )
                    receipt = latest.get("receipt")
                    if isinstance(receipt, dict) and receipt.get("nonce") == nonce:
                        return {
                            "ok": receipt.get("accepted") is True,
                            "status": receipt.get("status"),
                            "action": name,
                            "revision": latest["revision"],
                            "next": "Refresh observe() and verify the effect before another action.",
                        }
                raise TimeoutError(
                    "No game acknowledgement. Outcome unknown. Check the game before retrying."
                )
            finally:
                # Never clear a replacement or a request belonging to another process.
                try:
                    if not path.is_symlink():
                        with path.open("rb") as current:
                            own = current.read(len(request) + 1) == request
                        if own:
                            path.unlink()
                except FileNotFoundError:
                    pass
