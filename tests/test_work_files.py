# -*- coding: utf-8 -*-
"""Regression checks for item data, work files, output paths, backups and error reporting."""
import datetime as _dt
import json
import os
import shutil
import subprocess
import sys
import tempfile
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import _env as ENV
import ability_gear as AG
import export_parser as EP
import generator as G
import project as P
from project import Project

fails = []
counts = {"checks": 0}


def check(cond, msg):
    counts["checks"] += 1
    if not cond:
        fails.append(msg)
        sys.stdout.buffer.write(("NG: %s\n" % msg).encode("utf-8"))


def section(title, fn):
    """Run a group of checks."""
    try:
        fn()
    except Exception:
        fails.append("%s: 例外で止まった" % title)
        sys.stdout.buffer.write(("NG: %s: 例外で止まった\n%s" % (title, traceback.format_exc())).encode("utf-8"))


LUAC = ENV.LUAC if ENV.LUAC and os.path.exists(ENV.LUAC) else ""
LUA51 = ENV.LUA51 if ENV.LUA51 and os.path.exists(ENV.LUA51) else ""
skipped = []


def luac_ok(text):
    """Check Lua 5.1 syntax."""
    if not LUAC:
        return None
    d = tempfile.mkdtemp()
    try:
        p = os.path.join(d, "t.lua")
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        r = subprocess.run([LUAC, "-p", p], capture_output=True)
        return r.returncode == 0
    finally:
        shutil.rmtree(d, ignore_errors=True)


def lua_eval(expr):
    """Evaluate a literal in Lua 5.1 and compare the resulting string."""
    if not LUA51:
        return None
    d = tempfile.mkdtemp()
    try:
        p = os.path.join(d, "t.lua")
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write("io.write(%s)\n" % expr)
        r = subprocess.run([LUA51, p], capture_output=True)
        return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else None
    finally:
        shutil.rmtree(d, ignore_errors=True)


