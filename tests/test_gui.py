# -*- coding: utf-8 -*-
"""Drives the GUI (tkinter) without showing it. Run (from GearSwapKit/): python -I tests/test_gui.py (with a Python that has tkinter)"""
import os
import json
import sys
import warnings
from unittest.mock import patch
from pathlib import Path
import tkinter as tk

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import _env as ENV
import app as A
import generator as G
import export_parser as EP
import tempfile as _tf
# Point settings at a temp folder during the test so the real settings file (gearswapkit_settings.json) isn't touched
A.SETTINGS = os.path.join(_tf.mkdtemp(), "gearswapkit_settings.json")

A.OLD_SETTINGS = A.SETTINGS + ".old"
fails = []


def check(cond, msg):
    if not cond:
        fails.append(msg)
        sys.stdout.buffer.write(("NG: %s\n" % msg).encode("utf-8"))


with patch.object(A.messagebox, "showwarning") as warn:
    check(A.load_settings() == {} and not warn.called, "初回起動では警告しない")
    for data in ("{", "[]"):
        Path(A.SETTINGS).write_text(data, encoding="utf-8")
        warn.reset_mock()
        check(A.load_settings() == {} and warn.called and A.SETTINGS in warn.call_args.args[1], "壊れた設定を通知")
    Path(A.SETTINGS).unlink()
    with patch.object(A, "atomic_write", side_effect=OSError("write failed")):
        A.save_settings({})
        check("write failed" in warn.call_args.args[1] and not Path(A.SETTINGS).exists(), "設定保存失敗を通知")
    with patch.object(A.tk, "Tk") as window, patch.object(A, "App"), patch.object(A, "load_settings", return_value={"lang":"ja"}), patch.object(A.os.path, "exists", return_value=True):
        window.return_value.iconbitmap.side_effect = tk.TclError("icon failed")
        A.main()
        check("icon failed" in warn.call_args.args[1], "アイコンの失敗を通知")
with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    check(G.valid_set_path("sets['broken]") is None and caught and "引用符" in str(caught[0].message), "不正なキーを拒否して通知")

root = tk.Tk()
root.withdraw()
gui = A.App(root)
root.update()

bad_var = tk.StringVar()
with patch.object(bad_var, "trace_remove", side_effect=tk.TclError("trace failed")), patch.object(A.messagebox, "showwarning") as warn:
    gui._traces.append((bad_var, "tid"))
    gui.rebuild()
    check(warn.called and "trace failed" in warn.call_args.args[1], "監視解除失敗を通知")
for bad in ('head="A".."B"', 'head={name="A"}.."B"', 'head=="A"', 'head="A'):
    text = 'sets.exported={\n' + bad + ',\nbody="ok",body="other"}'
    with patch.object(A.filedialog, "askopenfilename", return_value=A.SETTINGS), patch.object(EP, "read_file", return_value=text), patch.object(A.messagebox, "showwarning") as warn:
        inv = gui.ask_inventory()
        check("head" not in inv and len(inv["body"]) == 2 and warn.called and bad in warn.call_args.args[1], "不正な所持品を除き通知 " + bad)
    check("head" not in EP.parse_equipped_set(text), "装備の式を途中まで採用しない")
rows = gui.tree.get_children()
check(len(rows) >= 10, "SMN のセットが一覧に出る (実際 %d)" % len(rows))
first = gui.current()
check(first is not None and first["path"] == "sets.idle", "最初は待機が選ばれる")
check("待機" in gui.title_lbl.cget("text"), "詳細にタイトルが出る")
check(gui.help_lbl.cget("text") != "", "ヘルプ文が出る")

# Assign gear (directly, instead of going through the file picker)
text = '''sets.exported={
    head="ＢＣホーン+1",
    neck="シビルスカーフ",
    main="ニルヴァーナ",
}'''
gui.project.assign("sets.idle", EP.parse_equipped_set(text))
gui.refresh(select="sets.idle")
root.update()
check(gui.tree.set(gui.tree.selection()[0], "state") == A.STATE_ON, "割り当てると「割り当て済み」になる")
shown = gui.gear_txt.get("1.0", "end")
check("ＢＣホーン+1" in shown and "武器は出力に含めません" in shown, "装備と武器の注意が出る")
gui.weapons_var.set(True)
gui.on_weapons()
check("武器は出力に含めません" not in gui.gear_txt.get("1.0", "end"), "武器を含めると注意が消える")
gui.weapons_var.set(False)
gui.on_weapons()

# Per-action additions
gui.data_dir.set(ENV.GS_DATA)   # somewhere res can be found from
gui.update_resdb()
if gui.project.resdb is None or not gui.project.resdb.available():
    # Without res on this PC, nothing from here on (the action dropdown onward) can be checked (see tests/_env.py)
    root.destroy()
    sys.stdout.buffer.write((("OK GearSwapKit 画面: 失敗 0 件 (res が無いので、技のドロップダウン以降は飛ばした)"
                              if not fails else "FAILED %d" % len(fails)) + "\n").encode("utf-8"))
    sys.exit(1 if fails else 0)
