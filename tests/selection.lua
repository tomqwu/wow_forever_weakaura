dofile('tests/core.lua')
local E=ForeverHUD
local checks=0
local function check(v,m)checks=checks+1;assert(v,m)end
assert(loadfile('src/ForeverHUD/Catalog.lua'))('ForeverHUD',E)
assert(loadfile('src/ForeverHUD/Discovery.lua'))('ForeverHUD',E)
assert(loadfile('src/ForeverHUD/Selection.lua'))('ForeverHUD',E)
local S,D=E.selection,E.discovery
local frames={}
ForeverAuras.GetRegion=function(id)
    frames[id]=frames[id] or {SetOffset=function(self,x,y)self.x,self.y=x,y end,SetScale=function(self,s)self.scale=s end}
    return frames[id]
end
local function loadout(class,names)
    UnitClass=function()return class,class end
    -- Stay folded is on by default (0.14.23); these layout checks start expanded-style.
    E.InitDB(); E.Profile().cooldownLayout='Class plan'; E.Profile().school='Auto'; E.Profile().cleave=false; E.Profile().stayFolded=false
    local allowed={};for _,name in ipairs(names)do allowed[name]=true end
    D.eligible={}
    for id,entry in pairs(E.catalog)do
        if entry.cls==class and allowed[entry.key]then
            D.eligible[id]={id=entry.seeds[1],name=entry.key}
        end
    end
    S.Refresh()
end
local function selected(name)
    return S.positions['ForeverHUD | '..E.classNames[E.class]..' | Primary | '..name]
