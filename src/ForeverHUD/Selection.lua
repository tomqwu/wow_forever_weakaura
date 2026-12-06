local _, E = ...
local S={primary={},used={},positions={}}
E.selection=S
-- 0.12: every row grows outward from the seal (one spine). Rank 1 sits
-- nearest the seal, its inner edge at x=±52; ability icons are 40 px with
-- 7 px gaps. Matches SEAL_EDGE in scripts/build.py.
S.SEAL_EDGE,S.ICON,S.STEP=52,40,47
S.WING_X=S.SEAL_EDGE+S.ICON/2
-- 0.9.7: spell suggestions always sit right above the DoT row (fixed in the
-- import). The left (attack) cooldown wing, whose native icons may appear
-- only while on cooldown, rises above them instead: 40 px icons centred
-- 42 px higher clear the 32 px suggestion row (0.14.9: 8 px row gaps).
-- Matches WING_LIFT in scripts/build.py.
S.WING_LIFT=42
function S.FromSeal(sign,rank)
    return sign*(S.WING_X+(rank-1)*S.STEP)
end
-- 0.10: suggestions follow the spec. The current school (detected from
-- talents or chosen in /fhud) picks its own list; without one, 'Leveling'.
function S.SuggestSpec(mode)
    local fallback
    for _,entry in pairs(E.catalog or {}) do
        if entry.cls==E.class and entry.module=='suggest' then
            if entry.spec==mode then return mode end
            if entry.spec=='Leveling' then fallback='Leveling' end
        end
    end
    return fallback
end
-- The lift applies only while the current list exists and suggestions are on.
function S.LeftLift()
    local p=E.Profile()
    if not p or p.suggest==false or not S.suggestSpec then return 0 end
    return S.WING_LIFT