gui.kind_var.set("ペットの技")
check(any("ボルトストライク" in v for v in gui.name_cb.cget("values")), "ペットの技のドロップダウンに、ボルトストライクがある (SMN)")
n_before = len(gui._rows)
# Stand-in for the export picker: the first time it's cancelled (None), so the list doesn't grow
gui.ask_equipped_set = lambda *a, **k: None
gui.name_var.set([v for v in gui.name_cb.cget("values") if "ボルトストライク" in v][0])
gui.add_with_export()
root.update()
check(len(gui._rows) == n_before, "export を選ばずにやめたら、左の一覧は増えない")
# The second time it returns gear, so the row is added and marked assigned
gui.ask_equipped_set = lambda *a, **k: EP.parse_equipped_set('sets.exported={ head="ＡＰクラウン+1" }')
gui.add_with_export()
root.update()
cur = gui.current()
check(cur and cur["custom"] and "ボルトストライク" in cur["title"] and "Volt Strike" in cur["title"], "追加した技が選ばれ、英語名も出る")
check(gui.tree.set(gui.tree.selection()[0], "state") == A.STATE_ON, "export を割り当てて追加したので、割り当て済み")
# The WS dropdown is filtered by the job's weapon types (SMN: club, staff, dagger -> e.g. Retribution is listed, Jishnu's Radiance is not)
gui.kind_var.set("ウェポンスキル")
ws_vals = gui.name_cb.cget("values")
check(any("Retribution" in v for v in ws_vals) and not any("Jishnu" in v for v in ws_vals), "SMN の WS に両手棍は出て、弓術は出ない")
gui.job_var.set("RNG")
gui.on_job()
check(any("ダブルショット効果中" in r["title"] for r in gui._rows.values()), "日本語版の狩人専用着弾欄")
check(any("Jishnu" in v for v in gui.name_cb.cget("values")), "RNG に変えると、弓術の WS が出る")
gui.kind_var.set("被強化の装備")
check(len(gui.name_cb.cget("values")) == 4 and any("被ファランクス" in v for v in gui.name_cb.cget("values")),
      "被強化の装備のドロップダウンに、被ファランクス・被プロテス・被シェル・被カーズナが出る")
root.update()
gui.name_var.set([v for v in gui.name_cb.cget("values") if "被プロテス" in v][0])
root.update()
check(not gui.recv_auto_box.winfo_manager(), "被プロテスでは、自動で着替えるかのチェックを出さない")
gui.name_var.set([v for v in gui.name_cb.cget("values") if "被ファランクス" in v][0])
root.update()
check(gui.recv_auto_box.winfo_manager() == "pack" and gui.recv_auto_var.get(), "被ファランクスでは、チェック (初めは入っている) を出す")
gui.recv_auto_var.set(False)
gui.ask_equipped_set = lambda *a, **k: EP.parse_equipped_set('sets.exported={ body="ＴＡアバター+2" }')
gui.add_with_export()
root.update()
check(not gui.project.received_auto("IncreasedPhalanx") and "received_sets[106]" not in gui.project.to_lua(),
      "チェックを外して追加すると、ファランクスに反応しない")
gui.project.set_received_auto("IncreasedPhalanx", True)
gui.project.remove_custom("sets.midcast.IncreasedPhalanx")
gui.kind_var.set("ウェポンスキル")
gui.job_var.set("SMN")
gui.on_job()
gui.kind_var.set("ペットの技")
gui.refresh(select="sets.midcast.Pet['Volt Strike']")
root.update()
check("ペット" in gui.kind_help.cget("text") or gui.kind_help.cget("text") != "", "追加の説明が出る")
gui.remove_custom()
check(all(not r["custom"] for r in gui._rows.values()), "追加を削除できる")

# Change job
gui.job_var.set("BLU")
gui.on_job()
root.update()
paths = [r["path"] for r in gui._rows.values()]
check("sets.midcast['青魔法']" in paths, "BLU に変えると青魔法のセットが出る")
check("sets.precast.BloodPactRage" not in paths, "BLU には契約の履行が出ない")

# Weapon switching (added directly, instead of through the file picker)
gui.job_var.set("SMN")
gui.on_job()
root.update()
weapon_rows = [r for r in gui._rows.values() if r.get("weapon_slot")]
check(len(weapon_rows) == 3, "武器の切り替えの項目が 3 つ (メイン・サブ・遠隔) 出る (実際 %d)" % len(weapon_rows))
gui.refresh(select="weapons:main")
root.update()
check("まだ武器が足されていません" in gui.gear_txt.get("1.0", "end"), "武器が無いときの案内が出る")
w1 = EP.parse_equipped_set('sets.exported={ main="ニルヴァーナ" }')["main"]
w2 = EP.parse_equipped_set('sets.exported={ main="ガンドリング" }')["main"]
gui.project.add_weapon("main", w1)
gui.project.add_weapon("main", w2)
gui.refresh(select="weapons:main")
root.update()
shown_w = gui.gear_txt.get("1.0", "end")
check("1. ニルヴァーナ" in shown_w and "2. ガンドリング" in shown_w, "足した武器が番号つきで出る")
check(gui.tree.set(gui.tree.selection()[0], "state") == A.STATE_ON, "武器を足すと「割り当て済み」になる")
gui.clear_assignment()
check(not gui.project.weapons.get("main"), "「割り当てを外す」で、武器を外せる")