end
loadout('WARLOCK',{'Shadow Bolt','Corruption','Immolate','Drain Life','Drain Soul','Life Tap','Fear','Health Funnel'})
check(selected('Shadow Bolt') and selected('Corruption') and selected('Immolate'),'Leveling learned attacks fill main row')
check(selected('Life Tap').side==1 and selected('Shadow Bolt').side==2,'Two-sided functional hierarchy')
check(not selected('Conflagrate'),'No untrained maximum-level slot')
check(selected('Drain Life') and not selected('Drain Soul'),'Learned slot fallback has stable priority')
check(selected('Health Funnel').x-selected('Fear').x==47,'Unlearned priority slots compact without gaps or reordered learned skills')
check(selected('Shadow Bolt').x<0 and selected('Life Tap').x>0,'Class plans put attacks left over Health and support right')
do
    -- 0.9.7: suggestions stay right above the DoT row; the left (attack)
    -- wing rises above them, the right wing stays put.
    local function region(name)return ForeverAuras.GetRegion('ForeverHUD | Warlock | Primary | '..name)end
    check(region('Shadow Bolt').y==42 and region('Life Tap').y==0,'Left wing lifts above the suggestions; right wing unchanged')
    check(not frames['ForeverHUD | Warlock | Suggest'],'The suggestion row itself is never moved (outside Stay folded)')
    E.Profile().suggest=false;S.Refresh()
    check(region('Shadow Bolt').y==0,'With suggestions off, the left wing stays at its normal height')
    E.Profile().suggest=true;S.Refresh()
    check(region('Shadow Bolt').y==42,'Turning suggestions back on lifts it again')
    -- 0.14.10: the Globes style lowers both wings onto the rail (y 0, one
    -- skill bar) and moves the shard text under the resource globe; Bars
    -- puts everything back.
    E.DisplayID=E.DisplayID or function(name)return 'ForeverHUD | Warlock | '..name end
    local shards=ForeverAuras.GetRegion(E.DisplayID('Soul Shards'))
    E.Profile().frameStyle='Globes';S.ApplyLayout()
    check(region('Shadow Bolt').y==-80 and region('Life Tap').y==-80 and region('Shadow Bolt').x<0 and region('Life Tap').x>0,
        'Globes: both wings sit on the rail, on their own sides')
    check(shards.x==240 and shards.y==-93,'Globes: Soul Shards under the resource globe')
    local maint=ForeverAuras.GetRegion(E.DisplayID('Maintenance'))
    check(maint.x==240 and maint.y==99,'Globes: the upkeep row sits above the resource globe (out of combat)')
    -- 0.14.17: the seal rises off the rail and the wings close in by 48 px.
    local seal=ForeverAuras.GetRegion(E.DisplayID('Seal'))
    check(seal.x==0 and seal.y==76,'Globes: the seal sits above the rail')
    check(region('Shadow Bolt').x==selected('Shadow Bolt').x+48 and region('Life Tap').x==selected('Life Tap').x-48
        and region('Life Tap').x==24,'Globes: both wings close in on the centre')
    E.Profile().frameStyle='Bars';S.ApplyLayout()
    check(region('Shadow Bolt').y==42 and region('Life Tap').y==0 and shards.x==138 and shards.y==-13 and maint.x==286 and maint.y==13,
        'Bars restores the wings, the shard text and the upkeep row')
    check(seal.y==13 and region('Shadow Bolt').x==selected('Shadow Bolt').x and region('Life Tap').x==72,'Bars restores the seal and the wing spacing')
    -- In combat the upkeep row (native aura buttons) is left where it is.
    local inCombat=E.InCombat;E.InCombat=function()return true end
    E.Profile().frameStyle='Globes';S.ApplyLayout()
    check(maint.x==286 and region('Shadow Bolt').y==-80,'In combat the upkeep row stays; the spell wings still move')
    E.InCombat=inCombat;E.Profile().frameStyle='Bars';S.ApplyLayout()
    -- 0.14.19: Stay folded lays the wings out at 60% beside the folded seal
    -- and the suggestion row above it, out of combat only.
    local function near(a,b)return math.abs(a-b)<1e-6 end
    local row=ForeverAuras.GetRegion(E.DisplayID('Suggest'))
    E.Profile().stayFolded=true;S.ApplyLayout()
    local sb,lt=region('Shadow Bolt'),region('Life Tap')
    check(S.mini and sb.scale==0.6 and lt.scale==0.6,'Mini: the wings shrink to 60%')
    check(near(lt.x*0.6,71) and near(lt.y*0.6,13-80),'Mini: the first support spell sits 6 px right of the folded seal, at its centre')
    check(near(sb.x*0.6,-(71+(math.abs(selected('Shadow Bolt').x)-72)*0.6)),'Mini: attack spells keep their order, 60% apart, on the left')
    -- 0.14.22: full size, the first suggestion centred 4 px above the seal's art.
    check(row.scale==1 and row.x==0 and row.y==86 and row.y-16==13+106/2+4,'Mini: the full-size suggestion row sits above the seal')
    check(S.RightWing('ForeverHUD | Warlock | Primary | Life Tap') and not S.RightWing('ForeverHUD | Warlock | Primary | Shadow Bolt')
        and not S.RightWing('unknown'),'Mini: RightWing tells the support side from the attack side')
    check(seal.y==13,'Mini: the seal is at its folded height')
    E.Profile().frameStyle='Globes';S.ApplyLayout()
    check(seal.y==13 and near(lt.x*0.6,71),'Mini overrides the Globes positions')
    E.Profile().frameStyle='Bars'
    -- 0.14.30 Minimal style, folded: half-size seals, the 70% tray row right
    -- under the folded seal, the mini wings and suggestions closer in.
    local folded=ForeverAuras.GetRegion(E.DisplayID('Seal | Retracted'))
    local tray=ForeverAuras.GetRegion(E.DisplayID('Tray | Row'))
    check(folded.scale==nil and tray.scale==nil,'Bars never touches the folded seal or the tray row')
    E.Profile().frameStyle='Minimal';S.ApplyLayout()
    check(seal.scale==0.5 and folded.scale==0.5 and near(seal.y*0.5,13) and near(folded.y*0.5,13) and folded.x==0,'Minimal: both seals are half size at the same centre')
    check(tray.scale==1 and tray.x==0 and near(tray.y+34/2+4,13-106*0.5/2),'Minimal: normal-size tray icons 4 px under the small seal (0.14.33)')
    check(lt.scale==0.6 and near(lt.x*0.6,106*0.5/2+6+12),'Minimal mini: the wings sit 6 px beside the small seal')
    check(row.scale==1 and near(row.y-16,13+106*0.5/2+4),'Minimal mini: suggestions sit 4 px above the small seal')
    -- In combat the tray row (native aura buttons) is left alone.
    E.InCombat=function()return true end
    E.Profile().frameStyle='Bars';S.ApplyLayout()
    check(near(tray.y,13-106*0.5/2-4-17) and seal.scale==1 and folded.scale==1 and folded.y==13,'In combat the tray row stays; the plain seal textures follow the style')
    E.InCombat=inCombat;S.ApplyLayout()
    check(tray.scale==1 and tray.y==-61 and seal.scale==1 and seal.y==13 and row.y==86 and near(lt.x*0.6,71),'Bars restores the seals, tray row and mini layout')
    -- 0.14.31: a class group that carries the row seal puts the tray row on
    -- the seal's line, the mini wing 4 px above it and suggestions above that.
    do
        local getData=ForeverAuras.GetData
        local markID='ForeverHUD | Warlock | Tray | Row | Seal'
        ForeverAuras.GetData=function(id)if id==markID then return {id=id} end return getData and getData(id) end
        check(not E.HasRowSeal() and not E.RowSeal(),'Bars has no row seal')
        E.Profile().frameStyle='Minimal';S.ApplyLayout()
        check(E.HasRowSeal() and E.RowSeal() and E.TrayY()==13 and tray.scale==1 and tray.y==13,'Minimal with the row seal: the tray row sits on the seal line')
        check(near(sb.y*0.6+80,13+52/2+4+12) and sb.x<0 and near(row.y-16,13+52/2+4+24+4),'Minimal with the row seal: mini wing above the row, suggestions above the wing')
        -- 0.14.40: the target distance takes a line between the class icon
        -- and the wing; the wing and suggestions start above it.
        do
            local distID='ForeverHUD | Warlock | Target distance'
            local before=ForeverAuras.GetData
            ForeverAuras.GetData=function(id)if id==distID then return {id=id} end return before(id) end
            S.ApplyLayout()
            check(E.RangeLine()==14 and near(sb.y*0.6+80,13+52/2+4+14+12) and near(row.y-16,13+52/2+4+14+24+4),'Row seal with the target distance: wing and suggestions one text line higher')
            E.Profile().range=false;S.ApplyLayout()
            check(E.RangeLine()==0 and near(sb.y*0.6+80,13+52/2+4+12),'Target distance off: no extra line')
            E.Profile().range=true
            ForeverAuras.GetData=before;S.ApplyLayout()
        end
        E.Profile().tray=false;check(not E.HasRowSeal(),'No tray, no row seal')
        E.Profile().tray=true
        -- 0.14.34 Vertical: Minimal with the icons in a column. An older
        -- class group (no column) keeps the Minimal row.
        E.Profile().frameStyle='Vertical';S.ApplyLayout()
        check(E.Minimal() and E.Vertical() and not E.HasColumn() and E.RowSealID()==markID and E.HasRowSeal() and E.Gate('tray','WARLOCK')==E.Retracted() and not E.Gate('trayColumn','WARLOCK'),
            'Vertical without the column falls back to the Minimal row')
        local columnID='ForeverHUD | Warlock | Tray | Column | Seal'
        local lineID='ForeverHUD | Warlock | Tray | Line | Seal'
        local rowData=ForeverAuras.GetData
        ForeverAuras.GetData=function(id)if id==columnID or id==lineID then return {id=id} end return rowData(id) end
        check(E.HasColumn() and E.TrayVariant()=='Column' and E.RowSealID()==columnID and E.HasRowSeal() and E.TrayY()==13,'Vertical with the column: the seal is the column icon')
        local folded=E.Retracted
        E.Retracted=function()return true end
        check(E.Gate('trayColumn','WARLOCK') and not E.Gate('tray','WARLOCK') and not E.Gate('trayLine','WARLOCK'),'Vertical shows the column only')
        -- 0.14.35: Minimal shows the line that starts at the class icon.
        E.Profile().frameStyle='Minimal'
        check(E.TrayVariant()=='Line' and E.Gate('trayLine','WARLOCK') and not E.Gate('tray','WARLOCK') and not E.Gate('trayColumn','WARLOCK') and E.RowSealID()==lineID,'Minimal shows the line only')
        E.Profile().frameStyle='Bars'
        check(E.TrayVariant()==nil and E.Gate('tray','WARLOCK') and not E.Gate('trayLine','WARLOCK') and not E.Gate('trayColumn','WARLOCK'),'Bars shows the centred row only')
        E.Profile().frameStyle='Vertical';E.Profile().tray=false
        check(not E.HasColumn() and E.TrayVariant()==nil and not E.Gate('trayColumn','WARLOCK'),'No tray, no column')
        E.Profile().tray=true;E.Retracted=folded
        ForeverAuras.GetData=rowData
        E.Profile().frameStyle='Bars';S.ApplyLayout()
        check(tray.y==-61 and row.y==86 and near(lt.x*0.6,71),'Bars restores the row under the seal')
        ForeverAuras.GetData=getData
    end
    -- Minimal, expanded: full-size wings in the Bars positions (0.14.33).
    E.Profile().stayFolded=false;E.Profile().frameStyle='Minimal';S.ApplyLayout()
    check(lt.scale==1 and sb.scale==1 and lt.x==72 and sb.x==selected('Shadow Bolt').x and sb.y==42 and lt.y==0,
        'Minimal: normal 40 px cooldown icons at the Bars positions')
    check(shards.x==138 and maint.x==286,'Minimal keeps the Bars spots for the shard text and upkeep row')
    E.Profile().frameStyle='Bars';S.ApplyLayout()
    check(lt.scale==1 and lt.x==72 and sb.y==42,'Bars restores full-size wings')
    E.Profile().stayFolded=true;S.ApplyLayout()
    -- In combat the layout is frozen: no scale or suggestion-row changes.
    E.InCombat=function()return true end
    E.Profile().stayFolded=false;S.ApplyLayout()
    check(S.mini and lt.scale==0.6 and row.y==86,'In combat the mini layout stays')
    E.InCombat=inCombat;S.ApplyLayout()
    check(not S.mini and lt.scale==1 and sb.scale==1 and lt.x==72 and row.scale==1 and row.x==-68 and row.y==78,
        'Out of combat, turning Stay folded off restores the full layout and the suggestion row')
    -- An opened HUD uses the full layout even with Stay folded on.
    local state=E.state
    E.state={open=true};E.Profile().stayFolded=true;S.ApplyLayout()
    check(not S.mini and lt.scale==1,'Opened: full layout')
    E.state=state;E.Profile().stayFolded=false;S.ApplyLayout()
    -- 0.10: the current spec picks its suggestion list; Leveling without talents.
    local function allowed(id)return S.Allowed(id,E.catalog[id])end
    local leveling,affliction='ForeverHUD | Warlock | Suggest | Corruption','ForeverHUD | Warlock | Suggest | Affliction | Corruption'
    check(S.suggestSpec=='Leveling' and allowed(leveling) and not allowed(affliction),'No talents: the Leveling list')
    E.Profile().school='Affliction';S.Refresh()
    check(S.suggestSpec=='Affliction' and allowed(affliction) and not allowed(leveling)
        and not allowed('ForeverHUD | Warlock | Suggest | Destruction | Immolate'),'A spec loads only its own list')
    E.Profile().school='Auto';S.Refresh()
    loadout('MAGE',{})
    check(S.suggestSpec==nil and S.LeftLift()==0,'A class without a Leveling list shows none and keeps its wing down')
    E.Profile().school='Fire';S.Refresh()
    check(S.suggestSpec=='Fire' and S.LeftLift()==42,'Mage Fire list loads and lifts the wing')
    loadout('WARLOCK',{'Shadow Bolt','Corruption','Immolate','Drain Life','Drain Soul','Life Tap','Fear','Health Funnel'})