end
-- Only purchased, readable ranks contribute. Unavailable data leaves Leveling.
function S.TalentSchool()
    local config=E.Call(C_ClassTalents and C_ClassTalents.GetActiveConfigID)
    local info=E.Number(config) and E.Call(C_Traits and C_Traits.GetConfigInfo,config)
    if type(info)~="table" or not E.Readable(info.treeIDs) or type(info.treeIDs)~="table" then return end
    local nodes=E.Number(info.treeIDs[1]) and E.Call(C_Traits.GetTreeNodes,info.treeIDs[1])
    if type(nodes)~="table" then return end
    local columns,xs={},{}
    for _,id in ipairs(nodes) do
        local node=E.Number(id) and E.Call(C_Traits.GetNodeInfo,config,id)
        if type(node)=="table" and E.Readable(node.posX) and type(node.posX)=="number" then
            local x=node.posX
            if not columns[x] then xs[#xs+1]=x; columns[x]=0 end
            if E.Readable(node.ranksPurchased) and type(node.ranksPurchased)=="number" and node.ranksPurchased>0 then
                columns[x]=columns[x]+node.ranksPurchased
            end
        end
    end
    table.sort(xs)
    local step
    for i=2,#xs do
        local gap=xs[i]-xs[i-1]
        if gap>0 and (not step or gap<step) then step=gap end
    end
    if not step then return end
    local totals={columns[xs[1]]}
    for i=2,#xs do
        if xs[i]-xs[i-1]>2*step then totals[#totals+1]=0 end
        totals[#totals]=totals[#totals]+columns[xs[i]]
    end
    if #totals~=3 then return end
    local best
    for i,points in ipairs(totals) do if points>0 and (not best or points>totals[best]) then best=i end end
    return best and E.schools[E.class][best]
end
local function copy(value)
    if type(value)~="table" then return value end
    local result={}; for k,v in pairs(value) do result[k]=copy(v) end; return result
end
local function preparation(entry)
    return entry.identities[5697] or entry.identities[698] or entry.identities[20608]
end
-- 0.13.17 (user: "yes hide it, it's very dumb"): Shadow Ward is a situational
-- ward (it only absorbs shadow damage), cast when a shadow caster shows up,
-- not a cooldown to watch. The game's Cooldown Manager files it under
-- Utility; ForeverHUD leaves it out of the Utility wing and its overflow row.
-- All four ranks (SpellNameData.lua: 6229, 11739, 11740, 28610).
S.SKIP_UTILITY={[6229]=true,[11739]=true,[11740]=true,[28610]=true,
    -- 0.14.12 (user, after asking twice: "why howl of horror still there!!!!"):
    -- Howl of Terror, both ranks (SpellNameData.lua: 5484, 17928). The game
    -- files it under Utility; the player does not want it on the HUD.
    [5484]=true,[17928]=true}
local function skipped(entry)
    for spell in pairs(entry.identities or {}) do if S.SKIP_UTILITY[spell] then return true end end
    return false
end
function E.SortCDM(a,b)
    -- cloneId is FA's public identity key, never a duration, stack or alpha.
    local function key(row)
        local value=row and row.cloneId
        local id=E.Readable(value) and tonumber(value)
        return id and E.discovery.cdmRank and E.discovery.cdmRank[id] or math.huge,id or 0
    end
    local ar,ai=key(a);local br,bi=key(b)
    return ar~=br and ar<br or ar==br and ai<bi
end
-- 0.13.14 (user: "Only my buffs"): the right-hand row holds buffs on the
-- player. The Cooldown Manager's tracked list also carries what the player
-- puts on the target (Demonic Brand, curses, Fear, Banish, DoTs); the game's
-- spell data decides, as ForeverAuras decides a CDM aura's unit
-- (CooldownViewerCatalog.lua CDMSpellTargetsEnemy): an entry with any harmful
-- spell among its IDs (spell, override, linked) is a target aura. Spell data
-- is never secret; cached per spell.
local harmful={}
-- 0.13.15 (user: "why you taking off the brand buff from CDM?"): target
-- debuffs that set up the player's own damage stay in the row. Demonic Brand
-- (talent 1293695, debuff 1293696) is a Magic debuff on the target that makes
-- the caster's pet hit harder; the Warlock watches it like a buff.
S.KEEP_TARGET={[1293695]=true,[1293696]=true}
function S.TargetAura(entry)
    for spell in pairs(entry and entry.identities or {}) do
        if S.KEEP_TARGET[spell] then return false end
    end
    for spell in pairs(entry and entry.identities or {}) do
        local known=harmful[spell]
        if known==nil then
            local value=E.Call(C_Spell and C_Spell.IsSpellHarmful,spell)
            known=E.Readable(value) and value==true or false
            harmful[spell]=known
        end
        if known then return true end
    end
    return false
end
local function cdmTrigger(data)
    -- The user may have edited or replaced this entry's trigger in /fa.
    local first=type(data)=='table' and type(data.triggers)=='table' and data.triggers[1]
    local trigger=type(first)=='table' and first.trigger
    if type(trigger)=='table' and type(trigger.cdmSpells)=='table' and type(trigger.cdmSpells.multi)=='table' then return trigger end
end
local function syncEntries(api,id,selected,show)
    local data=api.GetData(id)
    if not cdmTrigger(data) then return end
    local old=data.triggers[1].trigger.cdmSpells.multi
    for key in pairs(old) do if not selected[tonumber(key)] then old=nil; break end end
    if old then for key in pairs(selected) do if not old[key] and not old[tostring(key)] then old=nil; break end end end
    if old and (not show or (data.triggers[1].trigger.cdmShow==show and data.triggers[1].trigger.use_cdmShowGCD==false)) then return end
    data=copy(data); data.triggers[1].trigger.cdmSpells.multi=selected
    if show then data.triggers[1].trigger.cdmShow=show;data.triggers[1].trigger.use_cdmShowGCD=false end
    api.Add(data)
end
function S.SyncCDM()
    local api=E.API()
    if E.InCombat() or not api or not api.GetData or not api.Add then return end
    -- api.Add during an import would replace displays mid-update (the Druid
    -- form handler reaches here without the discovery import guard).
    if E.Importing() then E.Bind(); return end
    local represented={}
    for id,entry in pairs(E.catalog) do
        if entry.cls==E.class and entry.key and E.discovery.eligible[id] and not entry.prep
            and (entry.module=='primary' or entry.module=='utility') then
            represented[E.discovery.eligible[id].name]=true
        end
    end
    local selected,utility,items={},{},{}
    -- FA owns cooldown state, charges, overrides and clone rendering.
    for id,entry in pairs(E.discovery.cdm) do
        if S.nativeMode then
            if not preparation(entry) then
                if entry.category=='Essential' and not S.nativeUsed[id] then selected[id]=true
                elseif entry.category=='Utility' and not S.nativeUsed[id] and not skipped(entry) then utility[id]=true
                elseif entry.category=='EquipSlotEssential' then items[id]=true end
            end
        elseif (entry.category=="Essential" or entry.category=="Utility" or entry.category=="SpecAgnosticEssential")
            and not represented[entry.name] then
            if not preparation(entry) then selected[id]=true end
        end
    end
    local ID=E.DisplayID
    -- 0.13.16 (user: "Shooting a wand should never spin up a buff icon";
    -- "Always show the wing"): a wand Shoot puts spells on a shared lockout
    -- that ForeverAuras reports as "on cooldown" (it keeps only the ready
    -- look, WandCooldown.lua), so a cooldown-only Utility icon appeared on
    -- every shot. Utility (the right wing over the resource bar and its
    -- overflow row) is always shown instead: nothing appears or disappears,
    -- a real cooldown still shows its countdown. Damage (left) and items
    -- stay cooldown-only. 0.14.4 (user: "Wing combat-only"): those Utility
    -- displays carry a native In Combat load in the import, so out of combat
    -- the wing and its row are empty.
    S.UTILITY_SHOW='always'
    syncEntries(api,ID('Native cooldowns | Entries'),selected,'cooldown')
    syncEntries(api,ID('Native utility | Entries'),utility,S.UTILITY_SHOW)
    syncEntries(api,ID('Native items | Entries'),items,'cooldown')
    for index=1,8 do
        local cdmID=S.nativeSlots and S.nativeSlots[index]
        syncEntries(api,ID('Primary | Native '..index..' | Entry'),cdmID and {[cdmID]=true} or {},index>4 and S.UTILITY_SHOW or 'cooldown')
    end
    local buffs,bars,representedBuffs,representedBuffIDs={},{},{},{}
    local p=E.Profile()
    for id,entry in pairs(E.catalog) do
        -- The CDM's tracked list also holds the player's DoTs on the target.
        -- A DoT the HUD's own target-effects row shows stays out of the
        -- native row above the HUD (unless that row is switched off).
        -- Curated class buffs are off in Forever mode, so the native row
        -- carries them instead of skipping them.
        local shown=(entry.module=='buffs' and not (entry.effect and S.nativeMode)) or entry.module=='maintenance' or (entry.module=='dots' and p.dots~=false)
        if entry.cls==E.class and shown and entry.kind=='aura' and E.discovery.eligible[id] then
            local record=E.discovery.eligible[id]
            representedBuffs[record.name]=true;representedBuffIDs[record.id]=true
            for _,seed in ipairs(entry.seeds)do
                representedBuffIDs[seed]=true
                local info=E.Call(C_Spell and C_Spell.GetSpellInfo,seed)
                if type(info)=='table' and E.Readable(info.name) and type(info.name)=='string' then representedBuffs[info.name]=true end
            end
        end
    end
    for id,entry in pairs(E.discovery.cdm) do
        local duplicate=representedBuffs[entry.name]
        for spell in pairs(entry.identities)do if representedBuffIDs[spell] then duplicate=true;break end end
        if entry.category=='TrackedBar' and not preparation(entry) then bars[id]=true end
        if (entry.category=='TrackedBuff' or (entry.category=='TrackedBar' and not p.trackedBars) or entry.category=='SpecAgnosticTracked')
            and not duplicate and not preparation(entry) and not S.TargetAura(entry) then buffs[id]=true end
    end
    -- Class plan mode uses the curated class buffs on the right rim, so the
    -- native buff row at the same spot stays empty.
    syncEntries(api,ID('Native player effects | Entries'),S.nativeMode and buffs or {})
    syncEntries(api,ID('Native tracked bars | Entries'),bars)
    -- Native multi-entry pickers sort IDs internally. Re-sort ordinary clone
    -- containers by the public manager order, only outside combat. FA's
    -- SortUpdatedChildren only moves children flagged as updated, so a pure
    -- manager reorder needs a full reload; do that only when the order changed.
    local ranks={}
    for id,rank in pairs(E.discovery.cdmRank or {})do ranks[#ranks+1]=id..'='..rank end
    table.sort(ranks)
    local key=table.concat(ranks,',')
    if key==S.rankKey then return end
    S.rankKey=key
    for _,name in ipairs({'Native cooldowns','Native utility','Native items','Native tracked bars','Primary | Native left','Primary | Native right'})do
        local region=api.GetRegion and api.GetRegion(ID(name))
        if region and region.ReloadControlledChildren then region:ReloadControlledChildren()
        elseif region and region.SortUpdatedChildren then region:SortUpdatedChildren() end
    end
end
-- 0.14.10 (user: "just make it like latest diablo"): in the Globes style both
-- cooldown wings come down from PRIMARY_Y onto the rail at GLOBE_Y, one skill
-- bar between the globes; the Soul Shards text moves under the resource globe.
-- Matches GLOBE_X, GLOBE_Y, PRIMARY_Y and GLOBE_SHARDS in scripts/build.py.
S.PRIMARY_Y,S.GLOBE_X,S.GLOBE_Y=80,240,0
S.SHARDS_BARS,S.SHARDS_GLOBES={138,-13},{240,-93}
-- 0.14.17 (user: "Seal above the rail"): in the Globes style the seal rises
-- off the rail and both wings close in on the centre, so the globes sit 20%
-- closer. Matches GLOBE_WING_SHIFT and GLOBE_SEAL_Y in scripts/build.py.
S.GLOBE_WING_SHIFT=48
S.SEAL_BARS,S.SEAL_GLOBES=13,76
-- 0.14.11 (user: "it's too long"): the upkeep row goes above the resource
-- globe in the Globes style. It holds native aura buttons, so its group is
-- moved only out of combat (E.ApplyLayout runs then; a call during combat
-- leaves it where it is until the next one).
-- 0.14.14: both sit just outside the 180 px class ornament.
S.MAINT_BARS,S.MAINT_GLOBES={286,13},{240,99}
function S.Globes()
    local p=E.Profile()
    return p and p.frameStyle=='Globes' or false
end
-- 0.14.19 (user: "when foldable combat, make mini CDM and recommendation
-- engine minimize around it"): with Stay folded, while the HUD is folded the
-- cooldown wings are laid out at 60% beside the folded seal (inner edges
-- +-59, 6 px outside its 106 px art, centred at y=13) and the suggestion row
-- above it (0.14.19 at 70%; 0.14.22 full size, below).
-- Scale and the suggestion row change only out of combat; in combat the
-- last layout stays (S.mini), so a fold or click in combat moves nothing.
-- Matches SUGGEST_ROW_X, SUGGEST_Y and RETRACTED_SEAL in scripts/build.py.
S.MINI_SCALE,S.MINI_EDGE,S.MINI_Y=0.6,59,13
-- 0.14.22 (user: "recommendation is too small"): the suggestion row keeps its
-- full 32 px size above the folded seal; its lead edge at x=16 centres the
-- first suggestion over the seal, 4 px above the seal's art (top y=66).
S.MINI_SUGGEST_SCALE,S.MINI_SUGGEST_LEAD,S.MINI_SUGGEST_Y=1,16,86
S.SUGGEST_ROW_X,S.SUGGEST_Y,S.SUGGEST_HALF=-68,78,16
-- 0.14.22 (user: "Death Coil why it's there?", chose "Hide right wing when
-- folded"): the folded combat view keeps only the damage wing on the left.
-- The right wing (Cooldown Manager Utility, or the class plan's support
-- side) shows only in the expanded HUD.
function S.RightWing(id)
    local position=S.positions[id]
    return position~=nil and position.x>0
end
function S.WantMini()
    local p=E.Profile()
    return p~=nil and p.stayFolded==true and not (E.state and E.state.open)
end
local function scale(region,value)
    if region.SetScale then region:SetScale(value) end
end
function S.ApplyLayout()
    local api=E.API(); if not api or not api.GetRegion then return end
    local globes=S.Globes()
    local lift=S.LeftLift()
    local combat=E.InCombat()
    local was=S.mini
    if not combat then S.mini=S.WantMini() end
    local mini=S.mini==true
    -- 0.14.30 Minimal style: half-size seals, a 70% tray row right under the
    -- folded seal and 80% wings; the mini wings and the suggestion row close
    -- in on the smaller seal (6 px beside it, 4 px above it).
    local minimal=E.Minimal and E.Minimal() or false
    local sealScale=minimal and E.MINIMAL.seal or 1
    local edge=minimal and E.FOLDED_SEAL*sealScale/2+6 or S.MINI_EDGE
    -- 0.14.31: with the seal in the tray row (one line of small icons), the
    -- mini wing sits 4 px above that row and the suggestions 4 px above it.
    local rowSeal=E.HasRowSeal and E.HasRowSeal() or false
    local miniY=S.MINI_Y
    -- 0.14.40: one text line higher when the target distance shows there.
    if rowSeal then edge=2;miniY=S.SEAL_BARS+E.ROW_SEAL*E.TrayScale()/2+4+(E.RangeLine and E.RangeLine() or 0)+S.ICON*S.MINI_SCALE/2 end
    for id,position in pairs(S.positions) do
        local region=api.GetRegion(id)
        -- Ordinary spell displays only, never root ancestry or native aura
        -- buttons. Cached form selection can reposition these ordinary icons.
        local y=globes and S.GLOBE_Y-S.PRIMARY_Y or (position.x<0 and lift or 0)
        local x=position.x
        if globes then x=x<0 and x+S.GLOBE_WING_SHIFT or x-S.GLOBE_WING_SHIFT end
        -- A scaled frame's offsets are in its own (scaled) units.
        local size=minimal and E.MINIMAL.icon or 1
        if mini then
            size=S.MINI_SCALE
            local sign=position.x<0 and -1 or 1
            x=sign*(edge+S.ICON*size/2+(math.abs(position.x)-S.WING_X)*size)/size
            y=(miniY-S.PRIMARY_Y)/size
        else x,y=x/size,y/size end
        if region and region.SetOffset then
            if not combat then scale(region,size) end
            region:SetOffset(x,y)
        end
    end
    -- The in-combat seal (an ordinary texture); the folded seal stays put.
    local seal=E.DisplayID and E.DisplayID('Seal')
    local sealRegion=seal and api.GetRegion(seal)
    S.sealY=globes and not mini and S.SEAL_GLOBES or S.SEAL_BARS
    if sealRegion and sealRegion.SetOffset then scale(sealRegion,sealScale);sealRegion:SetOffset(0,S.sealY/sealScale) end
    -- The folded seal is an ordinary texture too; only its size changes.
    local folded=E.DisplayID and E.DisplayID('Seal | Retracted')
    local foldedRegion=folded and (minimal or S.sealShrunk) and api.GetRegion(folded)
    if foldedRegion and foldedRegion.SetOffset then
        scale(foldedRegion,sealScale);foldedRegion:SetOffset(0,S.SEAL_BARS/sealScale);S.sealShrunk=minimal
    end
    -- The tray row holds native aura buttons: out of combat only.
    if not combat and (minimal or S.trayMoved) then
        local id=E.DisplayID and E.DisplayID('Tray | Row')
        local row=id and api.GetRegion(id)
        if row and row.SetOffset then
            local size=E.TrayScale()
            scale(row,size);row:SetOffset(0,E.TrayY()/size);S.trayMoved=minimal
        end
    end
    -- The suggestion row is touched only to enter or leave the mini layout,
    -- and only out of combat (its children may be native aura buttons).
    if not combat and (mini or S.suggestMoved) then
        local id=E.DisplayID and E.DisplayID('Suggest')
        local row=id and api.GetRegion(id)
        if row and row.SetOffset then
            if mini then
                local size=S.MINI_SUGGEST_SCALE
                scale(row,size)
                local y=minimal and S.SEAL_BARS+E.FOLDED_SEAL*sealScale/2+4+S.SUGGEST_HALF or S.MINI_SUGGEST_Y
                if rowSeal then y=miniY+S.ICON*S.MINI_SCALE/2+4+S.SUGGEST_HALF end
                row:SetOffset(S.MINI_SUGGEST_LEAD/size-S.SUGGEST_HALF,y/size)
                S.suggestMoved=true
            else
                scale(row,1);row:SetOffset(S.SUGGEST_ROW_X,S.SUGGEST_Y);S.suggestMoved=false
            end
        end
    end
    if was~=S.mini and E.motion and E.state and E.state.world then E.motion.Reconcile() end
    -- An ordinary text display (no aura buttons).
    local shards=E.DisplayID and E.DisplayID('Soul Shards')
    local region=shards and api.GetRegion(shards)
    local at=globes and S.SHARDS_GLOBES or S.SHARDS_BARS
    if region and region.SetOffset then region:SetOffset(at[1],at[2]) end
    if not E.InCombat() then
        local maint=E.DisplayID and E.DisplayID('Maintenance')
        local group=maint and api.GetRegion(maint)
        local spot=globes and S.MAINT_GLOBES or S.MAINT_BARS
        if group and group.SetOffset then group:SetOffset(spot[1],spot[2]) end
    end
end
function S.Refresh()
    local available={}
    for id,entry in pairs(E.catalog or {}) do
        if entry.cls==E.class and entry.module=="primary" and entry.key and E.discovery.eligible[id] then
            available[entry.key]={id=id,record=E.discovery.eligible[id]}
        end
    end
    local p=E.Profile()
    if not E.InCombat() then S.talentMode=S.TalentSchool() end
    local mode=p.school~="Auto" and p.school or S.talentMode
    if not mode and E.class=="WARRIOR" then
        mode=available['Mortal Strike'] and 'Arms' or available.Bloodthirst and 'Fury'
            or available['Shield Slam'] and 'Protection'
    end
    mode=mode or 'Leveling'
    S.suggestSpec=S.SuggestSpec(mode)
    local stage=mode
    if E.class=="WARRIOR" then
        if mode=="Arms" and not available['Mortal Strike'] then stage="ArmsEarly" end
        if mode=="Fury" and not available.Bloodthirst then stage="FuryEarly" end
    end
    if E.class=='DRUID' then
        local power=E.Call(UnitPowerType,'player')
        if power==1 then stage='Bear'
        elseif power==3 then stage='Cat'
        elseif mode=='Feral' then stage='Caster' end
    end
    local plans=E.plans[E.class]
    local scheme=plans[stage] or plans.Leveling or plans[E.schools[E.class][1]]
    S.primary,S.used,S.positions={},{},{}
    S.mode,S.stage=mode,stage
    S.nativeMode=p.cooldownLayout~='Class plan' and E.discovery.cdmReady==true
    S.nativeSlots,S.nativeUsed={},{}
    if S.nativeMode then
        -- The player's own Cooldown Manager split decides the side: Essential
        -- (damage rotation) fills the left wing over Health, Utility
        -- (defensive, control, support) the right wing over the resource bar.
        -- Entries beyond four per side stay in the native rows below.
        local function ordered(category)
            local records={}
            for _,id in ipairs(E.discovery.cdmOrder[category] or {})do
                local record=E.discovery.cdm[id]
                if record and not preparation(record) and not (category=='Utility' and skipped(record)) and not S.used[record.name] and #records<4 then
                    S.used[record.name]=true;records[#records+1]=record
                end
            end
            return records
        end
        local sides={ordered('Essential'),p.utility~=false and ordered('Utility') or {}}
        local prefix='ForeverHUD | '..E.classNames[E.class]
        local api=E.API()
        local wing=api and api.GetData and api.GetData(prefix..' | Primary | Native left')
        S.nativeWings=wing and wing.regionType=='dynamicgroup'
        -- Each wing is a centred dynamic group placed at its bar's centre.
        -- Each wing grows away from the seal; its first icon's centre is the group origin.
        if S.nativeWings and #sides[1]>0 then S.positions[prefix..' | Primary | Native left']={x=-S.WING_X,side=1,slot=1}end
        if S.nativeWings and #sides[2]>0 then S.positions[prefix..' | Primary | Native right']={x=S.WING_X,side=2,slot=1}end
        -- Every selected entry is rendered by an unchanged native FA CDM
        -- trigger inside an ordinary slot group. Never move its private widget.
        -- Entries 1-4 sit in the left wing, 5-8 in the right wing.
        for side,records in ipairs(sides) do
            for slot,record in ipairs(records) do
                local index=(side-1)*4+slot
                local id=prefix..' | Primary | Native '..index
                S.nativeSlots[index]=record.cdmID;S.nativeUsed[record.cdmID]=true
                S.primary[id]=true
                if not S.nativeWings then S.positions[id]={x=S.FromSeal(side==1 and -1 or 1,slot),side=side,slot=slot}end
            end
        end
    else for side,slots in ipairs(scheme) do
        local shown={}
        for index,choices in ipairs(slots) do
            if E.class=="WARRIOR" and stage=="Fury" and side==2 and index==4 and p.cleave and available.Cleave then choices={"Cleave"} end
            for _,key in ipairs(choices) do
                local entry=available[key]
                if entry and not S.used[entry.record.name] then
                    S.primary[entry.id]=true; S.used[entry.record.name]=true
                    shown[#shown+1]={id=entry.id,slot=index}
                    break
                end
            end
        end
        -- Plan side 1 is cooldown/support, side 2 attack/heal. Damage sits
        -- left over Health and support right, growing out from the seal.
        for rank,item in ipairs(shown) do
            S.positions[item.id]={x=S.FromSeal(side==1 and 1 or -1,rank),side=side,slot=item.slot}
        end
    end end
    S.ApplyLayout(); S.SyncCDM()
    if E.motion and E.state then E.motion.Reconcile() end
end
function S.Allowed(id,entry)
    if entry.prep then return false end
    if entry.module=='suggest' then return entry.spec==S.suggestSpec end
    -- The right rim shows one buff row: the Cooldown Manager's tracked buffs
    -- in Forever mode, the curated class buffs in Class plan mode.
    if entry.effect then return not S.nativeMode end
    if entry.proc then
        local record=E.discovery.eligible[id]
        return record~=nil and (S.nativeMode or not S.used[record.name])
    end
    if entry.module=="primary" and entry.key then return S.primary[id]==true end
    if entry.module=="utility" and entry.key then
        if S.nativeMode then return false end
        local record=E.discovery.eligible[id]
        return record~=nil and not S.used[record.name]
    end
    return true
end
function E.BindAbility(id)
    if not S.positions[id] or S.layoutTimer then return end
    -- Newly eligible regions can be created only after the load-flag scan.
    -- Coalesce their init callbacks after registration rather than leaving
    -- fresh slots stacked at the generator's temporary center coordinate.
    S.layoutTimer=C_Timer.NewTimer(0,function()
        S.layoutTimer=nil
        -- Init actions also run while an import rebuilds the groups. Hand off
        -- to the bind retry, which refreshes selection and layout afterwards.
        -- (Ordinary icon offsets stay allowed in combat for form switches.)
        if E.Importing() then E.Bind();return end
        S.ApplyLayout()
        if E.motion and E.state then E.motion.Reconcile() end
    end)
end
function S.Stop()
    if S.layoutTimer then S.layoutTimer:Cancel();S.layoutTimer=nil end
    S.rankKey=nil
    S.primary,S.used,S.positions={},{},{}
    S.nativeMode=false;S.nativeSlots,S.nativeUsed={},{}
end
function E.ReminderContext()
    return E.class=='WARRIOR' and S.mode=='Arms' and E.state and E.state.HostileTarget()
end