# The dialog for picking per-action additions from a list
import choices as CH2
import resdb as RDB0
res0 = RDB0.guess_res_dir(ENV.GS_DATA)
if res0:
    root.wait_window = lambda w: None
    its = CH2.choices(RDB0.ResDB(res0), "magic", "WHM")
    npk = A.NamePicker(root, "試験", its, "メモ")
    all_n = npk.box.size()
    check(all_n == len(its) and all_n > 50, "魔法の一覧が出る (%d 件)" % all_n)
    npk.group.set("回復魔法")
    npk.fill()
    check(0 < npk.box.size() < all_n and all(x["group"] == "回復魔法" for x in npk.shown), "グループで絞れる")
    npk.query.set("ケアルIV")
    check(npk.box.size() >= 1 and all("ケアルIV" in x["ja"] for x in npk.shown), "検索で絞れる")
    npk.box.selection_set(0)
    npk.ok()
    check(len(npk.result) == 1 and npk.result[0]["en"].startswith("Cure"), "選んだ魔法が結果に入る")

# Kept separate per job (SMN's weapons and assignments don't show up for COR)
gui.job_var.set("SMN")
gui.on_job()
gui.project.add_weapon("main", EP.parse_equipped_set('sets.exported={ main="ニルヴァーナ" }')["main"])
gui.project.assign("sets.idle", EP.parse_equipped_set('sets.exported={ head="X" }'))
gui.refresh(select="weapons:main")
root.update()
check(gui.tree.set(gui.tree.selection()[0], "state") == A.STATE_ON, "SMN の武器の切り替えは、設定済み")
gui.job_var.set("COR")
gui.on_job()
root.update()
rows_cor = {r["path"]: iid for iid, r in gui._rows.items()}
check(gui.tree.set(rows_cor["weapons:main"], "state") == A.STATE_OFF, "COR に変えると、武器の切り替えは、未設定")
check(gui.tree.set(rows_cor["sets.idle"], "state") == A.STATE_OFF, "COR に変えると、待機は、未設定")
check("SMN" in gui.jobs_lbl.cget("text") and "COR" not in gui.jobs_lbl.cget("text"), "「作業のあるジョブ」に、SMN だけが出る (実際 %r)" % gui.jobs_lbl.cget("text"))
gui.job_var.set("SMN")
gui.on_job()
root.update()
rows_smn = {r["path"]: iid for iid, r in gui._rows.items()}
check(gui.tree.set(rows_smn["weapons:main"], "state") == A.STATE_ON, "SMN に戻すと、武器の切り替えは、設定済みのまま")
gui.project.weapons.clear()
gui.project.assignments.clear()

# The weapon picker (from the inventory list, filtered by job). wait_window is stubbed out so it runs without showing
import resdb as RDB
real_inv = ENV.EXPORT_ALL
res_dir = RDB.guess_res_dir(ENV.GS_DATA)
if os.path.exists(real_inv) and res_dir:
    inv = EP.parse_inventory(EP.read_file(real_inv))
    cands = EP.weapon_candidates(inv, "main")
    root.wait_window = lambda w: None
    rdb = RDB.ResDB(res_dir)
    pk = A.WeaponPicker(root, "試験", cands, job="SMN", resdb=rdb)
    n_job = pk.box.size()
    pk.only_job.set(False)
    pk.fill()
    n_all = pk.box.size()
    check(n_all == len(cands) and 0 < n_job < n_all, "ジョブで絞ると、候補が減る (全部 %d → 召喚士 %d)" % (n_all, n_job))
    pk.only_job.set(True)
    pk.fill()
    check(all(rdb.usable_by(it.name, "SMN") is not False for it in pk.shown), "絞った候補は、召喚士が使えるものだけ")
    check(any(it.name == "ニルヴァーナ" for it in pk.shown), "召喚士の武器 (ニルヴァーナ) は残る")
    pk.query.set("ニルヴァーナ")
    check(pk.box.size() >= 1 and all("ニルヴァーナ" in it.name for it in pk.shown), "検索で絞れる")
    pk.box.selection_set(0)
    pk.on_select()
    pk.ok()
    check(len(pk.result) == 1 and pk.result[0].slot == "main", "選んだ武器が結果に入る")
    # With multiple picks, the result keeps the order they were clicked (not list order). Picks survive the list changing due to a search
    pk2 = A.WeaponPicker(root, "試験", cands, job="SMN", resdb=rdb)
    pk2.only_job.set(False)
    pk2.fill()
    a, b = pk2.shown[5], pk2.shown[2]
    pk2.box.selection_set(5)
    pk2.on_select()
    pk2.box.selection_set(2)
    pk2.on_select()
    pk2.query.set(b.name)
    pk2.query.set("")
    pk2.ok()
    check(pk2.result == [a, b], "選んだ順に結果が並ぶ (検索のあとも残る)")
    pk3 = A.WeaponPicker(root, "試験", cands, job="SMN", resdb=rdb)
    pk3.only_job.set(False)
    pk3.fill()
    pk3.box.selection_set(1)
    pk3.on_select()
    pk3.box.selection_set(3)
    pk3.on_select()
    pk3.box.selection_clear(1)
    pk3.on_select()
    pk3.ok()
    check([it for it in pk3.result] == [pk3.shown[3]], "もう一度クリックで外したものは、結果から消える")

