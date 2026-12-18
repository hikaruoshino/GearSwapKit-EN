-- Read generated GEO.lua from stdin and exercise Mote selection, post-cast hooks and recovery.
local lib, dir, lang, case = arg[1], arg[2], arg[3], arg[4]
local spells = dofile(dir..'/spells.lua')
local skills = dofile(dir..'/skills.lua')
local abilities = dofile(dir..'/job_abilities.lua')
local buffs = dofile(dir..'/buffs.lua')
local ja = abilities[386]
assert(ja.en == 'Entrust' and ja.prefix == '/jobability' and ja.status == 584)
local buff = buffs[ja.status]
assert(buff.en == 'Entrust' and buff.ja == 'エントラスト')
-- refresh.lua lowercases buff names. The user_data_table in statics.lua looks them up case-insensitively.
local buff_mt = {__index=function(t, k)
    if type(k) == 'string' then return rawget(t, k:lower()) end
end}

-- Skip Windower initialization only. Run the real Mote-Include code for gear selection.
local file = assert(io.open(lib, 'rb'))
local mote, count = file:read('*a'):gsub('\ninit_include%(%)', '\n', 1)
file:close()
assert(count == 1, 'Check the initialization call in Mote-Include')
local function noop() end
local worn, disabled, active = {}, {}, nil
local withheld = {}  -- Slots GearSwap holds until unlocked.
local function combine(...)
    local result = {}
    for i=1,select('#', ...) do
        for k,v in pairs((select(i, ...))) do result[k] = v end
    end
    return result
