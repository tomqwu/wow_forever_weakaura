local _, E = ...
-- Public, out-of-combat identity discovery only. No cooldown/aura observations.
local D = {spells={}, byID={}, cdm={}, eligible={}, requested={}}
E.discovery = D
function E.Readable(v) return not issecretvalue or not issecretvalue(v) end
function E.Number(v) return E.Readable(v) and type(v)=="number" and v==v and v>0 and v<2^31 end
function E.Call(fn, ...)
    if type(fn) ~= "function" then return end
    local ok, result = pcall(fn, ...)
    if ok and E.Readable(result) then return result end
end
local function text(v) return E.Readable(v) and type(v)=="string" and v~="" and v~="?" end
local function metadata(id)
    if not E.Number(id) then return end
    local info=E.Call(C_Spell and C_Spell.GetSpellInfo,id)
    if type(info)~="table" or not text(info.name) or not E.Number(info.iconID) or info.iconID==134400 then return end
    return {id=id,name=info.name,icon=info.iconID}
end
local function known(id)
    return E.Number(id) and E.Call(C_SpellBook and C_SpellBook.IsSpellKnown,id)==true
end
local function index(id, record)
    if E.Number(id) then D.byID[id]=record end
end
local function remember(id, base, passive, level)
    if not (known(id) or known(base)) then return end
    local record=metadata(id)
    if not record then return end
    record.passive,record.level=passive,level or 0
    index(id,record); index(base,record)
    local previous=D.spells[record.name]
    if not previous or record.level>=previous.level then D.spells[record.name]=record end
    local baseInfo=metadata(base)
    if baseInfo then
        local previousBase=D.spells[baseInfo.name]
        if not previousBase or record.level>=previousBase.level then D.spells[baseInfo.name]=record end
    end
end
function D.ScanBook()
    D.spells,D.byID={},{}
    local book=C_SpellBook
    local bank=Enum and Enum.SpellBookSpellBank and Enum.SpellBookSpellBank.Player
    if not book or not bank then return end
    local count=E.Call(book.GetNumSpellBookSkillLines)
    if not E.Number(count) or count>100 then return end
    for line=1,count do
        local info=E.Call(book.GetSpellBookSkillLineInfo,line)
        if type(info)=="table" and E.Readable(info.itemIndexOffset) and type(info.itemIndexOffset)=="number"
            and E.Readable(info.numSpellBookItems) and type(info.numSpellBookItems)=="number"
            and info.itemIndexOffset>=0 and info.numSpellBookItems>=0 and info.numSpellBookItems<=1000 then
            for slot=info.itemIndexOffset+1,info.itemIndexOffset+info.numSpellBookItems do
                local item=E.Call(book.GetSpellBookItemInfo,slot,bank)
                if type(item)=="table" and E.Readable(item.isOffSpec) and item.isOffSpec==false
                    and E.Readable(item.isPassive) and type(item.isPassive)=="boolean" then
                    local level=E.Call(book.GetSpellBookItemLevelLearned,slot,bank)
                    local base=E.Number(item.baseSpellID) and item.baseSpellID or item.actionID
                    remember(item.spellID,base,item.isPassive,E.Number(level) and level or 0)
                end
            end
        end
    end
end
-- 0.14.41 (user BugSack capture: Blizzard_CooldownViewer errors "while
-- execution tainted by 'ForeverHUD'" and a blocked
-- RightManagedFrameContainer:ClearAllPoints()): the data provider's methods
-- rebuild its cache when it is stale (CheckBuildDisplayData), and a cache
-- built from addon code taints every native viewer that reads it. So the
-- cache is only read, field by field, and never through a provider method.
-- While it is stale the scan uses the client API's default order and looks
-- again a few times; Blizzard's own viewers rebuild the cache.
D.STALE_DELAY,D.STALE_TRIES=3,5
local function cdmCache()
    local settings=CooldownViewerSettings
    local provider=type(settings)=='table' and settings.dataProvider or CooldownViewerDataProvider
    if type(provider)~='table' then return nil,false end
    local data=provider.displayData
    if provider.displayDataDirty~=false or type(data)~='table' or type(data.orderedCooldownIDs)~='table'
        or type(data.cooldownInfoByID)~='table' then return nil,true end
    return data,false
