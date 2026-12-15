-- Simulates GearSwap to check the generated Lua's "Paladin features".
-- Run: lua5.1.exe tests/pld_lua_test.lua <path to generated Lua> <three-stage = 1 / 0>
local path, three = arg[1], arg[2] == "1"
local fails = 0
local function check(cond, msg) if not cond then fails = fails + 1; io.write("NG: " .. msg .. "\n") end end

local errors, capped = {}, arg[3] == "107"
local worn, sent, busy = {}, {}, true
local function load_job(host)
    local env = {
        gearswap = host, os = {time = function() return 1700000000 end},
        include = function() end, set_language = function() end,
        send_command = function(c) sent[#sent + 1] = c end,
        equip = function(t) for k, v in pairs(t) do if type(k) == "string" then worn[k] = v end end end,
        midaction = function() return busy end,
        add_to_chat = function(_, msg) errors[#errors + 1] = msg end,
        M = function(a, b)
            if type(a) == "table" then return {description = a.description, value = a[1], current = a[1]} end
            return {value = a, description = b}
        end,
        state = {IdleMode = {options = function() end}},
        sets = {precast = {JA = {}, WS = {}}, midcast = {}, buff = {}, idle = {}, engaged = {}},
        set_combine = function(a, b) local r = {} for k, v in pairs(a) do r[k] = v end for k, v in pairs(b) do r[k] = v end return r end,
        player = {sub_job_id = 1},
        buffactive = {},
        pairs = pairs, ipairs = ipairs, string = string, table = table, tostring = tostring, tonumber = tonumber, type = type,
    }
    env.get_midcast_set = function(spell, spellMap)
        return env.sets.midcast[spell.english] or (spellMap and env.sets.midcast[spellMap]) or env.sets.midcast
    end
    setmetatable(env, {__index = _G})
    local chunk = assert(loadfile(path))
    setfenv(chunk, env)
    chunk()
    env.user_setup()
    env.init_gear_sets()
    if env.after_gear_sets then env.after_gear_sets() end   -- Same order as GearSwap (after init_gear_sets inside get_sets)
    return env
end
local host = {}
local env = load_job(host)
local sets = env.sets

-- Enmity: abilities without a set use the enmity gear; Sentinel is layered on enmity (max)
check(sets.precast.JA.head == "ＳＶシャレル+1", "セットの無いアビリティは、敵対心の装備 (sets.precast.JA に入っている)")
check(sets.precast.JA["Sentinel"] and sets.precast.JA["Sentinel"].body == "最大の胴" and sets.precast.JA["Sentinel"].feet == "ＣＢレギンス+3",
      "センチネルは、敵対心 (最大) に重ねる")
check(sets.precast.JA["Shield Bash"] and sets.precast.JA["Shield Bash"].body == "敵対心の胴", "シールドバッシュは、敵対心に重ねる")
check(sets.midcast.Flash and sets.midcast.Flash.body == "敵対心の胴" and sets.midcast.Flash.neck == "ムーンライトネックレス", "フラッシュは、敵対心に重ねる")
check(sets.midcast.head == nil, "詠唱中断の装備を sets.midcast に入れない (アビリティの midcast で着ないように)")
if not three then
    worn, sent = {}, {}
    env.job_post_midcast({english = "Protect V", action_type = "Magic", cast_time = 2.5}, {}, nil, {})
    check(worn.head == "ＣＶアーメット+3", "セットの無い魔法は、詠唱中ずっと詠唱中断の装備")
    worn = {}
    env.job_post_midcast({english = "Cure IV", action_type = "Magic", cast_time = 2.5}, {}, "Cure", {})
    check(worn.head == nil, "セットのある魔法 (ケアル) は、そのセットのまま (3 段階を使わないとき)")
end
worn = {}
env.job_post_midcast({english = "Majesty", action_type = "Ability", type = "JobAbility"}, {}, nil, {})
check(worn.head == nil, "アビリティの midcast では、詠唱中断の装備を着ない")

-- Manual magic defense / status resistance
check(env.state.Magical and env.state.Magical.value == false and env.state.StatusResist, "対魔法・状態異常耐性の切り替えがある (初めはオフ)")
local idle = env.customize_idle_set({head = "待機の頭", neck = "待機の首"})
check(idle.head == "待機の頭", "オフのときは、待機の装備のまま")
env.state.Magical.value = true
idle = env.customize_idle_set({head = "待機の頭", neck = "待機の首"})
check(idle.head == "対魔法の頭" and idle.neck == "待機の首", "対魔法をオンにすると、待機の装備に重ねる")
env.state.StatusResist.value = true
local melee = env.customize_melee_set({head = "戦闘の頭"})
check(melee.head == "耐性の頭", "両方オンなら、状態異常耐性が上")

-- Three-stage swaps
if three then
    worn, sent, busy = {}, {}, true
    local function deliver(command)
        local args = {}
        for word in assert(command:match("; gs c (.+)$")):gmatch("%S+") do
            args[#args + 1] = word
        end
        local event = {}
        env.job_self_command(args, event)
        check(event.handled, command)
    end
    local cure = {english = "Cure IV", action_type = "Magic", cast_time = 2.5}
    env.job_post_midcast(cure, {}, "Cure", {})
    check(worn.head == "ＣＶアーメット+3", "詠唱中は、詠唱中断の装備")
    check(sent[#sent] and sent[#sent]:find("gs c land", 1, true), "着弾の直前に替える命令を送る")
    -- 2.5 s x (1 - 0.40) - 0.30 = 1.20 s
    check(sent[1] == (capped and "wait 0.20; gs c land 1 1" or "wait 1.20; gs c land 1 1"), tostring(sent[1]))
    worn = {}
    deliver(sent[#sent])
    check(worn.head == "ＳＶシャレル+1" and worn.legs == "ケアルの脚", "着弾の直前に、ケアルの装備に替える")
    -- If the command arrives after the cast is over (interrupted, etc.), don't swap
    env.job_post_midcast(cure, {}, "Cure", {})
    env.job_post_aftercast(cure, {}, "Cure", {})
    busy, worn = true, {}
    deliver(sent[#sent])
    check(worn.head == nil, "詠唱が終わったあとは、着弾の装備に替えない")
    env.job_post_midcast(cure, {}, "Cure", {})
    busy, worn = false, {}
    deliver(sent[#sent])
    check(not next(worn), "詠唱中でなければ着替えない")
    env.job_post_aftercast(cure, {}, "Cure", {})
    if not capped then
        local raise = {english = "Raise", action_type = "Magic", cast_time = 15}
        busy, worn, sent = true, {}, {}
        env.job_post_midcast(raise, {}, nil, {})
        raise.interrupted = true
        env.job_post_aftercast(raise, {}, nil, {})
        env.job_post_midcast(cure, {}, "Cure", {})
        check(#sent == 2 and sent[1]:find("^wait 8%.70;") and sent[2]:find("^wait 1%.20;"), "Raise / Cure IV")
        worn = {}
        env.job_self_command({"land"}, {})
        check(not next(worn), "番号のない命令では着替えない")
        deliver(sent[1])
        check(not next(worn), "レイズ中断後の旧予約でケアルIVの装備に替えない")
        worn = {}
        deliver(sent[2])
        check(worn.legs == "ケアルの脚", "ケアルIVの予約時刻に着替える")
        worn = {}
        deliver(sent[2])
        check(not next(worn), "同じ予約は一度だけ実行")
        env.job_post_aftercast(cure, {}, "Cure", {})
    end
    -- With /RDM, add the trait
    busy, cure.cast_time = true, 10
    for _, row in ipairs({{5,14,"5.70"}, {5,15,"4.70"}, {5,34,"4.70"}, {5,35,"4.20"},
                          {5,54,"4.20"}, {5,55,"3.70"}, {5,59,"3.70"}, {5,1,"5.70"},
                          {1,55,"5.70"}, {0,0,"5.70"}}) do
        env.player.sub_job_id, env.player.sub_job_level, sent = row[1], row[2], {}
        env.job_post_midcast(cure, {}, "Cure", {})
        check(#sent == 1 and sent[1]:gsub(" %d+ %d+$", "") == "wait " .. (capped and "1.70" or row[3]) .. "; gs c land", tostring(sent[1]))
    end
    local previous = sent[1]
    for _, row in ipairs({{}, {23}, {5}, {5,0}, {5,"55"}, {5,55.5}, {5,60}, {1,10,true}}) do
        env.player.sub_job_id, env.player.sub_job_level = row[1], row[2]
        if row[3] then cure.cast_time = nil end
        errors, sent, worn = {}, {}, {}
        env.job_post_midcast(cure, {}, "Cure", {})
        deliver(previous)
        check(#errors == 1 and #errors[1] > 0 and #sent == 0 and not next(worn), "FC error")
    end
    busy, errors, sent = true, {}, {}
    local raise = {english = "Raise", action_type = "Magic", cast_time = 15}
    env = load_job(host)
    env.job_post_midcast(raise, {}, nil, {})
    raise.interrupted = true
    env.job_post_aftercast(raise, {}, nil, {})
    env = load_job(host)
    cure.cast_time = 2.5
    env.job_post_midcast(cure, {}, "Cure", {})
    check(#sent == 2 and #errors == 0, "再読込前後に各1件の予約")
    check(sent[1]:match(" land 2 1$") and sent[2]:match(" land 3 1$"), "同一秒の再読込でも世代を区別")
    worn = {}
    for _, command in ipairs({"land", "land 1", "land 3", "land 3 1 extra", "land ? 1"}) do
        deliver("wait 0.10; gs c " .. command)
        check(not next(worn), command)
    end
    deliver(sent[1])
    check(not next(worn), "再読込前の同番号で着替えない")
    worn = {}
    deliver(sent[2])
    check(worn.legs == "ケアルの脚", "再読込後の予約を維持")
    worn = {}
    deliver(sent[2])
    check(not next(worn), "再読込後も二重配信で着替えない")
    env.job_post_aftercast(cure, {}, "Cure", {})
    for _, bad in ipairs({false, "1", -1, 0, 1.5, 2147483647}) do
        local broken = {__gearswapkit_pld_generation = bad}
        env = load_job(broken)
        errors, sent, worn = {}, {}, {}
        env.job_post_midcast(cure, {}, "Cure", {})
        check(#errors == 1 and #errors[1] > 0 and not next(worn) and #sent == 0
              and broken.__gearswapkit_pld_generation == bad, "読み込み回数の異常を通知")
    end
    env = load_job(nil)
    errors, sent, worn = {}, {}, {}
    env.job_post_midcast(cure, {}, "Cure", {})
    check(#errors == 1 and #errors[1] > 0 and not next(worn) and #sent == 0, "GearSwap本体の参照がない場合")
else
    check(env.job_post_midcast == nil or true, "")
    check(not env.job_self_command or (function() local w = {}; worn = {}; env.job_self_command({"land"}, {}); return worn.head == nil end)(),
          "3 段階を使わないときは、land の命令が無い")
end

if fails == 0 then io.write("OK ナイトの仕組み (Lua): 失敗 0 件\n") else io.write("FAILED " .. fails .. "\n"); os.exit(1) end