end
local received_action, equip_count = nil, 0
local env = setmetatable({
    windower={raw_register_event=function(name, fn) assert(name == 'action') received_action = fn end},
    _global={}, _settings={}, mote_vars={set_breadcrumbs={append=noop, clear=noop}},
    sets={precast={JA={}, FC={}}, midcast={}},
    state={Buff={}, EquipStop={}, CombatForm={}, CombatWeapon={}, DefenseMode={current='None'},
           Kiting={}, CastingMode={current='Normal'}},
    classes={SpellMaps={}, CustomIdleGroups={}, CustomMeleeGroups={}, NoSkillSpells={contains=function() return false end}},
    player={name='Trial', main_job='GEO', status='Idle', hp=1, equipment=worn}, buffactive={}, pet={}, world={},
    areas={Cities={contains=function() return false end}},
    midaction=function() return active ~= nil, active end,
    pet_midaction=function() return false end, set_elemental_gear=noop, set_language=noop,
    empty={name="empty"}, set_combine=combine, add_to_chat=function(code, msg) assert(code ~= 123, msg) end,
    equip=function(...)
        equip_count = equip_count + 1
        for k,v in pairs(combine(...)) do
            if disabled[k] then withheld[k] = v elseif k ~= 'Pet' then worn[k] = v end
        end
    end,
}, {__index=_G})
env._G = env
local queued = {}
local cycling = case == 'wake' or case == 'emergency' or case == 'ordinary'
if cycling then env.send_command = function(cmd) queued[#queued+1] = cmd end end
for _, file in ipairs({'Modes.lua','Mote-SelfCommands.lua'}) do
    setfenv(assert(loadfile((lib:gsub('Mote%-Include%.lua$', file)))), env)()
end
for _, field in ipairs({'IdleMode','OffenseMode','HybridMode'}) do env.state[field] = env.M{} end
local system, sidecar = io.read('*a')
if arg[5] ~= 'combined' then
    system, sidecar = system:match('^(.-)\n%-%- GEO_gear%.lua\n(.*)$')
    assert(system and sidecar and (arg[5] ~= 'split') == (system:find('function init_gear_sets', 1, true) ~= nil))
end
-- Only replace file discovery. The real load_sidecar determines which gear takes precedence.
local utility = assert(io.open((lib:gsub('Mote%-Include%.lua$', 'Mote-Utility.lua')), 'rb'))
local loader = utility:read('*a'):match('function load_sidecar%(job%).-function optional_include%(filenames%).-\nend')
utility:close()
setfenv(assert(loadstring(assert(loader))), env)()
env.gearswap = {pathsearch=function(names) return sidecar and names[1] == 'GEO_gear.lua' end}
env.include = function(name)
    if name == 'GEO_gear.lua' then
        return setfenv(assert(loadstring(sidecar, '@GEO_gear.lua')), env)()
    end
    assert(name == 'Mote-Include.lua')
    setfenv(assert(loadstring(mote)), env)()
    env.load_sidecar(env.player.main_job)
    env.job_setup()
    env.user_setup()
    env.init_gear_sets()
end
setfenv(assert(loadstring(system, '@GEO.lua')), env)()
if arg[5] == 'bad_sleep' or arg[5] == 'bad_doom' then
    local path = arg[5] == 'bad_sleep' and 'sets.Sleep' or 'sets.midcast.IncreasedCursna'
    local ok, err = pcall(env.get_sets)
    assert(not ok and tostring(err):find(path, 1, true) and equip_count == 0, path..' must report a type error')
    return
end
env.get_sets()
if case == 'layers' and arg[5] == 'sidecar' then
    assert(env.sets.idle.Pet.main == env.empty, 'Preserve the explicit Pet set in the split file')
end

local function action(r, target)
    local kind = assert(({['/magic']='Magic', ['/jobability']='Ability'})[r.prefix])
    return {id=r.id, name=r[lang], english=r.en, japanese=r.ja, prefix=r.prefix, type=r.type,
            action_type=kind, skill=r.skill and skills[r.skill][lang], target={type=target, ispartymember=target == 'PLAYER'}}
end
local normal = lang == 'ja' and 'イドリス' or 'Idris'
local special = lang == 'ja' and 'ガーダ' or 'Gada'
local weapon = (case == 'partial' or case == 'unset') and normal or special
local neck = case == 'unset' and 'geo' or 'duration'
local function check(label, main, head, neckpiece)
    local got = table.concat({worn.main, worn.head, worn.neck}, '/')
    local want = table.concat({main, head, neckpiece}, '/')
    assert(got == want, lang..' '..case..' '..label..' got '..got..' / expected '..want)
end
local function midcast(a)
    active = a  -- GearSwap send_action passes the registered spell object.
    env.midcast(a)
end
local function update_buff(id, gain)
    local name = buffs[id][lang]
    -- On English sleep, packet_parsing.lua removes the cast before updating buffs and notifying the job.
    if gain and name:lower() == 'sleep' then active = nil end
    env.buffactive[id] = gain and 1 or nil
    env.buffactive[name:lower()] = env.buffactive[id]
    return name
end
local function change(id, gain, other)
    -- Both buffs from the same update are already visible on the first notification.
    local name = update_buff(id, gain)
    local second = other and update_buff(other, gain)
    env.buff_change(name, gain)
    if second then env.buff_change(second, gain) end
end
local function aftercast(a, interrupted)
    env._global.spell = active  -- flow.lua retrieves the original cast from command_registry.
    active = nil  -- Completion and interruption clear midaction before aftercast.
    a.interrupted = interrupted
    env.aftercast(a)
    env._global.spell = nil
end
local function finish(a, interrupted)
    aftercast(a, interrupted)
    local status = env.player.status == 'Idle' and env.pet.isvalid and 'Luopan' or env.player.status
    check('restore', status, status, status)
    assert(worn.body == status and worn.sub == status, 'Restore body and sub')
end
local function cast(a, main, head, neckpiece, interrupted)
    env.precast(a)
    check('precast', 'FC', 'FC', 'FC')
    midcast(a)
    check(a.name..' midcast', main, head, neckpiece)
    finish(a, interrupted)
end

env.handle_equipping_gear('Idle')
if cycling then
    -- Do not send delayed commands. Pass just the weapon selection through Mote.
    assert(table.remove(queued) == 'wait 3; gs c weapons')
    env.self_command({'weapons'})
    env.buffactive = setmetatable({}, buff_mt)
    assert(not env.sets.idle.main and not env.sets.engaged.main and not env.sets.precast.FC.main)
    assert(not env.sets.midcast[skills[44][lang]].main and env.sets.Sleep.main)
end
if case == 'wake' then
    assert(not env.sets.midcast.Entrust.main)
    for _, interrupted in ipairs({false,true}) do
        env.self_command({'cycle','MainWeapons'})
        assert(worn.main == env.state.MainWeapons.current)
        if interrupted then
            worn.main = special  -- Manually equip a different weapon from the selected one.
            env.sets.midcast.Entrust.sub = env.empty
        end
        local weapon = worn.main
        change(buff.id,true)
        local a = action(spells[770], 'PLAYER')
        env.precast(a)
        midcast(a)
        assert(worn.main == weapon and worn.neck == 'Duration')
        if interrupted then worn.sub = 'Manual' end  -- An explicit cast slot takes priority over the weapon worn before Sleep.
        change(2,true)
        assert(worn.main == env.sets.Sleep.main and worn.main ~= weapon)
        if interrupted then change(15,true) end
        local count = equip_count
        change(2,false)
        assert(worn.main == weapon, 'on waking '..worn.main..' / expected '..weapon)
        change(buff.id,false)
        if env.midaction() then
            assert(lang == 'ja' and equip_count == count + 1 and #queued == 0)
            assert(worn.neck == 'Duration' and worn.hands == (interrupted and 'Cursna' or 'Geo'))
            if interrupted then
                assert(worn.sub == env.empty)
                change(15,false)
            end
            aftercast(a, interrupted)
        else
            assert(lang == 'en' and #queued == 0, 'Do not reselect the weapon after waking')
        end
        assert(worn.main == weapon and worn.neck == 'Idle')
        local next_spell = action(spells[770], 'SELF')
        env.precast(next_spell)
        midcast(next_spell)
        assert(worn.main == weapon and worn.neck ~= 'Duration', 'Next normal Indi cast')
        aftercast(next_spell)
        if lang == 'en' then break end
    end
    return
end
if case == 'emergency' or case == 'ordinary' then
    local entrusted = case == 'emergency'
    local doom, sleep = env.sets.midcast.IncreasedCursna, env.sets.Sleep
    local manual = lang == 'ja' and 'カジャロッド' or 'Kaja Rod'
    env.self_command({'cycle','MainWeapons'})
    assert(worn.main == normal and entrusted == (env.sets.midcast.Entrust ~= nil))
    local function start()
        worn.main = manual
        if entrusted then change(buff.id,true) end
        local a = action(spells[770], entrusted and 'PLAYER' or 'SELF')
        env.precast(a)
        midcast(a)
        assert(worn.main == manual and (worn.neck == 'Duration') == entrusted)
        return a
    end
    for _, status in ipairs({'Idle','Engaged'}) do
        env.player.status = status
        for _, interrupted in ipairs({false,true}) do
            local a = start()
            change(15,true)
            assert(worn.main == doom.main and worn.hands == 'Cursna')
            change(15,false)
            assert(worn.main == manual, 'after Doom wears off '..worn.main)
            if entrusted then
                assert(worn.hands == 'Geo' and worn.neck == 'Duration')
                change(buff.id,false)
            end
            aftercast(a,interrupted)
            assert(worn.main == manual and worn.neck == status)
            local next_spell = action(spells[770], 'SELF')
            env.precast(next_spell)
            midcast(next_spell)
            assert(worn.main == manual and worn.neck ~= 'Duration')
            aftercast(next_spell)
        end
        local other = {[2]=15,[15]=2}
        for _, first in ipairs({2,15,0}) do
            for _, lost in ipairs({2,15}) do
                local a = start()
                if first == 0 then change(15,true,2) else change(first,true) change(other[first],true) end
                assert(worn.main == sleep.main)
                if env.midaction() then aftercast(a,true) end
                change(lost,false)
                assert(worn.main == (lost == 2 and doom.main or sleep.main))
                change(other[lost],false)
                assert(worn.main == manual and worn.hands == status and #queued == 0, 'after overlapping buffs wear off '..worn.main)
                if entrusted then change(buff.id,false) end
            end
        end
    end
    -- Detect incoming Cursna in the main file. Doom removal and spell completion are separate events.
    if arg[5] == 'combined' then
        assert(received_action and spells[20].en == 'Cursna')
        env.windower.ffxi = {get_player=function() return {id=1} end, get_mob_by_id=function() return {in_party=true} end}
        env.coroutine = {schedule=function(fn, delay) assert(type(fn)=='function' and delay > 0) end}
        for _, first in ipairs({true, false}) do
            change(15,true)
            received_action({category=8,actor_id=2,param=24931,targets={{id=1,actions={{param=20}}}}})
            assert(table.remove(queued) == 'gs c received_save; gs equip sets.midcast.IncreasedCursna')
            env.self_command({'received_save'})
            env.equip(doom)
            if first then change(15,false) end
            received_action({category=4,actor_id=2,param=20})
            assert(table.remove(queued) == 'gs c received_restore')
            env.self_command({'received_restore'})
            if not first then change(15,false) end
            assert(worn.main == manual, 'after incoming Cursna ends '..worn.main)
        end
    end
    -- Select a weapon during an emergency, then make a manual change.
    change(15,true)
    env.self_command({'cycle','MainWeapons'})
    assert(worn.main == doom.main)
    change(15,false)
    assert(worn.main == env.state.MainWeapons.current)
    change(2,true)
    worn.main = manual
    change(2,false)
    assert(worn.main == manual and #queued == 0)
    if entrusted and arg[5] == 'sidecar' then
        -- The split file still includes a weapon assigned before weapon cycling was enabled.
        env.sets.midcast.Entrust.main = special
        change(buff.id,true)
        local a = action(spells[770], 'PLAYER')
        env.precast(a)
        midcast(a)
        assert(worn.main == special)
        change(15,true)
        env.self_command({'cycle','MainWeapons'})
        aftercast(a,true)
        assert(worn.main == doom.main)
        change(15,false)
        assert(worn.main == env.state.MainWeapons.current, 'weapon reselected during the cast '..worn.main)
        change(buff.id,false)
        worn.main = manual
    end
    -- Recover each slot separately. GearSwap uses empty to clear the ranged slot.
    worn.sub, worn.range = 'Shield', 'empty'
    doom.sub, sleep.range = env.empty, {name='SlipRange'}
    change(15,true)
    change(2,true)
    change(15,false)
    assert(worn.main == sleep.main and worn.sub == 'Shield' and worn.range == sleep.range)
    change(2,false)
    assert(worn.main == manual and worn.range == env.empty)
    disabled.main = true
    change(15,true)
    assert(worn.main == manual and withheld.main == doom.main)
    change(15,false)
    assert(worn.main == manual and withheld.main == manual, 'Do not leave the Cursna weapon equipped after unlocking')
    disabled.main = nil
    env.equip(withheld)
    assert(worn.main == manual)
    local warnings = {}
    env.add_to_chat = function(code, msg)
        assert(code == 123 and msg:find('main',1,true))
        warnings[#warnings+1] = msg
    end
    worn.main = nil
    change(15,true)
    assert(#warnings == 1 and worn.hands == 'Cursna')
    change(15,false)
    assert(worn.main == doom.main, 'Do not substitute empty or the selected weapon for an unreadable slot')
    worn.main = manual
    change(15,true)
    worn.main = nil
    change(15,false)
    assert(#warnings == 2 and worn.main == nil)
    return
end
if arg[5] == 'inactive' then
    local count = equip_count
    for _, id in ipairs({2,15}) do
        change(id,true)
        change(id,false)
    end
    assert(equip_count == count, 'No swap for empty or missing emergency gear')
    change(buff.id,true)
    change(15,true)
    local a = action(spells[770], 'SELF')
    env.precast(a)
    midcast(a)
    assert(worn.main == special and worn.hands == 'geo')
    count = equip_count
    change(15,false)
    assert(equip_count == count)
    aftercast(a)
    return
end
if case == 'modes' then
    local idle, engaged = env.sets.idle, env.sets.engaged
    local function start()
        local a = action(spells[770], 'PLAYER')
        env.precast(a)
        midcast(a)
        return a
    end
    env.buffactive = setmetatable({}, buff_mt)
    for _, entry in ipairs({{'Idle','IdleMode','DT',idle.DT,idle.main},
                            {'Engaged','OffenseMode','Acc',engaged.Acc,engaged.main},
                            {'Engaged','HybridMode','DT',engaged.DT,engaged.main}}) do
        local status, field, option, selected, weapon = unpack(entry)
        env.player.status = status
        local function cycle(expected)
            env.self_command({'cycle', field})
            assert(env.state[field].current == expected, field..' mode change')
        end
        for _, interrupted in ipairs({false,true}) do
            selected.main = interrupted and env.empty or 'ModeWeapon'
            change(buff.id,true)
            local spell = start()
            if interrupted then change(15,true) end
            local count = equip_count
            cycle(option)
            assert(worn.main == special and worn.hands == (interrupted and 'Cursna' or 'geo') and worn.head == 'single',
                   field..' during the cast '..tostring(worn.main))
            assert(equip_count == count, 'Change only the mode')
            aftercast(spell, interrupted)
            assert(equip_count == count + 1 and worn.main == selected.main and worn.body == selected.body)
            if interrupted then change(15,false) end
            cycle('Normal')
            assert(worn.main == weapon, 'Switch after casting')
        end
        change(buff.id,false)
        local normal_cast = start()
        cycle(option)
        assert(worn.main == env.empty, 'Switch immediately for normal Indi casts')
        aftercast(normal_cast)
        selected.main = nil
        for _, interrupted in ipairs({false,true}) do
            change(buff.id,true)
            start()
            assert(worn.main == special and worn.head == 'single' and worn.hands == 'geo')
            change(buff.id,false)
            aftercast(action(spells[770], 'PLAYER'), interrupted)
            assert(worn.main == weapon, field..' on return '..worn.main)
            assert(worn.body == selected.body and worn.hands == 'geo', 'Do not fill slots with regular armor')
            local next_spell = start()
            assert(worn.main == weapon and worn.head == 'single', 'The next normal Indi cast must not keep the Entrust weapon')
            aftercast(next_spell)
        end
        change(buff.id,true)
        for _, value in ipairs({'Explicit',env.empty}) do
            selected.main = value
            aftercast(start(),true)
            assert(worn.main == value)
        end
        selected.main, disabled.main, worn.main = nil, true, 'Locked'
        aftercast(start())
        assert(worn.main == 'Locked')
        disabled.main = nil
        -- English sleep skips aftercast. Also cover an explicit weapon to restore.
        if lang == 'en' then selected.main = weapon end
        for _, with_weapon in ipairs({false,true}) do
            env.sets.Sleep.main = with_weapon and 'SleepWeapon' or nil
            local interrupted = start()
            change(2,true)
            assert(env.midaction() == (lang == 'ja'))
            if env.midaction() then aftercast(interrupted,true) end
            assert(worn.head == 'Sleep')
            change(2,false)
            assert(worn.main == weapon, field..' on waking '..worn.main)
        end
        selected.main = nil
        worn.main = 'Other'
        change(2,true)
        change(2,false)
        assert(worn.main == 'Other', 'Keep the weapon worn before Sleep when not casting')
        env.sets.Sleep.main = nil
        cycle('Normal')
    end
    env.player.status = 'Idle'
    local spell = start()
    change(15,true)
    assert(worn.hands == 'Cursna')
    change(15,false)
    assert(worn.hands == 'geo' and worn.head == 'single' and worn.main == special)
    change(2,true)
    change(2,false)
    if env.midaction() then
        assert(worn.head == 'single' and worn.hands == 'geo' and worn.main == special)
        aftercast(spell,true)
    end
    assert(worn.head == 'Idle' and worn.main == idle.main)
    spell = start()
    change(15,true)
    aftercast(spell)
    assert(worn.hands == 'Cursna')
    change(15,false)
    assert(worn.hands == 'Idle' and worn.main == idle.main)
    -- Choose the return set after casting. Leave sub alone if the Entrust set did not change it.
    env.self_command({'cycle','OffenseMode'})
    engaged.sub, worn.sub = 'BattleSub', 'OtherSub'
    spell = start()
    env.player.status = 'Engaged'
    env.status_change('Engaged', 'Idle')
    assert(worn.main == special)
    aftercast(spell)
    assert(worn.main == engaged.main and worn.body == engaged.Acc.body and worn.sub == 'OtherSub')
    return
end
if case == 'sequence' or case == 'control' or case == 'manual' or case == 'manual_unset' then
    local manual = case == 'manual' or case == 'manual_unset'
    local enabled = case == 'sequence' or case == 'manual'
    local idle, fc = env.sets.idle, env.sets.precast.FC
    local indi = spells[770]
    assert(indi.en == 'Indi-Refresh' and buffs[15].en == 'doom' and buffs[15].ja == '死の宣告')
    assert((received_action == nil) == (arg[5] == 'late'), 'Detect incoming buffs only when registered in the main file')
    assert(not env.sets.midcast[indi.ja] and not env.sets.precast.JA[ja.ja])
    env.buffactive = setmetatable({}, buff_mt)
    for _, target in ipairs({'SELF','PLAYER'}) do
        local ability = action(ja, 'SELF')
        env.precast(ability)
        midcast(ability)
        assert(worn.main == (manual and 'JA' or idle.main), 'activation gear '..tostring(worn.main))
        aftercast(ability)
        change(buff.id, true)
        local stone = action(spells[159], 'MONSTER')
        env.precast(stone)
        midcast(stone)
        assert(worn.main == env.sets.midcast[stone.skill].main)
        aftercast(stone)
        local spell = action(indi, target)
        env.precast(spell)
        assert(worn.main == fc.main)
        midcast(spell)
        assert(worn.head == (manual and 'single' or 'geo'), 'per-spell gear '..worn.head)
        assert(worn.main == (enabled and special or (manual and fc.main or normal)))
        change(buff.id, false)
        aftercast(action(indi, target))
        assert(worn.main == idle.main)
    end
    if manual then
        -- Preserve both explicit Japanese and English keys in the split file.
        env.sets.precast.JA[ja.ja] = {main='指定'}
        env.sets.midcast[indi.ja] = {head='指定'}
        env.precast(action(ja, 'SELF'))
        assert(worn.main == (lang == 'ja' and '指定' or 'JA'))
        local spell = action(indi, 'SELF')
        env.precast(spell)
        midcast(spell)
        assert(worn.head == (lang == 'ja' and '指定' or 'single'))
        assert(env.sets.precast.JA[ja.en].main == 'JA' and env.sets.midcast[indi.en].head == 'single')
        aftercast(spell)
        if lang == 'ja' then
            env.sets.midcast[indi.ja] = nil
            local unknown = action(indi, 'SELF')
            unknown.english = nil
            env.precast(unknown)
            assert(env.sets.midcast[indi.ja] == nil, 'Do not add an alias if the English name is missing')
            env.sets.midcast[indi.en] = false
            local ok, err = pcall(env.precast, action(indi, 'SELF'))
            assert(not ok and tostring(err):find(indi.en, 1, true), 'Report an invalid English gear set')
        end
        return
    end
    for _, status in ipairs({'Idle', 'Engaged'}) do
        env.player.status = status
        local back = status == 'Idle' and idle.main or 'Engaged'
        change(buff.id, true)
        change(15, true)
        assert(worn.hands == 'Cursna', 'hands on gaining Doom '..tostring(worn.hands))
        local spell = action(indi, 'PLAYER')
        env.precast(spell)
        midcast(spell)
        if enabled then assert(worn.hands == 'Cursna', 'precast while doomed '..worn.hands) end
        change(15, false)
        assert(worn.main == (enabled and special or back), 'Doom removed '..worn.main)
        assert(worn.hands == (enabled and 'geo' or status), 'hands on Doom removal '..worn.hands)
        if enabled and status == 'Engaged' then
            env.sets.midcast.IncreasedCursna.main = 'DoomWeapon'
            env.sets.Sleep.main = 'SleepWeapon'
        end
        change(15, true)
        assert(worn.hands == 'Cursna', 'Keep incoming Cursna gear during the cast')
        if enabled then assert(worn.main == (env.sets.midcast.IncreasedCursna.main or special)) end
        change(15, false)
        assert(worn.main == (enabled and special or back), 'remove Cursna gear midcast '..worn.main)
        assert(worn.hands == (enabled and 'geo' or status), 'hands after gaining and losing Doom midcast '..worn.hands)
        change(2, true)
        assert(env.midaction() == (lang == 'ja'))
        assert(worn.head == 'Sleep', 'Apply Sleep gear during the cast')
        if enabled and status == 'Engaged' then
            assert(worn.main == 'SleepWeapon')
            change(15, true)
            change(15, false)
            assert(worn.main == 'SleepWeapon', 'Keep Sleep gear until Sleep wears off')
        end
        change(2, false)
        local ongoing = enabled and env.midaction()
        assert(worn.main == (ongoing and special or back), 'Sleep removed '..worn.main)
        assert(worn.head == (ongoing and 'geo' or status), 'head on waking '..worn.head)
        if env.midaction() then aftercast(action(indi, 'PLAYER'), status == 'Engaged') end
        assert(worn.main == back and worn.hands == status)
    end
    if enabled then
        for _, id in ipairs({770, 809}) do
            change(buff.id, id == 809)
            local spell = action(spells[id], 'SELF')
            env.precast(spell)
            midcast(spell)
            change(15, true)
            change(15, false)
            assert(worn.main == 'Engaged', 'Normal Indi and Geo casts still restore gear when the buff wears off')
            aftercast(spell)
        end
        env.player.status, env.pet.isvalid = 'Idle', true
        local gear, petset = env.sets.midcast.Entrust, idle.Pet
        local function ammo_trial(interrupted, expected)
            local spell = action(indi, 'SELF')
            env.precast(spell)
            midcast(spell)
            if not disabled.ammo and gear.ammo then assert(worn.ammo == gear.ammo) end
            aftercast(action(indi, 'SELF'), interrupted)
            assert(worn.body == 'Luopan' and worn.ammo == expected, 'luopan idle ammo '..tostring(worn.ammo))
        end
        assert(gear.ammo and idle.ammo and gear.ammo ~= idle.ammo)
        ammo_trial(false, idle.ammo)
        ammo_trial(true, idle.ammo)
        petset.ammo = 'Explicit'
        ammo_trial(false, 'Explicit')
        petset.ammo = env.empty
        ammo_trial(true, env.empty)
        petset.ammo, disabled.ammo, worn.ammo = nil, true, 'Locked'
        disabled.main, worn.main = true, 'Locked'
        ammo_trial(true, 'Locked')
        assert(worn.main == 'Locked')
        disabled.main = nil
        disabled.ammo, petset.range = nil, 'Other'
        ammo_trial(false, gear.ammo)  -- Do not force idle ammo onto a different ranged weapon in the luopan set.
        petset.range, petset.ranged = nil, 'Other'
        ammo_trial(false, gear.ammo)
        petset.ranged, gear.range = nil, 'Other'
        ammo_trial(false, gear.ammo)
        gear.range, gear.ammo, worn.ammo = nil, nil, 'Unchanged'
        ammo_trial(false, 'Unchanged')
    end
    return
end
if arg[5] == 'missing' or arg[5] == 'broken' then
    env.buffactive = {[buff.id]=1}
    local before = worn.main
    local ok, err = pcall(env.midcast, action(spells[770], 'SELF'))
    assert(not ok and tostring(err):find('sets.midcast.Entrust', 1, true), arg[5]..' no diagnostic '..tostring(err))
    assert(worn.main == before and worn.head == 'Idle' and worn.neck == 'Idle', 'Do not swap gear on error')
    return
end
local ability = action(ja, 'SELF')
local individual = case == 'custom' or case == 'layers' or case == 'unset' or case == 'legacy'
local activation = individual and 'JA' or 'Idle'
env.precast(ability)
check('ability precast', activation, 'Idle', 'Idle')
midcast(ability)
check('ability activation', activation, 'Idle', 'Idle')
finish(ability)

env.buffactive = {[buff.id]=1, [buff[lang]]=1}
cast(action(spells[159], 'MONSTER'), 'Stone', 'Stone', 'Stone')
worn.main = 'changed'
cast(action(spells[779], 'PLAYER'), weapon, 'geo', neck)
env.player.status = 'Engaged'
cast(action(spells[809], 'PLAYER'), normal, 'geo', 'geo')
cast(action(spells[771], 'SELF'), weapon, 'geo', neck, true)
env.buffactive = {[buff.id]=1}
cast(action(spells[779], 'PLAYER'), weapon, 'geo', neck)
env.buffactive = setmetatable({[buff[lang]:lower()]=1}, buff_mt)
local indi = action(spells[770], 'PLAYER')
local single_main = case == 'unset' and 'FC' or weapon
local single_neck = case == 'unset' and 'FC' or neck
cast(indi, single_main, individual and 'single' or 'geo', single_neck)
indi = action(spells[770], 'PLAYER')
indi.english, indi.target = nil, nil  -- The display name is enough, even with no target information.
cast(indi, single_main, individual and 'single' or 'geo', single_neck)
env.midcast({action_type='Item', type='Item', prefix='/item', name=spells[779][lang],
             english=spells[779].en, target={type='PLAYER'}})
check('item with the same name', 'Engaged', 'Engaged', 'Engaged')

local a = action(spells[779], 'SELF')
env.precast(a)
finish(a, true)  -- Interrupted before midcast.
a = action(spells[779], 'SELF')
env.precast(a)
env.buffactive = {}  -- Entrust wears off after precast.
midcast(a)
check('Entrust expired', normal, 'geo', 'geo')
finish(a)
cast(action(spells[779], 'SELF'), normal, 'geo', 'geo')
if case == 'custom' then cast(action(spells[770], 'SELF'), 'single', 'single', 'single') end
if case == 'layers' or case == 'unset' or case == 'legacy' then
    -- Normal per-spell gear still overrides only the head slot. Other slots keep Fast Cast gear.
    cast(action(spells[770], 'SELF'), 'FC', 'single', 'FC')
end

if case == 'layers' then
    env.buffactive = {[buff.id]=1}
    local spell = action(spells[770], 'SELF')
    env.precast(spell)
    assert(worn.body == 'FC' and worn.sub == 'FC')
    midcast(spell)
    check('Geomancy, per-spell, then Entrust', special, 'single', 'duration')
    assert(worn.body == 'geo' and worn.sub == 'geo', 'Expected Geomancy body and sub, got '..worn.body..'/'..worn.sub)
    finish(spell)

    -- An explicit Lua empty is the GearSwap table. An omitted export slot has no entry.
    local own = env.sets.midcast['Indi-Refresh']
    own.sub = env.empty
    env.sets.midcast.Entrust.hands = env.empty
    local body = {name='Augmented', augments={'Pet: Haste+1'}, priority=10}
    env.sets.midcast[skills[44][lang]].body = body
    disabled.main = true
    spell = action(spells[770], 'PLAYER')
    env.precast(spell)
    midcast(spell)
    check('locked main', 'Engaged', 'single', 'duration')
    assert(worn.sub == env.empty and worn.hands == env.empty and worn.body == body)
    disabled.main = nil
    finish(spell, true)

    -- An empty Entrust set in the split file falls back to normal per-spell selection.
    env.sets.midcast.Entrust = {}
    spell = action(spells[770], 'SELF')
    env.precast(spell)
    midcast(spell)
    check('empty Entrust set', 'FC', 'single', 'FC')
    assert(worn.sub == env.empty and worn.body == 'FC')
    env.player.status = 'Idle'
    env.status_change('Idle', 'Engaged')
    check('disengage with an empty Entrust set', 'Idle', 'Idle', 'Idle')
    finish(spell)
end

local function status_change(new)
    local old = env.player.status
    env.player.status = new
    env.status_change(new, old)
end
local function luopan(gain)
    env.pet.isvalid = gain
    env.pet_change(env.pet, gain)
end
if case == 'luopan' then
    status_change('Idle')
    luopan(true)
    local idle, petset, dedicated = env.sets.idle, env.sets.idle.Pet, env.sets.midcast.Entrust
    assert(petset.body == 'Luopan' and petset.main == nil)
    local function trial(id, interrupted, expected, removed)
        local spell = action(spells[id], 'SELF')
        env.precast(spell)
        midcast(spell)
        local main = worn.main
        -- The notification can have a different spell object. Entrust may wear off before the result.
        env.buffactive[buff.id] = nil
        -- When paralysis clears the registry first, only the original spell reaches aftercast.
        if removed then active = nil end
        aftercast(removed and spell or action(spells[id], 'SELF'), interrupted)
        assert(worn.main == expected, lang..' luopan recovery '..tostring(interrupted)..' '..tostring(main)..' -> '..tostring(worn.main)..' expected '..tostring(expected))
        assert(worn.body == 'Luopan')
    end
    for _, interrupted in ipairs({false, true}) do
        env.buffactive = {[buff.id]=1}
        trial(770, interrupted, 'Idle')
        assert(petset.main == nil and worn.sub == 'geo' and worn.head == 'geo', 'Do not fill slots the Entrust set did not change')
    end
    env.buffactive = {[buff.id]=1}
    trial(770, true, 'Idle', true)
    env.buffactive = {[buff.id]=1}
    trial(809, false, normal)
    trial(770, false, normal)
    dedicated.sub, dedicated.range = env.empty, 'Instrument'
    petset.main, petset.sub = 'PetWeapon', env.empty
    env.buffactive = {[buff.id]=1}
    trial(770, false, 'PetWeapon')
    assert(worn.sub == env.empty and worn.range == 'Idle')
    petset.main, petset.sub = env.empty, nil
    env.buffactive = {[buff.id]=1}
    trial(770, true, env.empty)
    assert(worn.sub == 'Idle')
    petset.main, disabled.main, worn.main = nil, true, 'Locked'
    env.buffactive = {[buff.id]=1}
    trial(770, true, 'Locked')
    disabled.main = nil
    env.buffactive = setmetatable({[buff.id]=1, [buffs[2][lang]]=1}, buff_mt)
    env.sets.Sleep.main = 'Emergency'
    trial(770, false, 'Emergency')
    assert(worn.head == 'Sleep')
    env.buffactive = {[buff.id]=1}
    idle.main = nil
    trial(770, false, special)  -- Do not guess a replacement when no return weapon is configured.
end
if case == 'basic' or case == 'partial' or case == 'unset' then
    status_change('Idle')
    luopan(true)
    check('luopan before casting', 'Luopan', 'Luopan', 'Luopan')
    env.buffactive = {[buff.id]=1}
    local spell = action(spells[779], 'PLAYER')
    env.precast(spell)
    midcast(spell)
    if case == 'partial' then
        status_change('Engaged')
        check('engage while casting', normal, 'geo', neck)
        finish(spell, true)
        status_change('Idle')
    else
        luopan(false)
        if case == 'unset' then
            check('normal recovery without an Entrust set', 'Idle', 'Idle', 'Idle')
        else
            check('luopan disappears midcast', special, 'geo', neck)
            env.buffactive = {}
            env.buff_change(buff[lang], false)
            status_change('Engaged')
            check('Entrust wears off and combat starts after midcast', special, 'geo', neck)
        end
        finish(action(spells[779], 'PLAYER'))  -- The success notification carries a different spell table from the original cast.
    end
    status_change('Idle')
    luopan(true)
    check('luopan after completion or interruption', 'Luopan', 'Luopan', 'Luopan')
    env.buffactive = {[buff.id]=1}
    for _, id in ipairs({159, 809}) do
        local other = action(spells[id], 'MONSTER')
        env.precast(other)
        midcast(other)
        status_change('Engaged')
        check('engage during another spell', 'Engaged', 'Engaged', 'Engaged')
        status_change('Idle')
        finish(other)
    end
    if case == 'basic' then
        spell = action(spells[770], 'SELF')
        env.precast(spell)
        midcast(spell)
        status_change('Engaged')
        status_change('Idle')
        check('protect self-targeted casts only while casting', special, 'geo', neck)
        finish(spell)
        spell = action(spells[770], 'SELF')
        env.precast(spell)
        midcast(spell)
        change(2, true)
        assert(worn.head == 'Sleep', 'Allow emergency gear')
        if env.midaction() then aftercast(spell, true) end
        change(2, false)
        check('Sleep wears off after casting', 'Luopan', 'Luopan', 'Luopan')
    end
    luopan(false)
    status_change('Engaged')
    env.buffactive = {}
    spell = action(spells[779], 'SELF')
    env.precast(spell)
    midcast(spell)
    env.buffactive = {[buff.id]=1}
    luopan(true)
    check('Entrust gained after midcast does not apply', 'Engaged', 'Engaged', 'Engaged')
    finish(spell)
    luopan(false)
end

if case == 'basic' then
    -- Check every Indi and Geo spell in res while Entrust is active, even after another action.
    env.buffactive = {[buff.id]=1}
    for _, r in pairs(spells) do
        if r.skill == 44 then
            assert(r.prefix == '/magic' and r.type == 'Geomancy')
            local indi_spell = r.en:sub(1, 5) == 'Indi-'
            assert(indi_spell == (r.ja:find('^インデ') ~= nil))
            cast(action(r, 'PLAYER'), indi_spell and special or normal, 'geo', indi_spell and neck or 'geo')
        end
    end

    -- Report split file mismatches and missing spell names without applying Entrust gear.
    local function expect_error(spell, key)
        local ok, err = pcall(env.midcast, spell)
        assert(not ok and tostring(err):find(key, 1, true), 'no diagnostic '..key..' '..tostring(err))
        check('Do not swap gear on error', 'Engaged', 'Engaged', 'Engaged')
    end
    expect_error({action_type='Magic'}, 'spell.name')
    env.sets.midcast.Entrust = 'invalid'
    expect_error(a, 'sets.midcast.Entrust')
    env.sets.midcast.Entrust = nil
    expect_error(a, 'sets.midcast.Entrust')
end