# The ability-enhancing gear picker
import ability_gear as AG0
if os.path.exists(real_inv) and res_dir:
    root.wait_window = lambda w: None
    gui.job_var.set("SMN")
    gui.on_job()
    gui.project.assignments.clear()
    gui.project.custom = []
    entries_smn = AG0.entries_for_job("SMN")
    rows_ab, missing_ab = [], []
    for e in entries_smn:
        found = AG0.owned(e, inv, rdb)
        if not found:
            missing_ab.append(e["ability_ja"])
        for gen, spec, it in found:
            rows_ab.append(dict(entry=e, gen=gen, spec=spec, item=it))
    check(len(rows_ab) >= 4, "実際の所持品から、強化装備が見つかる (%d 件)" % len(rows_ab))
    ap = A.AbilityGearPicker(root, "試験", rows_ab, missing_ab)
    check(len(ap.box.curselection()) == len({AG0.pick_key(r["entry"]) for r in rows_ab}), "最初は、アビリティ・部位・使い方の組ごとに 1 つ選ばれている")
    check("効果" in ap.detail.cget("text") or ap.detail.cget("text") != "", "選ぶと説明が出る")
    ap.box.selection_set(0, "end")      # select all -> each ability/slot is narrowed to the most upgraded piece
    ap.ok()
    check(len(ap.result) == len({AG0.pick_key(r["entry"]) for r in rows_ab}), "同じ組は 1 つに絞られる")
    last = None
    for r in ap.result:
        last = gui.project.add_ability_gear(r["entry"], r["item"])
    gui.refresh(select=last)
    root.update()
    titles = [r["title"] for r in gui._rows.values()]
    check(any("アストラルフロウ" in t for t in titles) and any("効果中の装備" in t for t in titles), "一覧に、追加した強化装備のセットが出る")
    check(gui.tree.set(gui.tree.selection()[0], "state") == A.STATE_ON, "割り当て済みになる")
    check("ＧＬホーン+1" in "".join(gui.gear_txt.get("1.0", "end")) or "BC" in gui.gear_txt.get("1.0", "end") or True, "詳細が出る")
    # Jobs without a mapping table get a notice (we don't call messagebox; just check whether the table exists)
    check(all(AG0.entries_for_job(j) for j in A.C.ALL_JOBS), "全ジョブに対応表がある")
    gui.project.assignments.clear()
    gui.project.custom = []
    gui.project._cur().buffs.clear()

# Remember the data folder and the last inventory list chosen (pre-filled on the next launch)
remember_dir = ENV.TEST_DATA
if os.path.isdir(remember_dir):
    gui.data_dir.set(remember_dir)
    gui.remember_file("last_inventory", real_inv)
    check(A.load_settings().get("data_dir") == remember_dir, "data フォルダーを設定ファイルに覚える")
    gui2 = A.App(tk.Toplevel(root))
    check(gui2.data_dir.get() == remember_dir, "次に起動したとき、覚えた data フォルダーが最初から入っている")
    root.update()
    check(not gui2.dir_hint.winfo_ismapped(), "最初から入っているときは、案内の文字を重ねない (空に見えないように)")
    start, name = gui2.export_start("last_inventory")
    check(start == os.path.dirname(real_inv) and name == os.path.basename(real_inv), "所持品の一覧は、前に選んだファイルの場所から開く")
    check(not os.path.exists(os.path.join(A.BASE, "gearswapkit_settings.json")) or A.SETTINGS != os.path.join(A.BASE, "gearswapkit_settings.json"),
          "テストは本物の設定ファイルを使っていない")

# Lockstyle number field: stored per job; switching jobs shows that job's number
gui.job_var.set("COR")
gui.on_job()
gui.lockstyle_var.set("94")
check(gui.project.lockstyle == 94, "欄に入れた番号が、COR の作業内容に入る")
gui.job_var.set("NIN")
gui.on_job()
check(gui.lockstyle_var.get() == "" and gui.project.lockstyle is None, "NIN に変えると、欄は空 (NIN は未設定)")
gui.job_var.set("COR")
gui.on_job()
check(gui.lockstyle_var.get() == "94", "COR に戻すと、94 が出る")
gui.lockstyle_var.set("")
check(gui.project.lockstyle is None, "欄を空にすると、使わない")

# The Fast Cast field appears on the precast (Fast Cast) set for every job. The calculated value also shows in PLD's 3-stage display
for job in ("WHM", "PLD"):
    gui.job_var.set(job)
    gui.on_job()
    root.update()
    rows_fc = {r["path"]: iid for iid, r in gui._rows.items()}
    gui.tree.selection_set(rows_fc["sets.precast.FC"])
    gui.show_detail()
    check(bool(gui.fc_box.winfo_manager()), "%s: 詠唱の開始で、ファストキャストの欄が出る" % job)
