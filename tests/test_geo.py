"""Check GEO Entrust activation and Indi casts after saving and regenerating Lua."""
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import mock_open, patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import _env
import export_parser as ep
import generator
import i18n
from project import Project
from resdb import ResDB

MOTE = Path(_env.GS_DATA).parent / "libs/Mote-Include.lua"
INDI = "sets.midcast.Entrust"
JA = "sets.precast.JA['Entrust']"
GEO = "sets.midcast['風水魔法']"


def gear(slots):
    return ep.parse_equipped_set("sets.exported={" + slots + "}")


def full_set(label, main=None):
    return gear(",".join('%s="%s"' % (slot, main if main and slot == "main" else label) for slot in ep.SLOTS))


class EntrustTest(unittest.TestCase):
    def tearDown(self):
        i18n.set_lang("ja")

    def test_assignment(self):
        p = Project("GEO")
        self.assertEqual([e["path"] for e in p.entries()].count(INDI), 1)
        self.assertEqual(p.add_pair(1, "Entrust", "エントラスト"), "ok")
        p.assign(JA, gear('hands="JA"'))
        p.assign(INDI, gear('main="Gada"'))
        self.assertNotIn("Gada", p.to_lua())  # Weapon output is off.
        p.include_weapons = True
        self.assertIn("Gada", p.to_lua())
        p.add_weapon("main", ep.Item("main", "", '"Cycle"'))
        self.assertNotIn("Gada", p.to_lua())  # Weapon cycles still exclude managed slots.
        self.assertNotIn(INDI, [e["path"] for e in Project("RDM").entries()])

    def test_same_name(self):
        p = Project("GEO")
        self.assertEqual(p.add_custom(2, "Entrust"), ("dup", None))
        self.assertEqual(p.add_pair(2, "Entrust", None), "dup")
        self.assertEqual(p.add_pair(1, "Entrust", "エントラスト"), "ok")
        self.assertEqual(p.add_custom(2, "Indi-Refresh")[0], "ok")
        self.assertEqual(Project("RDM").add_custom(2, "Entrust")[0], "ok")

    def test_saved_collision(self):
        other = "sets.midcast['Indi-Refresh']"
        for lang in ("ja", "en"):
            i18n.set_lang(lang)
            for collision in ("sets.midcast['Entrust']", 'sets["midcast"]["Entrust"]'):
                job = {"custom": [[collision, "Entrust"], [other, "Indi", INDI], [JA, "JA"]],
                       "assignments": {INDI: {"main": '"Gada"'}, collision: {"main": '"Wrong"'},
                                       other: {"head": '"Hat"'}, JA: {"main": '"Ability"'}}}
                for data in (dict(job="GEO", include_weapons=True, **job),
                             dict(job="GEO", include_weapons=True, jobs={"GEO": job})):
                    with self.subTest(lang=lang, collision=collision, old="jobs" not in data):
                        p = Project.from_json(json.dumps(data))
                        self.assertTrue(any("custom sets" in w and "Entrust" in w for w in p.load_warnings))
                        self.assertTrue(any("custom alias " + INDI in w for w in p.load_warnings))
                        lua = p.to_lua()
                        self.assertEqual(lua.count(INDI + " = "), 1)
                        self.assertNotIn("Wrong", lua)
                        self.assertIn("Wrong", p.to_json())  # Keep unused gear from conflicting assignments.
                        for item in ("Gada", "Hat", "Ability"):
                            self.assertIn(item, lua)
                        self.assertEqual(Project.from_json(p.to_json()).to_lua(), lua)

    def test_bad_gear(self):
        p = Project.from_json(json.dumps({"job": "GEO", "include_weapons": True, "assignments": {
            INDI: {"main": "broken()"}, GEO: {"main": '"Idris"'}}}))
        self.assertTrue(any(INDI in msg and "main" in msg for msg in p.load_warnings), p.load_warnings)
        lua = p.to_lua()
        self.assertIn('main="Idris"', lua)
        self.assertNotIn("broken()", lua)
        self.assertNotIn(INDI + " = {", lua)

    def test_legacy_alias_warnings(self):
        p = Project("GEO")
        key = "sets.midcast['Indi-Refresh']"
        alias = "sets.midcast['インデリフレシュ']"
        self.assertEqual(p.add_custom(2, "Indi-Refresh"), ("ok", key))
        self.assertEqual(p.add_custom(2, "Indi-Refresh"), ("dup", None))
        p.assign(key, gear('head="single"'))
        before = p.to_json()
        for rows in (b"broken", b'[1]={en="Indi-Refresh",ja="\xff"}',
                     '[1]={en="Indi-Refresh",ja="インデリフレシュ"}\n[2]={en="Indi-Refresh",ja="インデ別名"}'.encode()):
            with self.subTest(rows=rows):
                p.set_resdb(ResDB(_env.RES))
                with patch("resdb.open", mock_open(read_data=rows), create=True):
                    lua = p.to_lua()
                self.assertIn(key + " = {", lua)
                self.assertNotIn(alias + " = ", lua)
                self.assertTrue(any("Indi-Refresh" in s for s in p.alias_warnings))
                self.assertEqual(p.to_json(), before)
        i18n.set_lang("en")
        self.assertIn(key + " = {", p.to_lua())
        self.assertFalse(p.alias_warnings)
        i18n.set_lang("ja")
        p.set_resdb(ResDB(_env.RES))
        self.assertEqual(p.to_lua().count(alias + " = " + key), 1)
        self.assertFalse(p.alias_warnings)
        # An alias must not replace an explicit entry in a saved project.
        p.custom.append((alias, "既存", None))
        p.assign(alias, gear('head="Existing"'))
        lua = p.to_lua()
        self.assertIn('head="Existing"', lua)
        self.assertNotIn(alias + " = " + key, lua)
        self.assertTrue(any("Indi-Refresh" in s for s in p.alias_warnings))

        p = Project("GEO")
        self.assertEqual(p.add_custom(1, "Entrust"), ("ok", JA))
        p.assign(JA, gear('hands="JA"'))
        p.assign(INDI, gear('neck="duration"'))
        p.set_resdb(ResDB(_env.RES))
        with patch("resdb.open", side_effect=PermissionError("job_abilities.lua"), create=True):
            lua = p.to_lua()
        self.assertIn(JA + " = {", lua)
        self.assertIn(INDI + " = {", lua)
        self.assertNotIn("sets.precast.JA['エントラスト']", lua)
        self.assertTrue(any("job_abilities.lua" in s and "Entrust" in s for s in p.alias_warnings))

    @unittest.skipUnless(MOTE.is_file() and Path(_env.LUA51).is_file() and Path(_env.RES, "spells.lua").is_file(),
                         "Requires Mote-Include, Lua 5.1 and Windower res")
    def test_wake_weapon(self):
        for lang, idle, main, sleep in (("ja", "ソールスティス", "イドリス", "プライムモール"),
                                        ("en", "Solstice", "Idris", "Prime Maul")):
            i18n.set_lang(lang)
            p = Project("GEO")
            p.include_weapons = True
            for name in (idle, main):
                p.add_weapon("main", ep.Item("main", name, '"%s"' % name))
            p.assign("sets.idle", gear('main="%s",neck="Idle",hands="Idle"' % idle))
            p.assign("sets.engaged", gear('main="%s",neck="Engaged",hands="Engaged"' % idle))
            p.assign("sets.precast.FC", gear('main="%s",neck="FC"' % idle))
            p.assign(GEO, gear('main="%s",hands="Geo"' % main))
            system = p.to_lua()
            p.assign(INDI, gear('neck="Duration"'))
            p.assign("sets.Sleep", gear('main="%s"' % sleep))
            p.assign("sets.midcast.IncreasedCursna", gear('hands="Cursna"'))
            for case in ("wake", "emergency", "ordinary"):
                if case == "emergency":
                    cure = "デイブレイクワンド" if lang == "ja" else "Daybreak"
                    p.assign("sets.midcast.IncreasedCursna", gear('main="%s",hands="Cursna"' % cure))
                if case == "ordinary":
                    p.clear(INDI)
                text = p.to_lua()
                begin, end = generator.GEAR_SECTION_BEGIN("GEO")[2], generator.GEAR_SECTION_END()[0]
                side = text[text.index(begin):text.index(end) + len(end)]
                for mode, output in (("combined", text), ("sidecar", system + "\n-- GEO_gear.lua\n" + side)):
                    with self.subTest(lang=lang, case=case, mode=mode):
                        subprocess.run([_env.LUA51, HERE / "geo_lua_test.lua", MOTE, _env.RES, lang, case, mode],
                                       input=output.encode(), check=True)

    @unittest.skipUnless(MOTE.is_file() and Path(_env.LUA51).is_file() and Path(_env.RES, "spells.lua").is_file(),
                         "Requires Mote-Include, Lua 5.1 and Windower res")
    def test_cast_events(self):
        for lang, idle, fc, stone, normal, special, ammo, casting in (
                ("ja", "ソールスティス", "カジャロッド", "マクセンチアス", "イドリス", "ガーダ", "ストンチタスラム", "インパティエンス"),
                ("en", "Solstice", "Kaja Rod", "Maxentius", "Idris", "Gada", "Staunch Tathlum", "Impatiens")):
            i18n.set_lang(lang)
            p = Project("GEO")
            p.include_weapons = True
            p.assign("sets.idle", gear('main="%s",ammo="%s",head="Idle",hands="Idle"' % (idle, ammo)))
            p.assign("sets.engaged", gear('main="Engaged",head="Engaged",hands="Engaged"'))
            p.assign("sets.idle.Luopan", gear('body="Luopan"'))
            p.assign("sets.idle.DT", gear('body="DT"'))
            p.assign("sets.engaged.Acc", gear('body="Acc"'))
            p.assign("sets.engaged.DT", gear('body="Hybrid"'))
            p.assign("sets.precast.FC", gear('main="%s",head="FC"' % fc))
            p.assign("sets.midcast['精霊魔法']", gear('main="%s"' % stone))
            p.assign(GEO, gear('main="%s",head="geo",hands="geo"' % normal))
            plain = p.to_lua()  # Only the split file defines emergency and Entrust gear.
            p.assign("sets.midcast.IncreasedCursna", gear('hands="Cursna"'))
            p.assign("sets.Sleep", gear('head="Sleep"'))
            system = p.to_lua()  # Keep a main file without spell-specific or Entrust sets.
            for case in ("control", "sequence", "manual", "manual_unset", "modes"):
                if case in ("sequence", "modes"):
                    p.assign(INDI, gear('main="%s",ammo="%s"' % (special, casting)))
                if case == "modes":
                    p.set_resdb(ResDB(_env.RES))
                    p.assign("sets.precast.FC", gear('head="FC"'))
                if case == "manual":
                    p.add_custom(1, "Entrust")
                    p.assign(JA, gear('main="JA"'))
                    p.add_custom(2, "Indi-Refresh")
                    p.assign("sets.midcast['Indi-Refresh']", gear('head="single"'))
                if case == "manual_unset":
                    p.clear(INDI)
                text = p.to_lua()
                begin, end = generator.GEAR_SECTION_BEGIN("GEO")[2], generator.GEAR_SECTION_END()[0]
                side = text[text.index(begin):text.index(end) + len(end)]
                outputs = [("sidecar", system + "\n-- GEO_gear.lua\n" + side)]
                if case in ("sequence", "control", "modes"):
                    outputs.append(("combined", text))
                if case in ("sequence", "modes"):
                    outputs.append(("late", plain + "\n-- GEO_gear.lua\n" + side))
                if case == "sequence":
                    for mode, edit in (("inactive", "sets.Sleep = nil\n    sets.midcast.IncreasedCursna = {}"),
                                       ("bad_sleep", "sets.Sleep = false"),
                                       ("bad_doom", "sets.midcast.IncreasedCursna = 'wrong'")):
                        edited = side.replace("\nend", "\n    " + edit + "\nend", 1)
                        outputs.append((mode, plain + "\n-- GEO_gear.lua\n" + edited))
                for mode, output in outputs:
                    with self.subTest(lang=lang, case=case, mode=mode):
                        subprocess.run([_env.LUA51, HERE / "geo_lua_test.lua", MOTE, _env.RES, lang, case, mode],
                                       input=output.encode(), check=True)

    @unittest.skipUnless(MOTE.is_file() and Path(_env.LUA51).is_file() and Path(_env.RES, "spells.lua").is_file(),
                         "Requires Mote-Include, Lua 5.1 and Windower res")
    def test_cast(self):
        db = ResDB(_env.RES)
        for lang, normal, special in (("ja", "イドリス", "ガーダ"), ("en", "Idris", "Gada")):
            i18n.set_lang(lang)
            for case in ("basic", "custom", "partial", "layers", "unset", "luopan", "legacy"):
                with self.subTest(lang=lang, case=case):
                    p = Project("GEO")
                    p.set_resdb(db)
                    p.include_weapons = True
                    for key, label in (("sets.idle", "Idle"), ("sets.engaged", "Engaged"),
                                       ("sets.precast.FC", "FC"), ("sets.midcast['精霊魔法']", "Stone")):
                        p.assign(key, full_set(label))
                    p.assign(GEO, full_set("geo", normal))
                    p.assign("sets.idle.Luopan", gear('body="Luopan"') if case == "luopan" else full_set("Luopan"))
                    p.assign("sets.Sleep", gear('head="Sleep"'))
                    if case in ("custom", "layers", "unset", "legacy"):
                        if case == "legacy":
                            p.set_resdb(None)  # Enter English names manually without res.
                        self.assertEqual(p.add_custom(1, "Entrust" if case == "legacy" else "エントラスト"), ("ok", JA))
                        p.assign(JA, gear('main="JA"'))
                        status, path = p.add_custom(2, "Indi-Refresh" if case == "legacy" else "インデリフレシュ")
                        self.assertEqual((status, path), ("ok", "sets.midcast['Indi-Refresh']"))
                        p.assign(path, gear('main="single",head="single",neck="single"' if case == "custom" else 'head="single"'))
                    if case != "unset":
                        slots = 'neck="duration"'
                        if case != "partial":
                            slots += ',main="%s"' % special
                        p.assign(INDI, gear(slots))
                    saved = json.loads(p.to_json())
                    job = saved["jobs"]["GEO"]
                    old = dict(job="GEO", include_weapons=True, assignments=job["assignments"], custom=job["custom"])
                    p.set_resdb(db)
                    expected = p.to_lua()
                    if lang == "en":
                        self.assertNotRegex(expected, "[ぁ-ヿ一-鿿]")
                    for data in (saved, old):
                        reopened = Project.from_json(json.dumps(data))
                        self.assertEqual(reopened.load_warnings, [])
                        if case == "legacy":
                            reopened.set_resdb(db)
                            self.assertTrue(all(not a for _p, _l, a in reopened.custom))
                        before = reopened.to_json()
                        generated = reopened.to_lua()
                        self.assertEqual(reopened.to_json(), before)
                        self.assertEqual(generated, expected)
                        self.assertEqual(reopened.orphans, [])
                    # Run split gear as a separate Lua chunk when Mote loads.
                    begin = generator.GEAR_SECTION_BEGIN("GEO")[2]
                    end = generator.GEAR_SECTION_END()[0]
                    a, b = generated.index(begin), generated.index(end) + len(end)
                    sidecar = "\n-- GEO_gear.lua\n" + generated[a:b]
                    outputs = [("combined", generated), ("split", generated[:a] + generated[b:] + sidecar)]
                    if case in ("basic", "layers", "luopan", "legacy"):
                        # Remove the Entrust set and regenerate only the main file, keeping the split file.
                        p.clear(INDI)
                        p.include_weapons = case == "luopan"
                        if case == "luopan":
                            p.clear("sets.idle.Luopan")
                        if case == "layers":
                            # Preserve a manually defined Pet set instead of aliasing Luopan.
                            sidecar = sidecar.replace("    sets.idle.Luopan = {",
                                                      "    sets.idle.Pet = {main=empty}\n    sets.idle.Luopan = {")
                        system = p.to_lua()
                        self.assertNotIn(INDI + " = {", system)
                        outputs.append(("sidecar", system + sidecar))
                        if case == "basic":
                            # Distinguish an outdated split file missing a required set from a broken optional set.
                            separate = "\n-- GEO_gear.lua\n" + system[system.index(begin):system.index(end) + len(end)]
                            outputs.append(("missing", generated + separate))
                            outputs.append(("broken", system + separate.replace(
                                "function init_gear_sets()", "function init_gear_sets()\n    sets.midcast.Entrust = false")))
                    for mode, text in outputs:
                        with self.subTest(mode=mode):
                            subprocess.run([_env.LUA51, HERE / "geo_lua_test.lua", MOTE, _env.RES, lang, case, mode],
                                           input=text.encode("utf-8"), check=True)


if __name__ == "__main__":
    unittest.main()