# Item validation
def t1():
    bad = [
        ('head={ name="Nyame Helm", augments={os.execute("calc")} }', "augments の中の関数の呼び出し"),
        ('head={ name="Nyame Helm", priority=(function() os.exit() end)() }', "priority の無名関数"),
        ('head={ name="Nyame Helm", augments={\'A\'..io.read()} }', "文字列の連結"),
        ('head={ name="Nyame Helm", bag=gear.Bag }', "変数"),
        ('head={ name="Nyame Helm", foo=1 }', "許可していない項目"),
        ('head={ name="Nyame Helm", [os.time()]=1 }', "式のキー"),
        ('head={ name="Nyame Helm"; "Path: A" }', "名前の無い値"),
        ('head={ name=("Nyame Helm") }', "括弧の式"),
        ('head={ augments={\'A\'} }', "name が無い"),
        ('head={ name="Nyame\\nHelm" }', "名前に改行"),
    ]
    for src, why in bad:
        got = EP.parse_equipped_set("sets.exported={\n    %s,\n    neck=\"Sanctity Necklace\",\n}" % src)
        check("head" not in got, "1: %s の装備は読まない" % why)
        check(got.get("neck") is not None, "1: %s の行があっても、ほかの装備は読む" % why)
        rej = getattr(EP, "rejected_lines", lambda t: [])("sets.exported={\n    %s,\n}" % src)
        check(len(rej) == 1 and rej[0][0] == 2 and rej[0][2], "1: %s を、理由つきで知らせる (%r)" % (why, rej))
        try:
            EP.Item("head", "Nyame Helm", src[len("head="):])
            check(False, "1: Item に %s を渡すと断る" % why)
        except ValueError as ex:
            check(bool(str(ex)), "失敗の理由がある")
    # Accept supported forms and serialize them for Lua 5.1.
    ok = ("sets.exported={ head={ name=\"Nyame Helm\", augments={'Path: B', '\"Fast Cast\"+6', 'Pet: \\'x\\'',}, "
          "bag=\"wardrobe\", priority=5 }, back={ [\"name\"]='Cape', augment='DEX+3' } }")
    got = EP.parse_equipped_set(ok)
    h = got.get("head")
    check(h is not None and h.name == "Nyame Helm", "1: 許可した項目だけの表は読む")
    if h is not None:
        check(h.raw == "{ name=\"Nyame Helm\", augments={'Path: B','\"Fast Cast\"+6','Pet: \\'x\\'',}, bag=\"wardrobe\", priority=5}",
              "1: 表を決まった形 (//gs export と同じ閉じ方) で書き直す (%s)" % h.raw)
        check(EP.Item("head", "x", h.raw) == h, "1: 書き直した表は、もう一度読んでも同じ")
    b = got.get("back")
    check(b is not None and b.raw == "{ name=\"Cape\", augment='DEX+3'}", "1: [\"name\"] と augment も読む (%s)" % (b and b.raw))
    # Escapes in names and augments.
    tricky = 'sets.exported={ head="A\\"B\\\\C", neck={ name="N\'1", augments={\'x\\\\\\\'y\',} } }'
    got = EP.parse_equipped_set(tricky)
    check(got.get("head") is not None and got["head"].name == 'A"B\\C', "1: 名前の \\\" と \\\\ を Lua のとおりに読む (%r)" % (got.get("head") and got["head"].name))
    if got.get("head") is not None and got.get("neck") is not None:
        line = "local t = {head=%s, neck=%s}" % (got["head"].raw, got["neck"].raw)
        r = luac_ok(line)
        if r is None:
            skipped.append("1: luac (エスケープの構文)")
        else:
            check(r, "1: 書き直した表が Lua 5.1 の構文として正しい")
        v = lua_eval("(%s) .. '|' .. (%s).name .. '|' .. (%s).augments[1]" % (got["head"].raw, got["neck"].raw, got["neck"].raw))
        if v is None:
            skipped.append("1: lua5.1 (エスケープの値)")
        else:
            check(v == 'A"B\\C|N\'1|x\\\'y', "1: Lua 5.1 で読むと元の文字になる (%r)" % v)
    # Keep expressions from work files out of generated Lua.
    work = {"version": 2, "job": "WAR", "include_weapons": False, "jobs": {"WAR": {
        "custom": [], "buffs": {}, "weapons": {"main": ["{ name=\"Naegling\", augments={os.remove('x')} }"]},
        "assignments": {"sets.idle": {"head": "{ name=\"Nyame Helm\", augments={io.popen('calc')} }", "neck": "\"Sanctity Necklace\""}},
        "ammo": {}, "ws_ammo": {}}}}
    pr = Project.from_json(json.dumps(work))
    lua = pr.to_lua()
    check("io.popen" not in lua and "os.remove" not in lua, "1: 作業のファイルの式は、生成 Lua に出ない")
    check(pr.is_assigned("sets.idle") and "head" not in pr.assignments["sets.idle"], "1: 式のある装備だけを外し、ほかは読む")
    check(len(getattr(pr, "load_warnings", [])) >= 2, "1: 外した装備を、読み込みの警告に残す (%r)" % getattr(pr, "load_warnings", None))
    # A later write to raw must not change output.
    it = EP.parse_equipped_set('sets.exported={ head="Nyame Helm" }')["head"]
    try:
        it.raw = "os.execute('calc')"
    except (AttributeError, ValueError) as ex:
        check(bool(str(ex)), "失敗の理由がある")
    lines = G.set_lines("sets.idle", {"head": it}, False)
    check(not any("os.execute" in ln for ln in lines), "1: Item の raw を後から書き換えても、生成 Lua に出ない")