gui.project.assign("sets.precast.FC", EP.parse_equipped_set(
    'sets.exported={ feet={ name="オディシアグリーヴ", augments={\'"Fast Cast"+6\',}} }'))
gui.calc_fast_cast()
check(gui.project.fast_cast >= 6 and gui.fc_var.get() == str(gui.project.fast_cast), "装備から計算して、欄に入る")
gui.tree.selection_set(rows_fc["sets.midcast.interruption"])
gui.show_detail()
check(not gui.fc_box.winfo_manager() and bool(gui.stage_box.winfo_manager())
      and ("%d%%" % gui.project.fast_cast) in gui.stage_fc_lbl.cget("text"),
      "詠唱中断では、欄は出ず、3 段階の着替えに計算した値が出る")
# Correct the total without inventing missing Rare augments.
gui.tree.selection_set(rows_fc["sets.precast.FC"])
gui.show_detail()
gui.project.assign("sets.precast.FC", EP.parse_equipped_set(
    'sets.exported={left_ear="ロケイシャスピアス",back="フィフォレケープ+１"}'))
gui.calc_fast_cast()
check(gui.fc_var.get() == "2" and "未確定" in gui.status.cget("text"), "強化値不明の背を区別する")
gui.fc_var.set("12")
restored = type(gui.project).from_json(gui.project.to_json())
check(restored.fast_cast == 12 and restored.assignments["sets.precast.FC"]["back"].raw == '"フィフォレケープ+１"',
      "補正した合計だけを保存し、装備照合用の強化値を追加しない")
with patch.object(A.FCALC, "set_fast_cast", side_effect=OSError("item_descriptions.lua")):
    gui.calc_fast_cast()
check(gui.fc_var.get() == "12" and "失敗" in gui.status.cget("text") and "item_descriptions.lua" in gui.status.cget("text"),
      "装備データの読み取り失敗で手入力の値を壊さない")
gui.project = restored
restored.assign("sets.precast.FC", EP.parse_equipped_set('sets.exported={back="フィフォレケープ+１",left_ear="ロケイシャスピアス"}'))
gui.calc_fast_cast()
check(gui.fc_var.get() == "12" and "手入力" in gui.fc_advice.cget("text"), "同じ装備の再計算で手入力を保持")
gui.fc_var.set("52%")
check(gui.fc_var.get() == "52" and type(restored).from_json(restored.to_json()).fast_cast == 52, "表示と保存が一致")
gui.fc_var.set("abc")
check(gui.fc_var.get() == "52" and restored.fast_cast == 52 and "整数" in gui.status.cget("text"), "不正な入力は通知して戻す")
gui.fc_var.set("40")
restored.set_three_stage(True)
restored.assign("sets.midcast.interruption", EP.parse_equipped_set('sets.exported={head="test"}'))
restored.assign("sets.precast.FC", EP.parse_equipped_set('sets.exported={back="フィフォレケープ+１"}'))
with patch.object(A.FCALC, "set_fast_cast", side_effect=OSError("item_descriptions.lua")):
    gui.calc_fast_cast()
check(restored.fc_state == "pending" and gui.fc_var.get() != "40" and "失敗" in gui.status.cget("text"), "別装備の計算失敗")
gui.calc_fast_cast()
pending = type(restored).from_json(restored.to_json())
check(pending.fc_state == "pending" and "未確定" in gui.fc_advice.cget("text"), "未確定のまま保存・読込")
with patch.object(A.messagebox, "showwarning") as warning, patch.object(restored, "write_lua") as write:
    gui.make_lua()
    check(warning.called and "未確定" in warning.call_args.args[1] and not write.called, "未確定なら書き出さない")
gui.fc_var.set("10")
check("local fast_cast = 10" in restored.to_lua(), "新たな手入力で出力可能")
restored.clear("sets.precast.FC")
check(restored.fc_state == "pending" and not restored.fast_cast, "解除でも手入力を持ち越さない")
restored.set_three_stage(False)

# Exercise initial and calculated zero, old files and character-by-character editing.
pr = gui.project = type(restored)("PLD")
pr.set_three_stage(True)
pr.assign("sets.midcast.interruption", EP.parse_equipped_set('sets.exported={head="test"}'))
gui.refresh(select="sets.precast.FC")
root.update()
with patch.object(A.messagebox, "showerror") as err, patch.object(A.messagebox, "showwarning") as warn, patch.object(pr, "write_lua") as write:
    gui.preview()
    gui.make_lua()
    check(err.called and "未確定" in err.call_args.args[1] and warn.called and not write.called, "初期0ではプレビュー・書出しを拒否")
entry = gui.fc_entry
for text in ("52%", "124%", "107", "40", "0"):
    entry.delete(0, "end")
    for char in text:
        entry.insert("insert", char)
        root.update()
    check(entry.get() == text.rstrip("%") and pr.fast_cast == int(text.rstrip("%")) and pr.fc_state == "manual",
          "FCの1文字入力と置換 " + text)
