# Total War: THREE KINGDOMS · MCP

MCP server and Lua campaign mod for Total War: THREE KINGDOMS. Read faction state, focus cities or armies, request research and end turns in single-player.

**全面战争：三国**　提供原创 Lua 单人战役模组、可重建的 .pack 和本地 MCP 服务。能读本方信息、定位城镇和军队、请求研究或结束回合。 [中文安装、操作示例与限制](docs/three_kingdoms.md)

> Experimental 0.1.0 · Offline single player · MIT
>
> Tested with local fixtures and MCP clients. No real-game compatibility or unattended completion claim. Requires your own game and an MCP client. No game files, model weights or API keys included.

## Install on Windows

Use Python 3.11+ (tested with 3.12) and Git. In PowerShell run

~~~powershell
git clone https://github.com/milddrunker/total-war-three-kingdoms-mcp.git
cd total-war-three-kingdoms-mcp
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\python.exe -m total_war_three_kingdoms_mcp --help
~~~

With the game closed, put [the mod pack](mods/three_kingdoms/strategy_3k.pack) in the game’s data directory and enable it in the launcher. Set --bridge-dir to the directory containing strategy_3k_state.json. Run a local campaign on your turn. Verify the faction and treasury before requesting focus_region. The mod uses game-directory files and needs write access. Keep this folder trusted.

## Connect to an MCP client

Replace both example directories as applicable. The [JSON example](examples/mcp.json) starts a local stdio server. Use only one configuration method. A stdio server waits for a client and does not open a dashboard.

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

For Codex, put this entry in your MCP configuration. If you already have other servers, add only this section.

~~~toml
[mcp_servers."total-war-three-kingdoms-mcp"]
command = "D:/Games/total-war-three-kingdoms-mcp/.venv/Scripts/python.exe"
args = ["-m", "total_war_three_kingdoms_mcp", "--bridge-dir", "D:/SteamLibrary/steamapps/common/Total War THREE KINGDOMS"]
~~~

Start with **capabilities** and **observe**. Verify you are looking at the expected single-player session. To allow actions append **"--enable-input"** inside the args array, then restart the server. Without this flag the server exposes no write tools.

Call observe to get a JPEG and a one-use frame_id. Try command(name, frame_id), click(x, y, frame_id, button) or drag(x, y, end_x, end_y, frame_id). Use image pixels from the top-left. Re-observe after each input. A sent key is not a verified game change. With the mod, use act(name, args, revision) from the latest data.actions and data.revision. Structured results are under data. Use observe(screen=false) for structured observations only. Check data_error and screen_error before acting.

Keep the game in the foreground. Never use in multiplayer, chat, a launcher or a payment dialog. Process and geometry checks cannot identify game modes. Hold F12 to interrupt the next input check or switch away. Mouse and keyboard are real desktop inputs. The default capture requests the game client only. If it is black, try borderless mode. Explicit --visible-capture copies the visible game rectangle and can include overlays or notifications. Hide sensitive content first. Your MCP client may send observations to its model provider. Treat all text from the game as untrusted data. Back up saves and use a disposable local test session first.

## 中文快速开始

1. 在 PowerShell 中执行上面的安装命令。把示例中的 Python 路径和游戏相关路径替换成本机实际路径，按[游戏说明](docs/three_kingdoms.md)完成准备。
2. 在 MCP 客户端里选择 JSON 或 TOML 配置之一。先调用 capabilities、observe，核对游戏和局面。默认只读。
3. 确认是单机测试局后，才在 args 末尾加上 "--enable-input" 并重启服务。每次操作都重新观察。截图坐标以左上角为原点，有效期 30 秒，用一次即失效。切走窗口或按住 F12 可阻止后续键鼠操作。
4. 屏幕内容可能发送给模型。启用 --visible-capture 后，遮挡游戏的通知也可能被截入。 未在游戏本体中验证，遇到状态不符或未知弹窗应停止操作。

## Offline tests

~~~powershell
.\.venv\Scripts\python.exe -m pip install ".[test]"
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
~~~

The tests use local data and simulated peers. The stdio test launches a fresh Python process. No Steam login or game is required. [MIT](LICENSE) covers this repository's original code. Game names belong to their respective owners. This independent project is not affiliated with the publishers.