# Set paths and job codes
def t2():
    evil = "sets.idle = {} os.execute('calc') --"
    work = {"version": 2, "job": "WAR", "include_weapons": False, "jobs": {"WAR": {
        "custom": [[evil, "x", None], ["sets.precast.WS['Savage Blade']", "WS: Savage Blade", "sets.precast.WS['x'] os.exit() --"],
                   ["sets.precast.JA['Tactician\\'s Roll']", "JA", None]],
        "buffs": {"sets.buff['Doom'] = os.exit()": [15, "Doom", "死の宣告", "idle", "Magic"],
                  "sets.buff['Aftermath']": [270, "Aftermath", "アフターマス", "idle", "Magic'); os.exit(); --"]},
        "assignments": {evil: {"head": "\"Nyame Helm\""}, "sets.idle;os.exit()": {"head": "\"Nyame Helm\""},
                        "sets.precast.WS['Savage Blade']": {"head": "\"Nyame Helm\""},
                        "sets.precast.JA['Tactician\\'s Roll']": {"head": "\"Nyame Helm\""},
                        "sets.buff['Aftermath']": {"head": "\"Nyame Helm\""}},
        "received_manual": ["Phalanx = os.exit()"],
        "ammo": {"physical; os.exit()": "\"Chrono Bullet\""}, "ws_ammo": {}}}}
    pr = Project.from_json(json.dumps(work))
    lua = pr.to_lua()
    check("os.execute" not in lua and "os.exit" not in lua, "2: 作業のファイルのパス・別名・バフの式は、生成 Lua に出ない")
    check(pr.is_assigned("sets.precast.WS['Savage Blade']"), "2: 正しいパスの割り当ては読む")
    check(any(c[0] == "sets.precast.JA['Tactician\\'s Roll']" for c in pr.custom), "2: エスケープしたキーのパスも読む")
    check(not any(c[0] == evil for c in pr.custom) and evil not in pr.assignments, "2: 式の付いたパスは読まない")
    check(not any(c[2] and "os.exit" in c[2] for c in pr.custom), "2: 式の付いた別名は外す")
    check("Phalanx = os.exit()" not in pr._cur().received_manual, "2: 被強化の名前も確かめる")
    check("physical; os.exit()" not in pr._cur().ammo, "2: 矢弾の役目も確かめる")
    check(len(getattr(pr, "load_warnings", [])) >= 5, "2: 外したものを警告に残す (%d)" % len(getattr(pr, "load_warnings", [])))
    r = luac_ok(lua)
    if r is None:
        skipped.append("2: luac (作業のファイルから作った Lua)")
    else:
        check(r, "2: 外したあとの生成 Lua も構文として正しい")
    # Path validation
    vp = getattr(P, "valid_set_path", None)
    check(vp is not None, "2: パスを確かめる関数がある")
    if vp:
        for good in ("sets.idle", "sets.midcast['強化魔法'].Other", "sets.precast.JA['Tactician\\'s Roll']", "sets.precast.JA.Maneuver",
                     "sets.precast.WS[\"Savage Blade\"]"):
            check(vp(good) is not None, "2: 正しいパス %s を認める" % good)
        check(vp("sets.precast.WS[\"Savage Blade\"]") == "sets.precast.WS['Savage Blade']", "2: パスを決まった書き方にそろえる")
        for badp in ("sets.idle.end", "sets.idle()", "sets", "foo.idle", "sets.idle['a'..b]", "sets.idle['a\nb']", "sets..idle",
                     "sets.idle['x'] = os.exit()", "sets.idle --", "sets.idle[1]", "_G.os", "sets.idle['a']['b'']"):
            check(vp(badp) is None, "2: 正しくないパス %r を断る" % badp)
    # Jobs
    try:
        Project.from_json(json.dumps({"version": 2, "job": "..\\..\\evil", "jobs": {}}))
        check(False, "2: FF11 のジョブの略称でないジョブの作業は開かない")
    except ValueError as ex:
        check(bool(str(ex)), "失敗の理由がある")
    pj = Project.from_json(json.dumps({"version": 2, "job": "WAR", "jobs": {
        "WAR": {"assignments": {"sets.idle": {"head": "\"A\""}}},
        "../x": {"assignments": {"sets.idle": {"head": "\"A\""}}}}}))
    check("../x" not in pj._jobs, "2: jobs の中の知らないジョブは読まない")
    d = tempfile.mkdtemp()
    try:
        outer = os.path.join(d, "out")
        os.makedirs(outer)
        pe = Project("WAR")
        pe.assign("sets.idle", {"head": EP.Item("head", "A", '"A"')})
        pe.job = "../evil"
        try:
            pe.write_lua(outer)
            check(False, "2: ジョブの略称でないときは書き出さない")
        except ValueError as ex:
            check(bool(str(ex)), "失敗の理由がある")
        check(not os.path.exists(os.path.join(d, "evil.lua")), "2: 選んだフォルダーの外に書かない")
        so = getattr(P, "safe_output_path", None)
        check(so is not None, "2: 書き出し先を確かめる関数がある")
        if so:
            check(os.path.dirname(so(outer, "WAR.lua")) == os.path.realpath(outer), "2: フォルダーの中のファイル名は認める")
            for badn in ("../WAR.lua", "..\\WAR.lua", "sub/WAR.lua", os.path.join(d, "WAR.lua"), "CON.lua", "nul.lua", "COM1.lua",
                         "WAR.lua.", "", "C:WAR.lua"):
                try:
                    so(outer, badn)
                    check(False, "2: 書き出し先 %r を断る" % badn)
                except ValueError as ex:
                    check(bool(str(ex)), "失敗の理由がある")
    finally:
        shutil.rmtree(d, ignore_errors=True)


