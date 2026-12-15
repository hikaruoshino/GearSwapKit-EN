# -*- coding: utf-8 -*-
"""Read exports with Japanese paths and UTF-8, UTF-8 BOM or CP932 encoding."""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import export_parser as EP

fails = []


def check(cond, msg):
    if not cond:
        fails.append(msg)
        sys.stdout.buffer.write(("NG: %s\n" % msg).encode("utf-8"))


SET = 'sets.exported={\n    main="ブルトガング",\n    head="ＡＢボネット+2",\n    neck={ name="無の喉輪", augments={\'HP+5\',}},\n}\n'
INV = 'sets.exported={\n    main="ブルトガング",\n    sub="ドゥバン",\n    main="ニャメの盾",\n}\n'

tmp = tempfile.mkdtemp(prefix="キット試験_")
try:
    sub = os.path.join(tmp, "日本語フォルダー 全角　空白")
    os.makedirs(sub)
    cases = [
        ("召喚士の待機セット.lua", SET.encode("utf-8")),
        ("所持品の一覧（全部）.lua", INV.encode("utf-8")),
        ("BOM付き　待機.lua", b"\xef\xbb\xbf" + SET.encode("utf-8")),
        ("シフトJIS 待機.lua", SET.encode("cp932")),
        ("ＡＢ装備 ①.lua", SET.encode("utf-8")),
    ]
    for name, data in cases:
        path = os.path.join(sub, name)
        with open(path, "wb") as f:
            f.write(data)
        text = EP.read_file(path)
        check("ブルトガング" in text, "%s: 内容を読めた" % name)
        if name.startswith("所持品"):
            check(EP.looks_like_inventory(text), "%s: 所持品の一覧と判定" % name)
            check(len(EP.parse_inventory(text).get("main", [])) == 2, "%s: main が 2 件" % name)
        else:
            check(not EP.looks_like_inventory(text), "%s: 1 セットと判定" % name)
            eq = EP.parse_equipped_set(text)
            check(len(eq) == 3 and eq["head"].name == "ＡＢボネット+2", "%s: 3 部位を読めた (実際 %d)" % (name, len(eq)))
    broken = os.path.join(tmp, "破損.lua")
    with open(broken, "wb") as output:
        output.write(b"\x81")
    try:
        EP.read_file(broken)
        check(False, "壊れた文字を置き換えて続行しない")
    except OSError as ex:
        check("CP932" in str(ex) and broken in str(ex), "CP932でも読めないときは原因を伝える")
finally:
    shutil.rmtree(tmp, ignore_errors=True)

sys.stdout.buffer.write(("== test_jp_filenames: 失敗 %d 件\n" % len(fails)).encode("utf-8"))
sys.exit(1 if fails else 0)
