"""Check ranged midcast gear and Fast Cast totals from exports."""
from pathlib import Path
import json
from unittest.mock import patch
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import _env
import export_parser as ep
import fastcast
import i18n
from project import Project, atomic_write

MOTE = Path(_env.GS_DATA).parent / "libs/Mote-Include.lua"
JOBS = {"COR": ("sets.RA_TripleShot", 467, "Triple Shot", "トリプルショット"),
        "RNG": ("sets.RA_DoubleShot", 433, "Double Shot", "ダブルショット")}


class ShotTest(unittest.TestCase):
    def tearDown(self):
        i18n.set_lang("ja")

    def test_jobs(self):
        from set_catalog import ALL_JOBS
        for job in ALL_JOBS:
            paths = [e["path"] for e in Project(job).entries()]
            for owner, (path, *_) in JOBS.items():
                self.assertEqual(paths.count(path), int(job == owner))

    @unittest.skipUnless(MOTE.is_file() and Path(_env.LUA51).is_file(), "Mote-Include と Lua 5.1 が必要")
    def test_mote(self):
        for job, (path, buff, en, ja) in JOBS.items():
            for lang in ("ja", "en"):
                i18n.set_lang(lang)
                p = Project(job)
                p.add_pair(1, en, ja)
                p.set_ammo("physical", ep.Item("ammo", "physical", '"physical"'))
                for key, name in [("sets.precast.RA", "snap"), ("sets.RA_STP", "base"),
                                  ("sets.RA_ACC", "acc"), ("sets.idle", "Idle"), ("sets.engaged", "Engaged"),
                                  ("sets.precast.JA['%s']" % en, "activation")]:
                    p.assign(key, ep.parse_equipped_set('sets.exported={head="%s"}' % name))
                for special in ((0, 1, 2, 3) if job == "RNG" else (0, 1)):
                    if special == 2:
                        entries = json.loads((HERE.parent / "ability_gear.json").read_text(encoding="utf-8"))["jobs"]["RNG"]
                        entry = next(e for e in entries if e["ability_en"] == en)
                        p.add_ability_gear(entry, ep.Item("head", "", '"legacy"'))
                    if special:
                        gear = 'body="extra"' if special == 3 else 'head="shot",ammo="wrong"'
                        p.assign(path, ep.parse_equipped_set("sets.exported={" + gear + "}"))
                    saved = Project.from_json(p.to_json())
                    self.assertEqual(p.to_lua(), saved.to_lua())
                    with tempfile.TemporaryDirectory() as tmp:
                        lua, _ = saved.write_lua(tmp)
                        subprocess.run([_env.LUA51, HERE / "shots_lua_test.lua", lua, MOTE,
                                        str(buff), en, str(special)], check=True)


