from pathlib import Path

from .three_kingdoms import COMMANDS, ThreeKingdomsBridge

NAME = "total-war-three-kingdoms-mcp"
DESCRIPTION = "Total War: Three Kingdoms. Campaign state and acknowledged mod requests, plus foreground campaign shortcuts."
EXES = {"three_kingdoms.exe"}


def options(parser):
    parser.add_argument(
        "--bridge-dir", type=Path, help="Game directory where the mod publishes its state"
    )


def configure(args):
    if not args.bridge_dir:
        return COMMANDS, None, None
    mod = ThreeKingdomsBridge(args.bridge_dir)
    return COMMANDS, mod.observe, mod.act