end
function D.ScanCDM()
    D.cdm,D.cdmOrder,D.cdmRank,D.cdmReady={},{},{},false
    local api=C_CooldownViewer
    if not api or not Enum or not Enum.CooldownViewerCategory then return end
    -- The cache the native viewers use includes saved ordering and Hidden
    -- placement. Never inspect viewer frames or cooldowns.
    local data,stale=cdmCache()
    if D.staleTimer then D.staleTimer:Cancel();D.staleTimer=nil end
    if not stale then D.staleTries=0
    elseif (D.staleTries or 0)<D.STALE_TRIES and C_Timer and C_Timer.NewTimer then
        D.staleTries=(D.staleTries or 0)+1
        D.staleTimer=C_Timer.NewTimer(D.STALE_DELAY,function() D.staleTimer=nil;D.Schedule() end)
    end
    for name,category in pairs(Enum.CooldownViewerCategory) do
        local ids
        local arranged=data~=nil
        if arranged then
            ids={}
            for _,id in ipairs(data.orderedCooldownIDs) do
                local info=data.cooldownInfoByID[id]
                if type(info)=='table' and E.Readable(info.category) and info.category==category then ids[#ids+1]=id end
            end
        else ids=E.Call(api.GetCooldownViewerCategorySet,category,false) end
        if type(ids)=="table" then
            if name=='Essential' then D.cdmReady=true end
            D.cdmOrder[name]={}
            for _,id in ipairs(ids) do
                local info=E.Number(id) and (arranged and data.cooldownInfoByID[id]
                    or E.Call(api.GetCooldownViewerCooldownInfo,id))
                if type(info)=="table" and E.Readable(info.isKnown) and info.isKnown==true
                    and E.Readable(info.isInvisible) and info.isInvisible~=true then
                    local override=E.Number(info.overrideSpellID) and info.overrideSpellID
                    local record=metadata(override or info.spellID)
                    -- Equipped item entries can have no spell metadata.
                    if not record and name=='EquipSlotEssential' and E.Number(info.equipSlot) then
                        record={id=id,name='item:'..id,item=true}
                    end
                    if record then
                        record.cdmID,record.category=id,name
                        record.identities={}
                        for _,seed in pairs({info.spellID,override}) do
                            if E.Number(seed) then record.identities[seed]=true end
                        end
                        if E.Readable(info.linkedSpellIDs) and type(info.linkedSpellIDs)=="table" then
                            for _,seed in ipairs(info.linkedSpellIDs) do
                                if E.Number(seed) then record.identities[seed]=true end
                            end
                        end
                        D.cdm[id]=record
                        D.cdmOrder[name][#D.cdmOrder[name]+1]=id
                        D.cdmRank[id]=#D.cdmOrder[name]
                    end
                end
            end
        end
    end
end
function D.Resolve(seed, kind)
    if not E.Number(seed) then return end
    local direct=D.byID[seed]
    if direct then direct=D.spells[direct.name] or direct end
    if direct and direct.passive and kind~='aura' then return end
    if direct and (kind=="aura" or not direct.passive) then return direct end
    local info=metadata(seed)
    if info then
        local rank=D.spells[info.name]
        if rank and (kind=="aura" or not rank.passive) then return rank end
    elseif C_Spell and C_Spell.RequestLoadSpellData and not D.requested[seed] then
        D.requested[seed]=true; D.awaiting=D.awaiting or {}; D.awaiting[seed]=true
        E.Call(C_Spell.RequestLoadSpellData,seed)
    end
    -- Proc IDs are not necessarily spellbook abilities. A learned native CDM
    -- identity may qualify them; mere existence of their metadata never does.
    for _,entry in pairs(D.cdm) do
        if entry.identities[seed] and (kind=='aura' or entry.category=='Essential' or entry.category=='Utility'
            or entry.category=='SpecAgnosticEssential') then return entry end
    end
    if kind=="aura" and known(seed) then return info end -- genuine learned passive talents
end
function D.ApplyFlags()
    local api,p=E.API(),E.Profile()
    if not api or not api.SetLoadFlag then return end
    for id,entry in pairs(E.catalog or {}) do
        local on=p and p.enabled and E.LiveWorld() and E.class==entry.cls and p[entry.module]~=false and D.eligible[id]~=nil
        if on and E.selection then on=E.selection.Allowed(id,entry) end
        if on and entry.requires then on=p[entry.requires]~=false end
        if entry.module=='fx' and (not p or not p.art) then on=false end
        api.SetLoadFlag(entry.flag,on==true)
    end
end
function D.Refresh()
    D.timer=nil;D.firstAsk=nil
    local p=E.Profile()
    if not p or not p.enabled or D.stopped then return end
    if E.InCombat() then D.pending=true; return end
    D.requested=D.requested or {}
    local api=E.API()
    if api and api.IsImporting and api.IsImporting() then
        D.pending=true;E.Bind();return
    end
    if E.perf then E.perf.refresh=E.perf.refresh+1 end
    D.ScanBook(); D.ScanCDM(); D.eligible={}
    for id,entry in pairs(E.catalog or {}) do
        if entry.cls==E.class then
            for _,seed in ipairs(entry.seeds) do
                local record=D.Resolve(seed,entry.kind)
                if record then D.eligible[id]=record; break end
            end
        end
    end
    D.pending=nil
    if E.selection then E.selection.Refresh() end
    if E.RefreshEquipment then E.RefreshEquipment() end
    if E.RefreshPresentation then E.RefreshPresentation() end
    D.ApplyFlags(); E.Notify()
    -- Native identity/layout data may arrive just after world entry. Bounded
    -- login settling only; no polling once entries arrive or the budget ends.
    if D.settleRemaining and D.settleRemaining>0 and not next(D.cdm) then
        D.settleRemaining=D.settleRemaining-1
        D.timer=C_Timer.NewTimer(.25,D.Refresh)
    else D.settleRemaining=nil end
end
-- 0.13.19 (performance): a refresh waits until its events have been quiet
-- for half a second, so a burst costs one rescan. A steady stream still
-- refreshes once the first request is two seconds old.
D.DELAY,D.MAX_WAIT=.5,2
local function now() local t=E.Call(GetTime); return type(t)=='number' and t or 0 end
function D.Schedule()
    if D.stopped then return end
    local p=E.Profile(); if not p or not p.enabled then return end
    if E.InCombat() then D.pending=true; return end
    if D.timer then
        if D.firstAsk and now()-D.firstAsk>=D.MAX_WAIT then return end
        D.timer:Cancel()
    else D.firstAsk=now() end
    D.timer=C_Timer.NewTimer(D.DELAY,D.Refresh)
end
local frame=CreateFrame("Frame")
D.events=frame
-- 0.13.19: SPELL_TEXT_UPDATE, GET_ITEM_INFO_RECEIVED and UNIT_INVENTORY_CHANGED
-- fire constantly while looting, trading and changing buffs and never change
-- what is learned; equipment is PLAYER_EQUIPMENT_CHANGED. Spell data results
-- count only for the spells discovery itself asked for.
local refreshEvents={"SPELLS_CHANGED","LEARNED_SPELL_IN_SKILL_LINE","SPELL_DATA_LOAD_RESULT",
    "TRAIT_CONFIG_UPDATED","PLAYER_TALENT_UPDATE","PLAYER_SPECIALIZATION_CHANGED","PLAYER_EQUIPMENT_CHANGED",
    "UPDATE_SHAPESHIFT_FORM",
    "LOADING_SCREEN_DISABLED",
    "COOLDOWN_VIEWER_DATA_LOADED","COOLDOWN_VIEWER_SPELL_OVERRIDE_UPDATED","COOLDOWN_VIEWER_TABLE_HOTFIXED"}
D.refreshEvents=refreshEvents
function D.Start()
    local p=E.Profile(); if not p or not p.enabled then D.Stop(); return end
    if D.stopped~=false then D.settleRemaining=8 end
    D.stopped=false
    if EventRegistry and EventRegistry.RegisterCallback and not D.layoutCallback then
        EventRegistry:RegisterCallback('CooldownViewerSettings.OnDataChanged',D.Schedule,D)
        D.layoutCallback=true
    end
    for _,event in ipairs(refreshEvents) do pcall(frame.RegisterEvent,frame,event) end
    D.Schedule()
end
function D.Stop()
    D.stopped=true
    if D.layoutCallback and EventRegistry and EventRegistry.UnregisterCallback then
        EventRegistry:UnregisterCallback('CooldownViewerSettings.OnDataChanged',D)
        D.layoutCallback=nil
    end
    D.settleRemaining=nil
    if E.selection then E.selection.Stop() end
    if D.timer then D.timer:Cancel(); D.timer=nil end
    if D.staleTimer then D.staleTimer:Cancel(); D.staleTimer=nil end
    D.staleTries=nil
    for _,event in ipairs(refreshEvents) do frame:UnregisterEvent(event) end
    D.eligible,D.spells,D.byID,D.cdm,D.requested,D.cdmOrder,D.awaiting={},{},{},{},{},{},{}
    D.firstAsk=nil
    D.cdmReady=false
    D.cdmRank={}
    D.ApplyFlags()
end
frame:SetScript("OnEvent",function(_,event,arg)
    if event=='SPELL_DATA_LOAD_RESULT' then
        if not (D.awaiting and D.awaiting[arg]) then return end
        D.awaiting[arg]=nil
    end
    if E.perf then E.perf.events[event]=(E.perf.events[event] or 0)+1 end
    if event=='UPDATE_SHAPESHIFT_FORM' and E.class=='DRUID' and E.selection then
        -- Reuse learned identities in combat. No spellbook/CDM scan or root
        -- ancestry mutation; native module flags switch the ordinary skills.
        E.selection.Refresh();D.ApplyFlags();E.Notify()
    end
    D.Schedule()
end)
function E.ReportSpells()
    if E.InCombat() then print("ForeverHUD: "..E.L("Changes apply after combat.")); return end
    D.Refresh()
    print("ForeverHUD: "..E.L("Learned spell identities"))
    local rows={}
    for name,record in pairs(D.spells) do rows[#rows+1]=name.." ["..record.id.."]" end
    table.sort(rows); for _,row in ipairs(rows) do print(row) end
    print('ForeverHUD: '..E.L('Forever cooldown layout'))
    for _,category in ipairs({'Essential','Utility','EquipSlotEssential','HiddenActive'})do
        for _,id in ipairs(D.cdmOrder and D.cdmOrder[category] or {})do
            local record=D.cdm[id]
            if record then print(E.L(category)..': '..record.name..' [CDM '..id..']')end
        end
    end
    local api=E.API()
    for id,entry in pairs(E.catalog or {}) do
        if entry.cls==E.class and entry.kind=="aura" then
            local region=api and api.GetRegion and api.GetRegion(id)
            local data=api and api.GetData and api.GetData(id)
            -- Attachment existence only: never inspect native visibility/alpha.
            print(id..": eligible="..tostring(D.eligible[id]~=nil)..", native="..tostring(region~=nil and region.blizzardAuraDisplay~=nil)
                ..", suppression="..tostring(region~=nil and region.blizzardSuppressed~=nil)
                ..", fallback="..tostring(data and data.triggers and data.triggers.secretFallback or 'default'))
        end
    end
end