end
do
    -- 0.12: one spine; each side grows outward from the seal, rank 1's inner
    -- edge at x=±52 (40 px icons, 47 px steps).
    local nearest={}
    for _,pos in pairs(S.positions) do
        local d=math.abs(pos.x)
        if not nearest[pos.side] or d<nearest[pos.side] then nearest[pos.side]=d end
        check((d-72)%47==0,'Slots step outward from the seal')
    end
    check(nearest[1]==72 and nearest[2]==72,'Both sides start at the seal edge')
end
for id,entry in pairs(E.catalog) do
    if entry.cls=='WARLOCK' and entry.prep then check(not S.Allowed(id,entry),'Preparation excluded') end
    if entry.cls=='WARLOCK' and entry.key=='Fear' and entry.module=='utility' then check(not S.Allowed(id,entry),'Main ability absent from secondary') end
end
loadout('WARRIOR',{'Bloodrage','Retaliation','Shield Wall','Berserker Rage','Heroic Strike','Rend','Overpower','Thunder Clap','Sunder Armor'})
check(S.stage=='Leveling' and selected('Heroic Strike').slot==1,'Warrior leveling source fallback')
E.Profile().school='Arms';S.Refresh()
check(S.stage=='ArmsEarly' and selected('Thunder Clap').slot==3,'Early Arms source fallback')
loadout('WARRIOR',{'Bloodrage','Retaliation','Shield Wall','Mortal Strike','Overpower','Slam','Rend','Sweeping Strikes'})
check(S.stage=='Arms' and selected('Mortal Strike').slot==1 and selected('Slam').slot==3,'Learned Arms capstone plan')
loadout('WARRIOR',{'Death Wish','Recklessness','Bloodrage','Shield Wall','Bloodthirst','Whirlwind','Execute','Heroic Strike','Cleave'})
check(S.stage=='Fury' and selected('Heroic Strike').slot==4,'Fury source plan')
E.Profile().cleave=true;S.Refresh()
check(selected('Cleave').slot==4 and not selected('Heroic Strike'),'Manual Fury Cleave replaces Heroic Strike')
loadout('WARRIOR',{'Shield Slam','Revenge','Shield Block','Shield Wall','Last Stand','Bloodrage','Thunder Clap','Sunder Armor'})
check(S.stage=='Protection' and selected('Shield Slam').side==2 and selected('Shield Block').side==1,'Protection source plan')
C_ClassTalents={GetActiveConfigID=function()return 1 end}
C_Traits={GetConfigInfo=function()return {treeIDs={1}} end,
    GetTreeNodes=function()return {1,2,3,4,5,6}end,
    GetNodeInfo=function(_,id)return {posX=({0,10,100,110,200,210})[id],ranksPurchased=id==4 and 5 or 0}end}