class FastCastTest(unittest.TestCase):
    @unittest.skipUnless(Path(_env.RES, "items.lua").is_file(), "Windower res が必要")
    def test_owner_and_conditions(self):
        for name in ("ＰＩチュリダル+3", "Pitre Churidars +3", "ピトルチュリダル", "ＰＩチュリダル+1",
                     "ＰＩチュリダル+2", "ＰＩチュリダル+4", "ＰＮチュリダル+2", "ウッコサッシュ", "ヘカカラシリス"):
            self.assertEqual(fastcast.item_fast_cast(_env.RES, ep.Item("legs", "", '"%s"' % name)), (0, False), name)
        for name, expected in (("ニビルスタッフ", (4, False)), ("ブンジハット", (10, False)),
                               ("グリオアヴァール", (4, False)), ("リーガルパンプス", (3, True)),
                               ("リーガルパンプス+1", (4, True)), ("賢者の杖", (20, False)),
                               ("フヴェルゲルミル", (0, True)), ("メネロスリング", (-10, False)),
                               ("龍脈の外套", (0, True)), ("ジャリリング", (0, True)),
                               ("ヘルボルガレア", (0, True)), ("ハイドレマスク", (0, True)),
                               ("アンガティルベレー", (0, True))):
            self.assertEqual(fastcast.item_fast_cast(_env.RES, ep.Item("main", "", '"%s"' % name)), expected, name)
        for suffix, bonus in (("", 7), ("+1", 8), ("+2", 9)):
            it = ep.Item("right_ear", "", '"レサジーピアス%s"' % suffix)
            for slot, want in (("right_ear", bonus), ("left_ear", 0)):
                self.assertEqual(fastcast.set_fast_cast(_env.RES, {slot: it})[0::2], (want, []))
        items = ep.parse_equipped_set("""sets.exported={ear1="ロケイシャスピアス",ear2="レサジーピアス+2",
            legs="ＰＩチュリダル+3",left_ring="メネロスリング",back={name="フィフォレケープ+1",augments={'Rank:15'}}}""")
        total, rows, unknown = fastcast.set_fast_cast(_env.RES, items)
        self.assertEqual((total, unknown), (11, []))
        self.assertIn(("left_ring", "メネロスリング", -10), rows)

    def test_fc_scope(self):
        for raw, expected in ((r'\"Fast Cast\"+4%\nPet: \"Fast Cast\"+7%', (4, False)),
                              ('ファストキャスト＋５％ 召喚獣：ファストキャスト＋８％', (5, False)),
                              ('Automaton: Accuracy+40 Fast Cast+10%', (0, False)),
                              ('Fast Cast+5% Set: Fast Cast+2%', (5, True)),
                              ('Fast Cast+4% Unity Ranking: Fast Cast+1～3%', (4, True)),
                              ('Fast Cast+5% Pet: Attack+10', (5, False))):
            self.assertEqual(fastcast._bonus(raw, "head"), expected, raw)
        it = ep.Item("feet", "", """{name="test",augments={'Pet: "Fast Cast"+9','"Fast Cast"+6'}}""")
        self.assertEqual(fastcast.item_fast_cast(None, it), (6, False))
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "items.lua").write_text('[1] = {id=1,en="Hat",ja="帽子"}', encoding="utf-8")
            Path(tmp, "item_descriptions.lua").write_text('[1] = {id=1,en="Fast Cast+9%",ja="ファストキャスト+3%"}', encoding="utf-8")
            self.assertEqual(fastcast.item_fast_cast(tmp, ep.Item("head", "", '"Hat"')), (0, True))

    def test_fc_150(self):
        p = Project("PLD")
        p.set_three_stage(True)
        p.assign("sets.precast.FC", ep.parse_equipped_set('sets.exported={legs="ＰＩチュリダル+3"}'))
        p.set_fast_cast(10, "auto")
        data = json.loads(p.to_json())
        del data["jobs"]["PLD"]["fc_calc"]
        old = Project.from_json(json.dumps(data))
        self.assertFalse(old.fc_confirmed)
        with self.assertRaises(ValueError):
            old.to_lua()
        data["jobs"]["PLD"]["fc_state"] = "manual"
        manual = Project.from_json(json.dumps(data))
        self.assertEqual((manual.fast_cast, manual.fc_state), (10, "manual"))

    def test_cape(self):
        for name in ("フィフォレケープ+１", "フィフォレケープ ＋１", "Fi Follet Cape +1", "fi follet cape+1"):
            for aug, value in [("Rank:1", 1), ("Rank: 5", 5), ("Rank 6", 5), ("ランク１５", 10),
                               ('"Fast Cast"+10', 10), ("ファストキャスト＋５％", 5),
                               ("Rank:12", 0), ("Path: A", 0), ("Fast Cast+20", 0)]:
                it = ep.Item("back", name, """{name="%s",augments={'%s'}}""" % (name, aug))
                self.assertEqual(fastcast.item_fast_cast(None, it), (value, not value))
        for entries, expected in [("'Rank:15','Fast Cast+10'", (10, False)),
                                  ("'Rank:5','Fast Cast+10'", (0, True))]:
            it = ep.Item("back", "", """{name="Fi Follet Cape +1",augments={%s}}""" % entries)
            self.assertEqual(fastcast.item_fast_cast(None, it), expected)
        self.assertEqual(fastcast.item_fast_cast(None, ep.Item("back", "", '"Fi Follet Cape"')), (0, False))
        self.assertEqual(fastcast.item_fast_cast(None, ep.Item("back", "", '"Fi Follet Cape +1"')), (0, True))

    @unittest.skipUnless(Path(_env.RES, "items.lua").is_file(), "Windower res が必要")
    def test_earring(self):
        for name in ("ロケイシャスピアス", "Loquac. Earring", "LOQUACIOUS EARRING"):
            items = ep.parse_equipped_set("""sets.exported={left_ear="%s",
                back={name="フィフォレケープ+1",augments={'Rank:15','"Fast Cast"+10'}}}""" % name)
            self.assertEqual(fastcast.set_fast_cast(_env.RES, items)[0], 12)

    def test_no_double_count(self):
        earring = ep.Item("left_ear", "", """{name="Loquac. Earring",augments={'"Fast Cast"+2'}}""")
        self.assertEqual(fastcast.item_fast_cast(None, earring), (2, False))
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "items.lua").write_text('[14812] = {id=14812,en="Loquac. Earring",ja="ロケイシャスピアス"}', encoding="utf-8")
            Path(tmp, "item_descriptions.lua").write_text('[14812] = {id=14812,en="Fast Cast+2%"}', encoding="utf-8")
            self.assertEqual(fastcast.item_fast_cast(tmp, earring), (2, False))

    @unittest.skipUnless(Path(_env.RES, "items.lua").is_file(), "Windower res が必要")
    def test_variable_fc(self):
        for name in ("タンモガイ", "Tanmogayi +1", "デマサルデーゲン", "ＴＥシャポー+1"):
            item = ep.Item("main", "", '"%s"' % name)
            self.assertEqual(fastcast.item_fast_cast(_env.RES, item), (0, True), name)
        for span in ("＋３～６％", "+1〜3%", "+4-10%", "+3%~6%"):
            with tempfile.TemporaryDirectory() as tmp:
                Path(tmp, "items.lua").write_text('[1] = {id=1,en="Sword",ja="剣"}', encoding="utf-8")
                Path(tmp, "item_descriptions.lua").write_text('[1] = {id=1,en="Fast Cast%s"}' % span, encoding="utf-8")
                self.assertEqual(fastcast.item_fast_cast(tmp, ep.Item("main", "", '"Sword"')), (0, True), span)

    def test_precast_gear(self):
        p = Project("PLD")
        p.set_three_stage(True)
        parse = ep.parse_equipped_set
        normal = parse('sets.exported={main="サクパタソード",ammo="サピエンスオーブ"}')
        other = parse('sets.exported={main="タンモガイ"}')
        p.assign("sets.midcast.interruption", parse('sets.exported={head="test"}'))
        p.assign("sets.precast.FC", normal)
        p.set_fast_cast(2)
        p.assign("sets.precast.FC.Cure", other)
        self.assertNotIn("タンモガイ", p.to_lua())
        self.assertEqual(p.fc_state, "manual")
        p.set_job("WHM")
        p.include_weapons = True
        p.set_job("PLD")
        with self.assertRaises(ValueError):
            p.to_lua()
        p.set_fast_cast(12, "auto")
        with self.assertRaises(ValueError):
            Project.from_json(p.to_json()).to_lua()
        p.set_fast_cast(7)
        p.assign("sets.midcast.Cure", other)
        p.clear("sets.midcast.Cure")
        self.assertIn("local fast_cast = 7 ", Project.from_json(p.to_json()).to_lua())
        p.add_weapon("main", normal["main"])
        self.assertFalse(p.fc_confirmed)
        self.assertFalse(p.cure_fc_differs)
        self.assertEqual(set(p.fc_items()), {"ammo"})
        p.set_fast_cast(2)
        p.clear("weapons:main")
        self.assertFalse(p.fc_confirmed)
        p.assign("sets.precast.FC.Cure", normal)
        p.set_fast_cast(12)
        p.clear("sets.precast.FC.Cure")
        self.assertEqual((p.fast_cast, p.fc_state), (12, "manual"))

    def test_restore_fc_failure(self):
        p = Project("PLD")
        p.include_weapons = True
        p.set_three_stage(True)
        p.assign("sets.midcast.interruption", ep.parse_equipped_set('sets.exported={head="test"}'))
        p.assign("sets.precast.FC", ep.parse_equipped_set('sets.exported={main="サクパタソード",ammo="サピエンスオーブ"}'))
        p.set_job("WHM")  # Shared settings affect inactive jobs too.
        for state in ("auto", "manual"):
            p.set_job("PLD")
            p.set_fast_cast(12, state)
            p.set_job("WHM")
            saved = p.to_json()
            for field in ("fast_cast", "include_weapons", "missing_flag", "assignments", "weapons",
                          "bad_item", "bad_slot", "cure", "cycle", "ammo", "ws_ammo"):
                with self.subTest(state=state, field=field):
                    data = json.loads(saved)
                    jd = data["jobs"]["PLD"]
                    sets = jd["assignments"]
                    if field == "include_weapons":
                        data[field] = "true"
                    elif field == "missing_flag":
                        del data["include_weapons"]
                    elif field == "bad_item":
                        sets["sets.precast.FC"]["main"] = None
                    elif field == "bad_slot":
                        sets["sets.precast.FC"]["invalid"] = '"test"'
                    elif field == "cure":
                        sets["sets.precast.FC.Cure"] = []
                    elif field == "cycle":
                        jd["weapons"] = {"main": [None]}
                    elif field in ("ammo", "ws_ammo"):
                        jd[field] = []
                    else:
                        del jd[field]
                    r = Project.from_json(json.dumps(data))
                    r.set_job("PLD")
                    self.assertTrue(any("fast_cast" in w for w in r.load_warnings))
                    self.assertEqual((r.fast_cast, r.fc_state), (0, "pending"))
                    with self.assertRaises(ValueError):
                        r.to_lua()
                    with tempfile.TemporaryDirectory() as tmp:
                        with self.assertRaises(ValueError):
                            Project.from_json(r.to_json()).write_lua(tmp)
                        self.assertFalse(list(Path(tmp).iterdir()))
                    if field == "assignments":
                        # Restore interruption gear as well when all sets were lost.
                        r.assign("sets.midcast.interruption", ep.parse_equipped_set('sets.exported={head="test"}'))
                    r.set_fast_cast(2)
                    self.assertIn("local fast_cast = 2 ", r.to_lua())
            data = json.loads(saved)
            data["jobs"]["PLD"]["assignments"]["sets.midcast.Cure"] = {"body": None}
            r = Project.from_json(json.dumps(data))
            r.set_job("PLD")
            self.assertTrue(r.load_warnings)
            self.assertEqual((r.fast_cast, r.fc_state), (12, state))
            self.assertIn("local fast_cast = 12 ", r.to_lua())

    def test_old_fc_formats(self):
        for data in ({"job": "PLD", "fast_cast": 12}, {"job": "PLD", "jobs": {"PLD": {"fast_cast": 12}}}):
            r = Project.from_json(json.dumps(data))
            self.assertFalse(r.load_warnings)
            self.assertEqual((r.fast_cast, r.fc_state), (12, "legacy"))
        r = Project.from_json('{"job":"PLD","three_stage":true}')
        self.assertFalse(r.load_warnings)
        self.assertFalse(r.fc_confirmed)

    def test_initial_zero(self):
        p = Project("PLD")
        self.assertFalse(p.has_changes("PLD"))
        p.set_three_stage(True)
        p.assign("sets.midcast.interruption", ep.parse_equipped_set('sets.exported={head="test"}'))
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                Project.from_json(p.to_json()).write_lua(tmp)
            self.assertFalse(list(Path(tmp).iterdir()))
            p.set_fast_cast(0)
            Project.from_json(p.to_json()).write_lua(tmp)
            self.assertIn("local fast_cast = 0 ", Path(tmp, "PLD.lua").read_text(encoding="utf-8"))

    def test_missing_row(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "items.lua").write_text('[1] = {id=1,en="Sapience Orb",ja="サピエンスオーブ"}\n[2] = {id=2,en="Other",ja="他"}', encoding="utf-8")
            Path(tmp, "item_descriptions.lua").write_text('[2] = {id=2,en="Defense+1"}\n[3] = {id=3,en="Fast Cast+2%"}', encoding="utf-8")
            items = ep.parse_equipped_set('sets.exported={ammo="サピエンスオーブ",head="Other"}')
            self.assertEqual(fastcast.set_fast_cast(tmp, items), (0, [], ["サピエンスオーブ"]))

    def test_state(self):
        p = Project("PLD")
        p.set_three_stage(True)
        p.set_fast_cast(40)
        data = json.loads(p.to_json())
        del data["jobs"]["PLD"]["fc_state"]
        old = Project.from_json(json.dumps(data))
        self.assertEqual(old.fast_cast, 40)
        self.assertFalse(Project.from_json(old.to_json()).fc_confirmed)
        with self.assertRaises(ValueError):
            old.to_lua()
        old.assign("sets.precast.FC", ep.parse_equipped_set('sets.exported={ammo="Sapience Orb"}'))
        with self.assertRaises(ValueError):
            Project.from_json(old.to_json()).to_lua()
        old.set_fast_cast(2, "pending")
        restored = Project.from_json(old.to_json())
        self.assertEqual((restored.fast_cast, restored.fc_state), (2, "pending"))
        with self.assertRaises(ValueError):
            restored.to_lua()
        restored.set_fast_cast(2, "auto")
        restored.to_lua()

    def test_cleanup_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "PLD.lua")
            path.write_text("original")
            for op in ("project.os.replace", "project.shutil.copy2"):
                with patch(op, side_effect=OSError("write error")), patch("project.os.remove", side_effect=OSError("cleanup error")):
                    with self.assertRaisesRegex(OSError, "write error.*cleanup error"):
                        if op.endswith("replace"):
                            atomic_write(path, "new")
                        else:
                            Project("PLD").write_lua(tmp)
                self.assertEqual(path.read_text(), "original")

    def test_bad_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            it = ep.Item("left_ear", "", '"Loquac. Earring"')
            with self.assertRaises(FileNotFoundError):
                fastcast.item_fast_cast(tmp, it)
            for name in ("items.lua", "item_descriptions.lua"):
                Path(tmp, name).write_text("invalid", encoding="utf-8")
            with self.assertRaises(ValueError):
                fastcast.item_fast_cast(tmp, it)


if __name__ == "__main__":
    unittest.main()