# Loading and saving projects
class _Var:
    def __init__(self, v=None):
        self.v = v

    def get(self):
        return self.v

    def set(self, v):
        self.v = v


def _fake_app(A, project, project_path=None, data_dir=""):
    gui = A.App.__new__(A.App)
    gui.project = project
    gui.project_path = project_path
    gui.settings = {}
    gui.data_dir = _Var(data_dir)
    gui.job_var = _Var()
    gui.weapons_var = _Var()
    gui.said = []
    gui.remember_file = lambda key, path: None
    gui.update_resdb = lambda: None
    gui.show_lockstyle = lambda: None
    gui.update_recv_auto_box = lambda: None
    gui.refresh = lambda select=None: None
    gui.say = lambda msg: gui.said.append(msg)
    return gui


def t3():
    try:
        import app as A
    except Exception as ex:      # Tkinter unavailable
        skipped.append("3: app を読み込めない (%s)" % ex)
        return
    real = (A.filedialog.askopenfilename, A.filedialog.asksaveasfilename, A.messagebox.askyesnocancel,
            A.messagebox.showerror, A.messagebox.showwarning, A.messagebox.askyesno, A.messagebox.showinfo)
    d = tempfile.mkdtemp()
    try:
        other = Project("BLU")
        other.assign("sets.idle", {"head": EP.Item("head", "B", '"B"')})
        other_path = os.path.join(d, "BLU_kit.json")
        with open(other_path, "w", encoding="utf-8") as f:
            f.write(other.to_json())
        broken_path = os.path.join(d, "broken.json")
        with open(broken_path, "w", encoding="utf-8") as f:
            f.write('{"version": 2, "job": "../WAR", "jobs": {"WAR": {"assignments": []}}}')
        asked, errors = [], []
        answer = [None]
        A.messagebox.askyesnocancel = lambda *a, **k: asked.append(a) or answer[0]
        A.messagebox.showerror = lambda *a, **k: errors.append(a)
        A.messagebox.showwarning = lambda *a, **k: None
        A.messagebox.showinfo = lambda *a, **k: None

        def unsaved():
            p = Project("WAR")
            p.assign("sets.idle", {"head": EP.Item("head", "A", '"A"')})
            return p

        # Cancel keeps the current work.
        cur = unsaved()
        gui = _fake_app(A, cur)
        A.filedialog.askopenfilename = lambda **k: other_path
        answer[0] = None
        gui.open_project()
        check(asked and gui.project is cur, "3: 未保存の作業があると聞き、キャンセルなら今の作業のまま")
        # No switches without saving.
        asked.clear()
        answer[0] = False
        gui.open_project()
        check(asked and gui.project is not cur and gui.project.job == "BLU", "3: いいえなら、保存せずに切り替える")
        # Yes saves before switching.
        cur = unsaved()
        gui = _fake_app(A, cur)
        asked.clear()
        answer[0] = True
        save_to = os.path.join(d, "WAR_kit.json")
        A.filedialog.asksaveasfilename = lambda **k: save_to
        gui.open_project()
        check(os.path.exists(save_to) and gui.project.job == "BLU", "3: はいなら、保存してから切り替える")
        if os.path.exists(save_to):
            with open(save_to, encoding="utf-8") as f:
                check(Project.from_json(f.read()).has_work("WAR"), "3: 保存したファイルに今の作業が入る")
        # Cancelling the save dialog keeps the current work.
        cur = unsaved()
        gui = _fake_app(A, cur)
        A.filedialog.asksaveasfilename = lambda **k: ""
        gui.open_project()
        check(gui.project is cur, "3: 保存をやめたら、切り替えない")
        # Validate before asking whether to save.
        cur = unsaved()
        gui = _fake_app(A, cur)
        asked.clear()
        errors.clear()
        A.filedialog.askopenfilename = lambda **k: broken_path
        gui.open_project()
        check(gui.project is cur and errors and not asked, "3: 読めない作業は先に確かめ、今の作業を残す")
        # Skip the prompt for unchanged saved work.
        saved_path = os.path.join(d, "saved.json")
        cur = unsaved()
        with open(saved_path, "w", encoding="utf-8") as f:
            f.write(cur.to_json())
        gui = _fake_app(A, cur, project_path=saved_path)
        asked.clear()
        A.filedialog.askopenfilename = lambda **k: other_path
        gui.open_project()
        check(not asked and gui.project.job == "BLU", "3: 保存済みで変えていなければ、聞かずに切り替える")
        # Skip the prompt for an empty project.
        gui = _fake_app(A, Project("WAR"))
        asked.clear()
        gui.open_project()
        check(not asked and gui.project.job == "BLU", "3: 作業が無ければ、聞かずに切り替える")

        # Report errors during Lua generation.
        pe = Project("WAR")
        pe.assign("sets.idle", {"head": EP.Item("head", "A", '"A"')})

        def boom(_d):
            raise TypeError("bad data")
        pe.write_lua = boom
        gui = _fake_app(A, pe, data_dir=d)
        errors.clear()
        A.messagebox.askyesno = lambda *a, **k: True
        try:
            gui.make_lua()
            check(bool(errors), "6: Lua を作る途中の型の違いを、画面に知らせる")
        except TypeError:
            check(False, "6: Lua を作る途中の型の違いで、画面が止まらない")

        # Save changed settings even without gear.
        pf = Project("PLD")
        pf.set_fast_cast(40)
        gui = _fake_app(A, pf, data_dir=d)
        closed = []
        gui.root = type("R", (), {"destroy": lambda self: closed.append(1)})()
        gui.on_close()
        check(os.path.exists(os.path.join(d, "PLD_kit.json")), "4: 装備が無くても、ファストキャストを変えた作業は閉じるときに保存する")
    finally:
        (A.filedialog.askopenfilename, A.filedialog.asksaveasfilename, A.messagebox.askyesnocancel,
         A.messagebox.showerror, A.messagebox.showwarning, A.messagebox.askyesno, A.messagebox.showinfo) = real
        shutil.rmtree(d, ignore_errors=True)


