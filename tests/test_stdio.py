"""Protocol-level check. Starts the installed package, never a game."""

import sys
import unittest

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


class StdioTest(unittest.IsolatedAsyncioTestCase):
    async def test_discovery_readonly(self):
        parameters = StdioServerParameters(
            command=sys.executable, args=["-m", "total_war_three_kingdoms_mcp"]
        )
        async with stdio_client(parameters) as streams, ClientSession(*streams) as session:
            result = await session.initialize()
            self.assertEqual(result.serverInfo.name, "total-war-three-kingdoms-mcp")
            listing = await session.list_tools()
            self.assertEqual({t.name for t in listing.tools}, {"observe", "capabilities"})
            check = await session.call_tool("capabilities", {})
            self.assertFalse(check.isError)
            self.assertIs(check.structuredContent["input"], False)
