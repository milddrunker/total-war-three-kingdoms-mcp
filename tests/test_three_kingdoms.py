"""No game, real keyboard, game files, or network needed."""

from __future__ import annotations

import json
import runpy
import struct
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from total_war_three_kingdoms_mcp.three_kingdoms import ThreeKingdomsBridge

try:
    from lupa.lua51 import LuaRuntime
except ImportError:
    LuaRuntime = None

MOD = Path(__file__).resolve().parents[1] / "mods" / "three_kingdoms"
STATE = "strategy_3k_state.json"
REQUEST = "strategy_3k_request.txt"


class BridgeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.bridge = ThreeKingdomsBridge(self.folder)
        self.path = self.folder / STATE
        self.request = self.folder / REQUEST
        self.doc = {
            "protocol": "sg3k-1",
            "session": "12_33",
            "revision": 123,
            "timestamp": int(time.time()),
            "state": {
                "single_player": True,
                "player_turn": True,
                "pending_battle": False,
                "regions": [{"key": "city"}],
                "armies": [{"cqi": 9}],
                "research_idle": True,
                "research_cooldown": 0,
            },
        }

    def publish(self):
        self.path.write_text(json.dumps(self.doc), encoding="utf-8")

    def test_pack_is_reproducible_and_contains_only_the_script(self):
        raw = (MOD / "strategy_3k.pack").read_bytes()
        self.assertEqual(raw, runpy.run_path(str(MOD / "build_pack.py"))["build"]())
        magic, kind, count, deps, files, n, stamp = struct.unpack("<4s6I", raw[:28])
        self.assertEqual((magic, kind, count, deps, files, stamp), (b"PFH5", 3, 0, 0, 1, 0))
        self.assertEqual(struct.unpack("<IB", raw[28:33]), (len(raw) - 28 - n, 0))
        self.assertEqual(raw[33 : 28 + n], b"script\\campaign\\mod\\strategy_3k.lua\0")
        source = MOD / "script/campaign/mod/strategy_3k.lua"
        self.assertEqual(raw[28 + n :], source.read_bytes().replace(b"\r\n", b"\n"))

    def test_snapshot_guards(self):
        with self.assertRaisesRegex(RuntimeError, "Missing"):
            self.bridge.observe()
        self.doc["timestamp"] -= 120
        self.publish()
        with self.assertRaisesRegex(RuntimeError, "Stale"):
            self.bridge.observe()
        self.doc["state"]["single_player"] = False
        self.publish()
        with self.assertRaisesRegex(RuntimeError, "Invalid"):
            self.bridge.observe()

    def test_request_guards(self):
        self.publish()
        self.assertEqual(len(self.bridge.observe()["actions"]), 4)
        for name, args, rev in [
            ("end_turn", {"confirm": True}, 122),
            ("end_turn", {"confirm": 1}, 123),
            ("begin_research", {"key": "tech\nend_turn"}, 123),
            ("focus_region", {"region": "enemy_city"}, 123),
            ("focus_army", {"cqi": True}, 123),
            ("focus_army", {"cqi": 10}, 123),
            ("focus_army", {"cqi": 9, "other": 1}, 123),
            ("execute", {}, 123),
        ]:
            with self.subTest(name=name, args=args), self.assertRaises(ValueError):
                self.bridge.act(name, args, rev)
            self.assertFalse(self.request.exists())
        self.doc["state"]["pending_battle"] = True
        self.publish()
        self.assertEqual(self.bridge.observe()["actions"], {})
        with self.assertRaises(ValueError):
            self.bridge.act("end_turn", {"confirm": True}, 123)

    def test_mailbox_exclusivity_and_timeout(self):
        self.publish()
        self.request.write_bytes(b"other")
        with self.assertRaisesRegex(RuntimeError, "Another request"):
            self.bridge.act("focus_army", {"cqi": 9}, 123)
        self.assertEqual(self.request.read_bytes(), b"other")
        self.request.unlink()
        with (
            patch("total_war_three_kingdoms_mcp.three_kingdoms._ACK_SECONDS", 0),
            self.assertRaises(TimeoutError),
        ):
            self.bridge.act("focus_army", {"cqi": 9}, 123)
        self.assertFalse(self.request.exists())