# Changes from defaults
def t4():
    cases = [("PLD", lambda p: p.set_fast_cast(40), lambda p: p.fast_cast == 40, "ファストキャスト"),
             ("PLD", lambda p: p.set_three_stage(True), lambda p: p.three_stage, "3 段階の着替え"),
             ("PUP", lambda p: p.set_pup_auto(True), lambda p: p.pup_auto, "オートマトンの自動の事前着替え"),
             ("BLM", lambda p: p.set_auto_waist(True), lambda p: p.auto_waist, "属性帯の自動選択"),
             ("PLD", lambda p: p.set_received_auto("IncreasedPhalanx", False),
              lambda p: not p.received_auto("IncreasedPhalanx"), "被強化の手動")]
    for job, change, test, label in cases:
        p = Project(job)
        change(p)
        hc = getattr(p, "has_changes", p.has_work)
        check(hc(job), "4: %s だけ変えた作業を、作業ありとみなす" % label)
        p2 = Project.from_json(p.to_json())
        p2.set_job(job)
        check(test(p2), "4: %s だけ変えた作業を、保存して読み戻せる" % label)
    check(not Project("WAR").has_work("WAR") and not getattr(Project("WAR"), "has_changes", lambda j: False)("WAR"),
          "4: 何も変えていなければ、作業なし")


