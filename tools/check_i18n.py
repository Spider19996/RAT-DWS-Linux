#!/usr/bin/env python3
"""Checks the translation table in ratdws_i18n.py against the source code.

Usage:  python3 tools/check_i18n.py          list unused entries and texts without translation
        python3 tools/check_i18n.py --fix    also delete the unused entries from ratdws_i18n.py
"""
import ast, glob, os, sys

here = os.path.dirname(os.path.abspath(__file__))
i18n_path = os.path.join(here, "ratdws_i18n.py")
src = open(i18n_path, encoding="utf-8").read()
tree = ast.parse(src)
table = next(n for n in ast.walk(tree) if isinstance(n, ast.Dict) and len(n.keys) > 20)
entries = {k.value: (k, v) for k, v in zip(table.keys, table.values)}

used, wrapped = set(), set()                     # all string constants / strings passed to T()
for path in glob.glob(os.path.join(here, "*.py")):
    if path == i18n_path or path.endswith("check_i18n.py"):
        continue
    for node in ast.walk(ast.parse(open(path, encoding="utf-8").read())):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            used.add(node.value)
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "T" and node.args \
                and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
            wrapped.add(node.args[0].value)

unused = sorted(k for k in entries if k not in used)
missing = sorted(t for t in wrapped if t not in entries and any(c.isalpha() for c in t))
print(f"{len(entries)} entries, {len(unused)} unused, {len(missing)} texts without translation")
for k in unused:
    print("  unused :", repr(k[:70]))
for k in missing:
    print("  missing:", repr(k[:70]))

if "--fix" in sys.argv and unused:
    b = src.encode()
    offs = [0]
    for line in src.split("\n"):
        offs.append(offs[-1] + len(line.encode()) + 1)
    cuts = []
    for k in unused:
        kn, vn = entries[k]
        s, e = offs[kn.lineno - 1] + kn.col_offset, offs[vn.end_lineno - 1] + vn.end_col_offset
        while b[e:e + 1] in (b",", b" "):
            e += 1
        cuts.append((s, e))
    for s, e in sorted(cuts, reverse=True):
        b = b[:s] + b[e:]
    out = "\n".join(l for l in b.decode().split("\n") if l.strip() or True)
    ast.parse(out)
    open(i18n_path, "w", encoding="utf-8").write(out)
    print(f"{len(unused)} entries deleted.")
