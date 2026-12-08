local _, E = ...
-- All combat readings and timers belong to ForeverAuras' native triggers.
-- This helper owns preferences, the anchor, and cosmetic controls only.
ForeverHUD = E
-- v0.3.2 strings compare this field literally. Preserve that bridge while
-- allowing class imports to update independently with this compatible helper.
E.version = "0.3.2"
E.releaseVersion = "0.14.42"
E.importAPI = 2
E.rootID = "ForeverHUD"
-- Since 0.5.0 displays every class shares live in one Core group; each class
-- group holds only its own spells, effects and art.
E.coreID = "ForeverHUD | Core"
E.coreParts = {
    ["Health"]=true, ["Resource"]=true, ["Cast"]=true,
    ["Native cooldowns"]=true, ["Native utility"]=true, ["Native items"]=true,
    ["Native player effects"]=true, ["Native tracked bars"]=true,
    ["Globes"]=true,
}
E.classNames = {
    WARLOCK="Warlock", WARRIOR="Warrior", MAGE="Mage", PRIEST="Priest",
    ROGUE="Rogue", DRUID="Druid", HUNTER="Hunter", SHAMAN="Shaman", PALADIN="Paladin",
}
local defaults = {
    enabled=true, locked=true, combatOnly=false, hoverUtility=false,
    -- 0.13.7: the default sits lower (was y=-160): about 10% of a 768-unit screen.
    scale=1, x=0, y=-235, opacity=1, castScale=1,
    school="Auto", cleave=false, cooldownLayout="Forever",
    expandCombat=true, stayFolded=true, unfoldSound=false, unfold=true,
    resourceFlow=true, swingMode="Auto",
    hideDefaultCast=false, castBarMode="Default",
    fx=true,
    alerts=true,
    resources=true, primary=true, utility=true, dots=true, buffs=true, maintenance=true, trackedBars=false,
    cast=false, pet=true, art=true, motion=true, nameplates=false,
    tray=true, suggest=true, range=true, upkeep=true, bagMissing=true,
    -- 0.14.6: "Bars" (the sculpted bar chassis) or "Globes" (round health
    -- and resource globes either side of a band). 0.14.30: "Minimal" (plain
    -- bars, small seal and icons, no painted frame).
    frameStyle="Bars",
}
E.FRAME_STYLES = {"Bars", "Globes", "Minimal", "Vertical"}
function E.Globes()
    local p = E.Profile()
    return p ~= nil and p.frameStyle == "Globes"