# Unique backups
def t5():
    class FixedDT:
        class datetime:
            @staticmethod
            def now():
                return _dt.datetime(2026, 11, 13, 12, 0, 0)
    real = P.datetime
    P.datetime = FixedDT
    d = tempfile.mkdtemp()
    try:
        pr = Project("WAR")
        versions = []
        for name in ("A", "B", "C", "D"):
            pr.assign("sets.idle", {"head": EP.Item("head", name, '"%s"' % name)})
            path, backup = pr.write_lua(d)
            with open(path, encoding="utf-8") as f:
                versions.append(f.read())
        baks = sorted(f for f in os.listdir(d) if f.endswith(".bak"))
        check(len(baks) == 3, "5: 同じ秒に 4 回出力すると、バックアップが 3 つ残る (%r)" % baks)
        contents = set()
        for b in baks:
            with open(os.path.join(d, b), encoding="utf-8") as f:
                contents.add(f.read())
        check(versions[0] in contents, "5: 最初の版のバックアップが消えない")
        check(contents == set(versions[:3]), "5: どの版のバックアップも残る")
    finally:
        P.datetime = real
        shutil.rmtree(d, ignore_errors=True)


# Data validation
def _with_data(name, content, fn):
    d = tempfile.mkdtemp()
    real_file = G.__file__
    saved = G._DATA_CACHE.pop(name, "absent")
    with open(os.path.join(d, name), "w", encoding="utf-8") as f:
        f.write(content)
    G.__file__ = os.path.join(d, "generator.py")
    try:
        G.MISSING_DATA.clear()
        return fn()
    finally:
        G.__file__ = real_file
        G._DATA_CACHE.pop(name, None)
        if hasattr(G, "_DATA_ERRORS"):
            G._DATA_ERRORS.pop(name, None)
        if saved != "absent":
            G._DATA_CACHE[name] = saved
        shutil.rmtree(d, ignore_errors=True)