check(S.TalentSchool()=='Fury','Invested talent points choose school, not class artwork')
for class,schools in pairs(E.schools)do
    loadout(class,{})
    for _,school in ipairs(schools)do E.Profile().school=school;S.Refresh();check(S.mode==school,'Every class has three manual plans')end
end
local data={triggers={{trigger={cdmSpells={multi={}}}}}}
local buffData={triggers={{trigger={cdmSpells={multi={}}}}}}
local writes=0
ForeverAuras.GetData=function(id)
    if id:find('Native player effects',1,true) then return buffData end
    if id:find('Native cooldowns',1,true) then return data end
end
ForeverAuras.Add=function(new)writes=writes+1;if new.triggers[1].trigger.cdmSpells.multi[102] then buffData=new else data=new end end
D.cdm={[100]={name='Native extra',category='Essential',identities={}},[101]={name='Summon',category='Utility',identities={[698]=true}},[102]={name='Buff',category='TrackedBuff',identities={}},[103]={name='Breathing',category='TrackedBuff',identities={[5697]=true}}}
-- The native buff row is Cooldown Manager (Forever) mode's.
S.nativeMode,S.nativeUsed=true,{}
S.SyncCDM()
check(data.triggers[1].trigger.cdmSpells.multi[100] and not data.triggers[1].trigger.cdmSpells.multi[101],'Native learned combat overflow excludes preparation')
check(buffData.triggers[1].trigger.cdmSpells.multi[102] and not buffData.triggers[1].trigger.cdmSpells.multi[103],'Additional learned tracked buffs/counters exclude preparation')
S.SyncCDM();check(writes==2,'Unchanged CDM selections do not rewrite imports')
D.cdm[104]={name='Native extra 2',category='Essential',identities={}}
ForeverAuras.IsImporting=function()return true end
S.SyncCDM();check(writes==2,'CDM selection never calls Add during a native import')
ForeverAuras.IsImporting=nil
if E.bindTimer then E.bindTimer:Cancel();E.bindTimer=nil end
S.SyncCDM();check(writes==3 and data.triggers[1].trigger.cdmSpells.multi[104],'Deferred CDM selection applies after the import')
D.cdm[104]=nil
local edited={triggers={{trigger={type='aura2'}}}}
local previousData=ForeverAuras.GetData
ForeverAuras.GetData=function(id)if id:find('Native cooldowns',1,true)then return edited end return previousData(id)end
check(pcall(S.SyncCDM),'A user-edited CDM entry trigger is skipped, not indexed')
ForeverAuras.GetData=previousData
local reloads,previousRegion=0,ForeverAuras.GetRegion
ForeverAuras.GetRegion=function(id)
    if id:find('Native cooldowns',1,true)then return {ReloadControlledChildren=function()reloads=reloads+1 end} end
    return previousRegion(id)