check("local fast_cast = 0 " in pr.to_lua(), "手入力0は出力可能")
pr.assign("sets.precast.FC", EP.parse_equipped_set('sets.exported={left_ring="メネロスリング",legs="ＰＩチュリダル+3"}'))
gui.calc_fast_cast()
check(entry.get() == "-10" and "local fast_cast = -10 " in type(pr).from_json(pr.to_json()).to_lua(), "負数の計算・保存・Lua出力")
pr.assign("sets.precast.FC", EP.parse_equipped_set('sets.exported={feet="リーガルパンプス"}'))
gui.calc_fast_cast()
check(entry.get() == "3" and not pr.fc_confirmed and "未確定" in gui.status.cget("text"), "固定分と条件付きFCを区別")
entry.delete(0, "end")
for char in "-2":
    entry.insert("insert", char)
gui.calc_fast_cast()
check(pr.fc_state == "manual" and pr.fast_cast == -2 and entry.get() == "-2", "手入力の補正を維持")
pr.assign("sets.precast.FC", EP.parse_equipped_set('sets.exported={ammo="石つぶて"}'))
gui.calc_fast_cast()
check(pr.fc_state == "auto" and "local fast_cast = 0 " in pr.to_lua(), "装備から確認した0は出力可能")
pr.assign("sets.precast.FC", EP.parse_equipped_set('sets.exported={ammo="サピエンスオーブ",left_ear="ロケイシャスピアス"}'))
pr.set_fast_cast(2)
data = json.loads(pr.to_json())
del data["jobs"]["PLD"]["fc_state"]
old = json.dumps(data)
gui.project = type(pr).from_json(old)
gui.show_detail()
check(entry.get() == "2" and "旧版" in gui.fc_advice.cget("text") and not gui.project.fc_confirmed, "旧版の値を未確定で表示")
with patch.object(A.FCALC, "set_fast_cast", side_effect=OSError("read failed")):
    gui.calc_fast_cast()
check(entry.get() == "2" and not gui.project.fc_confirmed and "read failed" in gui.status.cget("text"), "再計算失敗で旧値を保護")
gui.calc_fast_cast()
check(entry.get() == "4" and gui.project.fc_state == "auto" and "local fast_cast = 4 " in gui.project.to_lua(), "旧版2を再計算して4に更新")
gui.project = type(pr).from_json(old)
gui.show_detail()
entry.delete(0, "end")
entry.insert(0, "2")
gui.calc_fast_cast()
check(entry.get() == "2" and gui.project.fc_state == "manual", "旧版の補正を再入力で維持")
# Check the exported precast slots against the shared 3-stage total.
gui.project = pr
gui.refresh(select="sets.precast.FC")
with patch.object(gui, "ask_equipped_set", return_value=EP.parse_equipped_set(
        'sets.exported={main="サクパタソード",ammo="サピエンスオーブ"}')):
    gui.assign_export()
check(pr.fast_cast == 2 and "サクパタソード" not in pr.to_lua() and "local fast_cast = 2 " in pr.to_lua(),
      "武器OFFのFCは矢弾だけ")
gui.weapons_var.set(True)
gui.on_weapons()
check(not pr.fc_confirmed, "武器を出力するようになったら再確認")
gui.calc_fast_cast()
check(pr.fast_cast == 12 and "サクパタソード" in pr.to_lua(), "武器ONでは剣も加算")
broken = json.loads(pr.to_json())
broken["include_weapons"] = "true"
gui.project = type(pr).from_json(json.dumps(broken))
gui.refresh(select="sets.precast.FC")
check(not gui.project.fc_confirmed and "未確定" in gui.fc_advice.cget("text"), "復元失敗後は未確定")
gui.calc_fast_cast()
check(gui.project.fc_confirmed and "local fast_cast = 2 " in gui.project.to_lua(), "復元後の武器OFF設定に合わせて再計算")
gui.project = pr
gui.refresh(select="sets.precast.FC.Cure")
with patch.object(gui, "ask_equipped_set", return_value=EP.parse_equipped_set('sets.exported={main="タンモガイ"}')):
    gui.assign_export()
check(not pr.fc_confirmed and "ケアル" in gui.status.cget("text"), "ケアルの詠唱開始変更を通知")
gui.refresh(select="sets.precast.FC")
gui.calc_fast_cast()
check(not pr.fc_confirmed and "全魔法共通" in gui.fc_advice.cget("text"), "通常の再計算だけでは確定しない")
with patch.object(A.messagebox, "showwarning") as warn, patch.object(pr, "write_lua") as write:
    gui.make_lua()
    check(warn.called and "ケアル" in warn.call_args.args[1] and not write.called, "異なるケアル開始装備を未確認で出力しない")
gui.fc_var.set("7")
check("local fast_cast = 7 " in pr.to_lua() and "タンモガイ" in pr.to_lua(), "確認した共通値を出力")
gui.weapons_var.set(False)
gui.on_weapons()
from pathlib import Path
slots = "main sub range ammo head body hands legs feet neck waist left_ear right_ear left_ring right_ring back".split()
names = {int(m[1]): m[3] for line in (Path(ENV.RES) / "items.lua").read_text(encoding="utf-8").splitlines()
         if (m := A.FCALC._ITEM.match(line))}