def t6():
    smn = {"sets.midcast.Pet.AvatarPhysicalPacts", "sets.midcast.Pet.AvatarMagicalPacts"}
    for content, label in (('{"SMN": "abc"}', "ジョブの値が文字列"),
                           ('{"SMN": [1, "x", {"en": 5, "kind": "physical"}, {"en": "Poison Nails", "kind": ["physical"]}, '
                            '{"en": "Volt Strike", "kind": "physical"}]}', "行の型が違う")):
        def run():
            rows = G.pet_map_rows("SMN", smn)
            check("pet_moves.json" in G.MISSING_DATA, "6: pet_moves.json (%s) を、読めなかったデータとして知らせる" % label)
            return rows
        try:
            rows = _with_data("pet_moves.json", content, run)
            check(isinstance(rows, dict), "6: pet_moves.json (%s) でも止まらない" % label)
            if label == "行の型が違う":
                check(rows.get("Volt Strike") == "AvatarPhysicalPacts", "6: 正しい行は使う")
        except Exception as ex:
            check(False, "6: pet_moves.json (%s) で止まった (%s)" % (label, type(ex).__name__))

    def run_blu():
        rows = G.blu_map_rows("BLU", {"sets.midcast.BluePhysical"})
        check("blu_spells.json" in G.MISSING_DATA, "6: blu_spells.json の型の違いを知らせる")
        return rows
    try:
        rows = _with_data("blu_spells.json", '{"spells": {"Bad": ["x"], "Sickle Slash": "BluePhysical"}}', run_blu)
        check(rows.get("Sickle Slash") == "BluePhysical", "6: blu_spells.json の正しい行は使う")
    except Exception as ex:
        check(False, "6: blu_spells.json の型の違いで止まった (%s)" % type(ex).__name__)
    # Check Lua generation with malformed inputs.
    def run_build():
        pr = Project("SMN")
        pr.assign("sets.midcast.Pet.AvatarPhysicalPacts", {"head": EP.Item("head", "A", '"A"')})
        return pr.to_lua()
    try:
        lua = _with_data("pet_moves.json", '{"SMN": [{"en": 1}]}', run_build)
        check("get_sets" in lua, "6: pet_moves.json の型が違っても Lua を作れる")
    except Exception as ex:
        check(False, "6: pet_moves.json の型の違いで Lua を作れない (%s)" % type(ex).__name__)

    # ability_gear.json
    d = tempfile.mkdtemp()
    try:
        for content, label in (("[1, 2]", "一番外側が配列"), ('{"jobs": []}', "jobs が配列"),
                               ('{"jobs": {"SMN": "x"}}', "ジョブの値が文字列"),
                               ('{"jobs": {"SMN": [1, {"ability_en": 5}, {"ability_en": "Astral Flow", "ability_ja": "アストラルフロウ", '
                                '"slot": "head", "timing": "use", "effect": "e", "items": [{"ja": "ＧＬホーン+1"}]}, '
                                '{"ability_en": "X", "ability_ja": "X", "slot": "head", "timing": "while_active", "effect": "e", '
                                '"items": [{"ja": "Y"}], "buff": {"id": "abc", "en": "X", "ja": "X"}}, '
                                '{"ability_en": "Z", "ability_ja": "Z", "slot": "head", "timing": "use", "effect": "e", '
                                '"items": [{"ja": "Y"}], "set_path": "sets.x = os.exit()"}]}}', "エントリの型が違う")):
            p = os.path.join(d, "ag.json")
            with open(p, "w", encoding="utf-8") as f:
                f.write(content)
            try:
                table = AG.load(p)
                lst = AG.entries_for_job("SMN", table)
                check(isinstance(lst, list), "6: ability_gear.json (%s) でも止まらない" % label)
                if label == "エントリの型が違う":
                    check([e["ability_en"] for e in lst] == ["Astral Flow"], "6: 正しいエントリだけを使う (%r)" % [e.get("ability_en") for e in lst])
                errs = getattr(AG, "LOAD_ERRORS", None)
                check(bool(errs), "6: ability_gear.json (%s) の異常を記録する" % label)
            except Exception as ex:
                check(False, "6: ability_gear.json (%s) で止まった (%s)" % (label, type(ex).__name__))
        # Check the bundled ability mappings.
        real_table = AG.load()
        check(sum(len(v) for v in real_table.values()) >= 150 and not getattr(AG, "LOAD_ERRORS", []),
              "6: 本物の ability_gear.json は、異常なしで読む")
    finally:
        shutil.rmtree(d, ignore_errors=True)
    # Report invalid work file fields.
    for content, label in (('[]', "一番外側が配列"), ('{"jobs": []}', "jobs が配列"),
                           ('{"job": "WAR", "jobs": {"WAR": {"assignments": []}}}', "assignments が配列"),
                           ('{"job": "WAR", "jobs": {"WAR": {"custom": [5]}}}', "custom の行が数"),
                           ('{"job": "WAR", "jobs": {"WAR": {"buffs": {"sets.buff[\'X\']": [1]}}}}', "buffs の行が短い"),
                           ('{"job": "WAR", "jobs": {"WAR": {"weapons": {"main": "\\"A\\""}}}}', "weapons が文字列"),
                           ('{"job": "WAR", "jobs": {"WAR": {"fast_cast": [1]}}}', "fast_cast が配列"),
                           ('{"job": "WAR", "jobs": {"WAR": {"assignments": {"sets.idle": {"head": 5}}}}}', "装備が数")):
        try:
            pr = Project.from_json(content)
            check(isinstance(pr, Project) and (pr.load_warnings if hasattr(pr, "load_warnings") else False),
                  "6: 作業の JSON (%s) を読み、異常を警告に残す" % label)
        except ValueError as ex:
            check(bool(str(ex)), "失敗の理由がある")                          # The GUI displays the error.
        except Exception as ex:
            check(False, "6: 作業の JSON (%s) で %s が出た (ValueError で知らせる)" % (label, type(ex).__name__))


