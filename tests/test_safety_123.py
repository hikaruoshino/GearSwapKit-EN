# -*- coding: utf-8 -*-
"""Regression checks for exports, safe output, backups and work files."""
import glob
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import export_parser as EP
import generator as G
import project as P
import set_catalog as C

fails = []


def check(cond, msg):
    if not cond:
        fails.append(msg)
        sys.stdout.buffer.write(("NG: %s\n" % msg).encode("utf-8"))


# 1. Slot aliases (ear1 etc.) are read as the full slot names; empty items are skipped
text = ('sets.exported={ main="Naegling", head="", ear1="Odnowa Earring +1", rear="Tuisto Earring",\n'
        '  ring2={ name="Gelatinous Ring +1", augments={"Path: A"} }, lring="Moonlight Ring" }')
got = EP.parse_equipped_set(text)
check(got.get("left_ear") and got["left_ear"].name == "Odnowa Earring +1", "ear1 を left_ear として読む")
check(got.get("right_ear") and got["right_ear"].name == "Tuisto Earring", "rear を right_ear として読む")
check(got.get("right_ring") and got["right_ring"].name == "Gelatinous Ring +1", "ring2 (表の形) を right_ring として読む")
check(got.get("left_ring") and got["left_ring"].name == "Moonlight Ring", "lring を left_ring として読む")
check("head" not in got, 'head="" を装備として読まない')
check(got.get("main") and got["main"].name == "Naegling", "正規名のスロットは今までどおり読む")
got2 = EP.parse_equipped_set('sets.x={ ranged="Gastraphetes", learring="Etiolation Earring", rearring="Eabani Earring" }')
check(got2.get("range") and got2["range"].name == "Gastraphetes", "ranged を range として読む")
check(got2.get("left_ear") and got2.get("right_ear"), "learring・rearring を left_ear・right_ear として読む")

# 2. Paladin gets the Cure I-IV help, the healing jobs get the Cure I-VI help (English)
def cure_help_en(job):
    for e in C.sets_for_job(job):
        if e["path"] == "sets.midcast.Cure":
            return e.get("help_en") or ""
    return None

pld, whm = cure_help_en("PLD"), cure_help_en("WHM")
check(pld is not None and "I-IV" in pld, "PLD の英語のケアルの説明が I-IV のもの (%r)" % (pld or "")[:40])
check(whm is not None and "I-VI" in whm, "WHM の英語のケアルの説明が I-VI のもの (%r)" % (whm or "")[:40])

# 3. Writing: if building the Lua fails, the current file stays and no temporary file is left
with tempfile.TemporaryDirectory() as d:
    pj = P.Project("PLD")
    lua = os.path.join(d, "PLD.lua")
    with open(lua, "w", encoding="utf-8") as f:
        f.write("-- old file\n")

    def boom():
        raise ValueError("generation failed")
    real = pj.to_lua
    pj.to_lua = boom
    try:
        pj.write_lua(d)
        check(False, "to_lua が失敗したら write_lua も失敗を返す")
    except ValueError as ex:
        check(bool(str(ex)), "失敗の理由がある")
    with open(lua, encoding="utf-8") as f:
        check(f.read() == "-- old file\n", "Lua を作る途中で失敗しても、今の PLD.lua は空にならない")
    check(not glob.glob(os.path.join(d, ".gsk_*")), "失敗しても一時ファイルが残らない")
    pj.to_lua = real
    path, backup = pj.write_lua(d)
    with open(path, encoding="utf-8") as f:
        check("get_sets" in f.read(), "成功すれば新しい Lua に置き換わる")
    check(backup and os.path.exists(backup), "上書きの前のバックアップが残る")
    if backup and os.path.exists(backup):
        with open(backup, encoding="utf-8") as f:
            check(f.read() == "-- old file\n", "バックアップの中身は、上書きの前のファイル")
    check(not glob.glob(os.path.join(d, ".gsk_*")), "成功しても一時ファイルが残らない")

    # atomic_write keeps the requested line ending
    p2 = os.path.join(d, "w.json")
    P.atomic_write(p2, "a\nb\n", newline="\n")
    with open(p2, "rb") as f:
        check(f.read() == b"a\nb\n", "atomic_write(newline='\\n') は LF で書く")

# 4. An unreadable data JSON returns {} and its name goes into MISSING_DATA
saved = G._DATA_CACHE.pop("pet_moves.json", "absent")
G._DATA_CACHE["pet_moves.json"] = None          # pretend it couldn't be read
G.MISSING_DATA.clear()
check(G._pet_moves() == {}, "pet_moves.json が読めないと {} を返す")
check("pet_moves.json" in G.MISSING_DATA, "読めなかった pet_moves.json を MISSING_DATA に残す")
del G._DATA_CACHE["pet_moves.json"]
if saved != "absent":
    G._DATA_CACHE["pet_moves.json"] = saved
