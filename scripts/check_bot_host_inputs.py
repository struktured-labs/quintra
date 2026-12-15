#!/usr/bin/env python3
"""The balance bot reads no host clock and no host randomness (#1212).

quintra_balance_bot.lua steps the emulator itself (emu:runFrame in its own
loop, no frame callbacks), so the only way host speed or host state can reach
its inputs is a call that asks the host: a clock, the date, a shell, or Lua's
own random generator. This fails on any such call in the bot or in a Lua file
it loads, on every code path, not only the path one replay happens to take.

A line may opt out with a `-- host-input-ok: <reason>` comment when the value
can never change an input (the human model's hang watchdog only aborts a run).

usage: check_bot_host_inputs.py [lua files...]   (default: the bot's sources)
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOT = "scripts/quintra_balance_bot.lua"
SOURCES = [BOT, "scripts/quintra_human_model.lua"]

FORBIDDEN = re.compile(
    r"\b(os\s*\.\s*(clock|time|date|difftime|execute|tmpname)"
    r"|io\s*\.\s*popen"
    r"|math\s*\.\s*random(seed)?"
    r"|collectgarbage)\b")
OPT_OUT = re.compile(r"--\s*host-input-ok:\s*\S")


def code_only(text):
    """Blank Lua comments and string contents, keeping every newline."""
    out, i, n = [], 0, len(text)

    def long_bracket(j):
        m = re.compile(r"\[(=*)\[").match(text, j)
        return (m.end(), "]" + m.group(1) + "]") if m else None

    def skip_to(j, end):
        k = text.find(end, j)
        k = n if k < 0 else k + len(end)
        out.append(re.sub(r"[^\n]", " ", text[j:k]))
        return k

    while i < n:
        c = text[i]
        if text.startswith("--", i):
            lb = long_bracket(i + 2)
            if lb:
                out.append("  ")
                i = skip_to(i + 2, lb[1])
            else:
                k = text.find("\n", i)
                k = n if k < 0 else k
                out.append(" " * (k - i))
                i = k  # the newline itself is kept by the main loop
            continue
        if c == "[":
            lb = long_bracket(i)
            if lb:
                i = skip_to(i, lb[1])
                continue
        if c in "'\"":
            out.append(c)
            j = i + 1
            while j < n and text[j] != c and text[j] != "\n":
                j += 2 if text[j] == "\\" else 1
            out.append(re.sub(r"[^\n]", " ", text[i + 1:j]))
            i = j
            continue
        out.append(c)
        i += 1
    return "".join(out)


def check(path):
    rel = os.path.relpath(path, ROOT)
    raw = open(path, encoding="utf-8").read()
    code = code_only(raw)
    assert code.count("\n") == raw.count("\n"), rel
    bad = []
    for no, (line, src) in enumerate(zip(code.split("\n"), raw.split("\n")), 1):
        m = FORBIDDEN.search(line)
        if m and not OPT_OUT.search(src):
            bad.append(f"{rel}:{no}: {m.group(0)}: {src.strip()}")
    return bad


def loaded_modules(path):
    """Every `*.lua` name the bot spells out, i.e. every file it can load."""
    raw = open(path, encoding="utf-8").read()
    return set(re.findall(r"[\"']([\w./-]*\.lua)[\"']", raw))


def main(argv):
    files = argv or [os.path.join(ROOT, s) for s in SOURCES]
    bad = []
    for f in files:
        bad += check(f)
    if not argv:
        known = {os.path.basename(s) for s in SOURCES}
        for name in sorted(loaded_modules(os.path.join(ROOT, BOT))):
            if os.path.basename(name) not in known:
                bad.append(f"{BOT}: loads {name}, which this check does not "
                           "scan: add it to SOURCES")
    if bad:
        print("[bot-host-inputs] FAIL the bot asks the host for a value that "
              "can change its inputs (#1212):", file=sys.stderr)
        for b in bad:
            print("  " + b, file=sys.stderr)
        return 1
    print(f"[bot-host-inputs] PASS {len(files)} Lua files read no host clock "
          "or host randomness")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