end
S.rankKey=nil;D.cdmRank={[100]=1}
S.SyncCDM();S.SyncCDM()
check(reloads==1,'Native rows reload once for a new Cooldown Manager order, not on every sync')
D.cdmRank={[100]=2};S.SyncCDM()
check(reloads==2,'A Cooldown Manager reorder reloads native rows')
ForeverAuras.GetRegion=previousRegion;D.cdmRank={}
ForeverAuras.GetData=nil
UnitPowerType=function()return 3 end
loadout('DRUID',{"Tiger's Fury",'Barkskin','Shred','Claw','Rake','Rip','Faerie Fire','Maul','Bash','Frenzied Regeneration'})
check(S.stage=='Cat' and selected('Shred') and not selected('Maul'),'Energy form selects learned cat skills')
UnitPowerType=function()return 1 end
InCombatLockdown=function()return true end
D.events.scripts.OnEvent(nil,'UPDATE_SHAPESHIFT_FORM')
check(S.stage=='Bear' and selected('Maul') and not selected('Shred'),'Combat form switch reuses learned identities and switches native flags')
check(D.pending,'Combat form switch defers spellbook/CDM rediscovery')
local id='ForeverHUD | Druid | Primary | Maul'
local late={SetOffset=function(self,x,y)self.x,self.y=x,y end}
ForeverAuras.GetRegion=function(key)if key==id then return late end end
E.BindAbility(id);local layout=S.layoutTimer;E.BindAbility(id)
check(layout and S.layoutTimer==layout,'Late native region init coalesces layout after registration')
layout.callback();check(late.x==S.positions[id].x,'Newly eligible ability receives slot position after load scan')
-- Native manager mode follows saved categories instead of authored spell plans.
InCombatLockdown=function()return false end
loadout('WARLOCK',{'Fear','Life Tap','Shadow Bolt'})
E.Profile().cooldownLayout='Forever';D.cdmReady=true
local saved={}
local function template(id)
    saved[id]=saved[id] or {id=id,triggers={{trigger={cdmSpells={multi={}},cdmShow='cooldown'}}}}
    return saved[id]
