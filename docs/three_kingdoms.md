# 全面战争：三国 · 单人战役

这套桥接在战役地图运行。游戏内的 Lua 脚本读取本方资料，MCP 客户端可以定位本方城市和军队、请求开始研究、请求结束回合。建造、招募、行军、外交等操作交给 Windows 前台截图和键鼠工具。工具不包含决策模型，也不承诺能自动完成一场战役。

## 安装与连接

1. 在 Steam 的游戏属性中浏览本地文件，找到 `Three_Kingdoms.exe`。下文称其所在文件夹为游戏根目录。先备份单人存档，退出游戏。
2. 把仓库里的 [strategy_3k.pack](../mods/three_kingdoms/strategy_3k.pack) 复制到游戏根目录下的 `data`，在启动器的模组管理器中勾选。它仅含一份[原创 Lua 脚本](../mods/three_kingdoms/script/campaign/mod/strategy_3k.lua)。若希望自行构建，在仓库根目录用 Python 3.11 或更高版本执行 `python mods/three_kingdoms/build_pack.py`，再复制生成的包。
3. 在仓库根目录执行 `python -m pip install .`。启动游戏，载入测试用单人战役，等到自己的回合且战役地图可以操作。确认游戏根目录内的 `strategy_3k_state.json` 正在更新。如果启动器更改了游戏工作目录，使用实际产生该文件的目录。
4. 在 MCP 客户端中配置 stdio 服务。下面是 PowerShell 中的启动命令示例，路径请换成实际路径。先使用默认只读模式。服务等待客户端发来 MCP 消息，终端不会显示菜单。

```powershell
$game = 'D:\SteamLibrary\steamapps\common\Total War THREE KINGDOMS'
total-war-three-kingdoms-mcp --bridge-dir "$game"
```

核对数据后，在客户端的服务启动参数中加上 `--enable-input` 才能提交动作。也可用模块方式启动。

```powershell
python -m total_war_three_kingdoms_mcp --bridge-dir "$game" --enable-input
```

## 首次验证

* 调用 `observe()`，将桥接结果中的 `state.turn`、`state.faction`、`state.treasury`、`state.regions` 与当前战役比对。军队以 `state.armies[].cqi` 标识。部分字段使用游戏内部名称。领地、军队的 `x` 和 `y` 是战役地图坐标，不能用作点击坐标。
* 打开输入权限后，推荐先试定位。选取 `state.regions[0].key` 和当前的 `revision`，填入 `act(name="focus_region", args={"region": "实际领地键"}, revision=当前版本号)`。再次观察，核对镜头中心。此动作只移动镜头。
* 用 `command(name="treasury", frame_id=本次截图编号)` 打开府库，重新观察截图。若要选择面板按钮，按新截图的像素坐标调用 `click(x=横坐标, y=纵坐标, frame_id=新截图编号, button="left")`。每次输入前确认窗口、地图和焦点，弹窗或文本框出现时先处理它们。

## 可用操作

`act` 使用 **桥接结果的 revision**。每次只发一个动作，参数须与本次 `actions` 一致。非本方回合或有待处理战斗时，脚本不接收这些动作。

| name | args | 实际效果 |
| --- | --- | --- |
| `focus_region` | `{"region":"本方领地键"}` | 将镜头移到该领地的城镇 |
| `focus_army` | `{"cqi":9}` | 将镜头移到该军队的主将。9 是示例值 |
| `begin_research` | `{"key":"技术内部键"}` | 研究空闲且冷却为零时，交给游戏校验并尝试研究。未提供所有合法技术的列表，不知道内部键时可打开改革面板操作 |
| `end_turn` | `{"confirm":true}` | 向游戏请求结束本方回合。请先检查未处理事项和弹窗，调用后核对回合进展 |

`command` 和 `click` 使用 **当前截图的 frame_id**。以下为战役地图默认快捷键。改过按键或切到战斗画面后不要继续套用。

| 命令 | 默认按键 |
| --- | --- |
| `faction`、`court`、`diplomacy`、`reforms` | 数字 1 至 4 |
| `spies`、`records`、`treasury`、`council` | 数字 5 至 8 |
| `missions`、`characters`、`armies`、`territories`、`factions` | Ctrl + F1 至 F5 |
| `issues`、`settlement_labels`、`center_capital`、`back` | N、Ctrl + T、Home、Esc |

## 边界和排错

* 单机专用。游戏内脚本在联机战役不启动。请勿在联网对局使用前台键鼠工具，它们无法单凭窗口识别游戏模式。脚本不接收任意 Lua、路径或控制台指令。它信任游戏工作目录，其他能写入此目录的程序也能创建请求，务必限制在可信本机环境。只读模式限制 MCP 客户端的写入，已启用的模组仍会发布状态并轮询请求。
* 游戏每隔约半秒的战役脚本时间检查一次请求，状态有变化或时间戳需要刷新时写入快照。若超过 6 秒没有更新，先检查游戏是否暂停、处于载入或战斗画面，再检查模组启用状态、工作目录及写权限。没有可用快照时不要复用旧数据。
* 只允许一个待处理请求，文件名为 `strategy_3k_request.txt`。游戏会校验会话、版本、时效和目标归属。正常情况下服务读取回执后清理自己的请求。5 秒未收到回执时，动作结果未知，先观察游戏，不要直接重复下令。若服务异常退出留下文件，先关闭服务和游戏，再将残留文件移出该目录。回执 `ok=true` 表示脚本已提交请求，最终结果以游戏为准。
* 使用 Lua 5.1 对模拟的战役接口验证了文件通信、动作、过期处理、多人禁用和打包一致性。未在真实游戏中验证启动器加载、镜头定位、研究及回合切换。首次测试建议只定位并打开面板。停止使用时关闭服务并在启动器取消勾选模组。

## 接口依据

* [Creative Assembly 三国战役脚本接口](https://chadvandy.github.io/tw_modding_resources/3k/scripting_doc.html) 列出单人判断、派系和部队查询、研究与回合接口。[战役脚本加载约定](https://tw-modding.com/wiki/Lua/First_Script) 说明脚本所在目录。
* [游戏手册中的战役快捷键](https://www.feralinteractive.com/en/manuals/threekingdomstw/1.0/steam/?access=zooevrj6xb) 与 [PC 版按键表](https://www.3dmgame.com/gl/3773855.html) 用于核对默认映射。
* [RPFM 游戏格式表](https://github.com/Frodo45127/rpfm/blob/master/rpfm_lib/src/games/supported_games.rs) 和 [PFH5 读写格式](https://github.com/Frodo45127/rpfm/blob/master/rpfm_lib/src/files/pack/pack_versions/pfh5.rs) 用于核对容器规格。构建脚本只依赖 Python 标准库。