end
-- 0.14.30 (user: "can icon smaller? maybe a minimism theme"): the Minimal
-- style is the Bars layout with the seal at half size, the tray icons at 70%
-- (34 -> 24 px) and the cooldown wings at 80% (40 -> 32 px), without the
-- painted chassis, shelves, runes and effects. The companion only scales and
-- moves displays that already exist; the imports are unchanged.
-- 0.14.33 (user: "overall too small, normal size like other bar, just the
-- class icon is spell size is fine"): the tray and cooldown icons are back
-- at their normal sizes; only the class seal is small (a tray-row icon while
-- folded, half size when expanded).
E.MINIMAL = {seal=0.5, tray=1, icon=1, handle=44}
-- Matches RETRACTED_SEAL, TRAY_ICON and TRAY_ROW1_Y in scripts/build.py.
E.FOLDED_SEAL, E.TRAY_ICON = 106, 34
-- 0.14.36: the class icon in the row (ROW_SEAL in scripts/build.py).
E.ROW_SEAL = 52
-- 0.14.34 (user: "should be vertical theme too"): the Vertical style is the
-- Minimal style with the folded icons in a column, the class icon on top.
function E.Minimal()
    local p = E.Profile()
    return p ~= nil and (p.frameStyle == "Minimal" or p.frameStyle == "Vertical")
end
function E.Vertical()
    local p = E.Profile()
    return p ~= nil and p.frameStyle == "Vertical"
end
function E.SealScale() return E.Minimal() and E.MINIMAL.seal or 1 end
function E.TrayScale() return E.Minimal() and E.MINIMAL.tray or 1 end
-- 0.14.31 (user: "icon can be smaller like similar size of buffs, maybe on
-- the left side follows by the missing buffs on the right"): class groups
-- from 0.14.31 carry the seal as the tray row's first icon. In the Minimal
-- style it replaces the large folded seal, and the row moves up onto the
-- seal's line. RowSeal() is the import's gate; HasRowSeal() also checks that
-- the installed class group has the icon (an older group keeps the half-size
-- seal above the row).
function E.RowSeal() return E.Minimal() end
local function installed(id)
    local api = E.API and E.API()
    if not api or not api.GetData or not id then return false end
    local ok, data = pcall(api.GetData, id)
    return ok and type(data) == "table" and data.id == id
end
-- 0.14.34: class groups carry the folded icons a second time as a column
-- ("... | Tray | Column") for the Vertical style.
-- 0.14.35 (user: "should like any other theme, right click can open config,
-- movable, hints mouseover"): and a third time as a line growing right
-- ("... | Tray | Line") for the Minimal style. ForeverAuras draws an icon in
-- a Modern Aura Group as a copy and parks the display itself off screen, and
-- in the centred row the copy's place depends on widths that cannot be read,
-- so a button could not follow the class icon there. The line and the column
-- start at a fixed point, the class icon on the HUD's anchor, where the
-- seal's button already sits.
-- TrayVariant(): "Column", "Line", or nil for the centred row (Bars, Globes,
-- or an older class group).
function E.TrayVariant()
    local p, classID = E.Profile(), E.ClassID and E.ClassID()
    if not p or not E.Minimal() or p.tray == false or not classID then return nil end
    if p.frameStyle == "Vertical" and installed(classID.." | Tray | Column | Seal") then return "Column" end
    if installed(classID.." | Tray | Line | Seal") then return "Line" end
    return nil
end
function E.HasColumn() return E.TrayVariant() == "Column" end
function E.RowSealID()
    local classID = E.ClassID and E.ClassID()
    return classID and (classID.." | Tray | "..(E.TrayVariant() or "Row").." | Seal") or nil
end
function E.HasRowSeal()
    local p = E.Profile()
    if not p or not E.Minimal() or p.tray == false then return false end
    return installed(E.RowSealID())
end
-- The tray row's centre: 4 px under the folded seal's art, or on the seal's
-- own line when the seal is in the row.
function E.TrayY()
    if E.HasRowSeal() then return 13 end
    return 13 - E.FOLDED_SEAL*E.SealScale()/2 - 4 - E.TRAY_ICON*E.TrayScale()/2
end
-- 0.14.31 (user: "sleeping bag not here?"): the Well-Rested reminder is for
-- characters below level 60 who carry the Cozy Sleeping Bag. Whether the buff
-- is up is ForeverAuras' native Show On Missing; this only reads the level
-- and the bag count. Matches SLEEPING_BAG_* in scripts/build.py.
E.SLEEPING_BAG = {buff=429959, item=211527, level=60}
function E.BagWanted()
    -- Unreadable (restricted) or missing values show nothing.
    local function read(fn, ...)
        if type(fn) ~= "function" then return nil end
        local ok, value = pcall(fn, ...)
        if ok and type(value) == "number" and not (issecretvalue and issecretvalue(value)) then return value end
    end
    local level = read(UnitLevel, "player")
    if not level or level >= E.SLEEPING_BAG.level then return false end
    local owned = read(C_Item and C_Item.GetItemCount or GetItemCount, E.SLEEPING_BAG.item)
    return owned ~= nil and owned > 0
end
-- 0.14.38 (user: "Healthstone not in inventory"): true while a Warlock
-- carries no Healthstone of any rank. Six ranks, three Improved Healthstone
-- variants each; must equal HEALTHSTONES in scripts/build.py. An unreadable
-- count shows nothing.
E.HEALTHSTONES = {5512, 19004, 19005, 5511, 19006, 19007, 5509, 19008, 19009,
    5510, 19010, 19011, 9421, 19012, 19013, 22103, 22104, 22105}
function E.NoHealthstone()
    local count = C_Item and C_Item.GetItemCount or GetItemCount
    if type(count) ~= "function" then return false end
    for _, item in ipairs(E.HEALTHSTONES) do
        local ok, owned = pcall(count, item)
        if not ok or type(owned) ~= "number" or (issecretvalue and issecretvalue(owned)) then return false end
        if owned > 0 then return false end
    end
    return true
end
-- Painted frame, runes and effects: Artwork on, and not the Minimal style.
function E.Decor()
    local p = E.Profile()
    return p ~= nil and p.art ~= false and p.art ~= nil and not E.Minimal()
end
-- 0.13.10: weapon enchant reminders are on by default only for the classes
-- that make their own (Firestone, Shaman imbues, Rogue poisons); anyone can
-- turn the oil/stone reminder on in the Modules tab.
local classDefaults = {imbue = {WARLOCK = true, SHAMAN = true}, oil = {ROGUE = true},
    petMissing = {WARLOCK = true, HUNTER = true}, fedMissing = {},
    -- 0.14.38: Soulstone and Healthstone reminders (Warlock).
    stones = {WARLOCK = true}}
E.classDefaults = classDefaults
local function fillClass(profile, force)
    for key, classes in pairs(classDefaults) do
        if force or type(profile[key]) ~= "boolean" then profile[key] = classes[E.class] == true end
    end
end
local anchor = CreateFrame("Frame", "ForeverHUDAnchor", UIParent)
anchor:SetSize(1, 1)
E.anchor = anchor
-- The input surface stays outside the native aura ancestry, so its ordinary
-- mouse visibility can follow combat-only mode without touching those widgets.
local handle = CreateFrame("Button", nil, UIParent)
handle:SetSize(68, 68)
handle:SetPoint("CENTER")
handle:RegisterForClicks("LeftButtonUp", "RightButtonUp")
handle:RegisterForDrag("LeftButton")
handle:SetFrameStrata("MEDIUM")
handle:Hide()
E.handle = handle
local outline = handle:CreateTexture(nil, "OVERLAY")
outline:SetAllPoints()
outline:SetColorTexture(0.65, 0.45, 1, 0.12)
outline:Hide()
E.outline = outline
local events = CreateFrame("Frame")
E.events = events
E.hookedRoots = setmetatable({}, {__mode="k"})
local function readable(v) return not issecretvalue or not issecretvalue(v) end
function E.API() return ForeverAuras or WeakAuras end
-- True while FA's import/update coroutine runs. Its phase 1 re-adds every
-- display without a parent; nothing here may move or re-add regions then.
function E.Importing()
    local api=E.API()
    return api and api.IsImporting and api.IsImporting()==true or false
end
function E.ClassID()
    return E.class and E.classNames[E.class] and ('ForeverHUD | '..E.classNames[E.class]) or nil
end
-- The display ID for a section name such as "Health" or "Primary | Native left":
-- Core parts live under the Core group, everything else under the class group.
function E.DisplayID(name)
    local section=name:match('^(.-) | ') or name
    if E.coreParts[section] then return E.coreID..' | '..name end
    local classID=E.ClassID()
    return classID and (classID..' | '..name) or nil
end
-- Gate/style calls from Core displays pass "CORE": they belong to the current class.
function E.Owner(class)
    if class=='CORE' then return E.class end
    return class
end
local function topRoot(api,id)
    local ok,data=pcall(api.GetData,id)
    if not ok or type(data)~='table' or data.id~=id then return nil end
    -- Native per-group updates preserve an existing combined parent.
    -- A fresh Core or class import has no parent and owns its own anchor.
    if data.parent then return E.rootID end
    return id
end
-- Every installed root this class uses: the combined root, or the standalone
-- class group and Core group. Never empty, so callers always have a target.
function E.GetRootIDs()
    local api,ids,seen=E.API(),{},{}
    if api and api.GetData then
        for _,id in ipairs({E.ClassID(),E.coreID}) do
            local root=id and topRoot(api,id)
            if root and not seen[root] then seen[root]=true;ids[#ids+1]=root end
        end
    end
    if #ids==0 then ids[1]=E.rootID end
    return ids
end
function E.GetRootID() return E.GetRootIDs()[1] end
local function rootRegions()
    local api,regions=E.API(),{}
    if not api or not api.GetRegion then return regions end
    for _,id in ipairs(E.GetRootIDs()) do
        local region=api.GetRegion(id)
        if region then regions[#regions+1]=region end
    end
    return regions
end
-- Paint a shared Core bar with the current class's colour.
E.RootRegions = rootRegions
function E.Tint(region,key)
    local colors=E.classColors and E.class and E.classColors[E.class]
    local color=colors and colors[key]
    if not region or not color or not region.Color then return end
    region:Color(color[1],color[2],color[3],color[4])
end
function E.Profile()
    if not E.class then return end
    return ForeverHUDDB and ForeverHUDDB.profiles and ForeverHUDDB.profiles[E.class]
end
local function fill(profile)
    if profile.castBarMode~='Default' and profile.castBarMode~='ForeverHUD' and profile.castBarMode~='Both' then
        profile.castBarMode=profile.cast~=false and profile.hideDefaultCast==true and 'ForeverHUD' or 'Default'
    end
    for key, value in pairs(defaults) do
        if type(profile[key]) ~= type(value) then profile[key] = value end
    end
    -- 0.14.23 (user: "make fold by default"): every class starts with Stay
    -- folded on, once. The option is from 0.14.18, so a saved "off" is the old
    -- default; after this a player's choice is kept.
    if profile.foldDefault ~= true then profile.stayFolded = true; profile.foldDefault = true end
    fillClass(profile)
    profile.cast=profile.castBarMode~='Default'
    profile.hideDefaultCast=profile.castBarMode=='ForeverHUD'
    local function limit(key, low, high)
        local value = profile[key]
        if value ~= value or value == math.huge or value == -math.huge then value = defaults[key] end
        profile[key] = math.max(low, math.min(high, value))
    end
    limit("scale", 0.6, 1.6); limit("opacity", 0.25, 1); limit("castScale", 0.6, 2)
    limit("x", -2000, 2000); limit("y", -1200, 1200)
    if E.schools and E.class then
        local valid=profile.school=="Auto"
        for _,school in ipairs(E.schools[E.class]) do if profile.school==school then valid=true end end
        if not valid then profile.school="Auto" end
    end
    if profile.cooldownLayout~='Forever' and profile.cooldownLayout~='Class plan' then profile.cooldownLayout='Forever' end
    if profile.swingMode~='Auto' and profile.swingMode~='Single' and profile.swingMode~='Dual' then profile.swingMode='Auto' end
    if profile.frameStyle~='Bars' and profile.frameStyle~='Globes' and profile.frameStyle~='Minimal' and profile.frameStyle~='Vertical' then profile.frameStyle='Bars' end
end
function E.InitDB()
    if type(ForeverHUDDB) ~= "table" then ForeverHUDDB = {} end
    if type(ForeverHUDDB.profiles) ~= "table" then ForeverHUDDB.profiles = {} end
    -- Version 2 (0.13.7): a profile still at the old default position moves
    -- to the new, lower default. A position the player chose is kept.
    if (tonumber(ForeverHUDDB.version) or 1) < 2 then
        for _, profile in pairs(ForeverHUDDB.profiles) do
            if type(profile) == "table" and profile.x == 0 and profile.y == -160 then profile.y = defaults.y end
        end
    end
    ForeverHUDDB.version = 2
    local _, class = UnitClass("player")
    if not readable(class) or not E.classNames[class] then E.class = nil; return end
    E.class = class
    if type(ForeverHUDDB.profiles[class]) ~= "table" then ForeverHUDDB.profiles[class] = {} end
    fill(ForeverHUDDB.profiles[class])
end
-- 0.13.7: opened by a target (or its 5 s hold) outside combat, the HUD is a
-- faint 20%; it is fully visible in combat, while inspected (seal click,
-- /fhud inspect, the settings panel) and in the /fa editor preview.
E.TARGET_ALPHA = 0.2
function E.AlphaFactor()
    if E.peeking then return E.PEEK_ALPHA end
    local s = E.state
    if not s or not s.open or E.combatEdge or E.InCombat() or s.combat == true then return 1 end
    if s.inspected or E.inspectingSettings or s.Preview() then return 1 end
    return E.TARGET_ALPHA
end
function E.InCombat()
    local value = InCombatLockdown()
    return not readable(value) or value == true
end
function E.LiveWorld()
    return not E.state or (E.state.world and not E.state.loading and not E.state.hidden)
end
-- Folded (out of combat, no hostile target, not inspected) with the tray on.
-- The options preview counts as open, so it always shows the full HUD.
function E.Retracted()
    local p = E.Profile()
    return p ~= nil and p.tray ~= false and E.state ~= nil and E.state.world == true and not E.state.Visible()
end
-- 0.14.19 (user: "when foldable combat, make mini CDM and recommendation
-- engine minimize around it"): with Stay folded, combat keeps the folded seal
-- and shows small cooldown wings beside it and the suggestions above it.
-- Only once the companion has laid them out small (out of combat).
function E.Mini()
    local p, s = E.Profile(), E.state
    if not p or not p.stayFolded or not s or s.world ~= true or s.Visible() then return false end
    if not (E.selection and E.selection.mini) then return false end
    local combat = s.combat
    if combat == nil then combat = E.InCombat() end
    return combat == true
end
-- 0.14.22: a class-plan spell shows in the mini layout only on the left wing.
function E.WingShown(id)
    return not (E.Mini() and E.selection and E.selection.RightWing and E.selection.RightWing(id))
end
-- DoT suggestions apply only in combat against a living hostile target.
function E.SuggestTarget()
    return E.InCombat() and E.state ~= nil and E.state.HostileTarget() == true
end
function E.Gate(module, class)
    class = E.Owner(class)
    local p = E.Profile()
    if not p or E.class ~= class or not p.enabled or not E.LiveWorld() then return false end
    local api = E.API()
    local preview = api and api.IsOptionsOpen and api.IsOptionsOpen()
    if E.state then E.state.ObservePreview(preview==true) end
    if not preview and p.combatOnly and not E.InCombat() then return false end
    if module == "base" then return true end
    -- Threshold cues sit by the bars, which the mini layout folds away.
    if module == "cue" then
        if E.Mini() then return false end
        module = "suggest"
    end
    -- 0.14.22: the right (Utility/support) wing stays out of the mini layout.
    if module == "rightWing" then
        if E.Mini() then return false end
        module = "primary"
    end
    if module == "trayColumn" then return E.Retracted() and E.TrayVariant() == "Column" end
    if module == "trayLine" then return E.Retracted() and E.TrayVariant() == "Line" end
    if p[module] == false then return false end
    local mini = (module == "primary" or module == "suggest") and E.Mini()
    -- 0.8 retracted mode: while folded only the seal and its tray remain.
    -- 0.14.34: the row, or its column or line twin, never two of them.
    if module == "tray" then return E.Retracted() and E.TrayVariant() == nil end
    if E.Retracted() and not mini and (module == "buffs" or module == "maintenance" or module == "trackedBars" or module == "suggest") then return false end
    if module == "motion" and not E.Decor() then return false end
    if module == "fx" and (not E.Decor() or (E.state and (not E.state.world or E.state.loading or E.state.hidden or preview
        or E.Call(UnitIsDeadOrGhost,"player")~=false))) then return false end
    if E.state and (module=="primary" or module=="resources" or module=="pet") and not E.state.Visible() and not mini then return false end
    if module == "utility" and p.hoverUtility and not preview then
        return E.hovering == true or E.utilityPinned == true
    end
    return true
end
-- 0.13.19: counters for /fhud perf. Plain integer increments; nothing is
-- timed or polled.
E.perf = {refresh = 0, notify = 0, skipped = 0, events = {}, since = type(GetTime) == "function" and GetTime() or 0}
function E.Notify()
    local api = E.API()
    local p = E.Profile()
    E.perf.notify = E.perf.notify + 1
    -- Folding and unfolding change which seal shows.
    E.PlaceHandle()
    if api and api.SetLoadFlag then
        for class in pairs(E.classNames) do
            local enabled = p and p.enabled and class == E.class and E.LiveWorld() or false
            api.SetLoadFlag("FOREVERHUD_"..class.."_base", enabled)
            for _, module in ipairs(E.modules) do
                local on = enabled and p[module[1]] ~= false
                -- 0.14.30: the Minimal style drops the runes and effects too.
                if module[1] == "motion" then on = on and E.Decor() end
                if module[1] == "fx" then on = on and E.Decor() end
                api.SetLoadFlag("FOREVERHUD_"..class.."_"..module[1], on)
            end
            api.SetLoadFlag('FOREVERHUD_'..class..'_fx_power',enabled and p.fx and E.Decor() and p.resources or false)
            -- 0.14.6 frame style: the bar chassis, shelves and long pet bar
            -- belong to Bars; the short pet bar under the Health globe to Globes.
            local globes = enabled and p.frameStyle == "Globes"
            api.SetLoadFlag('FOREVERHUD_'..class..'_chassis', enabled and E.Decor() and not globes or false)
            api.SetLoadFlag('FOREVERHUD_'..class..'_petBar', enabled and p.pet ~= false and not globes or false)
            api.SetLoadFlag('FOREVERHUD_'..class..'_petGlobe', globes and p.pet ~= false or false)
            -- The band behind the seal and the danger halo behind the Health globe.
            api.SetLoadFlag('FOREVERHUD_'..class..'_globeArt', globes and p.art ~= false or false)
            api.SetLoadFlag('FOREVERHUD_'..class..'_globes', globes and p.resources ~= false or false)
        end
        -- Core displays follow the current class's preferences.
        local enabled = p and p.enabled and E.class ~= nil and E.LiveWorld() or false
        api.SetLoadFlag("FOREVERHUD_CORE_base", enabled)
        for _, module in ipairs(E.modules) do
            api.SetLoadFlag("FOREVERHUD_CORE_"..module[1], enabled and p[module[1]] ~= false or false)
        end
        -- The two bars and the two globes are never loaded together.
        local globes = enabled and p.frameStyle == "Globes"
        api.SetLoadFlag("FOREVERHUD_CORE_resources", enabled and p.resources ~= false and not globes or false)
        api.SetLoadFlag("FOREVERHUD_CORE_globes", globes and p.resources ~= false or false)
    end
    if E.discovery then E.discovery.ApplyFlags() end
    if E.RefreshEquipment and not E.InCombat() then E.RefreshEquipment() end
    if E.RefreshCasting then E.RefreshCasting() end
    if E.RefreshFX then E.RefreshFX(false) end
    if E.RefreshAlerts then E.RefreshAlerts() end
    handle:SetShown(#rootRegions() > 0 and E.Gate("base", E.class) and (p.art or not p.locked))
    if E.RefreshInstallCue then E.RefreshInstallCue(false) end
    -- Target and inspection changes outside combat switch between faint and full.
    if E.RootAlpha and not E.InCombat() then E.RootAlpha() end
    if api and api.ScanEvents then api.ScanEvents("FOREVERHUD_UPDATE") end
end
-- 0.13.7: the ForeverHUD cast bar has its own size, on top of the HUD scale.
-- Only its region scale is set, outside combat.
function E.ApplyCastScale()
    local p, api = E.Profile(), E.API()
    if not p or E.InCombat() or (E.Importing and E.Importing()) or not api or not api.GetRegion then return end
    local region = api.GetRegion(E.coreID.." | Cast")
    if not region or not region.SetScale then return end
    -- Never a root: those carry the HUD scale.
    for _, root in ipairs(E.RootRegions()) do if root == region then return end end
    region:SetScale(p.castScale)
end
-- 0.14.20 (user: "single click doesn't fold it"): the click button sits on the
-- seal that is showing. Since 0.14.17 the open seal in the Globes style sits
-- above the rail (y=76) while the folded seal stays at y=13, and the button
-- had stayed at 13. It is a plain UIParent button, so it may move in combat.
function E.HandleY()
    -- The peek ghost keeps the button under the cursor on the folded seal.
    if E.Retracted() or E.peeking then return 13 end
    return E.selection and E.selection.sealY or 13
end
function E.PlaceHandle()
    local p = E.Profile()
    if not p then return end
    handle:ClearAllPoints()
    -- A scaled button's anchor offsets are in its own units.
    handle:SetPoint("CENTER", UIParent, "CENTER", p.x/p.scale, p.y/p.scale+E.HandleY())
    -- 0.14.30: a smaller button on the Minimal style's half-size seal.
    -- 0.14.35: while folded in the Minimal and Vertical styles the class
    -- icon is the first icon of a line or column that starts on the HUD's
    -- anchor, so the button stays here, at that icon's size.
    local rowSeal = E.Retracted() and E.HasRowSeal()
    local side = E.Minimal() and E.MINIMAL.handle or 68
    if rowSeal and E.TrayVariant() then side = E.ROW_SEAL end
    handle:SetSize(side, side)
    local api = E.API()
    -- 0.14.26: the target distance rides on the lower part of the seal that
    -- shows (an ordinary text display, so moving it in combat is allowed).
    local id = api and api.GetRegion and E.DisplayID and E.DisplayID("Target distance")
    local region = id and api.GetRegion(id)
    local drop = E.HandleY() - E.RANGE_DROP*E.SealScale()
    -- With the seal in the row, the distance sits just above the row, on
    -- the line E.RangeLine() keeps clear under the folded wing.
    if rowSeal then drop = 13 + E.ROW_SEAL*E.TrayScale()/2 + 2 + E.RANGE_LINE/2 end
    if region and region.SetOffset then region:SetOffset(0, drop) end
end
-- Matches RANGE_DROP in scripts/build.py.
E.RANGE_DROP = 31
-- 0.14.40 (user screenshot, Vertical: "overlapping?"): with the class icon in
-- the row, the distance text and the folded wing both sat right above it.
-- The wing and the suggestions now start one text line higher.
E.RANGE_LINE = 14
function E.RangeLine()
    local p = E.Profile()
    if not p or p.range == false or not E.HasRowSeal() then return 0 end
    return installed(E.DisplayID("Target distance")) and E.RANGE_LINE or 0
end
-- "28-30 yd", or "40+ yd" past the last range LibRangeCheck can tell.
-- 0.14.27: Warlocks pass E.HELLFIRE_YD; within it the text leads with the
-- client's own Hellfire name ("Hellfire 8-10 yd").
E.HELLFIRE_YD = 10
E.HELLFIRE_SPELL = 1949
function E.RangeText(low, high, hellfire)
    if type(low) ~= "number" then return "" end
    local yd = E.L("yd")
    if type(high) ~= "number" or high >= 999 then return math.floor(low) .. "+ " .. yd end
    local text = math.floor(low) .. "-" .. math.floor(high) .. " " .. yd
    if type(hellfire) == "number" and high <= hellfire then
        local name = GetSpellInfo and GetSpellInfo(E.HELLFIRE_SPELL)
        text = (name or E.L("Hellfire")) .. " " .. text
    end
    return text
end
function E.ApplyLayout()
    if E.InCombat() then E.pending = true; return end
    -- Never re-parent a root the importer has temporarily detached; the bind
    -- retry applies the layout once the import finishes.
    if E.Importing() then E.pending = true; E.Bind(); return end
    local p = E.Profile()
    if not p then handle:Hide(); return end
    anchor:ClearAllPoints()
    anchor:SetPoint("CENTER", UIParent, "CENTER", p.x, p.y)
    local regions = rootRegions()
    -- The Core and class roots share the anchor, so they move and scale together.
    for _, region in ipairs(regions) do
        -- FA can initialize before its companion anchor exists. Repair the
        -- actual parent/anchor once registered, outside combat, rather than
        -- assuming SELECTFRAME resolved its target during import.
        if region.SetParent then region:SetParent(anchor) end
        if region.SetAnchor then region:SetAnchor("CENTER",anchor,"CENTER") end
        if region.SetOffset then region:SetOffset(0,0) end
        -- Scale the group, keeping the screen position in UIParent units.
        region:SetScale(p.scale)
        if region.SetRegionAlpha then region:SetRegionAlpha(p.opacity * E.AlphaFactor()) end
    end
    handle:SetScale(p.scale)
    E.PlaceHandle()
    handle:SetShown(#regions > 0 and E.Gate("base", E.class) and (p.art or not p.locked))
    outline:SetShown(not p.locked)
    E.ApplyCastScale()
    -- 0.14.10: the frame style moves the cooldown wings and the shard text.
    if E.selection and E.selection.ApplyLayout then E.selection.ApplyLayout() end
    E.pending = nil
end
local function finishBind()
    E.bindTimer=nil
    if E.state and not E.state.world then return end
    local api=E.API()
    -- Import updates temporarily strip the root's parent in phase 1. Wait for
    -- the public import state to settle before choosing/anchoring its root.
    -- A large import can outlast the fast window, so keep retrying slowly
    -- rather than giving up and leaving the layout unapplied until combat.
    if E.Importing() then
        E.bindAttempts=E.bindAttempts+1
        E.bindTimer=C_Timer.NewTimer(E.bindAttempts<1200 and .1 or 1,finishBind)
        return
    end
    E.ApplyLayout()
    if E.discovery then E.discovery.Schedule() end
    if E.RefreshFX then E.RefreshFX(true) end
    -- An import just finished: it may have installed or updated a group.
    if E.RefreshInstallCue then E.RefreshInstallCue(true) end
    -- Hook each root region once: roots can switch between the combined and
    -- standalone Core/class groups, and re-hooking would stack handlers.
    for _,region in ipairs(rootRegions()) do
        if region.HookScript and not E.hookedRoots[region] then
            E.hookedRoots[region]=true
            region:HookScript('OnHide',function()if E.motion and not E.Importing() then E.motion.Stop() end end)
            region:HookScript('OnShow',function()if E.motion and E.state and not E.Importing() then E.motion.Reconcile() end end)
        end
    end
end
function E.Bind()
    if E.bindTimer or not C_Timer or not C_Timer.NewTimer then return end
    E.bindAttempts=0
    E.bindTimer=C_Timer.NewTimer(0,finishBind)
end
function E.Set(key, value)
    local p = E.Profile()
    if not p then return end
    local default = defaults[key]
    if classDefaults[key] then default = false end
    if default == nil or type(default) ~= type(value) then return end
    if key=='cast' then key,value='castBarMode',value and 'ForeverHUD' or 'Default'
    elseif key=='hideDefaultCast' then
        local mode=E.queued and E.queued.castBarMode or p.castBarMode
        key,value='castBarMode',value and 'ForeverHUD' or (mode~='Default' and 'Both' or 'Default')
    end
    -- Keep all preference edits out of restricted native widget ancestry.
    if E.InCombat() then
        E.queued = E.queued or {}; E.queued[key] = value
        if E.panel and E.panel.notice then E.panel.notice:SetText(E.L("Changes apply after combat.")) end
        return
    end
    p[key] = value; fill(p)
    if E.discovery and key=="enabled" then
        if value then E.discovery.Start() else E.discovery.Stop() end
    end
    if key=='enabled' and not value and E.ClearInteraction then E.ClearInteraction() end
    if E.state then
        if key=="enabled" then
            if value then E.state.Start() else E.state.Stop() end
        else E.state.Update(true) end
    end
    -- Suggestions decide whether the left wing sits above them (Selection.LeftLift).
    if E.discovery and (key=="school" or key=="cleave" or key=="cooldownLayout" or key=="suggest") then E.discovery.Schedule() end
    if E.RefreshPresentation then E.RefreshPresentation() end
    if E.RefreshEquipment then E.RefreshEquipment() end
    E.ApplyLayout(); E.Notify()
end
function E.Reset()
    if E.InCombat() then return end
    local p = E.Profile(); if not p then return end
    for key, value in pairs(defaults) do p[key] = value end
    fillClass(p, true)
    E.hovering, E.utilityPinned = false, false
    if E.state then E.state.Start() end
    if E.discovery then E.discovery.Start() end
    E.ApplyLayout(); E.Notify()
    if E.RefreshOptions then E.RefreshOptions() end
end
function E.ResetPosition()
    if E.InCombat() then
        E.Set("x",defaults.x); E.Set("y",defaults.y); return
    end
    local p=E.Profile(); if not p then return end
    p.x,p.y=defaults.x,defaults.y
    E.ApplyLayout(); E.Notify()
    if E.RefreshOptions then E.RefreshOptions() end
end
-- Bundled class imports. ForeverAuras' companion interface lists the current
-- class in /fa: "ready to install" when the group is missing (or predates
-- update tags), or an update when the installed tag's build is older. FA runs
-- the import and shows its window first; nothing here writes aura data.
local function bundleFor(class) return class and E.bundledImports and E.bundledImports[class] end
-- The bundles this character needs, Core first: class displays sit on top of it.
local function bundlesFor(class)
    local list={}
    if not bundleFor(class) then return list end
    if bundleFor('CORE') then list[#list+1]=bundleFor('CORE') end
    list[#list+1]=bundleFor(class)
    return list
end
E.BundlesFor=bundlesFor
local function companionEntry(bundle)
    return {name=bundle.rootID..' '..bundle.version, author='ForeverHUD', encoded=bundle.encoded, wagoVersion=bundle.build,
        versionNote=E.L('Bundled with ForeverHUD. ForeverAuras shows its import window before changing anything.')}
end
function E.InstalledBuild(rootID)
    local api=E.API()
    local data=api and api.GetData and api.GetData(rootID)
    if type(data)~='table' then return nil end
    local url=type(data.url)=='string' and data.url or ''
    return tonumber(url:match('wago%.io/[^/]+/(%d+)')) or 0
end
-- Displays of this class left without a parent by an import that stopped
-- part way. Read-only scan of FA's saved table; the class root itself is a
-- legitimate parentless display for a standalone class install.
function E.DetachedDisplays(rootID)
    local saved=ForeverAurasSaved and ForeverAurasSaved.displays
    if type(saved)~='table' then return 0 end
    local prefix,count=rootID..' | ',0
    for id,data in pairs(saved) do
        if type(id)=='string' and id:sub(1,#prefix)==prefix and type(data)=='table' and data.parent==nil then count=count+1 end
    end
    return count
end
local function warnDetached(rootID,count)
    print('ForeverHUD: '..E.L('%d displays of "%s" are outside their group because an earlier import stopped part way. In /fa, delete every top-level "%s" entry, then run /fhud install.'):format(count,rootID,rootID))
end
function E.RegisterBundledImport()
    local bundles,api=bundlesFor(E.class),E.API()
    if E.bundleRegistered or #bundles==0 or not api or not api.AddCompanionData then return end
    E.bundleRegistered=true
    for _,bundle in ipairs(bundles) do
        api.AddCompanionData({slugs={[bundle.slug]=companionEntry(bundle)}})
        local installed=E.InstalledBuild(bundle.rootID)
        -- FA's import window matches an existing group by UID and offers Update.
        if not installed or installed==0 then api.AddCompanionData({stash={[bundle.rootID]=companionEntry(bundle)}}) end
    end
end
function E.CheckDetached()
    if E.detachedChecked then return end
    local bundles=bundlesFor(E.class)
    if #bundles==0 then return end
    E.detachedChecked=true
    for _,bundle in ipairs(bundles) do
        local count=E.DetachedDisplays(bundle.rootID)
        if count>0 then warnDetached(bundle.rootID,count) end
    end
end
-- A class group from 0.4 or earlier still carries the displays that moved to
-- Core in 0.5.0; with both installed they would draw twice. Read-only check.
function E.OldClassLayout()
    local api,classID=E.API(),E.ClassID()
    if not api or not api.GetData or not classID then return false end
    local ok,data=pcall(api.GetData,classID..' | Health')
    return ok and type(data)=='table'
end
function E.CheckOldLayout()
    if E.oldLayoutChecked or not E.class then return end
    E.oldLayoutChecked=true
    if E.OldClassLayout() then
        print('ForeverHUD: '..E.L('"%s" is from ForeverHUD 0.4 or earlier. In /fa, delete that group, then run /fhud install to add the Core and the new class group.'):format(E.ClassID()))
    end
end
-- Before 0.4.0 this addon was EclipseHUD with "Eclipse | <Class>" auras. New
-- names mean new UIDs, so nothing is migrated: warn once so both get removed.
local LEGACY_PREFIX='Eclipse | '
function E.LegacyDisplays()
    local saved=ForeverAurasSaved and ForeverAurasSaved.displays
    if type(saved)~='table' then return 0 end
    local count=0
    for id in pairs(saved) do
        if type(id)=='string' and id:sub(1,#LEGACY_PREFIX)==LEGACY_PREFIX then count=count+1 end
    end
    return count
end
function E.CheckLegacy()
    if E.legacyChecked then return end
    E.legacyChecked=true
    if rawget(_G,'EclipseHUD')~=nil then
        print('ForeverHUD: '..E.L('The old EclipseHUD addon is still installed. Exit the game and delete Interface/AddOns/EclipseHUD.'))
    end
    local count=E.LegacyDisplays()
    if count>0 then
        print('ForeverHUD: '..E.L('%d old "Eclipse | ..." displays are still in /fa. ForeverHUD does not use them; delete every "Eclipse | ..." group.'):format(count))
    end
end
-- What still needs doing for this character's auras, as short localized
-- lines; empty when the Core and class groups are current. Read-only.
function E.AuraProblems()
    local problems={}
    local bundles=bundlesFor(E.class)
    if #bundles==0 then return problems end
    if E.OldClassLayout() then
        problems[#problems+1]=E.L('"%s" is from ForeverHUD 0.4 or earlier. In /fa, delete that group, then run /fhud install to add the Core and the new class group.'):format(E.ClassID())
        return problems
    end
    for _,bundle in ipairs(bundles) do
        local installed=E.InstalledBuild(bundle.rootID)
        if not installed then
            problems[#problems+1]=E.L('"%s" is not installed.'):format(bundle.rootID)
        elseif installed<bundle.build then
            problems[#problems+1]=E.L('"%s" is older than this addon (%s).'):format(bundle.rootID,bundle.version)
        end
        local detached=E.DetachedDisplays(bundle.rootID)
        if detached>0 then
            problems[#problems+1]=E.L('%d displays of "%s" are outside their group because an earlier import stopped part way. In /fa, delete every top-level "%s" entry, then run /fhud install.'):format(detached,bundle.rootID,bundle.rootID)
        end
    end
    return problems
end
-- One login reminder when the auras the addon ships are missing or older.
function E.CheckAuras()
    if E.aurasChecked or E.OldClassLayout() then return end
    E.aurasChecked=true
    local missing=false
    for _,bundle in ipairs(bundlesFor(E.class)) do
        local installed=E.InstalledBuild(bundle.rootID)
        if not installed or installed<bundle.build then missing=true end
    end
    if missing then print('ForeverHUD: '..E.L('Your ForeverHUD auras are missing or older than the addon. Type /fhud install (or open /fa) and choose Update Auras.')) end
end
-- FA runs one import window at a time, so /fhud install opens the first
-- bundle that is missing or older (Core before class) and says what is next.
function E.NextBundle()
    local bundles=bundlesFor(E.class)
    for index,bundle in ipairs(bundles) do
        local installed=E.InstalledBuild(bundle.rootID)
        if not installed or installed<bundle.build then return bundle,bundles[index+1] end
    end
    return bundles[#bundles],nil
end
function E.InstallBundled(force)
    local api=E.API()
    local bundle,later=E.NextBundle()
    if not bundle or not api or not api.Import then print('ForeverHUD: '..E.L('No bundled import is available for this class.'));return end
    if E.OldClassLayout() and not force then E.oldLayoutChecked=false;E.CheckOldLayout();return end
    for _,item in ipairs(bundlesFor(E.class)) do
        local count=E.DetachedDisplays(item.rootID)
        -- An import over detached displays meets their old UIDs outside the group.
        if count>0 and not force then warnDetached(item.rootID,count);return end
    end
    api.Import(bundle.encoded)
    if later then
        print('ForeverHUD: '..E.L('After "%s" is installed, run /fhud install again for "%s".'):format(bundle.rootID,later.rootID))
    end
end
-- Install cue (0.13.3; in the tray row since 0.13.5). While the HUD is folded
-- out of combat and this character's auras are missing, older than the addon
-- or left detached, a gear icon shows in the tray row, on the same line as
-- the other notifications.
--  * A class group from 0.13.5 on carries the icon itself ("... | Tray | Row |
--    Install"), so the native row centres it with the rest; the companion only
--    answers NeedsAuras() and lays an invisible strip over the row for the
--    tooltip and the click.
--  * An older or missing class group cannot draw it, so the companion draws
--    the same icon on the row's line: centred when there is no tray, else to
--    the right of a three-icon row.
-- Offsets follow the tray row (y=-61, 34 px icons, 8 px gap).
E.INSTALL_CUE = {size=34, y=-61, side=3*17+2*4+8+17, strip=230, icon="Interface\\Icons\\Trade_Engineering", breath=2.4, recheck=10}
function E.NeedsAuras() return E.cueProblems ~= nil and #E.cueProblems > 0 end
local cue = CreateFrame("Button", nil, UIParent)
cue:SetSize(E.INSTALL_CUE.size, E.INSTALL_CUE.size)
cue:RegisterForClicks("LeftButtonUp")
cue:SetFrameStrata("MEDIUM")
cue:Hide()
E.installCue = cue
local cueRing = cue:CreateTexture(nil, "BACKGROUND")
cueRing:SetAllPoints(); cueRing:SetColorTexture(0.04, 0.03, 0.06, 1)
local cueArt = cue:CreateTexture(nil, "ARTWORK")
cueArt:SetPoint("TOPLEFT", 3, -3); cueArt:SetPoint("BOTTOMRIGHT", -3, 3)
cueArt:SetTexture(E.INSTALL_CUE.icon); cueArt:SetTexCoord(0.09, 0.91, 0.09, 0.91)
local cueFrame = cue:CreateTexture(nil, "OVERLAY")
cueFrame:SetPoint("TOPLEFT", -3, 3); cueFrame:SetPoint("BOTTOMRIGHT", 3, -3)
cueFrame:SetTexture("Interface\\AddOns\\ForeverHUD\\Media\\icon-frame")
if cue.CreateAnimationGroup then
    local breath = cue:CreateAnimationGroup(); breath:SetLooping("REPEAT")
    for order, from in ipairs({1, 0.4}) do
        local step = breath:CreateAnimation("Alpha")
        step:SetFromAlpha(from); step:SetToAlpha(from == 1 and 0.4 or 1)
        step:SetDuration(E.INSTALL_CUE.breath / 2); step:SetOrder(order)
    end
    cue:SetScript("OnShow", function() breath:Play() end)
    cue:SetScript("OnHide", function() breath:Stop() end)
end
local cueTimer
-- 0.13.8: the periodic look is cheap. AuraProblems() walks every saved
-- ForeverAuras display (twice) to count detached ones, which hitched every
-- few seconds for players with many auras who had not updated yet. The
-- timer now only compares the two installed build numbers, and runs the
-- full check once when they stop being older.
local function buildsBehind()
    if E.OldClassLayout() then return true end
    for _, bundle in ipairs(E.BundlesFor(E.class)) do
        local installed = E.InstalledBuild(bundle.rootID)
        if not installed or installed < bundle.build then return true end
    end
    return false
end
-- recheck: true reads everything again; "light" only the build numbers.
-- Without it nothing is read, so Notify can call this freely.
function E.RefreshInstallCue(recheck)
    local before = E.NeedsAuras()
    if recheck == "light" then recheck = E.cueProblems ~= nil and #E.cueProblems > 0 and not buildsBehind() end
    if recheck or E.cueProblems == nil then E.cueProblems = E.AuraProblems() end
    local api, p, classID = E.API(), E.Profile(), E.ClassID()
    local folded = E.state == nil or (E.state.world == true and not E.state.Visible())
    local show = p ~= nil and p.enabled and E.NeedsAuras() and E.LiveWorld() and not E.InCombat()
        and (folded or #rootRegions() == 0)
    if show then
        local has = function(id) return api and api.GetData and classID and type(api.GetData(id)) == "table" end
        -- The installed class group draws the icon in its row; only catch the mouse.
        local inRow = p.tray ~= false and has(classID.." | Tray | Row | Install")
        -- 0.14.35: beside the class icon in a line, under it in a column;
        -- the strip never covers the class icon's own button.
        local variant = inRow and E.TrayVariant()
        local x = (inRow or not has(classID) or p.tray == false) and 0 or E.INSTALL_CUE.side
        cueRing:SetShown(not inRow); cueArt:SetShown(not inRow); cueFrame:SetShown(not inRow)
        cue:SetSize(inRow and E.INSTALL_CUE.strip or E.INSTALL_CUE.size, E.INSTALL_CUE.size)
        -- 0.14.30: the tray row is smaller and higher in the Minimal style.
        local tray = E.TrayScale()
        local size = p.scale*tray
        cue:SetScale(size); cue:ClearAllPoints()
        cue:SetPoint("CENTER", UIParent, "CENTER", p.x/size + x, p.y/size + E.TrayY()/tray)
        if variant then
            local c, half, gap = E.INSTALL_CUE, E.ROW_SEAL/2, 4
            cue:ClearAllPoints()
            if variant == "Column" then
                cue:SetSize(c.size, c.strip)
                cue:SetPoint("TOP", UIParent, "CENTER", p.x/size, p.y/size + (13 - half - gap)/tray)
            else
                cue:SetSize(c.strip, c.size)
                cue:SetPoint("LEFT", UIParent, "CENTER", p.x/size + (half + gap)/tray, p.y/size + 13/tray)
            end
        end
        E.installCueInRow = inRow == true
    end
    cue:SetShown(show == true)
    -- The row icon's trigger reads NeedsAuras(): tell ForeverAuras when it flips.
    if before ~= E.NeedsAuras() and api and api.ScanEvents then api.ScanEvents("FOREVERHUD_UPDATE") end
    -- While shown, look again now and then, so an import made in /fa clears it.
    if show and not cueTimer and C_Timer and C_Timer.NewTimer then
        cueTimer = C_Timer.NewTimer(E.INSTALL_CUE.recheck, function() cueTimer = nil; E.RefreshInstallCue("light") end)
    end
end
function E.StopInstallCue()
    if cueTimer then cueTimer:Cancel(); cueTimer = nil end
    cue:Hide()
end
cue:SetScript("OnClick", function()
    if E.InCombat() then return end
    E.InstallBundled()
    E.RefreshInstallCue(true)
end)
cue:SetScript("OnEnter", function()
    GameTooltip:SetOwner(cue, "ANCHOR_RIGHT")
    GameTooltip:SetText(E.L("ForeverHUD auras need installing or updating"))
    for _, line in ipairs(E.cueProblems or {}) do GameTooltip:AddLine(line, 1, 0.82, 0, true) end
    GameTooltip:AddLine(E.L("Click to install or update. In the window, choose Update Auras."), 0.6, 0.9, 0.6, true)
    GameTooltip:Show()
end)
cue:SetScript("OnLeave", function() GameTooltip:Hide() end)
local hoverTimer
local function stopHover()
    if hoverTimer then hoverTimer:Cancel(); hoverTimer = nil end
end
-- 0.9.4 hover peek: hovering the folded seal out of combat shows the whole
-- HUD as a faint ghost, inviting a click; leaving folds it straight back.
-- Only the companion's root alpha changes, outside combat lockdown.
E.PEEK_ALPHA = 0.35
local function rootAlpha()
    local p = E.Profile()
    if not p then return end
    local alpha = p.opacity * E.AlphaFactor()
    for _, region in ipairs(rootRegions()) do
        if region.SetRegionAlpha then region:SetRegionAlpha(alpha) end
    end
end
E.RootAlpha = rootAlpha
function E.SetPeek(on)
    on = on == true
    if on == (E.peeking == true) then return end
    -- 0.14.20 (user: "it shouldn't expand when mouse over if it stay folded").
    local p = E.Profile()
    -- 0.14.31: nor with the seal in an older class group's centred row, where
    -- the button cannot follow it.
    if on and (E.InCombat() or not E.state or E.state.open or not E.state.world or (p and p.stayFolded)
        or (E.HasRowSeal() and not E.TrayVariant())) then return end
    E.peeking = on or nil
    rootAlpha()
    -- Peek opens like an inspection; leaving closes at once (no 5 s hold).
    if E.state then E.state.Update(false, not on) end
end
function E.Hover(value)
    stopHover()
    local p=E.Profile()
    if not p or not p.enabled or (E.state and not E.state.world) then E.hovering=false;E.SetPeek(false);return end
    if value then
        E.hovering = true; E.SetPeek(true); E.Notify()
    elseif C_Timer and C_Timer.NewTimer then
        -- A short grace period lets the cursor move from the seal to its row.
        hoverTimer = C_Timer.NewTimer(0.7, function()
            E.hovering = false; hoverTimer = nil; E.SetPeek(false); E.Notify()
        end)
    else E.hovering = false; E.SetPeek(false); E.Notify() end
end
function E.ClearInteraction()
    stopHover();E.StopDrag(false);E.hovering,E.utilityPinned=false,false
    E.SetPeek(false)
end
-- 0.14.21: with Stay folded the seal does not expand; a click says so once
-- on screen, and hovering shows the same hint.
-- 0.14.23 (user: "make an option can be easier stay folded or expanded?"):
-- Shift-click on the seal (or /fhud fold) switches Stay folded on or off.
E.STAY_FOLDED_HINT = "Stay folded is on, so the HUD does not expand. Shift-click the seal to let it expand."
E.FOLDED_INTRO = "The HUD stays folded in combat. Shift-click the seal, or type /fhud fold, to let it expand."
local function hint(text)
    E.lastHint = text
    if UIErrorsFrame and UIErrorsFrame.AddMessage then UIErrorsFrame:AddMessage(text, 1, 0.82, 0) end
end
function E.StayFoldedHint() hint(E.L(E.STAY_FOLDED_HINT)) end
-- 0.14.23 (user: "give hint to user it can be expanded"): once per session,
-- when the HUD first starts folded, a chat line says how to let it expand.
function E.FoldedIntro()
    local p = E.Profile()
    if E.introShown or not p or not p.stayFolded then return end
    E.introShown = true
    print("|cffb48cffForeverHUD|r: " .. E.L(E.FOLDED_INTRO))
end
function E.ToggleStayFolded()
    local p = E.Profile()
    if not p then return end
    local queued = E.queued and E.queued.stayFolded
    local current = p.stayFolded
    if queued ~= nil then current = queued end
    local value = not current
    E.Set("stayFolded", value)
    if E.RefreshOptions then E.RefreshOptions() end
    local text = E.L(value and "Stay folded on: the HUD stays folded in combat." or "Stay folded off: the HUD expands in combat again.")
    if E.InCombat() then text = text .. " " .. E.L("Changes apply after combat.") end
    hint(text)
    return value
end
handle:SetScript("OnEnter", function()
    E.Hover(true)
    local p = E.Profile()
    if p and p.stayFolded and E.state and not E.state.open then
        GameTooltip:SetOwner(handle, "ANCHOR_TOP")
        GameTooltip:SetText(E.L("Stay folded"))
        GameTooltip:AddLine(E.L(E.STAY_FOLDED_HINT), 1, 0.82, 0, true)
        GameTooltip:AddLine(E.L("Right-click for settings."), 1, 1, 1, true)
        GameTooltip:AddLine(E.L("Ctrl-drag to move."), 1, 1, 1, true)
        GameTooltip:Show()
    elseif p and not p.locked then
        GameTooltip:SetOwner(handle, "ANCHOR_TOP")
        GameTooltip:SetText(E.L("Left-click to expand or fold. Right-click for settings."))
        GameTooltip:AddLine(E.L("Shift-click: Stay folded on or off."), 1, 1, 1, true)
        GameTooltip:AddLine(E.L("Ctrl-drag to move."), 1, 1, 1, true)
        GameTooltip:Show()
    end
end)
handle:SetScript("OnLeave", function() E.Hover(false); GameTooltip:Hide() end)
-- 0.14.24 (user: "can we make ctrl+click is movable?"): holding Ctrl, the
-- seal drags the HUD even while the position is locked; a Ctrl-click without
-- a drag does nothing.
local function ctrl() return IsControlKeyDown ~= nil and IsControlKeyDown() == true end
handle:SetScript("OnClick", function(_, button)
    if ctrl() then return end
    if IsShiftKeyDown and IsShiftKeyDown() then
        E.ToggleStayFolded()
        GameTooltip:Hide()
        E.Notify()
    elseif button == "RightButton" then
        if E.ToggleOptions then E.ToggleOptions() end
    else
        local opened
        if E.peeking and E.state then
            -- Clicking the ghost opens the HUD for real, at full opacity.
            E.peeking = nil; rootAlpha()
            E.state.manualFold = false; E.state.inspected = true; E.state.Update(false)
            opened = true
        else opened=E.state and E.state.ToggleInspect() end
        if opened==nil then E.utilityPinned=not E.utilityPinned else E.utilityPinned=opened end
        E.Notify()
    end
end)
handle:SetScript("OnDragStart", function()
    local p = E.Profile()
    if not p or (p.locked and not ctrl()) or E.InCombat() then return end
    GameTooltip:Hide()
    -- Move a UIParent-owned proxy, so FA's parented native widgets stay still
    -- until the drag ends and the saved layout is applied once.
    if not E.drag then
        E.drag = CreateFrame("Frame", nil, UIParent, "BackdropTemplate")
        E.drag:SetSize(68, 68); E.drag:SetMovable(true); E.drag:SetClampedToScreen(true)
        E.drag:SetBackdrop({bgFile="Interface\\Buttons\\WHITE8X8", edgeFile="Interface\\Buttons\\WHITE8X8", edgeSize=1})
        E.drag:SetBackdropColor(0.1, 0.06, 0.2, 0.85); E.drag:SetBackdropBorderColor(0.7, 0.5, 1, 1)
    end
    E.drag:ClearAllPoints(); E.drag:SetPoint("CENTER", UIParent, "CENTER", p.x, p.y)
    E.drag:Show(); E.drag:StartMoving()
end)
function E.StopDrag(save)
    if not E.drag or not E.drag:IsShown() then return end
    E.drag:StopMovingOrSizing()
    local x, y = E.drag:GetCenter()
    E.drag:Hide()
    if not save or E.InCombat() or not readable(x) or not readable(y) then return end
    local cx, cy = UIParent:GetCenter()
    if not readable(cx) or not readable(cy) or not x or not y or not cx or not cy then return end
    E.Set("x", math.floor(x-cx+0.5)); E.Set("y", math.floor(y-cy+0.5))
    if E.RefreshOptions then E.RefreshOptions() end
end
handle:SetScript("OnDragStop", function() E.StopDrag(true) end)
function E.Shutdown()
    if E.bindTimer then E.bindTimer:Cancel();E.bindTimer=nil end
    stopHover(); E.StopDrag(false)
    if E.discovery then E.discovery.Stop() end
    if E.state then E.state.Stop() end
    if E.StopPresentation then E.StopPresentation() end
    if E.StopCasting then E.StopCasting() end
    if E.StopFX then E.StopFX() end
    if E.StopAlerts then E.StopAlerts() end
    E.hovering, E.utilityPinned = false, false
    handle:Hide()
    E.StopInstallCue()
    local api = E.API()
    if api and api.SetLoadFlag then
        api.SetLoadFlag('FOREVERHUD_WARRIOR_pet_offhand',false)
        for class in pairs(E.classNames) do
            api.SetLoadFlag("FOREVERHUD_"..class.."_base", false)
            for _, module in ipairs(E.modules) do api.SetLoadFlag("FOREVERHUD_"..class.."_"..module[1], false) end
            api.SetLoadFlag('FOREVERHUD_'..class..'_fx_power',false)
        end
        api.SetLoadFlag("FOREVERHUD_CORE_base", false)
        for _, module in ipairs(E.modules) do api.SetLoadFlag("FOREVERHUD_CORE_"..module[1], false) end
    end
end
events:RegisterEvent("ADDON_LOADED")
events:RegisterEvent("PLAYER_LOGIN")
events:RegisterEvent("PLAYER_ENTERING_WORLD")
events:RegisterEvent("PLAYER_LEAVING_WORLD")
events:RegisterEvent("PLAYER_REGEN_DISABLED")
events:RegisterEvent("PLAYER_REGEN_ENABLED")
events:SetScript("OnEvent", function(_, event, addon)
    if event == "ADDON_LOADED" then
        if addon ~= "ForeverHUD" then return end
        E.InitDB(); events:UnregisterEvent("ADDON_LOADED")
        -- Before FA's login announcement, so /fa lists the bundled import.
        E.RegisterBundledImport()
    elseif event == "PLAYER_LEAVING_WORLD" then E.Shutdown(); return
    elseif event == "PLAYER_REGEN_DISABLED" then
        E.StopDrag(false)
        -- Combat starts just before lockdown: go to full opacity now (from a
        -- hover ghost or the faint targeted state).
        E.combatEdge = true; E.peeking = nil; rootAlpha()
    elseif event == "PLAYER_REGEN_ENABLED" then
        E.combatEdge = nil
        local p = E.Profile()
        if p and E.queued then
            for key, value in pairs(E.queued) do p[key] = value end
            fill(p); E.queued = nil
        end
        E.ApplyLayout()
        if E.discovery then
            if p and p.enabled then E.discovery.Start() else E.discovery.Stop() end
        end
        if E.state then
            if p and p.enabled then E.state.Update(false) else E.state.Stop() end
        end
        if p and not p.enabled then E.ClearInteraction() end
        if E.RefreshOptions then E.RefreshOptions() end
    else
        E.InitDB(); E.ApplyLayout()
        if E.discovery then E.discovery.Start() end
        if E.state then E.state.Start() end
        if event == "PLAYER_ENTERING_WORLD" then E.RegisterBundledImport(); E.CheckDetached(); E.CheckLegacy(); E.CheckOldLayout(); E.CheckAuras(); E.cueProblems = nil end
    end
    E.Notify()
end)