end
ForeverAuras.GetData=template
local nativeWrites=0
ForeverAuras.Add=function(d)nativeWrites=nativeWrites+1;saved[d.id]=d end
D.cdmOrder={Essential={13,11,12,14,15,16,17,18,19},Utility={30,32,34,35,36,37}}
D.cdmRank={[13]=1,[11]=2}
D.cdm={}
for _,id in ipairs(D.cdmOrder.Essential)do D.cdm[id]={cdmID=id,name='Native '..id,category='Essential',identities={}}end
D.cdm[30]={cdmID=30,name='Fear',category='Utility',identities={[5782]=true}}
D.cdm[31]={cdmID=31,name='Hidden spell',category='HiddenActive',identities={}}
D.cdm[32]={cdmID=32,name='Summoning',category='Utility',identities={[698]=true}}
D.cdm[33]={cdmID=33,name='Equipped item',category='EquipSlotEssential',identities={}}
for id=34,37 do D.cdm[id]={cdmID=id,name='Support '..id,category='Utility',identities={}}end
S.Refresh()
local noState=setmetatable({}, {__index=function()error('Protected state must not be inspected for sorting')end})
check(E.SortCDM({cloneId='13',region=noState},{cloneId='11',region=noState}),'Overflow sorting uses native identity rank instead of numeric ID or restricted state')
check(not E.SortCDM({cloneId='11'},{cloneId='13'}),'Native-order comparator is consistent in both directions')
check(S.nativeMode and S.nativeSlots[1]==13 and S.nativeSlots[2]==11,'Native Essential order replaces authored priorities, including uncatalogued spells')
check(S.nativeSlots[4]==14 and S.nativeUsed[14] and not S.nativeUsed[15],'The left (damage) wing takes the first four Essential entries')
check(S.nativeSlots[5]==30 and S.nativeSlots[6]==34 and S.nativeSlots[8]==36 and not S.nativeUsed[37],'The right wing takes Utility in Cooldown Manager order, skipping preparation')
local prefix='ForeverHUD | Warlock'
-- Native rows and auras live in Core since 0.5.0; DisplayID picks the group.
local function trigger(suffix)return saved[E.DisplayID(suffix:sub(4))].triggers[1].trigger end
check(E.DisplayID('Native cooldowns | Entries')=='ForeverHUD | Core | Native cooldowns | Entries'
    and E.DisplayID('Primary | Native 1 | Entry')==prefix..' | Primary | Native 1 | Entry','Shared rows resolve to Core, class wings to the class group')
check(trigger(' | Native cooldowns | Entries').cdmSpells.multi[15] and trigger(' | Native cooldowns | Entries').cdmSpells.multi[19]
    and not trigger(' | Native cooldowns | Entries').cdmSpells.multi[14] and trigger(' | Native cooldowns | Entries').cdmShow=='cooldown','Essential beyond the left wing overflows to the native row with real-cooldown filtering')
local utilityRow=trigger(' | Native utility | Entries').cdmSpells.multi
check(utilityRow[37] and not utilityRow[30] and not utilityRow[34] and not utilityRow[32],'Utility beyond the right wing overflows to its row; wing entries and preparation are not repeated')
check(trigger(' | Primary | Native 5 | Entry').cdmSpells.multi[30],'The right wing renders the first Utility entry natively')
-- 0.13.16: a wand shot's shared lockout reads as a cooldown, so Utility is
-- always shown (nothing pops up on a shot); damage stays cooldown-only.
check(trigger(' | Primary | Native 5 | Entry').cdmShow=='always' and trigger(' | Primary | Native 8 | Entry').cdmShow=='always'
    and trigger(' | Native utility | Entries').cdmShow=='always','The Utility wing and its overflow row are always shown')