# A deliberately small substitute for the 3K query/modify interfaces.
_FIXTURE = r"""
local opener = io.open
io.open = function(filename, mode)
    assert(filename == "strategy_3k_request.txt" or filename == "strategy_3k_state.json")
    return opener(test_directory .. "/" .. filename, mode)
end
local function api(t)
    return setmetatable({}, { __index = function(_, key)
        return function()
            if key == "is_null_interface" then return false end
            assert(t[key] ~= nil, "missing method: "..key)
            return t[key]
        end
    end })
end
local function list(value)
    return {num_items=function() return 1 end,
        item_at=function(_, i) assert(i == 0) return value end}
end
local place = api({logical_position_x=12, logical_position_y=23,
    display_position_x=12.5, display_position_y=23.5, generation_template_key="hero",
    action_points_remaining_percent=85})
local region = api({name="city", province_name="province", public_order=10,
    num_buildings=4, settlement=place, is_province_capital=true})
local army = api({command_queue_index=9, has_general=true, is_armed_citizenry=false,
    general_character=place, unit_list=list(1), active_stance="normal",
    upkeep=80, is_replenishing=false})
faction_data = {is_human=true, is_dead=false, name="test", treasury=200,
    projected_net_income=50, number_of_trade_routes=2,
    research_queue_idle=true, get_tech_research_cooldown=0,
    region_list=list(region), military_force_list=list(army)}
local faction = api(faction_data)
model_data = {local_faction=faction, is_multiplayer=false,
    world=api({whose_turn_is_it=faction}), pending_battle=api({is_active=false}),
    campaign_name="test_campaign", turn_number=2, season="summer",
    calendar_year=190, is_player_turn=true}
local model = api(model_data)
ended, focused, researched = 0, 0, 0
cm = {
    query_model=function() return model end,
    add_first_tick_callback=function(_, f) first=f end,
    repeat_callback=function(_, f) poll=f end,
    get_camera_position=function() return 0, 0, 4, 0, 1 end,
    set_camera_position=function(_, x, y, d)
        assert(x==12.5 and y==23.5 and d==4)
        focused=focused+1
    end,
    modify_scripting=function() return {
        end_turn=function() ended=ended+1 end
    } end,
    modify_model=function() return {
        get_modify_faction=function(_, f)
            assert(f == faction)
            return {begin_tech_research=function(_, key)
                researched=researched+1
                return key=="valid_tech"
            end}
        end
    } end
}
"""


@unittest.skipIf(LuaRuntime is None, "Optional integration test requires lupa.lua51")
class LuaCampaignTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.bridge = ThreeKingdomsBridge(self.folder)
        self.request = self.folder / REQUEST
        self.lua = LuaRuntime(unpack_returned_tuples=True)
        self.game = self.lua.globals()
        self.game.test_directory = str(self.folder)
        self.lua.execute(_FIXTURE)
        self.lua.execute((MOD / "script/campaign/mod/strategy_3k.lua").read_text(encoding="utf-8"))

    def test_multiplayer_never_starts(self):
        self.game.model_data.is_multiplayer = True
        self.game.first()
        self.assertIsNone(self.game.poll)
        self.assertFalse((self.folder / STATE).exists())

    def issue(self, name, args, *, change=False):
        revision = self.bridge.observe()["revision"]
        with ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(self.bridge.act, name, args, revision)
            for _ in range(150):
                if pending.done():
                    return pending.result()
                if self.request.exists() and self.request.read_bytes().endswith(b"\n"):
                    if change:
                        self.game.faction_data.treasury = 123
                    self.game.poll()
                    self.game.poll()  # Same command must never run twice.
                    break
                time.sleep(0.01)
            return pending.result(timeout=6)

    def test_lua_round_trip(self):
        self.game.first()
        first = self.bridge.observe()
        self.assertEqual(first["state"]["armies"][0]["cqi"], 9)
        self.assertEqual(first["state"]["regions"][0]["key"], "city")
        self.game.poll()
        self.assertEqual(self.bridge.observe()["revision"], first["revision"])
        self.assertTrue(self.issue("focus_army", {"cqi": 9})["ok"])
        self.assertTrue(self.issue("focus_region", {"region": "city"})["ok"])
        self.assertEqual(self.game.focused, 2)
        self.assertFalse(self.issue("begin_research", {"key": "unknown"})["ok"])
        self.assertTrue(self.issue("begin_research", {"key": "valid_tech"})["ok"])
        self.assertEqual(self.game.researched, 2)
        stale = self.issue("end_turn", {"confirm": True}, change=True)
        self.assertEqual(stale["status"], "stale_revision")
        self.assertEqual(self.game.ended, 0)
        self.assertTrue(self.issue("end_turn", {"confirm": True})["ok"])
        self.assertEqual(self.game.ended, 1)
        self.assertFalse(self.request.exists())

    def test_lua_rejects_expired_and_cross_session_commands(self):
        self.game.first()
        doc = self.bridge.observe()
        for sid, ttl in [(doc["session"], -10), ("111_1", 3)]:
            line = f"sg3k-1 {sid} {doc['revision']} {'a' * 24} {int(time.time()) + ttl} end_turn yes\n"
            self.request.write_bytes(line.encode("ascii"))
            self.game.poll()
            self.assertEqual(self.game.ended, 0)


if __name__ == "__main__":
    unittest.main()