G.MISSING_DATA.clear()
check(len(G._pet_moves().get("SMN", [])) > 100 and not G.MISSING_DATA, "読めるときは中身を返し、MISSING_DATA は空のまま")
check(isinstance(G._load_data("blu_spells.json", "spells"), dict) and not G.MISSING_DATA, "blu_spells.json の spells を読める")
with tempfile.TemporaryDirectory() as d:          # a JSON whose outermost value is [] counts as unreadable
    real_file = G.__file__
    with open(os.path.join(d, "bad.json"), "w", encoding="utf-8") as f:
        f.write("[1, 2]")
    G.__file__ = os.path.join(d, "generator.py")
    try:
        G.MISSING_DATA.clear()
        check(G._load_data("bad.json") == {} and "bad.json" in G.MISSING_DATA, "一番外側が辞書でない JSON は {} を返して記録する")
    finally:
        G.__file__ = real_file
        G._DATA_CACHE.pop("bad.json", None)
        G.MISSING_DATA.clear()

# Repeated writes in one second must keep every backup.
import datetime as _dt


class _FixedDT:
    class datetime:
        @staticmethod
        def now():
            return _dt.datetime(2026, 1, 2, 3, 4, 5)


_real_dt = P.datetime
P.datetime = _FixedDT
try:
    with tempfile.TemporaryDirectory() as d:
        pj = P.Project("WAR")
        outs = []
        for n in ("A", "B", "C"):
            pj.assign("sets.idle", {"head": EP.Item("head", n, '"%s"' % n)})
            path, _b = pj.write_lua(d)
            with open(path, encoding="utf-8") as f:
                outs.append(f.read())
        baks = sorted(glob.glob(os.path.join(d, "*.bak")))
        got = set()
        for b in baks:
            with open(b, encoding="utf-8") as f:
                got.add(f.read())
        check(len(baks) == 2 and got == set(outs[:2]), "同じ秒に 3 回出力すると、1 回目と 2 回目のバックアップが別々に残る (%d 個)" % len(baks))
finally:
    P.datetime = _real_dt

# Malformed nested data in work files.
for content, label in (('{"job": "WAR", "jobs": {"WAR": {"assignments": {"sets.idle": {"head": 5}}}}}', "装備が数"),
                       ('{"job": "WAR", "jobs": {"WAR": {"assignments": {"sets.idle": ["\\"A\\""]}}}}', "セットが配列"),
                       ('{"job": "WAR", "jobs": {"WAR": {"buffs": {"sets.buff[\'X\']": [1]}}}}', "バフの行が短い"),
                       ('{"job": "WAR", "jobs": {"WAR": {"buffs": {"sets.buff[\'X\']": ["a", 1, 2]}}}}', "バフの番号が文字"),
                       ('{"job": "WAR", "jobs": {"WAR": {"custom": [["sets.idle"], 3]}}}', "追加の行が短い・数"),
                       ('{"job": "WAR", "jobs": {"WAR": {"weapons": {"main": [{"name": "A"}]}}}}', "武器が辞書"),
                       ('{"job": "WAR", "jobs": {"WAR": {"ammo": {"physical": ["A"]}}}}', "矢弾が配列"),
                       ('{"job": "WAR", "jobs": {"WAR": {"three_stage": "yes", "pup_auto": [1], "fast_cast": {"x": 1}}}}', "設定の型")):
    try:
        pw = P.Project.from_json(content)
        check(len(pw.load_warnings) >= 1, "入れ子の型の違い (%s) を警告に残す" % label)
        pw.set_job("WAR")
        pw.to_lua()
    except ValueError as ex:
        check(bool(str(ex)), "失敗の理由がある")
    except Exception as ex:
        check(False, "入れ子の型の違い (%s) で %s が出た" % (label, type(ex).__name__))

# Opening another file while changes are unsaved.
try:
    import app as A
except Exception as ex:          # Skip this check if tkinter is unavailable.
    A = None
    sys.stdout.buffer.write(("SKIP: app を読み込めない (%s)\n" % ex).encode("utf-8"))
if A is not None:
    with tempfile.TemporaryDirectory() as d:
        other = os.path.join(d, "BLU_kit.json")
        pb = P.Project("BLU")
        pb.assign("sets.idle", {"head": EP.Item("head", "B", '"B"')})
        with open(other, "w", encoding="utf-8") as f:
            f.write(pb.to_json())
        gui = A.App.__new__(A.App)
        cur = P.Project("WAR")
        cur.assign("sets.idle", {"head": EP.Item("head", "A", '"A"')})
        gui.project, gui.project_path, gui.settings = cur, None, {}
        for name in ("remember_file", "update_resdb", "show_lockstyle", "update_recv_auto_box", "refresh", "say"):
            setattr(gui, name, lambda *a, **k: None)
        gui.job_var = gui.weapons_var = type("V", (), {"set": lambda self, v: None})()
        real = (A.filedialog.askopenfilename, A.messagebox.askyesnocancel)
        asked = []
        A.filedialog.askopenfilename = lambda **k: other
        A.messagebox.askyesnocancel = lambda *a, **k: asked.append(a) or None
        try:
            gui.open_project()
        finally:
            A.filedialog.askopenfilename, A.messagebox.askyesnocancel = real
        check(asked and gui.project is cur, "未保存の作業があると、開く前に聞き、キャンセルなら今の作業を残す")

if fails:
    sys.stdout.buffer.write(("FAILED %d 件\n" % len(fails)).encode("utf-8"))
    sys.exit(1)
sys.stdout.buffer.write("OK 1.2.3 の修正 (別名スロット・ケアルの英語・安全な書き出し・データの警告): 失敗 0 件\n".encode("utf-8"))