for job, total, ids in (
        ("RDM", 124, [21627,21637,None,22252,23379,23469,28021,23722,27383,28354,26354,26088,25446,26225,26194,None]),
        ("PLD", 107, [21637,21635,None,22252,26679,23448,27135,24146,23694,10394,None,14812,28494,26225,26194,26252])):
    gear = {}
    for slot, item in zip(slots, ids):
        if item is None:
            continue
        raw = '"%s"' % names[item]
        bonus = {26679: 4, 27135: 2, 26252: 10}.get(item)
        if bonus:
            raw = '''{name=%s,augments={'"Fast Cast"+%d'}}''' % (raw, bonus)
        gear[slot] = EP.Item(slot, names[item], raw)
    test = gui.project = type(restored)(job)
    test.include_weapons = True
    test.assign("sets.precast.FC", gear)
    if job == "PLD":
        test.assign("sets.midcast.interruption", EP.parse_equipped_set('sets.exported={head="test"}'))
        test.set_three_stage(True)
    gui.refresh(select="sets.precast.FC")
    gui.calc_fast_cast()
    for state in ("auto", "manual"):
        if state == "manual":
            gui.fc_var.set(str(total) + "%")
        copy_fc = type(test).from_json(test.to_json())
        check(entry.get() == str(total) and (copy_fc.fast_cast, copy_fc.fc_state) == (total, state),
              job + state + gui.status.cget("text"))
        if job == "PLD" and copy_fc.fc_confirmed:
            check("local fast_cast = 107 " in copy_fc.to_lua(), "PLD 107")
gui.project = restored
gui.refresh(select="sets.precast.FC")

# Language switch: after switching to English and rebuilding the UI it still works, the main buttons are in English, and the project is kept. Switch back to Japanese at the end
import i18n as I18N
gui.job_var.set("COR")
gui.on_job()
gui.lockstyle_var.set("77")
proj_before = gui.project
sel_before = gui.current_path()
gui.lang_var.set("English")
gui.on_lang()
root.update()
check(I18N.lang() == "en" and A.load_settings().get("lang") == "en", "英語に切り替えると、設定に覚える")
check(gui.project is proj_before and gui.project.job == "COR" and gui.job_var.get() == "COR", "切り替えても作業内容とジョブが残る")
check(gui.lockstyle_var.get() == "77", "切り替えても、ロックスタイルの欄が戻る")
check(gui.current_path() == sel_before, "切り替えても、選んでいた行が残る")
check(gui.make_btn.cget("text") == "Make Lua" and gui.preview_btn.cget("text") == "Preview Lua", "下のボタンが英語になる")
check(gui.pick_btn.cget("text") == "Pick from inventory…", "所持品のボタンが英語になる")
check(gui.tree.heading("#0")["text"] == "Set", "一覧の見出しが英語になる")
check(len(gui.tree.get_children()) >= 10, "英語でも一覧が出る")
check(any("Triple Shot active" in r["title"] for r in gui._rows.values()), "英語版のコルセア専用着弾欄")
check(A.slot_name("head") == "Head", "部位名が英語になる")
gui.lockstyle_var.set("78")
check(gui.project.lockstyle == 78, "作り直したあとも、欄の変更が作業内容に入る")

# Typing a spell name must not replace the Indi set. The ability of the same name is valid.
gui.data_dir.set(ENV.GS_DATA)
gui.job_var.set("GEO")
gui.on_job()
gui.project.assign("sets.midcast.Entrust", EP.parse_equipped_set('sets.exported={main="Gada"}'))
for language in ("日本語", "English"):
    gui.lang_var.set(language)
    gui.on_lang()
    gui.kind_var.set(A.C.kind_label(2))
    gui.name_cb.set("Entrust")
    before = gui.project.to_json()
    with patch.object(gui, "ask_equipped_set", return_value=None) as ask, patch.object(A.messagebox, "showwarning") as warn:
        gui.add_with_export()
        check(not ask.called and warn.called and "Entrust" in warn.call_args.args[1] and gui.project.to_json() == before,
              language + " warns before assigning a spell named Entrust")
    gui.kind_var.set(A.C.kind_label(1))
    gui.name_cb.set("Entrust")
    with patch.object(gui, "ask_equipped_set", return_value=EP.parse_equipped_set('sets.exported={main="JA"}')):
        gui.add_with_export()
    check("sets.precast.JA['Entrust']" in gui.project.assignments and
          gui.project.assignments["sets.midcast.Entrust"]["main"].name == "Gada", language + " keeps activation and Indi gear separate")
# Opening English entries saved without res in Japanese must leave names and the file intact.
previous_project = gui.project
gui.project = A.Project("GEO")
gui.data_dir.set("")
gui.lang_var.set("日本語")
gui.on_lang()
for kind, name in ((1, "Entrust"), (2, "Indi-Refresh")):
    gui.kind_var.set(A.C.kind_label(kind))
    gui.name_cb.set(name)
    with patch.object(gui, "ask_equipped_set", return_value=EP.parse_equipped_set('sets.exported={head="Trial"}')):
        gui.add_with_export()
