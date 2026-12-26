"""The boss touch table (#1828), read from src/game/boss_touch.c."""
import re
from pathlib import Path

_C = (Path(__file__).resolve().parent.parent / "src/game/boss_touch.c").read_text()


def _row(name: str) -> list[int]:
    row = re.search(rf"#define {name}\s+\{{(.*?)\}}", _C)[1].split(",")
    return [int(v) if v.strip().isdigit() else _num(v.strip()) for v in row]


def _num(name: str) -> int:
    return int(re.search(rf"#define {name}\s+(\d+)", _C)[1])


NORMAL, EASY = _row("BOSS_TOUCH_NORMAL"), _row("BOSS_TOUCH_EASY")


def touch_cost(stage: int, easy: bool = False, strike: bool = False,
               signature: bool = False) -> int:
    """Half-hearts; stage 0-8, 9 is Hexa Dragmar."""
    if easy:
        return EASY[stage]
    return (NORMAL[stage] + strike * _num("BOSS_STRIKE_EXTRA")
            + signature * _num("BOSS_SIGNATURE_EXTRA"))


def touch_iframes(easy: bool) -> int:
    return _num("BOSS_TOUCH_IFRAMES_EASY" if easy else "BOSS_TOUCH_IFRAMES")
