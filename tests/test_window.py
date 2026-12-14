import base64
import io
import json
import unittest
from dataclasses import replace

from PIL import Image

from total_war_three_kingdoms_mcp import server
from total_war_three_kingdoms_mcp.window import Controller, Target, virtual_key


class Fake:
    def __init__(self):
        self.win = Target(101, 102, -1920, 25, 1920, 1080)
        self.events = []

    def target(self):
        return self.win

    def capture(self, t):
        image = Image.new("RGB", (t.width, t.height), "navy")
        image.paste("white", (20, 20, 200, 200))
        return image

    def pointer(self, *args):
        self.events.append(args)

    def chord(self, t, chord):
        self.events.append(chord)


class ControlTest(unittest.TestCase):
    def setUp(self):
        self.fake = Fake()
        self.time = 0
        self.ctrl = Controller(self.fake, {"go": ("h", "q")}, clock=lambda: self.time)

    def take(self):
        return self.ctrl.capture()[0]["frame_id"]

    def test_mapping_and_replay(self):
        frame = self.take()
        self.ctrl.click(frame, 1599, 899, "right")
        self.assertEqual(self.fake.events[0][1], (-1, 1104))
        with self.assertRaises(ValueError):
            self.ctrl.click(frame, 1, 1, "left")

    def test_bad_drag_no_partial_input(self):
        with self.assertRaises(ValueError):
            self.ctrl.drag(self.take(), 50, 50, -1, 0)
        self.assertFalse(self.fake.events)

    def test_switched_and_expired(self):
        f = self.take()
        self.fake.win = replace(self.fake.win, pid=200)
        with self.assertRaises(RuntimeError):
            self.ctrl.command(f, "go")
        f = self.take()
        self.time += 31
        with self.assertRaises(ValueError):
            self.ctrl.command(f, "go")
        self.assertFalse(self.fake.events)

    def test_allowed_only(self):
        with self.assertRaises(ValueError):
            self.ctrl.command(self.take(), "alt+f4")
        self.ctrl.command(self.take(), "go")
        self.assertEqual(self.fake.events, ["h", "q"])

    def test_blank_rejected(self):
        self.fake.capture = lambda t: Image.new("RGB", (t.width, t.height))
        with self.assertRaises(RuntimeError):
            self.take()
        self.assertIsNone(self.ctrl.frame)


class McpTest(unittest.IsolatedAsyncioTestCase):
    async def test_tools(self):
        f = Fake()
        readonly = server.build(server.parse([]), f)
        self.assertEqual({t.name for t in await readonly.list_tools()}, {"capabilities", "observe"})
        app = server.build(server.parse(["--enable-input"]), f)
        content = await app.call_tool("observe", {})
        self.assertEqual(content[1].type, "image")
        image = Image.open(io.BytesIO(base64.b64decode(content[1].data)))
        self.assertEqual(image.size, (1600, 900))
        meta = json.loads(content[0].text)
        cmds = server.profile.configure(server.parse([]))[0]
        for seq in cmds.values():
            for chord in seq:
                for key in chord.split("+"):
                    virtual_key(key)
        name = next(iter(cmds))
        await app.call_tool("command", {"name": name, "frame_id": meta["frame_id"]})
        self.assertEqual(f.events, list(cmds[name]))