# Run all checks
def t_compat():
    old_v1 = ('{"job": "BLU", "include_weapons": false, "custom": [["sets.precast.WS[\'Savage Blade\']", "WS: Savage Blade"]], '
              '"assignments": {"sets.idle": {"head": "{ name=\\"Nyame Helm\\", augments={\'Path: B\',}}"}, '
              '"sets.precast.WS[\'Savage Blade\']": {"neck": "\\"Fotia Gorget\\""}}, "weapons": {}}')
    po = Project.from_json(old_v1)
    check(po.job == "BLU" and po.is_assigned("sets.idle") and po.is_assigned("sets.precast.WS['Savage Blade']"),
          "互換: 1 ジョブの古い形式を読む")
    check(po.assignments["sets.idle"]["head"].name == "Nyame Helm", "互換: 古い表の書き方の装備を読む")
    check(not getattr(po, "load_warnings", []), "互換: 古い形式で警告を出さない")
    v2 = {"version": 2, "job": "COR", "include_weapons": True, "jobs": {
        "COR": {"custom": [["sets.precast.CorsairRoll['Chaos Roll']", "JA: Chaos Roll", None]],
                "buffs": {"sets.buff['Triple Shot']": [467, "Triple Shot", "トリプルショット"]},
                "assignments": {"sets.precast.CorsairRoll['Chaos Roll']": {"head": "{ name=\"Lanun Tricorne +3\", augments={'Enhances \"Winning Streak\" effect',}}"},
                                "sets.buff['Triple Shot']": {"body": "\"Chasseur's Frac +3\""}},
                "weapons": {"range": ["{ name=\"Death Penalty\", augments={'Path: A',}}"]},
                "lockstyle": 12, "received_manual": [], "ammo": {"physical": "\"Chrono Bullet\""},
                "ws_ammo": {"Leaden Salute": "\"Living Bullet\""}, "three_stage": False, "fast_cast": 0, "pup_auto": False,
                "auto_waist": False}}}
    pc = Project.from_json(json.dumps(v2))
    check(pc.is_assigned("sets.precast.CorsairRoll['Chaos Roll']") and pc.lockstyle == 12 and pc.weapons.get("range")
          and pc.ammo.get("physical") and pc.ws_ammo.get("Leaden Salute") and pc._cur().buffs.get("sets.buff['Triple Shot']"),
          "互換: 1.3.0 の形式 (version 2) を全部読む")
    check(not getattr(pc, "load_warnings", []), "互換: 1.3.0 の形式で警告を出さない (%r)" % getattr(pc, "load_warnings", None))
    again = Project.from_json(pc.to_json())
    check(again.to_lua() == pc.to_lua(), "互換: 読み直して保存しても同じ Lua になる")
    r = luac_ok(pc.to_lua())
    if r is None:
        skipped.append("互換: luac")
    else:
        check(r, "互換: 古い作業から作った Lua が構文として正しい")


for title, fn in (("1", t1), ("2", t2), ("3", t3), ("4", t4), ("5", t5), ("6", t6), ("互換", t_compat)):
    section(title, fn)

if skipped:
    sys.stdout.buffer.write(("SKIP: %s\n" % " / ".join(skipped)).encode("utf-8"))
if fails:
    sys.stdout.buffer.write(("FAILED %d 件 (確認 %d 件)\n" % (len(fails), counts["checks"])).encode("utf-8"))
    sys.exit(1)
sys.stdout.buffer.write(("OK: %d checks passed\n" % counts["checks"]).encode("utf-8"))