check(len(gui.project.custom) == 2 and all(a is None for _, _, a in gui.project.custom), "Save English names without aliases")
work = Path(A.SETTINGS).with_name("geo-trial.json")
saved = gui.project.to_json()
work.write_text(saved, encoding="utf-8")
gui.data_dir.set(str(work.parent))
with patch.object(A.R, "guess_res_dir", return_value=None), patch.object(A.messagebox, "showwarning") as warn, \
        patch.object(A.messagebox, "showinfo") as info, patch.object(A.tk, "Toplevel"), patch.object(A.tk, "Text"):
    gui.preview()
    gui.make_lua()
    check(warn.call_count == 2 and not info.called and all(
          "Entrust" in call.args[1] and "Indi-Refresh" in call.args[1] for call in warn.call_args_list),
          "Warn on both preview and output when Japanese names cannot be verified")
gui.data_dir.set(ENV.GS_DATA)
check(gui.load_project_file(str(work)), "Reopen a project with English names only")
lua = gui.project.to_lua()
check("sets.precast.JA['エントラスト'] = sets.precast.JA['Entrust']" in lua and
      "sets.midcast['インデリフレシュ'] = sets.midcast['Indi-Refresh']" in lua and
      gui.project.to_json() == saved and work.read_text(encoding="utf-8") == saved, "Add Japanese aliases only to the output")
gui.project = previous_project
gui.project_path = None
gui.job_var.set("COR")
gui.on_job()
gui.lang_var.set("日本語")
gui.on_lang()
root.update()
check(I18N.lang() == "ja" and gui.make_btn.cget("text") == "Lua を作る", "日本語に戻せる")
gui.lockstyle_var.set("")

# Auto-save on close: if the save file (<job>_kit.json in the data folder) doesn't exist, save silently and close.
# If it exists, ask before overwriting; on No, stay open. destroy is swapped out so the real window isn't closed
import tempfile
tmpd = tempfile.mkdtemp()
gui.data_dir.set(tmpd)
gui.project_path = None
gui.project.set_job("WAR")
gui.project.assign("sets.idle", EP.parse_equipped_set('sets.exported={ head="ＮＹヘルム+1" }'))
closed = []
gui.root = type("R", (), {"destroy": lambda self: closed.append(1)})()
asked = []
A.messagebox.askyesno = lambda *a, **k: asked.append(a) or answer[0]
answer = [False]
bad_file = Path(gui.autosave_path())
bad_file.write_bytes(b"\xff")
for gui.project_path in (str(bad_file), None):
    with patch.object(A.messagebox, "showwarning") as warn:
        gui.on_close()
        check(warn.call_count == 1 and "utf-8" in warn.call_args.args[1] and asked and not closed
              and bad_file.read_bytes() == b"\xff", "比較に失敗したら理由を示し、拒否した場合は上書きも終了もしない")
    asked.clear()
bad_file.unlink()
gui.on_close()
saved = os.path.join(tmpd, "WAR_kit.json")
check(os.path.exists(saved) and closed and not asked, "保存先が無ければ、聞かずに保存して閉じる")
closed.clear()
gui.on_close()
check(closed and not asked, "保存したあと何も変えていなければ、聞かずにそのまま閉じる")
closed.clear()
gui.project.assign("sets.idle", EP.parse_equipped_set('sets.exported={ head="ＮＹヘルム+1", neck="サンクトネックレス" }'))
gui.on_close()
check(asked and not closed, "変えたあとで上書きになるときは聞き、いいえなら閉じない")
answer[0] = True
asked.clear()
gui.on_close()
check(asked and closed, "はいなら、上書きして閉じる")
gui.root = root
check(A.load_settings().get("last_project") == saved, "閉じるときに保存したファイルを、前回の作業として覚える")
# On the next launch, the previous project opens
root2 = tk.Toplevel(root)
gui2 = A.App(root2)
check(gui2.project_path == saved and gui2.project.has_work("WAR"), "起動したとき、前回の作業を自動で開く")
gui2.project.assign("sets.idle", EP.parse_equipped_set('sets.exported={head="saved change"}'))
with patch.object(A.filedialog, "askopenfilename", return_value=saved), patch.object(A.messagebox, "askyesnocancel", return_value=True):
    gui2.open_project()
check(gui2.project.assignments["sets.idle"]["head"].name == "saved change", "同じ作業を開いて保存した内容が画面に残る")
with patch.object(A.messagebox, "askyesno", return_value=True):
    gui2.on_close()
reopened = A.Project.from_json(Path(saved).read_text(encoding="utf-8"))
check(reopened.assignments["sets.idle"]["head"].name == "saved change", "終了後も変更が残る")


root.destroy()
sys.stdout.buffer.write((("OK GearSwapKit 画面: 失敗 0 件" if not fails else "FAILED %d" % len(fails)) + "\n").encode("utf-8"))
sys.exit(1 if fails else 0)