check(trigger(' | Primary | Native 1 | Entry').cdmShow=='cooldown' and trigger(' | Primary | Native 4 | Entry').cdmShow=='cooldown'
    and trigger(' | Native items | Entries').cdmShow=='cooldown','The damage wing and item row stay cooldown-only')
-- 0.13.17: Shadow Ward (situational) is left out of the Utility wing and row;
-- the next Utility entry takes its slot.
D.cdm[29]={cdmID=29,name='Shadow Ward',category='Utility',identities={[6229]=true,[28610]=true}}
table.insert(D.cdmOrder.Utility,1,29);S.Refresh()
check(S.nativeSlots[5]==30 and not S.nativeUsed[29] and not trigger(' | Native utility | Entries').cdmSpells.multi[29],'Shadow Ward stays out of the Utility wing and its row')
table.remove(D.cdmOrder.Utility,1);D.cdm[29]=nil;S.Refresh()
-- 0.14.12: Howl of Terror (both ranks) is left out the same way.
D.cdm[28]={cdmID=28,name='Howl of Terror',category='Utility',identities={[5484]=true}}
D.cdm[27]={cdmID=27,name='Howl of Terror',category='Utility',identities={[17928]=true}}
table.insert(D.cdmOrder.Utility,1,28);table.insert(D.cdmOrder.Utility,1,27);S.Refresh()
check(S.nativeSlots[5]==30 and not S.nativeUsed[28] and not S.nativeUsed[27]
    and not trigger(' | Native utility | Entries').cdmSpells.multi[28] and not trigger(' | Native utility | Entries').cdmSpells.multi[27],
    'Howl of Terror stays out of the Utility wing and its row')
