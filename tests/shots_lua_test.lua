-- Exercise the real Mote-Include gear selection and recovery without Windower initialization.
local path, lib, id, ja, special = arg[1], arg[2], tonumber(arg[3]), arg[4], arg[5]~='0'
local file = assert(io.open(lib, 'rb'))
local mote, count = file:read('*a'):gsub('\ninit_include%(%)', '\n', 1)
file:close()
assert(count == 1, 'Mote-Include の初期化位置を確認してください')
local function noop() end
local function load_job(active)
    local gear = {}
    local env = setmetatable({
        _global={}, _settings={}, mote_vars={set_breadcrumbs={append=noop,clear=noop}},
        sets={precast={JA={},WS={},RA={}},midcast={RA={}},buff={}},
        state={Buff={}, EquipStop={}, CombatForm={}, CombatWeapon={}, DefenseMode={current='None'},
               Kiting={}, RangedMode={current='Normal',options=noop}, IdleMode={current='Normal'},
               OffenseMode={current='Normal'},HybridMode={current='Normal'}},
        classes={SpellMaps={}, CustomRangedGroups={}, CustomIdleGroups={},CustomMeleeGroups={},
                 NoSkillSpells={contains=function() return false end}},
        player={status='Idle',hp=1,equipment=gear}, buffactive=active, pet={},world={},
        areas={Cities={contains=function() return false end}},
        pet_midaction=function() return false end, set_elemental_gear=noop,
        set_language=noop,send_command=noop,
        equip=function(s) for k,v in pairs(s) do if type(v)=='string' then gear[k]=v end end end,
    }, {__index=_G})
    env._G=env
    env.include=function(name)
        assert(name=='Mote-Include.lua')
        setfenv(assert(loadstring(mote)),env)()
        env.user_setup()
        env.init_gear_sets()
    end
    setfenv(assert(loadfile(path)),env)()
    env.get_sets()
    return env,gear
end
local env,gear=load_job({})
local ra={action_type='Ranged Attack',type='Misc',name='Ranged',english='Ranged'}
local function shoot(status, want, interrupted, dispel)
    env.player.status=status
    env.precast(ra)
    assert(gear.head=='snap' and gear.ammo=='physical','構え・物理弾')
    if dispel then env.buffactive[id]=nil end
    env.midcast(ra)
    assert(gear.head==want and gear.ammo=='physical','着弾 '..tostring(gear.head)..' / '..want)
    if arg[5]=='3' and env.buffactive[id] then assert(gear.body=='extra','別部位の専用装備') end
    ra.interrupted=interrupted
    env.aftercast(ra)
    assert(gear.head==status,'待機・戦闘復帰')
end
env.buffactive[id==433 and 467 or 433]=1
shoot('Idle','base')
env.buffactive[id]=1
local expected=arg[5]=='3' and 'legacy' or special and 'shot' or 'base'
shoot('Engaged',expected)
shoot('Idle',expected,true)
env,gear=load_job({[id]=1})
shoot('Idle',expected)
env.state.RangedMode.current='Acc'
shoot('Engaged',special and expected or 'acc')
shoot('Idle','acc',false,true)
env.buffactive[id]=1
env.precast(ra)
ra.interrupted=true
env.aftercast(ra)
assert(gear.head=='Idle','構えた直後の中断')
local ability={action_type='Ability',type='JobAbility',name=ja,english=ja}
env.precast(ability)
assert(gear.head=='activation','アビリティ使用時')
for _,a in ipairs({ability,{action_type='Ability',type='WeaponSkill'}, {action_type='Magic'},
                   {action_type='Ability',type='CorsairShot'}, {action_type='Ranged Attack',type='WeaponSkill'}}) do
    if env.job_post_midcast then env.job_post_midcast(a,{},nil,{}) end
    assert(gear.head=='activation','対象外の行動に着弾装備が混入')
end
