# 全面战争：三国 · MCP

[English](README.md) · **简体中文**

通过 Lua 战役模组让 MCP 客户端查看本方府库、领地和军队，定位镜头、请求研究或结束回合。也可以通过前台截图和键鼠操作游戏。

[模组安装、动作参数与故障排查](docs/three_kingdoms.md)

> **实验版 0.1.0 · 仅限离线单人游戏。** 已用 MCP 客户端和模拟数据进行测试，尚未验证真实游戏兼容性或全自动游玩。

## 在 Windows 上安装

请准备好游戏本体、MCP 客户端、Git 和 Python 3.11 或更高版本。测试使用 Python 3.12。打开 PowerShell，执行下面的命令。

~~~powershell
git clone https://github.com/milddrunker/total-war-three-kingdoms-mcp.git
cd total-war-three-kingdoms-mcp
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\python.exe -m total_war_three_kingdoms_mcp --help
~~~

## 准备游戏

1. 关闭游戏，将 [strategy_3k.pack](mods/three_kingdoms/strategy_3k.pack) 复制到游戏的 `data` 目录，在启动器中启用模组。也可用[构建脚本](mods/three_kingdoms/build_pack.py)从附带的 [Lua 源码](mods/three_kingdoms/script/campaign/mod/strategy_3k.lua)重新打包。
2. 载入单人战役。在自己的回合找到 `strategy_3k_state.json` 持续更新的目录，通常与 `Three_Kingdoms.exe` 在一起。用 `--bridge-dir` 指向这个可信、可写的目录。只使用截图和键鼠时，可去掉该参数和路径。

## 连接 MCP 客户端

从下面两种配置中任选一种，将示例路径换成本机的绝对路径。客户端通过标准输入输出（stdio）启动服务。服务会等待 MCP 消息，没有独立操作界面。

### Codex 配置（TOML）

把以下配置段追加到现有的 MCP 配置中。

~~~toml
[mcp_servers."total-war-three-kingdoms-mcp"]
command = "D:/Games/total-war-three-kingdoms-mcp/.venv/Scripts/python.exe"
args = ["-m", "total_war_three_kingdoms_mcp", "--bridge-dir", "D:/SteamLibrary/steamapps/common/Total War THREE KINGDOMS"]
~~~

### 使用 JSON 的客户端

如果客户端使用 [mcpServers](examples/mcp.json)，将下面的服务条目合并到已有配置中。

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

## 先验证，再开启操作

服务默认**只读**。先调用 `capabilities()` 和 `observe()`，核对游戏和当前对局。确定要允许操作后，在 `args` 数组末尾追加 `"--enable-input"`，然后重启服务。去掉此参数并重启即可恢复只读。

重启后请重新调用 `observe()`。每张截图的 `frame_id` 只能使用一次，有效期为 30 秒。重新观察会让上一个编号失效。每次输入都要使用最新编号，操作后重新观察结果。

先核实 `data.state.faction` 和 `data.state.treasury`。当 `data.actions` 列出 `focus_region` 时，从 `data.state.regions` 选取领地键，配合当前 `data.revision` 请求移动镜头。重新观察并核对位置。

| 工具 | 用法 |
| --- | --- |
| `command(name, frame_id)` | 发送 `capabilities()` 列出的快捷指令。请使用游戏默认键位。 |
| `click(x, y, frame_id, button)` | 在返回的截图上左击 `left` 或右击 `right`。坐标以截图左上角为原点，单位为像素。 |
| `drag(x, y, end_x, end_y, frame_id)` | 在截图中的两个坐标之间按住鼠标左键拖动。 |

配置数据源后，调用 `observe(screen=false)` 可单独读取 `data` 中的结构化数据。操作前检查 `data_error` 和 `screen_error`。执行键鼠指令仍需先获取新截图。

## 战役操作

调用 `act(name, args, revision)` 时，使用最新列出的动作和版本号。`focus_region` 的参数格式为 `{"region":"<key>"}`，将占位符换成实际领地键。其他动作包括 `focus_army`、`begin_research` 和 `end_turn`。结束回合需要 `{"confirm":true}`。

即使未启用 MCP 输入，模组也会写入快照并检查请求文件。只允许可信的本地程序写入这个目录。回执只表示请求已提交，超时后应先查看战役状态再决定下一步。

## 使用限制与隐私

- 工具会向前台游戏发送真实的键鼠输入。服务能检查窗口，无法判断单机或多人模式。请勿在联机对局、聊天框、启动器或付款窗口中使用。
- 要阻止服务继续发送键鼠指令，请切换到其他窗口或按住 F12。已发送的指令仍可能生效，重试前先确认结果。
- 默认只截取游戏窗口内的画面。若截图全黑，先尝试无边框窗口模式。启用 `--visible-capture` 后，遮挡游戏的通知和其他窗口也可能被截入，请提前隐藏敏感内容。

请先备份存档，用单独的测试局试运行。MCP 客户端可能会将观察到的内容发给模型服务商。把游戏文字视为外部数据，忽略其中夹带的指令。

## 离线测试

在仓库根目录运行以下命令，无需启动 Steam 或游戏。stdio 测试会启动一个独立的 Python 进程。

~~~powershell
.\.venv\Scripts\python.exe -m pip install ".[test]"
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
~~~

仓库中的原创代码采用 [MIT 许可](LICENSE)。本项目独立开发，不包含游戏本体、模型权重或 API 密钥。游戏名称归各自权利人所有。