table.remove(D.cdmOrder.Utility,1);table.remove(D.cdmOrder.Utility,1);D.cdm[28]=nil;D.cdm[27]=nil;S.Refresh()
E.Profile().utility=false;S.Refresh()
check(not S.nativeSlots[5] and not next(trigger(' | Primary | Native 5 | Entry').cdmSpells.multi),'With utility abilities off, the right wing stays empty')
E.Profile().utility=true;S.Refresh()
check(trigger(' | Native items | Entries').cdmSpells.multi[33],'Equipped cooldown items have a separate native row')
check(not trigger(' | Native cooldowns | Entries').cdmSpells.multi[31],'Hidden entries are never promoted into cooldown rows')
local fear=prefix..' | Utility | Fear'
check(not S.Allowed(fear,E.catalog[fear]) and not selected('Life Tap'),'Native mode unloads curated duplicates and unrelated filler')
check(trigger(' | Primary | Native 1 | Entry').cdmSpells.multi[13],'Native primary uses CDM identity selections rather than guessed spell IDs')
-- 0.8.1: the armor family is represented by its reminder, not an active icon.
local armor=prefix..' | Upkeep reminder | Demon armor missing'
D.eligible[armor]={id=687,name='Demon Skin'}
D.cdm[40]={cdmID=40,name='Demon Armor',category='TrackedBuff',identities={[706]=true}}
S.SyncCDM()
check(not trigger(' | Native player effects | Entries').cdmSpells.multi[40],'Maintenance families cannot reappear as duplicate native proc/buff icons')
-- The CDM's tracked list includes the player's DoTs; the HUD's own target row
-- shows them, so the native row above the HUD must not repeat them.
local immolate=prefix..' | Target effects | Immolate'
check(E.catalog[immolate] and E.catalog[immolate].module=='dots','Immolate is a catalogued HUD DoT')
D.eligible[immolate]={id=348,name='Immolate'}
D.cdm[41]={cdmID=41,name='Immolate',category='TrackedBuff',identities={[348]=true}}
S.SyncCDM()
check(not trigger(' | Native player effects | Entries').cdmSpells.multi[41],'A DoT shown in the HUD target row stays out of the native row above the HUD')
E.Profile().dots=false;S.SyncCDM()
check(trigger(' | Native player effects | Entries').cdmSpells.multi[41],'With the target row off, the native row keeps the DoT')
E.Profile().dots=true;D.eligible[immolate]=nil;D.cdm[41]=nil;S.SyncCDM()
-- 0.13.14: the right-hand row holds buffs on the player only. Target debuffs
-- in the tracked list (spell data: harmful) stay out, even with the DoT row off.
local harmfulAsked=0
C_Spell={IsSpellHarmful=function(id) harmfulAsked=harmfulAsked+1;return id==1293696 or id==1324451 end}
D.cdm[43]={cdmID=43,name='Demonic Brand',category='TrackedBuff',identities={[1293695]=true,[1293696]=true}}
D.cdm[44]={cdmID=44,name='Fear',category='TrackedBuff',identities={[1324448]=true,[1324451]=true}}
D.cdm[45]={cdmID=45,name='Demon Armor',category='TrackedBuff',identities={[1086]=true}}
E.Profile().dots=false;S.SyncCDM()
local rim=trigger(' | Native player effects | Entries').cdmSpells.multi
check(not rim[44],'Target debuffs from the tracked list stay off the player buff row')
check(rim[43],'Demonic Brand stays: it powers up the pet, so the Warlock watches it like a buff')
check(rim[45],'A buff on the player stays in the row')
local asked=harmfulAsked;S.SyncCDM();check(harmfulAsked==asked,'Spell harmfulness is cached')
C_Spell=nil;E.Profile().dots=true;D.cdm[43],D.cdm[44],D.cdm[45]=nil,nil,nil;S.SyncCDM()
-- 0.7.1: one buff row on the right rim. Forever mode shows the tracked buffs
-- (curated class buffs off, and not skipped from the native row).
local backlash=prefix..' | Player effects | Backlash'
check(E.catalog[backlash] and E.catalog[backlash].effect,'Curated class buffs are marked as rim effects')
D.eligible[backlash]={id=34936,name='Backlash'}
D.cdm[42]={cdmID=42,name='Backlash',category='TrackedBuff',identities={[34936]=true}}
S.SyncCDM()
check(S.nativeMode and not S.Allowed(backlash,E.catalog[backlash]),'Forever mode unloads the curated buff icons')
check(trigger(' | Native player effects | Entries').cdmSpells.multi[42],'Forever mode shows the tracked buff natively on the rim')
D.eligible[backlash]=nil;D.cdm[42]=nil;S.SyncCDM()
template(prefix..' | Primary | Native left').regionType='dynamicgroup'
S.Refresh()
check(S.nativeWings and S.positions[prefix..' | Primary | Native left'] and not S.positions[prefix..' | Primary | Native 1'],'New native cooldown wings compact shown clones while legacy slot roots remain compatible')
check(S.positions[prefix..' | Primary | Native left'].x<0 and S.positions[prefix..' | Primary | Native right'].x>0,'Essential wing left over Health, Utility wing right')
D.eligible.nativeProc={name='Native 13'}
check(S.Allowed('nativeProc',{proc=true}),'Native cooldown-only mode retains usable-proc cues while ready ability icons are hidden')
local before=nativeWrites;S.Refresh()
check(nativeWrites==before,'Unchanged native layout does not rewrite aura data')
D.cdmOrder.Essential={};S.Refresh()
check(not S.positions[prefix..' | Primary | Native left'] and S.positions[prefix..' | Primary | Native right'] and S.nativeMode,'A known empty Essential list does not invent left-wing icons')
D.cdmOrder.Utility={};S.Refresh()
check(not next(S.positions) and S.nativeMode,'Empty native lists invent no fallback icons')
E.Profile().cooldownLayout='Class plan';S.Refresh()
check(selected('Shadow Bolt') and not next(trigger(' | Primary | Native 1 | Entry').cdmSpells.multi),'Class plans are explicit and clear old native selections')
check(S.Allowed(prefix..' | Player effects | Backlash',E.catalog[prefix..' | Player effects | Backlash'])
    and not next(trigger(' | Native player effects | Entries').cdmSpells.multi),'Class plan mode uses the curated buffs and leaves the native rim row empty')
D.cdm[50]={cdmID=50,name='Corruption',category='TrackedBar',identities={[172]=true}}
-- Tracked bars and the native buff row are Cooldown Manager (Forever) mode.
E.Profile().cooldownLayout='Forever';D.cdmOrder.Essential={13,11}
E.Profile().trackedBars=true;S.Refresh()
check(trigger(' | Native tracked bars | Entries').cdmSpells.multi[50],'Tracked-bar identities have a separate native duration-bar renderer')
check(not trigger(' | Native player effects | Entries').cdmSpells.multi[50],'Enabled tracked bars do not duplicate the same native entry as an overflow icon')
E.Profile().trackedBars=false;S.Refresh()
check(trigger(' | Native player effects | Entries').cdmSpells.multi[50],'Disabling optional bars preserves legacy icon coverage')
D.cdmReady=false;E.Profile().cooldownLayout='Forever';S.Refresh()
check(not S.nativeMode and selected('Shadow Bolt'),'Unavailable CDM retains learned class-plan fallback')
print('Ability selection checks passed: '..checks)
