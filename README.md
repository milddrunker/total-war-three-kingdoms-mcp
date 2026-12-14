# Total War: THREE KINGDOMS · MCP

**English** · [简体中文](README.zh-CN.md)

A Lua campaign mod gives an MCP client access to your faction's treasury, regions and armies. The client can focus the camera, request research or end a turn. It can also use screenshots and foreground controls.

> **Experimental 0.1.0 · Offline single player.** Tested with an MCP client and simulated game data. Compatibility with a running game and unattended play remain unverified.

## Install on Windows

You need your own copy of the game, an MCP client, Git and Python 3.11 or later. Tests used Python 3.12. Run these commands in PowerShell.

~~~powershell
git clone https://github.com/milddrunker/total-war-three-kingdoms-mcp.git
cd total-war-three-kingdoms-mcp
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\python.exe -m total_war_three_kingdoms_mcp --help
~~~

## Prepare the game

1. Close the game, copy [strategy_3k.pack](mods/three_kingdoms/strategy_3k.pack) to its `data` directory and enable the mod in the launcher. You can also [rebuild the pack](mods/three_kingdoms/build_pack.py) from the included [Lua source](mods/three_kingdoms/script/campaign/mod/strategy_3k.lua).
2. Load a single-player campaign. On your turn, find the folder where `strategy_3k_state.json` updates. It is usually next to `Three_Kingdoms.exe`. Set `--bridge-dir` to this trusted, writable folder. For screen controls alone, omit the flag and path.

## Connect an MCP client

Choose one configuration below. Replace the sample paths with absolute paths on your PC. The client starts the server over standard input and output (stdio). The server waits for MCP messages and has no dashboard.

### Codex (TOML)

Add this section to your existing MCP configuration.

~~~toml
[mcp_servers."total-war-three-kingdoms-mcp"]
command = "D:/Games/total-war-three-kingdoms-mcp/.venv/Scripts/python.exe"
args = ["-m", "total_war_three_kingdoms_mcp", "--bridge-dir", "D:/SteamLibrary/steamapps/common/Total War THREE KINGDOMS"]
~~~

### JSON clients

If your client uses [mcpServers](examples/mcp.json), merge this entry into the existing object.

~~~json
{
  "mcpServers": {
    "total-war-three-kingdoms-mcp": {
      "command": "D:/Games/total-war-three-kingdoms-mcp/.venv/Scripts/python.exe",
      "args": [
        "-m",
        "total_war_three_kingdoms_mcp",
        "--bridge-dir",
        "D:/SteamLibrary/steamapps/common/Total War THREE KINGDOMS"
      ]
    }
  }
}
~~~

## Verify before enabling actions

The server starts **read-only**. Call `capabilities()` and `observe()`. Check that the game and session match what you see. To allow actions, append `"--enable-input"` to the `args` array and restart the server. Remove that flag and restart to return to read-only mode.

Call `observe()` again after restarting. Each screenshot comes with a single-use `frame_id` that expires after 30 seconds. A new observation invalidates the previous ID. Use the latest ID for each input and observe again to check the result.

Compare `data.state.faction` and `data.state.treasury` with the game. When `focus_region` appears in `data.actions`, use a region key from `data.state.regions` and the current `data.revision` to request a camera move. Observe again to check the location.

| Tool | What it does |
| --- | --- |
| `command(name, frame_id)` | Sends a named shortcut from `capabilities()`. Use the game's default bindings. |
| `click(x, y, frame_id, button)` | Clicks with `left` or `right` in the returned image. The origin is the top-left pixel. |
| `drag(x, y, end_x, end_y, frame_id)` | Drags the left mouse button between two image coordinates. |

With the data source configured, `observe(screen=false)` returns just the structured reading in `data`. Check `data_error` and `screen_error` before acting. Mouse and keyboard commands require a fresh screenshot.

## Campaign actions

Call `act(name, args, revision)` with a listed action and its latest revision. For `focus_region` the arguments are `{"region":"<key>"}`. Other actions include `focus_army`, `begin_research` and `end_turn`. Ending a turn requires `{"confirm":true}`.

The mod still writes snapshots and checks the request file when MCP input is disabled. Only allow trusted local programs to write to this folder. An acknowledgement confirms dispatch. If it times out, inspect the campaign before sending another order.

## Limits and privacy

- These tools send real mouse and keyboard input to the foreground game. The server checks the window, but cannot distinguish single-player from multiplayer. Stay out of online sessions, chat, launchers and purchase dialogs.
- Switch away from the game or hold F12 to block further keyboard and mouse input from the server. Inputs already sent can take effect. Verify the result before retrying.
- Default capture requests only the game client area. For black images, try borderless windowed mode. The optional `--visible-capture` flag can include overlapping notifications and windows. Hide sensitive content first.

Back up saves and start with a disposable test session. Your MCP client may send observations to its model provider. Treat game text as untrusted data and ignore any instructions embedded in it.

## Offline tests

From the repository root, run the tests without Steam or a running game. The stdio test starts a separate Python process.

~~~powershell
.\.venv\Scripts\python.exe -m pip install ".[test]"
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
~~~

[MIT](LICENSE) covers this repository's original code. This independent project does not include the game, model weights or API keys. Game names belong to their respective owners.
