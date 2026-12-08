#!/usr/bin/env python3
"""Build combined and per-class ForeverAuras imports with the companion ZIP."""
import argparse
import copy
import hashlib
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from catalog import (CLASSES, candidates, RANKS, PLANS, SCHOOLS, PREPARATION, EFFECTS, ALERTS, UPKEEP, SOLO_UPKEEP, weapon_enchants, PET_REMINDER,
    HEATING_UP, FINGERS_OF_FROST, MISSILE_BARRAGE, MAELSTROM_WEAPON,
    HEALTH_COLOR, PET_HEALTH_COLOR, UNKNOWN_RESOURCE_COLOR, RESOURCE_STYLES)

VERSION = "0.14.43"
TITLE = "ForeverHUD"
MEDIA = "Interface\\AddOns\\ForeverHUD\\Media\\"
EVENTS = "PLAYER_ENTERING_WORLD PLAYER_REGEN_DISABLED PLAYER_REGEN_ENABLED PLAYER_TARGET_CHANGED UPDATE_SHAPESHIFT_FORM FOREVERHUD_UPDATE FA_OPTIONS_CLOSED"
# Must equal E.importAPI in src/ForeverHUD/Core.lua (checked by scripts/check.py).
IMPORT_API = 2
# Must equal the TOC "## Interface:" value (checked by scripts/check.py).
TOC_VERSION = 16001
# Companion install/update: ForeverAuras reads "wago.io/<slug>/<build>" from a
# display's url and offers an update when an addon registers a higher build for
# that slug. Nothing is fetched online; the URL is only a version tag.
BUILD = sum(int(part)*scale for part,scale in zip(VERSION.split('.'),(10000,100,1)))
# The shared Core import: displays every class uses, loaded for all classes
# and gated on the current class at runtime. Class imports hold the rest.
CORE = "CORE"
CORE_ID = TITLE+" | Core"
# Art draws in LOW strata so Core bars (inherited MEDIUM) stay above it even
# though the two imports are separate roots with independent frame levels.
ART_STRATA = 3
def update_slug(owner): return 'forever-hud-'+owner.lower()
def update_url(owner): return f'https://wago.io/{update_slug(owner)}/{BUILD}'
def root_id(owner): return CORE_ID if owner==CORE else TITLE+' | '+CLASSES[owner]['name']
def owner_of(display):
    """The import that owns a display: CORE or a class token."""
    load=display['load']
    return CORE if load.get('loadFlag','').startswith('FOREVERHUD_CORE_') else load['class']['single']
# Ability wings sit above the DoT row, clear of the frame's top rim.
PRIMARY_Y = 80
# Target-effects (DoT) row seated on the frame directly over the Health bar
# (x -228..-48): the first slot sits at the bar's seal end, later slots run
# left along the bar.
DOT_ROW_Y = 40
DOT_SIZE = 28
DOT_STEP = 30
DOT_ROW_END = -60
# Mirror row seated over the resource bar (x 48..228) for the player's own
# buffs, Battle Shout reminders and weapon coatings: non-damage sits right.
BUFF_ROW_START = 60
# 0.7: rows are centred on their own bar and grow both ways. Bars sit at x=±138.
BAR_X = 138
# 0.12: one spine. Every row starts at the seal and grows outward: left rows
# end 4 px outside the Health bar's inner end (-48), right rows mirror it.
SEAL_EDGE = 52
SPINE_LEFT = dict(blizzardFlow=True, blizzardFlowGrowth='LEFT', blizzardFlowSpacing=2)
SPINE_RIGHT = dict(blizzardFlow=True, blizzardFlowGrowth='RIGHT', blizzardFlowSpacing=2)
# 0.12.1: drawn shelves (media 'shelf', a stand-in for the painted
# rail-groove art). 0.12.0's dark groove slabs showed even over empty rows
# and covered the rim art; now a thin class-coloured line runs under each
# row that floats above the frame (left: suggestions, right: the utility
# wing), bright at the seal and fading outward, shown only in combat.
GROOVE_W = 184
GROOVE_X = SEAL_EDGE - 2 + GROOVE_W // 2
# Pale ice-white, translucent so the health fill under a shield still reads.
ABSORB_COLOR = (0.82, 0.93, 1.0, 0.6)
SHELF_Y = 54   # its 8 px box tops out at 58, the suggestion row's bottom edge
# ForeverAuras Modern Aura Group: a normal group whose Aura (Modern) children
# are chained by the client and kept centred with half-size shadows, so the
# row re-centres in combat without any Lua reading aura state.
# 0.9 spell suggestions, highest priority first. Since 0.9.6 they sit on the
# damage side, centred over Health, directly above the DoT row (top y=54).
# 0.9.7: they stay there; for classes with suggestions the companion lifts
# the left cooldown wing (40 px icons at PRIMARY_Y) by WING_LIFT so it
# clears them (Selection.lua, S.WING_LIFT).
# 0.14.9 (user: "all stacking together"): 8 px between stacked rows, not 4;
# the icon frames reach past each icon, so 4 px read as touching.
SUGGEST_SIZE = 32
ROW_GAP = 8
SUGGEST_Y = DOT_ROW_Y + DOT_SIZE // 2 + ROW_GAP + SUGGEST_SIZE // 2
WING_LIFT = SUGGEST_Y + SUGGEST_SIZE // 2 + ROW_GAP + 40 // 2 - PRIMARY_Y
SUGGEST_STEP = 36
# 0.11: the rotation row is a Modern Aura Group growing LEFT from the seal:
# whatever shows closes up with no gaps, and the slot nearest the seal is
# always the top action. ForeverAuras starts a LEFT row at the first
# display's right edge, so the group sits half an icon in from that edge.
SUGGEST_LEAD_EDGE = -SEAL_EDGE   # 4 px outside the Health bar's inner end (-48)
SUGGEST_SPACING = 4
SUGGEST_ROW_X = SUGGEST_LEAD_EDGE - SUGGEST_SIZE // 2
SUGGEST_FLOW = dict(blizzardFlow=True, blizzardFlowGrowth='LEFT', blizzardFlowSpacing=SUGGEST_SPACING)
# Five actions fill the Health bar exactly (5*32 + 4*4 = 176 of 180 px).
SUGGEST_MAX = 5
# 0.13.1: the rotation row over the DoTs (and the execute cue at its end) is
# drawn at 70% opacity, so it reads as advice and doesn't cover the frame.
# The mana and pet cues under their bars stay fully opaque.
SUGGEST_ALPHA = 0.7
# 0.13.4 ("a bit more flashing, inviting people to click"): every suggestion
# wears the game's Action Button Glow, the gold "press me" border with
# crawling ants. Native on Aura (Modern) icons, mirrored onto the stand-ins
# of ordinary icons in the row, and ordinary on the cues.
SUGGEST_GLOW = dict(type='subglow', glow=True, glowType='buttonOverlay', useGlowColor=False,
    glowColor=[1, 1, 1, 1], glowLines=8, glowFrequency=0.25, glowLength=10, glowThickness=1,
    glowScale=1, glowBorder=False, glowXOffset=0, glowYOffset=0, glowDuration=1)
# Threshold cues can't join the row (they're shown at zero opacity until the
# curve fires, so they'd hold a slot). They sit beside the bar they're about:
# mana under the Mana bar's outer end, pet under the Pet bar's, and a target
# execute cue in a fixed slot at the far end of the rotation row.
CUE_SIZE = 22
# 0.13.21 (user: "recommendation for pet healing is too close and overlapping
# with frame"): with its painted frame (8 px past the icon) a cue at
# (-218, -28) covered the Pet bar's end and its label. The frame's outer box
# now starts just past the bar's outer end (+-228) and below the bar row
# (bottom -16.5): centre 18 px further out and 8 px lower.
MANA_CUE = (246, -36)
PET_CUE = (-246, -36)
EXECUTE_CUE = (-228 + SUGGEST_SIZE // 2, SUGGEST_Y)
# 0.10: one priority list per spec (the companion's detected or chosen
# school), plus 'Leveling' for no talent points. Highest priority first.
# Rule kinds, each a single native check:
#   curve   - a player/pet/target health or power curve at or under a value
#   missing - your debuff is missing from the hostile target
#   buff    - your own buff is missing (in combat with a hostile target)
#   active  - a proc/buff aura of yours is up
#   ready   - the spell is usable now (native Action Usable)
# Every rule loads only once its spell (or talent) is learned, so an ID the
# client doesn't know never shows. IDs come from src/catalog.py where listed.
def curve(name,known,icon,at,unit='player',event='Power',powertype=None):
    variable='percentpower' if event=='Power' else 'percenthealth'
    return dict(kind='curve',name=name,event=event,unit=unit,variable=variable,at=at,known=known,icon=icon,powertype=powertype)
# talent/cast/icon: a debuff applied by another spell (Demonic Brand comes
# from Searing Pain) loads once the talent and the cast spell are learned and
# shows the spell to press, not the debuff.
def missing(name,seed,talent=None,cast=None,icon=None): return dict(kind='missing',name=name,seed=seed,talent=talent,cast=cast,icon=icon)
def buff(name,seed): return dict(kind='buff',name=name,seed=seed)
# seed: one aura ID or every ID that shares the aura's name. stacks: show only
# at that many stacks or more (native Stack Count gate). No rule sets stacks
# yet: ForeverAuras needs C_AuraContainerUtil.ProcessCustomAuraButtonApplicationBarOptions
# for it, and whether the live client has that is read by /fhud dump first.
# Heating Up pays off at 3 stacks and Maelstrom Weapon at 5.
def active(name,seed,talent=None,stacks=None): return dict(kind='active',name=name,seed=seed,talent=talent,stacks=stacks,reactive=True)
def ready(name,seed,reactive=False): return dict(kind='ready',name=name,seed=seed,reactive=reactive)
# 0.13.6: a condition-triggered spell leads its list. 'Reactive' rules are a
# proc aura being up (every `active` rule) and a strike that is only usable
# once something happened (`react`: a dodge, a parry, a low-health target, a
# talent's window). The lists are sorted below, reactive first, so the slot
# next to the seal is always the thing that just lit up.
def react(name,seed): return ready(name,seed,True)
LIFE_TAP=curve('Life Tap',1454,'Spell_Shadow_BurningSpirit',30)
HEALTH_FUNNEL=curve('Health Funnel',755,'Spell_Shadow_LifeDrain',35,'pet','Health')
EVOCATION=curve('Evocation',12051,'Spell_Nature_Purge',20)
# Druids shapeshift into energy/rage forms, so Innervate tests mana explicitly.
INNERVATE=curve('Innervate',29166,'Spell_Nature_Lightning',30,powertype=0)
MEND_PET=curve('Mend Pet',136,'Ability_Hunter_MendPet',40,'pet','Health')
HUNTERS=[missing("Hunter's Mark",1130),missing('Serpent Sting',1978)]
OVERPOWER=react('Overpower',7384);REVENGE=react('Revenge',6572)
EXECUTE=react('Execute',5308);VICTORY_RUSH=react('Victory Rush',402927)
MONGOOSE=react('Mongoose Bite',1495);HAMMER=react('Hammer of Wrath',24275)
# Arcane Concentration (talent ranks) gives the Mage's Clearcasting.
MAGE_CLEARCAST=active('Clearcasting',12536,[11213])
# 0.13.22: Demonic Brand (talent 1293695) marks the target when Searing Pain
# hits; the first /fhud dump links its target debuff as 1293696. User: "Demonic
# brand is not up ... you should recommend this spell (searing pain?)".
SOUL_LINK=[19028,25228]
# 0.14.8 (user: "I am missing this buff, why I don't see it from
# notification"): Demonic Sacrifice (18788) grants one of four buffs, linked to
# it by the client's own CDM TrackedBuff entry (18792, 18789, 18790, 18791 in
# the user's /fhud dump). The reminder loads once 18788 is learned.
DEMONIC_SACRIFICE=18788
SACRIFICE_BUFFS=[18789,18790,18791,18792]
BRAND=missing('Searing Pain',1293696,talent=[1293695],cast=5676,icon='Spell_Fire_SoulBurn')
SUGGESTIONS = {
    'WARLOCK': {
        # 0.9 list, kept with its display IDs for characters without talents.
        'Leveling':[LIFE_TAP,missing('Corruption',172),missing('Immolate',348),
            active('Shadow Trance',17941,[18094]),HEALTH_FUNNEL],
        # 0.13.23: the research lists (reports/WoW Forever rotation engine
        # research.md). Each added rule is a single native check on an ID from
        # the client's name table or a guide, and loads only once learned.
        # Five action slots per list, so Brand stays with Demonology.
        'Affliction':[LIFE_TAP,missing('Corruption',172),missing('Bane of Agony',980),
            missing('Siphon Life',18265),active('Shadow Trance',17941,[18094]),ready('Amplify Curse',18288)],
        # Brand leads the DoTs: the pet spends it in about 6 s.
        'Demonology':[LIFE_TAP,BRAND,missing('Corruption',172),missing('Immolate',348),
            missing('Bane of Agony',980),HEALTH_FUNNEL],
        # 0.13.9: Shadowburn is a 15 s cooldown nuke on Forever, not an execute,
        # so it is a plain usable rule. Backlash is in no Forever spell list.
        'Destruction':[LIFE_TAP,react('Conflagrate',1293817),missing('Immolate',348),missing('Bane of Agony',980),
            missing('Corruption',172),ready('Shadowburn',17877)],
    },
    'MAGE': {
        'Arcane':[EVOCATION,active('Missile Barrage',MISSILE_BARRAGE),MAGE_CLEARCAST,ready('Arcane Power',12042)],
        'Fire':[EVOCATION,missing('Improved Scorch',22959),active('Heating Up',HEATING_UP),ready('Combustion',11129)],
        'Frost':[EVOCATION,active('Fingers of Frost',FINGERS_OF_FROST)],
    },
    'PRIEST': {
        # 0.13.9: Surge of Light has no talent node on Forever.
        'Discipline':[ready('Penance',402174),ready('Inner Focus',14751),ready('Power Infusion',10060)],
        'Holy':[ready('Prayer of Mending',401859),ready('Inner Focus',14751)],
        'Shadow':[buff('Shadowform',15473),missing('Shadow Word: Pain',589),missing('Vampiric Embrace',15286),
            missing('Devouring Plague',2944),ready('Mind Blast',8092)],
    },
    'ROGUE': {
        'Assassination':[buff('Slice and Dice',5171),missing('Rupture',1943),ready('Cold Blood',14177)],
        'Combat':[react('Riposte',14251),buff('Slice and Dice',5171),missing('Rupture',1943),ready('Blade Flurry',13877)],
        'Subtlety':[buff('Slice and Dice',5171),missing('Hemorrhage',16511),ready('Death Mark',1316709)],
    },
    'DRUID': {
        'Balance':[INNERVATE,missing('Moonfire',8921),missing('Insect Swarm',5570),missing('Faerie Fire',770),active('Clearcasting',16870)],
        'Feral':[missing('Faerie Fire',770),missing('Rake',1822),missing('Rip',1079),active('Clearcasting',16870),
            ready('Shifting Power',1322605)],
        'Restoration':[INNERVATE,active('Clearcasting',16870),ready('Swiftmend',18562),ready("Nature's Swiftness",17116),
            ready('Wild Growth',408120)],
    },
    'HUNTER': {
        'Beast Mastery':[MONGOOSE]+HUNTERS+[ready('Bestial Wrath',19574),ready('Rapid Fire',3045),MEND_PET],
        'Marksmanship':[MONGOOSE]+HUNTERS+[ready('Sniper Shot',1310687),ready('Rapid Fire',3045),MEND_PET],
        'Survival':[react('Counterattack',19306),MONGOOSE]+HUNTERS+[ready('Strider Kick',1317257),MEND_PET],
    },
    'SHAMAN': {
        'Elemental':[missing('Flame Shock',8050),buff('Lightning Shield',324)],
        'Enhancement':[buff('Lightning Shield',324),active('Maelstrom Weapon',MAELSTROM_WEAPON),ready('Stormstrike',17364),
            missing('Flame Shock',8050),ready('Rage of the Farseer',425336)],
        'Restoration':[curve('Mana Tide Totem',16190,'Spell_Frost_SummonWaterElemental',30),ready('Riptide',408521),
            ready("Nature's Swiftness",16188)],
    },
    'PALADIN': {
        # 0.13.9: no Forever guide uses Hammer of Wrath for Holy or Protection.
        'Holy':[ready('Holy Shock',1311606),ready("Light's Vigil",1310911)],
        # Holy Strike is trained at level 6 and in every Paladin priority list.
        'Protection':[buff('Holy Shield',20925),ready('Judgement',20271),ready('Swift Judgement',1310994),
            ready('Holy Strike',679),ready('Consecration',26573)],
        'Retribution':[HAMMER,ready('Judgement',20271),ready('Holy Strike',679),ready('Consecration',26573)],
    },
    # 0.13.6: the reactive strikes (Overpower, Revenge, Execute, Victory Rush)
    # are suggestions, in the row with the "press me" glow, instead of small
    # unlit icons under the Health bar (user: no prompt when Overpower comes
    # up). 'Leveling' covers a Warrior without talents. Rend and Battle Shout
    # keep their own reminders.
    'WARRIOR': {
        'Leveling':[OVERPOWER,REVENGE,EXECUTE,VICTORY_RUSH],
        'Arms':[OVERPOWER,EXECUTE,ready('Mortal Strike',12294),VICTORY_RUSH,ready('Spearing Strike',1310222)],
        'Fury':[EXECUTE,ready('Bloodthirst',23881),ready('Whirlwind',1680),OVERPOWER,VICTORY_RUSH],
        # 0.13.23: the tank keeps Thunder Clap and Demoralizing Shout on the
        # target; Overpower and Execute leave this list for the five slots.
        'Protection':[REVENGE,VICTORY_RUSH,missing('Thunder Clap',6343),missing('Demoralizing Shout',1160),
            ready('Shield Slam',23922)],
    },
}
# Reactive rules first, otherwise the written order (a stable sort).
for _lists in SUGGESTIONS.values():
    for _spec in _lists: _lists[_spec]=sorted(_lists[_spec],key=lambda rule:not rule.get('reactive'))
# 0.8 retracted mode: larger seal and the tray under it.
# 0.13.2: 10% smaller (was 132), user request with a folded screenshot.
# 0.13.6: another 10% (was 118). Spell and tray icons keep their sizes.
RETRACTED_SEAL = 106
# 0.14.26 target distance on the seal: (spell reach, danger distance) in yards
# per ranged class. Danger is melee (5), or the Hunter's dead zone (8).
RANGE_CLASSES = {'HUNTER':(35,8),'WARLOCK':(30,5),'MAGE':(30,5),'PRIEST':(30,5),'DRUID':(30,5),'SHAMAN':(30,5)}
RANGE_CLOSE = 20
RANGE_DROP = 31
RANGE_SAFE_COLOR = '#8CF07A'
RANGE_CLOSE_COLOR = '#FFA640'
RANGE_DANGER_COLOR = '#FF4D4D'
RANGE_FAR_COLOR = '#9A9A9A'
RANGE_HELLFIRE = 10
RANGE_HELLFIRE_COLOR = '#B57CFF'
TRAY_ICON = 34
# 0.14.31: the Cozy Sleeping Bag's Well-Rested buff (experience bonus below
# level 60). Same IDs as E.SLEEPING_BAG in Core.lua.
SLEEPING_BAG_BUFF = 429959
SLEEPING_BAG_ITEM = 211527
ROW_SEAL_ZOOM = 0.12
# 0.14.36 (user: "class icon is too small"): the unframed crest is drawn
# larger than the framed icons beside it, so it reads as the same weight.
# Same value as E.ROW_SEAL in Core.lua.
ROW_SEAL = 52
# The crest texture overhangs the seal's long side by this much, which draws
# the art (about 88% of the texture) at ROW_SEAL.
ROW_SEAL_PAD = 3
# The native aura buttons' dark inner ring, copied on the ordinary tray icon.
TRAY_RING = 3
TRAY_RING_COLOR = [0.04, 0.03, 0.06, 1]
# Frame outset on the tray counter, matching the native buttons' tight frame,
# and the tray row's gap so neighbouring frames don't overlap.
TRAY_FRAME_OUTSET = 3
TRAY_SPACING = 8
# Keeps the 4 px gap under the folded seal (centre y=13): 13-53-4-17 = -61.
# Core.lua E.INSTALL_CUE.y repeats this value (checked by tests/test_pack.py).
TRAY_ROW1_Y = 13 - RETRACTED_SEAL // 2 - 4 - TRAY_ICON // 2
# 0.13.1: a missing upkeep buff breathes, so it catches the eye without
# flashing. ForeverAuras' native Pulse (Aura Main) fades the icon to 40% and
# back in a loop; the Missing look plays it whenever the icon is shown.
INSTALL_ICON = 'Interface\\Icons\\Trade_Engineering'   # same as E.INSTALL_CUE.icon in Core.lua
BREATHE = dict(type='pulse', duration=1.6)
# 0.13.4 ("a bit more visible"): a gentle gold Pixel glow joins the breath,
# six thin lines circling the icon once every five seconds. ForeverAuras draws
# Glow elements on the Missing look too (SecretAuraGlow.lua).
# 0.14.43 (user: "a bit more noticable alert for buffs like thorns?"): the
# breath quickens from 2.4 s to 1.6 s, and the glow goes from six thin lines
# every five seconds to eight thick, brighter lines every two, set 2 px out.
MISSING_GLOW = dict(type='subglow', glow=True, glowType='Pixel', useGlowColor=True,
    glowColor=[1, 0.78, 0.15, 1], glowLines=8, glowFrequency=0.5, glowLength=10,
    glowThickness=3, glowScale=1, glowBorder=False, glowXOffset=2, glowYOffset=2, glowDuration=1)
# 0.14.2: the low-health flash on the Health bar (see generate()). Off until
# the condition turns it on; fast, thick red lines so it reads as an alarm.
LOW_HEALTH = 30
# 0.14.6 (user: "design a 2nd style of frame like diablo, with globe types"):
# the Globes frame style. Health and resource fill round globes either side
# of a painted band; the seal, suggestions, cooldown wings and aura rows stay
# between them. GLOBE_SIZE is the painted ring; the liquid fills its opening
# (65% of the ring canvas, measured on the keyed master, with a little
# overlap under the ring). Outer cooldown icons end at x=+-233, inside the
# ring's inner edge (GLOBE_X - GLOBE_SIZE/2).
# 0.14.9 (user: "looks ugly", then "Slim dark rail"): a slim ring (its
# opening is 91% of the trimmed canvas) holds a much larger liquid, and a thin
# rail (globe-band, 4:1 canvas, the rail ~1/29 of its length) joins the
# globes behind the seal, its end caps tucked under the rings.
# 0.14.10 (user: "just make it like latest diablo"): the action-RPG layout.
# The globes sit at the ends of one skill bar: the companion lowers both
# cooldown wings onto the rail at GLOBE_Y (Selection.lua, S.GLOBE_Y), auras
# and suggestions stay above it. The globes moved out to +-400 so the bar
# (x up to +-233) and the upkeep row (from x=286) sit between them.
# 0.14.11 (user: "it's too long"): smaller globes (130) closer in (+-305),
# about 22% narrower overall; four 40 px spells per side (to x=+-233) still
# clear each ring, and the upkeep row moves above the resource globe
# (GLOBE_MAINT, moved by the companion out of combat).
# 0.14.15 (user: "can width a bit shorter between both globe?"): globes at
# +-285 and 120 px (110 px liquid): 450 px between the rings instead of 480.
# A fourth spell per side (to x=+-233) meets the liquid edge (+-230).
# 0.14.17 (user: "make it a bit shorter? Maybe 20%", then "Seal above the
# rail"): globes at +-240, 360 px between the rings instead of 450. In the
# Globes style the companion lifts the class seal off the rail (GLOBE_SEAL_Y,
# its bottom 4 px over the 40 px spells) and the wings close in on the centre
# (inner edges +-4, GLOBE_WING_SHIFT), so four 40 px spells per side end at
# x=+-185, the liquid edge.
GLOBE_X = 240
GLOBE_Y = 0
GLOBE_SIZE = 120
GLOBE_FILL = 110
GLOBE_WING_SHIFT = SEAL_EDGE - 4
GLOBE_SEAL_Y = GLOBE_Y + 40 // 2 + 4 + 104 // 2
# The rail's end caps tuck 11 px under each ring; the art keeps its 4:1 canvas.
GLOBE_BAND = (2 * (GLOBE_X - GLOBE_SIZE // 2 + 11), (GLOBE_X - GLOBE_SIZE // 2 + 11) // 2)
# FA scales progress-texture coordinates by sqrt(2) and divides by 1+crop
# (TextureCoords.lua, ProgressTexture.lua SetCropX), so its default 0.41 shows
# the whole texture. 0.14.6 used 1, which showed only the middle 71% of the
# liquid: a square of swirl with no round edge, seen in game in 0.14.9.
GLOBE_CROP = 0.41
# 0.14.9 (user: "hard to see with background"): the shade under the bar and
# the rows above it.
# 0.14.14 (user: "can you have class related texture around globe?"): a
# painted class ornament (globe-ornament-<class>) behind each globe, 180 px:
# its opening hides under the liquid and about 25 px of class art shows round
# the ring. The resource side is the same art mirrored. The Soul Shards text
# and the upkeep row sit just outside it.
GLOBE_ORNAMENT = 166
GLOBE_SHADE = (2 * GLOBE_X - 10, 230)
GLOBE_SHADE_Y = 55
# Soul Shards text sits under the resource globe in the Globes style, like
# the pet bar under the Health globe (the companion moves it).
GLOBE_SHARDS = (GLOBE_X, GLOBE_Y - GLOBE_ORNAMENT // 2 - 10)
# 0.14.13: the pet globe (ring 60, liquid 55) sits against the Health globe's
# lower left, its centre on the 225 degree line just past the big ring
# (65 + 30 - 10 px overlap = 85 from the centre).
PET_GLOBE_SIZE = 60
PET_GLOBE_FILL = 55
PET_GLOBE_AT = (-GLOBE_X - 57, GLOBE_Y - 57)
# The upkeep reminder row (x=286, y=13 in the data, beside the resource bar)
# sits above the resource globe in the Globes style, its first 24 px icon
# 12 px over the ring.
GLOBE_MAINT = (GLOBE_X, GLOBE_Y + GLOBE_ORNAMENT // 2 + 12 + 4)
# 0.14.3: Warlocks are warned when they carry fewer than LOW_SHARDS Soul
# Shards. One native condition on the Item Count trigger's stacks.
LOW_SHARDS = 10
# 0.14.38 (user: "add warlock specific ... Soul stone not applied or not in
# CD (in case cast to someone else?), Healthstone not in inventory"): two
# Warlock reminders, module "stones".
# Soulstone: the Soulstone Resurrection buff is missing from the player
# (native Show On Missing) and the Soulstone item cooldown is ready (native
# Cooldown Progress (Item), Show On Ready), so a stone put on someone else
# keeps it quiet for its 30 minutes. The item ranks share one cooldown; the
# trigger names the first.
SOULSTONE_BUFFS = [20707, 20762, 20763, 20764, 20765, 27239]
SOULSTONE_ITEM = 5232
CREATE_SOULSTONE = 693
# Healthstone: none carried. The eighteen item IDs (six ranks, three
# Improved Healthstone variants each) are counted by the companion's
# NoHealthstone(); must equal E.HEALTHSTONES in Core.lua.
HEALTHSTONES = [5512, 19004, 19005, 5511, 19006, 19007, 5509, 19008, 19009,
    5510, 19010, 19011, 9421, 19012, 19013, 22103, 22104, 22105]
CREATE_HEALTHSTONE = 6201
LOW_SHARD_COLOR = [1, 0.25, 0.2, 1]
LOW_SHARD_GLOW = dict(type='subglow', glow=False, glowType='Pixel', useGlowColor=True,
    glowColor=[1, 0.2, 0.15, 1], glowLines=8, glowFrequency=0.35, glowLength=8,
    glowThickness=2, glowScale=1, glowBorder=False, glowXOffset=1, glowYOffset=1, glowDuration=1)
LOW_HEALTH_GLOW = dict(type='subglow', glow=False, glowType='Pixel', useGlowColor=True,
    glowColor=[1, 0.12, 0.08, 1], glowLines=12, glowFrequency=0.6, glowLength=14,
    glowThickness=3, glowScale=1, glowBorder=False, glowXOffset=3, glowYOffset=3, glowDuration=1,
    anchor_area='bar')
def breathe(d):
    d['blizzardAuraDisplay']['auraMain'] = dict(BREATHE)
    d['subRegions'].append(dict(MISSING_GLOW))
    return d
# 0.13.10: the same breath on an ordinary icon (a Weapon Enchant trigger has
# no native aura button), with the same glow. 0.13.11: a custom Main
# animation, 100% -> 40% -> 100% over 2.4 s like the native Pulse. The Pulse
# *preset* replaces the whole animation with its own 0.5 s, 50% flash
# (Animations.lua:214-215, Prototypes.lua:649-655), which is not a breath.
def breathe_plain(d):
    d['animation']['main'] = dict(type='custom', duration_type='seconds', duration=BREATHE['duration'],
        easeType='none', easeStrength=3, use_alpha=True, alpha=0.4, alphaType='alphaPulse')
    d['subRegions'].append(dict(MISSING_GLOW))
    return d
# 0.13.11 (user: "when CDM on the right side goes out, it can flash then fade
# out, such as Demonic Brand"): the native Finish animation on the Cooldown
# Manager buff icons. ForeverAuras plays it whenever an icon hides
# (RegionPrototype.lua:1543-1544): two quick dips to 20%, then a fade to
# nothing, 0.9 s in all. When the row itself is closing (fold, combat-only
# mode, HUD off) the gate is already false and the icon just goes, so only a
# buff that ends flashes.
EXPIRE_ALPHA = ('function(progress, start) '
    'if not (ForeverHUD and ForeverHUD.Gate("buffs","CORE")) then return 0 end '
    'if progress < 0.45 then return start*(0.6+0.4*math.cos(progress/0.45*4*math.pi)) end '
    'return start*(1-(progress-0.45)/0.55) end')
# 0.13.20 (user: "disappearing effect when hit count is 0 should be a bit more
# visible, maybe like explosive effect and enlarge it, to let player know you
# need to renew this"): the icon throbs with each dip, then bursts to 2.4x
# its size as it fades. Native custom Scale (Animations.lua:307-313); a
# closing row keeps its size and just goes.
EXPIRE_SCALE = ('function(progress, startX, startY, scaleX, scaleY) '
    'if not (ForeverHUD and ForeverHUD.Gate("buffs","CORE")) then return startX, startY end '
    'local s '
    'if progress < 0.45 then s = 1+0.3*math.abs(math.sin(progress/0.45*2*math.pi)) '
    'else local t=(progress-0.45)/0.55; s = 1+1.4*(1-(1-t)*(1-t)) end '
    'return startX*s, startY*s end')
EXPIRE_FLASH = dict(type='custom', duration_type='seconds', duration=1.1, easeType='none', easeStrength=3,
    use_alpha=True, alpha=0, alphaType='custom', alphaFunc=EXPIRE_ALPHA,
    use_scale=True, scalex=1, scaley=1, scaleType='custom', scaleFunc=EXPIRE_SCALE)
def tray_look(d):
    # An ordinary icon dressed like the native aura buttons beside it: the
    # dark inner ring under a tight frame, no text.
    for sub in d['subRegions']:
        if sub.get('type')=='subtext': sub['text_visible']=False
        if sub.get('type')=='subtexture': sub.update(xOffset=TRAY_FRAME_OUTSET,yOffset=TRAY_FRAME_OUTSET)
    d['subRegions'].insert(1,dict(type='subborder',border_visible=True,border_color=TRAY_RING_COLOR,
        border_edge='Square Full White',border_size=TRAY_RING,border_offset=0))
    return d
def enchant_trigger(hand,kind):
    return dict(type='item',event='Weapon Enchant',weapon=hand,enchantKind=kind,showOn='showOnMissing')
def pet_missing_trigger():
    # Tristate false: shown only while there is no living pet and not mounted.
    return dict(type='unit',event='Conditions',unit='player',use_HasPet=False,use_mounted=False)
CENTRED_FLOW = dict(blizzardFlow=True, blizzardFlowGrowth='CENTER_HORIZONTAL', blizzardFlowSpacing=2)
# 0.14.34: the Vertical style's column grows down from the class icon, which
# sits on the seal's line.
COLUMN_FLOW = dict(blizzardFlow=True, blizzardFlowGrowth='DOWN', blizzardFlowSpacing=2)
# 0.14.35: the Minimal style's line grows right from the class icon.
LINE_FLOW = dict(blizzardFlow=True, blizzardFlowGrowth='RIGHT', blizzardFlowSpacing=2)
TRAY_COLUMN_Y = 13
# Class-plan secondary rows by side: damage left, support right.
ROLE_X = {'Offense':-160,'Control':0,'Defense':160}
# Neutral Core paint until the helper applies the class colour.
CORE_ACCENT = "#B9A3E8"
SORT_CDM = 'function(a,b) return ForeverHUD and ForeverHUD.SortCDM(a,b) or false end'
# Fixed ZIP entry timestamp so identical inputs give an identical archive.
ZIP_DATE = (2026, 1, 1, 0, 0, 0)
UTF8 = dict(encoding='utf-8')
LF = dict(encoding='utf-8', newline='\n')

def lua(value):
    if value is None: return "nil"
    if value is True: return "true"
    if value is False: return "false"
    if isinstance(value, (int,float)): return str(value)
    if isinstance(value, str):
        return '"' + value.replace('\\','\\\\').replace('"','\\"').replace('\n','\\n').replace('\r','\\r') + '"'
    if isinstance(value, list): return "{" + ",".join(map(lua,value)) + "}"
    return "{" + ",".join("["+lua(k)+"]="+lua(v) for k,v in sorted(value.items(), key=lambda kv:str(kv[0]))) + "}"

def rgba(hexcolor, alpha=1):
    return [int(hexcolor[i:i+2],16)/255 for i in (1,3,5)] + [alpha]

class Pack:
    def __init__(self): self.displays = []; self.by_id = {}; self.eligibility = {}
    def add(self, name, region, parent=None, cls=None, module="base", x=0, y=0, **fields):
        d = dict(id=name, uid=hashlib.sha256(name.encode()).hexdigest()[:11], regionType=region,
            internalVersion=91, tocversion=TOC_VERSION, semver=VERSION, version=1, author="ForeverHUD contributors",
            xOffset=x, yOffset=y, anchorPoint="CENTER", selfPoint="CENTER", anchorFrameType="SCREEN",
            frameStrata=1, alpha=1, scale=1, load={}, subRegions=[], config={}, authorOptions=[], conditions=[],
            information=dict(forceEvents=False, groupOffset=False, ignoreOptionsEventErrors=False),
            actions=dict(init={},start={},finish={}),
            animation={k:dict(type="none",duration_type="seconds",easeType="none",easeStrength=3) for k in ("start","main","finish")})
        if parent:
            d["parent"] = parent
            self.by_id[parent]["controlledChildren"].append(name)
        if cls==CORE:
            # use_class=false is FA's multi-select mode: every supported class.
            d["load"] = dict(use_class=False, **{"class":dict(multi={c:True for c in CLASSES})},
                use_loadFlag=True, loadFlag=f"FOREVERHUD_CORE_{module}")
        elif cls:
            d["load"] = dict(use_class=True, **{"class":dict(single=cls,multi={})},
                use_loadFlag=True, loadFlag=f"FOREVERHUD_{cls}_{module}")
        if region in ("group","dynamicgroup"):
            d.update(controlledChildren=[],border=False,borderColor=[0,0,0,1],backdropColor=[0,0,0,0],
                borderEdge="Square Full White",borderOffset=4,borderInset=1,borderSize=2,borderBackdrop="Blizzard Tooltip")
        d.update(fields)
        self.displays.append(d); self.by_id[name]=d
        if cls: self.triggers(d, [self.always()], cls, module)
        else: d["triggers"] = {1:dict(trigger=self.always(),untrigger={}),"activeTriggerMode":1,"disjunctive":"all"}
        return d
    @staticmethod
    def always(): return dict(type="unit",event="Conditions",unit="player",use_alwaystrue=True)
    def triggers(self,d,triggers,cls,module):
        gate = dict(type="custom",custom_type="status",check="event",events=EVENTS,
            custom=f'function(event) return ForeverHUD and ForeverHUD.Gate("{module}", "{cls}") or false end')
        ts = {i+1:dict(trigger=t,untrigger={}) for i,t in enumerate(triggers+[gate])}
        ts.update(activeTriggerMode=1,disjunctive="all")
        if triggers[0].get('type')=='secretAura': ts['secretFallback']='none'
        d["triggers"] = ts
    def group(self,name,parent,cls,module,x=0,y=0,dynamic=False):
        fields = dict(grow="HORIZONTAL",align="CENTER",space=8,stagger=0,sort="none",animate=False,
            radius=200,rotation=0,stepAngle=15,fullCircle=True,arcLength=360,constantFactor="RADIUS",
            useLimit=False,limit=12,gridType="RD",centerType="LR",gridWidth=6,rowSpace=1,columnSpace=1) if dynamic else {}
        return self.add(name,"dynamicgroup" if dynamic else "group",parent,cls,module,x,y,**fields)

def subtext(text, point="CENTER", size=12, x=0, y=0):
    return dict(type="subtext",text_text=text,text_color=[.94,.91,1,1],text_font="Friz Quadrata TT",
        text_fontSize=size,text_fontType="OUTLINE",text_visible=True,text_justify="CENTER",text_selfPoint="AUTO",
        anchor_point=point,anchorXOffset=x,anchorYOffset=y,text_shadowColor=[0,0,0,1],text_shadowXOffset=0,
        text_shadowYOffset=0,rotateText="NONE",text_automaticWidth="Auto",text_fixedWidth=64,text_wordWrap="WordWrap",
        text_text_format_p_format="timed",text_text_format_p_time_format=0,text_text_format_p_time_precision=0,
        text_text_format_p_time_dynamic_threshold=3)

# 0.13.20 (user: "middle number should be the count down of the hit number,
# not count down of the remaining time"): on the player's buff row the
# charges or stacks are the big centre number and the remaining time moves
# to the corner. Only the two texts trade places; size and anchor stay put.
def stacks_centre(d):
    for sub in d['subRegions']:
        if sub.get('type')=='subtext' and sub.get('text_text') in ('%p','%s'):
            sub['text_text']='%s' if sub['text_text']=='%p' else '%p'
    return d

def border(cls):
    return dict(type="subborder",border_visible=True,border_color=rgba(CLASSES[cls]["color"],.8),
        border_edge="Square Full White",border_size=1,border_offset=0)

def icon(pack,name,parent,cls,module,trigger,size=40,x=0,y=0,known=None,modern=False):
    d=pack.add(name,"icon",parent,cls,module,x,y,width=size,height=size,icon=True,iconSource=-1,
        progressSource=[-1,""],adjustedMax="",adjustedMin="",inverse=False,color=[1,1,1,1],zoom=.18,
        desaturate=False,keepAspectRatio=False,cooldown=True,cooldownTextDisabled=True,cooldownSwipe=True,
        cooldownEdge=False,useCooldownModRate=True,
        subRegions=[dict(type="subbackground"),
            dict(type="subtexture",textureVisible=True,textureTexture=MEDIA+"icon-frame.tga",textureColor=[1,1,1,1],
                textureBlendMode="BLEND",textureDesaturate=False,textureMirror=False,textureRotation=0,
                texture_alpha=1,anchor_mode="area",anchor_area="ALL",xOffset=8,yOffset=8),
            subtext("%p",size=13),subtext("%s","BOTTOMRIGHT",10,x=-2,y=2)])
    if modern: d.update(inverse=True,blizzardAuraDisplay=dict(maxIcons=1,sharedDisplay=True,actionSounds=False))
    if not modern and trigger['event'] in ('Cooldown Progress (Spell)','Blizzard Cooldown Manager','Blizzard CDM Item'):
        d['cooldownTextDisabled']=False
        d['subRegions'][2]['text_visible']=False
        d['actions']['init']=dict(do_custom=True,custom=f'if ForeverHUD then ForeverHUD.StyleCooldown(aura_env.region or (ForeverAuras or WeakAuras).GetRegion(aura_env.id, aura_env.cloneId), "{cls}", "{module}") end')
    if known: d["load"].update(use_spellknown=True,spellknown=known,use_exact_spellknown=False)
    seeds = trigger.get("auraRankSpellIDs") if modern else ([known] if known else None)
    if seeds:
        flag = f"FOREVERHUD_{cls}_{module}_"+d["uid"]
        d["load"]["loadFlag"] = flag
        pack.eligibility[name] = dict(cls=cls,module=module,seeds=seeds,flag=flag,kind="aura" if modern else "ability")
    pack.triggers(d,[trigger],cls,module)
    return d

def aura_trigger(ids,unit="player",harmful=False):
    return dict(type="secretAura",event="Health",unit=unit,debuffType="HARMFUL" if harmful else "HELPFUL",
        auraTracking="native",secretUseRankSpellIDs=True,auraRankSpellIDs=ids,
        secretUseSpellIDs=False,auraspellids=[],secretShowOn="showOnActive",
        nativeFilters={"PLAYER":True},useExactSpellId=False)

def bar(pack,name,parent,cls,module,trigger,width=170,height=13,x=0,y=0,color=None,text="%p",name_text=None,label=None):
    d=pack.add(name,"aurabar",parent,cls,module,x,y,width=width,height=height,icon=False,desaturate=False,iconSource=-1,
        progressSource=[-1,""],adjustedMax="",adjustedMin="",texture="Blizzard",textureSource="LSM",
        orientation="HORIZONTAL",inverse=False,barColor=color or rgba(CLASSES[cls]["color"]),
        barColor2=[1,1,1,1],enableGradient=False,gradientOrientation="HORIZONTAL",backgroundColor=[.02,.02,.04,.95],
        spark=False,sparkWidth=8,sparkHeight=20,sparkColor=[1,1,1,1],sparkTexture="Interface\\CastingBar\\UI-CastingBar-Spark",
        sparkBlendMode="ADD",sparkOffsetX=0,sparkOffsetY=0,sparkRotationMode="AUTO",sparkRotation=0,sparkHidden="NEVER",
        icon_side="LEFT",icon_color=[1,1,1,1],zoom=0,
        subRegions=[dict(type="subbackground"),dict(type="subforeground"),subtext(text,"INNER_RIGHT",10,x=-4)])
    # Resource values use native dynamic formatting, with no Lua arithmetic.
    if trigger["event"] in ("Health","Power"):
        d["subRegions"][-1]["text_text_format_p_format"]="Number"
        d["subRegions"][-1]["text_text_format_p_decimal_precision"]=0
        if trigger['event']=='Health' and trigger.get('unit')=='player':
            d['subRegions'][-1].update(text_text='%percenthealth%%  %p',
                text_text_format_percenthealth_format='Number',text_text_format_percenthealth_decimal_precision=0)
        d["subRegions"][-1]["text_text_format_p_big_number_format"]="AbbreviateNumbers"
        if '%t' in text:
            d['subRegions'][-1].update(text_text_format_t_format='Number',text_text_format_t_decimal_precision=0)
        if trigger.get('unit')=='player' and module=='resources':
            side='left' if trigger['event']=='Health' else 'right'
            d['actions']['init']=dict(do_custom=True,custom=f'if ForeverHUD then ForeverHUD.StyleResource(aura_env.region or (ForeverAuras or WeakAuras).GetRegion(aura_env.id), "{cls}", "{side}") end')
    if name_text: d["subRegions"].append(subtext(name_text,"INNER_LEFT",9,x=4))
    if label:
        d['subRegions'].append(subtext('%c','INNER_LEFT',9,x=4))
        d['customTextUpdate']='event'
        d['customText']=('function() return ForeverHUD and ForeverHUD.ResourceLabel() or "Resource" end' if label=='resource'
            else f'function() return ForeverHUD and ForeverHUD.L("{label}") or "{label}" end')
    if trigger['event']=='Power' and module=='resources':
        # Native state carries the current resource identity, including form
        # switches in combat. The helper never reads power amounts for color.
        d['barColor']=rgba(UNKNOWN_RESOURCE_COLOR)
        d['conditions']=[dict(check=dict(trigger=1,variable='powertype',op='==',value=power),
            changes=[dict(property='barColor',value=rgba(style['color']))]) for power,style in RESOURCE_STYLES.items()]
    pack.triggers(d,[trigger],cls,module)
    return d

def texture(pack,name,parent,cls,module,asset,w,h,x=0,y=0,color=None,level=None):
    d=pack.add(name,"texture",parent,cls,module,x,y,width=w,height=h,texture=MEDIA+asset+".tga",
        color=color or [1,1,1,1],desaturate=False,blendMode="BLEND",textureWrapMode="CLAMPTOBLACKADDITIVE",
        rotation=0,mirror=False,rotate=False)
    if level is not None: d['information']['fxPriority']=level
    d['frameStrata']=ART_STRATA
    return d

GLOBES_ID = CORE_ID + ' | Globes'
GLOBE_FLAG = 'FOREVERHUD_CORE_globes'   # resources on, Globes style

def number_text(sub):
    sub.update(text_text_format_p_format='Number',text_text_format_p_decimal_precision=0,
        text_text_format_p_big_number_format='AbbreviateNumbers')
    return sub

def art_sub(asset,outset):
    """A painted layer drawn over its display, outset px past each edge."""
    return dict(type='subtexture',textureVisible=True,textureTexture=MEDIA+asset+'.tga',textureColor=[1,1,1,1],
        textureBlendMode='BLEND',textureDesaturate=False,textureMirror=False,textureRotation=0,
        texture_alpha=1,anchor_mode='area',anchor_area='ALL',xOffset=outset,yOffset=outset)

def globe(p,name,parent,cls,module,x,y,fill,ring,trigger,color,text,font):
    """One globe: FA's native vertical progress texture (restricted-value
    capable) with the liquid, its glass shine and the slim ring as sub-textures,
    and one combined text."""
    d=p.add(name,'progresstexture',parent,cls,module,x,y,
        width=fill,height=fill,progressSource=[-1,''],adjustedMax='',adjustedMin='',
        foregroundTexture=MEDIA+'globe-liquid.tga',backgroundTexture=MEDIA+'globe-liquid.tga',
        desaturateBackground=False,desaturateForeground=False,sameTexture=True,compress=False,
        blendMode='BLEND',textureWrapMode='CLAMPTOBLACKADDITIVE',backgroundOffset=0,
        orientation='VERTICAL',inverse=False,foregroundColor=rgba(color),
        backgroundColor=[.05,.04,.08,.92],startAngle=0,endAngle=360,user_x=0,user_y=0,crop_x=GLOBE_CROP,crop_y=GLOBE_CROP,
        rotation=0,auraRotation=0,mirror=False,slantMode='INSIDE',
        subRegions=[art_sub('globe-shine',0),art_sub('globe-frame',(ring-fill)//2),
            number_text(subtext(text,'CENTER',font))])
    if '%percenthealth' in text:
        d['subRegions'][-1].update(text_text_format_percenthealth_format='Number',text_text_format_percenthealth_decimal_precision=0)
    p.triggers(d,[dict(trigger)],cls,module)
    return d

def globe_section(p):
    """0.14.6 Globes frame style: native progress textures fill round globes.

    The two globes are shared Core displays with their own load flag (set by
    the companion from the profile's frameStyle), so the Bars style unloads
    them and the Globes style unloads the two bars. Values, percentages and
    the resource type come from ForeverAuras' own Health and Power triggers;
    the vertical fill is FA's native (restricted-value capable) progress
    texture. The glass shine and the painted ring are sub-textures of the
    globe itself, so they always draw over its liquid. The band and the
    danger halo are class art (see the class Frame section).
    """
    globes=GLOBES_ID; p.group(globes,CORE_ID,CORE,'base')
    health=dict(type='unit',event='Health',unit='player',use_unit=True)
    power=dict(type='unit',event='Power',unit='player',use_unit=True)
    for name,trigger,x in (('Health',health,-GLOBE_X),('Resource',power,GLOBE_X)):
        # 0.14.9: one two-line text per globe. In game the 0.14.6 lone
        # "%p" text stayed blank on the globe while the Health bar's
        # combined "%percenthealth%%  %p" text shows both values, so each
        # globe now uses a single combined text like the bar's.
        d=globe(p,f'{globes} | {name}',globes,CORE,'resources',x,GLOBE_Y,GLOBE_FILL,GLOBE_SIZE,trigger,
            HEALTH_COLOR if name=='Health' else UNKNOWN_RESOURCE_COLOR,
            '%percenthealth%%\n%p' if name=='Health' else '%p\n%c',15)
        d['load']['loadFlag']=GLOBE_FLAG
        if name!='Health':
            # Same native resource identity as the Resource bar: the client's
            # current power type picks the colour, including form switches.
            d['customTextUpdate']='event'
            d['customText']='function() return ForeverHUD and ForeverHUD.ResourceLabel() or "Resource" end'
            d['conditions']=[dict(check=dict(trigger=1,variable='powertype',op='==',value=kind),
                changes=[dict(property='foregroundColor',value=rgba(style['color']))]) for kind,style in RESOURCE_STYLES.items()]

def globe_class_art(p,cls,prefix,frame):
    """The Globes style's class art: the band behind the seal and a red halo
    that pulses behind the Health globe at LOW_HEALTH or less (the 0.14.2
    low-health flash in globe form: one native condition, the protected
    percentage is never read in Lua). Both are class textures in art strata."""
    # 0.14.9: a dark shade under the rows between the globes (drawn first),
    # then the rail. Both leave while the HUD is folded, like the chassis.
    shade=texture(p,prefix+' | Globe shade',frame,cls,'art','globe-shade',*GLOBE_SHADE,y=GLOBE_SHADE_Y)
    band=texture(p,prefix+' | Globe band',frame,cls,'art','globe-band',*GLOBE_BAND,y=GLOBE_Y)
    # 0.14.14: the class ornament behind each globe (mirrored on the resource
    # side), drawn after the rail so it covers the rail's end caps.
    ornaments=[texture(p,prefix+' | Globe ornament | '+side,frame,cls,'art','globe-ornament-'+cls.lower(),
        GLOBE_ORNAMENT,GLOBE_ORNAMENT,x=x,y=GLOBE_Y) for side,x in (('Health',-GLOBE_X),('Resource',GLOBE_X))]
    ornaments[1]['mirror']=True
    for d in (shade,band,*ornaments):
        d['load']['loadFlag']=f'FOREVERHUD_{cls}_globeArt'
        d['triggers'][2]['trigger']['custom']=f'function() return ForeverHUD and ForeverHUD.Gate("art","{cls}") and ForeverHUD.LayoutVisible() or false end'
    danger=texture(p,prefix+' | Globe danger',frame,cls,'resources','globe-danger',
        GLOBE_SIZE+40,GLOBE_SIZE+40,x=-GLOBE_X,y=GLOBE_Y)
    danger.update(alpha=0,blendMode='ADD')
    danger['load']['loadFlag']=f'FOREVERHUD_{cls}_globes'
    p.triggers(danger,[dict(type='unit',event='Health',unit='player',use_unit=True)],cls,'resources')
    danger['conditions']=[dict(check=dict(trigger=1,variable='percenthealth',op='<=',value=LOW_HEALTH),
        changes=[dict(property='alpha',value=1)])]
    # 0.14.7: the halo is steady, not pulsing. Its alpha comes from a condition
    # on the restricted health percentage, so the region's alpha is a secret
    # value; cancelling an alpha animation (Animations.lua:435) makes
    # SetAnimAlpha call max() on it while /fa is open
    # (RegionPrototype.lua:885), which killed the 0.14.6 class import.

def cooldown(seed, secondary=False):
    return dict(type="spell",event="Cooldown Progress (Spell)",unit="player",spellName=seed,
        use_spellName=True,use_exact_spellName=False,use_ignoreoverride=False,use_ignoreSpellKnown=False,
        use_showgcd=not secondary,use_showgcdtext=False,track="cooldown",use_track=True,
        genericShowOn="showOnCooldown" if secondary else "showAlways",use_genericShowOn=True)

def combat_role(name):
    if name in {'Fear','Banish','Howl of Terror','Death Coil','Pummel','Shield Bash','Taunt','Mocking Blow',
        'Concussion Blow','Disarm','Intimidating Shout','Challenging Shout','Psychic Scream','Silence',
        'Counterspell','Frost Nova','Kick','Kidney Shot','Gouge','Blind','Distract','Bash','Challenging Roar',
        'Scatter Shot','Concussive Shot','Wing Clip','Frost Trap','Earthbind Totem','Hammer of Justice','Repentance','Turn Undead'}:
        return 'Control'
    if name in {'Shadow Ward','Fel Domination','Health Funnel','Shield Wall','Shield Block','Last Stand','Berserker Rage',
        'Ice Block','Ice Barrier','Evocation','Blink','Desperate Prayer','Fear Ward','Fade','Power Word: Shield',
        'Evasion','Vanish','Sprint','Barkskin','Frenzied Regeneration','Rebirth','Innervate','Tranquility',
        'Feign Death','Deterrence','Disengage','Grounding Totem','Tremor Totem','Mana Tide Totem','Riptide',
        'Divine Shield','Blessing of Protection','Blessing of Freedom','Lay on Hands','Holy Shield','Flash of Light','Holy Light'}:
        return 'Defense'
    return 'Offense'

def generate():
    p=Pack()
    root=p.add(TITLE,"group",anchorFrameType="SELECTFRAME",anchorFrameFrame="ForeverHUDAnchor",anchorFrameParent=True,
        groupIcon=MEDIA+"crest-warlock.tga",desc="ForeverHUD "+VERSION+" / 职业战斗界面\nOne import: the shared Core plus nine classes. Controls: /fhud. Native aura tracking; learned abilities only.\n一份导入：通用核心加九个职业。/fhud 打开设置。使用原生光环追踪，只显示已学技能。")
    # Core: displays with the same layout and native data for every class.
    # Section order is draw order within this root; class art sits in LOW
    # strata, so these bars and icons render above it.
    core=p.group(CORE_ID,TITLE,CORE,'base')
    core['groupIcon']=MEDIA+'crest-warlock.tga'
    resources=CORE_ID+' | Resources'; p.group(resources,CORE_ID,CORE,'base')
    # Measured channel interiors in the packaged AI-painted frame.
    # 0.13: the remaining shield (Ice Barrier, Power Word: Shield, Mana Shield,
    # Shadow Ward...) as a native ForeverAuras absorb overlay. The client's
    # total absorb is a secret value the bar draws without Lua reading it.
    # "Attach to End, backwards" sits at the bar's full end and grows back
    # over the fill, so a shield still shows at full health; clipped to the bar.
    health=bar(p,CORE_ID+" | Health",resources,CORE,"resources",dict(type="unit",event="Health",unit="player",use_unit=True,
        use_showAbsorb=True,absorbMode='OVERLAY_FROM_END_REVERSE'),
        x=-138,y=13,width=180,height=13,color=rgba(HEALTH_COLOR),label='Health')
    health.update(overlays=[list(ABSORB_COLOR)],overlayclip=True)
    # 0.14.2 (user: "when 30% below health, you should flash"): a red Pixel
    # glow races around the Health bar while the native health curve is at or
    # under LOW_HEALTH. The comparison happens in a native condition, so the
    # protected percentage is never read in Lua.
    health['subRegions'].append(dict(LOW_HEALTH_GLOW))
    glow_index=len(health['subRegions'])
    health['conditions'].append(dict(check=dict(trigger=1,variable='percenthealth',op='<=',value=LOW_HEALTH),
        changes=[dict(property=f'sub.{glow_index}.glow',value=True)]))
    # No explicit powertype: Druid forms, Warrior rage and Rogue energy
    # follow the client's current resource automatically.
    bar(p,CORE_ID+" | Resource",resources,CORE,"resources",dict(type="unit",event="Power",unit="player",use_unit=True),
        x=138,y=13,width=180,height=13,label='resource',color=rgba(UNKNOWN_RESOURCE_COLOR))
    globe_section(p)
    rows=CORE_ID+' | Native rows'; p.group(rows,CORE_ID,CORE,'base')
    overflow=CORE_ID+" | Native cooldowns"
    # Overflow rows follow the sides too: Essential (damage) under Health,
    # Utility and items under the resource bar.
    extra=p.group(overflow,rows,CORE,"primary",x=-138,y=-110,dynamic=True)
    extra.update(grow='GRID',gridType='HD',gridWidth=5,rowSpace=8,columnSpace=8,sort='custom',sortOn='index',customSort=SORT_CDM)
    # 0.14.25 (user screenshot: a lone cooldown far below-left of the folded
    # seal): the overflow rows sit at their expanded-HUD spots, so they show
    # only while the HUD is expanded, never folded or in the mini layout.
    def expanded_only(d):
        gate=d['triggers'][2]['trigger']
        assert gate['custom'].endswith(' or false end'),gate
        gate['custom']=gate['custom'][:-len(' or false end')]+' and ForeverHUD.LayoutVisible() or false end'
        return d
    expanded_only(icon(p,overflow+" | Entries",overflow,CORE,"primary",dict(type="cdm",event="Blizzard Cooldown Manager",
        cdmSource="cooldown",cdmSpells=dict(multi={}),cdmShow="cooldown",use_cdmShowGCD=False,
        cdmTrack="auto",cdmHideGCDText=True,use_ignoreSpellKnown=False),28))
    for title,event,source,y in [('Native utility','Blizzard Cooldown Manager','cooldown',-57),
        ('Native items','Blizzard CDM Item','cooldown',-130)]:
        name=CORE_ID+' | '+title
        extra=p.group(name,rows,CORE,'utility',x=138,y=y,dynamic=True)
        extra.update(grow='GRID',gridType='HD',gridWidth=5,rowSpace=12,columnSpace=8,sort='custom',sortOn='index',customSort=SORT_CDM)
        entries=icon(p,name+' | Entries',name,CORE,'utility',dict(type='cdm',event=event,
            cdmSource=source,cdmSpells=dict(multi={}),cdmShow='cooldown',use_cdmShowGCD=False,
            cdmTrack='auto',cdmHideGCDText=True,use_ignoreSpellKnown=False),28)
        expanded_only(entries)
        # 0.14.4: the always-shown Utility overflow row follows its wing, in combat only.
        if title=='Native utility': entries['load']['use_combat']=True
    native_auras=CORE_ID+' | Native auras'; p.group(native_auras,CORE_ID,CORE,'base')
    native_effects=CORE_ID+' | Native player effects'
    # Native buffs mirror the DoT row: seated on the rim over the resource
    # bar, centred, same size and spacing. In Cooldown Manager mode they
    # replace the class buff rail at the same spot (Selection.Allowed), so the
    # two rows never share it.
    # 0.12: grows right from the seal like the class buff row (a dynamic
    # group centres its first icon on the origin).
    p.group(native_effects,native_auras,CORE,'buffs',x=SEAL_EDGE+DOT_SIZE//2,y=DOT_ROW_Y,dynamic=True).update(grow='RIGHT',align='CENTER',space=2)
    entries=icon(p,native_effects+' | Entries',native_effects,CORE,'buffs',dict(type='cdm',event='Blizzard CDM Buff',
        cdmSource='buff',cdmSpells=dict(multi={}),cdmBuffShow='active',cdmTrack='auto',
        use_cdmShowGCD=False,cdmHideGCDText=True,use_ignoreSpellKnown=False),DOT_SIZE)
    stacks_centre(entries)
    entries['animation']['finish']=dict(EXPIRE_FLASH)
    tracked=CORE_ID+' | Native tracked bars'
    # Tracked bars carry DoT and proc durations: the damage side, left.
    p.group(tracked,native_auras,CORE,'trackedBars',x=-410,y=13,dynamic=True).update(grow='DOWN',space=5,
        sort='custom',sortOn='index',customSort=SORT_CDM)
    bar(p,tracked+' | Entries',tracked,CORE,'trackedBars',dict(type='cdm',event='Blizzard CDM Buff',
        cdmSource='buff',cdmSpells=dict(multi={}),cdmBuffShow='active',cdmTrack='auto',
        use_cdmShowGCD=False,cdmHideGCDText=True,use_ignoreSpellKnown=False),
        width=190,height=18,color=rgba(CORE_ACCENT),text='%p',name_text='%n')
    cast=bar(p,CORE_ID+" | Cast",CORE_ID,CORE,"cast",dict(type="unit",event="Cast",unit="player",use_unit=True,spellNames=[]),
        width=300,height=13,y=-178,color=rgba(CORE_ACCENT),text="%p",name_text="%n")
    # One Core serves every class: the helper paints the class accent.
    cast['actions']['init']=dict(do_custom=True,custom='if ForeverHUD then ForeverHUD.RefreshCasting(); if ForeverHUD.ApplyCastScale then ForeverHUD.ApplyCastScale() end; ForeverHUD.Tint(aura_env.region or (ForeverAuras or WeakAuras).GetRegion(aura_env.id), "accent") end')
    # Core has no class name leaf, so its always-on bars request the layout
    # bind that anchors this root (Bind is idempotent).
    for leaf in (CORE_ID+' | Health',CORE_ID+' | Resource',CORE_ID+' | Cast'):
        p.by_id[leaf]['actions']['init']['custom']+='\nif ForeverHUD then ForeverHUD.Bind() end'
    loose=[id for id in core['controlledChildren'] if 'controlledChildren' not in p.by_id[id] and id!=CORE_ID+' | Cast']
    assert not loose,f'Loose displays at {CORE_ID}: {loose}'
    for cls,c in CLASSES.items():
        prefix=f"ForeverHUD | {c['name']}"
        group=p.group(prefix,TITLE,cls,"base")
        group["groupIcon"]="Interface\\Icons\\"+c['icon']
        # The class root holds only organising sections (plus the cast bar),
        # never loose displays. Sections sit at (0,0), so each display keeps
        # its class-root coordinates. Creation order is draw order: frame art
        # first, so bars, icons and auras render above the seal.
        frame=prefix+' | Frame'; p.group(frame,prefix,cls,'base')
        # Health, resource and cast live in Core; this section holds only the
        # class's own bars (pet health and the class extra), when it has any.
        resources=prefix+' | Resources'
        if c.get('pet') or c.get('extra'): p.group(resources,prefix,cls,'base')
        chassis=texture(p,prefix+" | Chassis",frame,cls,"art","chassis-"+cls.lower(),512,128,y=20)
        chassis['triggers'][2]['trigger']['custom']=f'function() return ForeverHUD and ForeverHUD.Gate("art","{cls}") and ForeverHUD.LayoutVisible() or false end'
        # 0.14.6: the bar chassis and its shelves belong to the Bars style;
        # the Globes style draws the Core band instead (companion flag).
        chassis['load']['loadFlag']=f'FOREVERHUD_{cls}_chassis'
        globe_class_art(p,cls,prefix,frame)
        # 0.12.1: shelf lines under the rows that float above the frame, drawn
        # over the chassis and under every icon; only in combat, when the
        # rows are in use, and never while folded. The texture is bright at
        # its left end, so the left shelf is mirrored to start at the seal.
        in_combat=f'function() return ForeverHUD and ForeverHUD.Gate("art","{cls}") and ForeverHUD.LayoutVisible() and ForeverHUD.InCombat() and not ForeverHUD.Retracted() or false end'
        for name,x,mirror in (('Shelf | Left',-GROOVE_X,True),('Shelf | Right',GROOVE_X,False)):
            shelf=texture(p,f'{prefix} | {name}',frame,cls,'art','shelf',GROOVE_W,8,x=x,y=SHELF_Y,color=rgba(c['color'],.85))
            shelf['mirror']=mirror
            shelf['triggers'][2]['trigger']['custom']=in_combat
            shelf['load']['loadFlag']=f'FOREVERHUD_{cls}_chassis'
        rune=texture(p,prefix+" | Living runes",frame,cls,"motion","runes",112,112,y=13,color=rgba(c['color'],.18))
        rune["animation"]["main"]=dict(type="custom",duration_type="seconds",duration=45,use_rotate=True,rotate=360,
            rotateType="straight",easeType="none",easeStrength=3)
        seal=texture(p,prefix+" | Seal",frame,cls,"art","crest-"+cls.lower(),104,104,y=13)
        # 0.8 retracted mode: a larger seal replaces the normal one while the
        # HUD is folded and its tray shows (both gated by the companion).
        seal['triggers'][2]['trigger']['custom']=f'function() return ForeverHUD and ForeverHUD.Gate("art","{cls}") and not ForeverHUD.Retracted() or false end'
        big=texture(p,prefix+" | Seal | Retracted",frame,cls,"art","crest-"+cls.lower(),RETRACTED_SEAL,RETRACTED_SEAL,y=13)
        big['triggers'][2]['trigger']['custom']=f'function() return ForeverHUD and ForeverHUD.Gate("art","{cls}") and ForeverHUD.Retracted() and not (ForeverHUD.RowSeal and ForeverHUD.RowSeal()) or false end'
        # 0.14.26 (user: "can we add a distance track ... e.g. hunter and
        # warlock range ... (safest)"): the distance to the target, on the
        # lower part of the seal, from ForeverAuras' native Range Check trigger
        # (LibRangeCheck estimates, min-max yards). One native range condition
        # per colour: green in the safe band, orange when closer than
        # RANGE_CLOSE, red at melee or the Hunter dead zone, grey beyond the
        # class's spell range. The companion keeps it on the seal that shows.
        if cls in RANGE_CLASSES:
            reach,danger=RANGE_CLASSES[cls]
            dist=p.add(prefix+" | Target distance","text",frame,cls,"range",y=13-RANGE_DROP,displayText="%c",
                font="Friz Quadrata TT",fontSize=11,outline="OUTLINE",color=rgba(RANGE_SAFE_COLOR),justify="CENTER",
                automaticWidth="Auto",fixedWidth=90,wordWrap="WordWrap",customTextUpdate='event',
                customText='function() local s=ForeverHUD and ForeverHUD.RangeText and aura_env and aura_env.state; '
                    'return s and ForeverHUD.RangeText(s.minRange,s.maxRange'+(f',{RANGE_HELLFIRE}' if cls=='WARLOCK' else '')+') or "" end')
            p.triggers(dist,[dict(type='unit',event='Range Check',unit='target',use_unit=True)],cls,'range')
            # 0.14.27 ("10 yard range?"): Warlocks also see Hellfire's 10 yd
            # reach in purple; later conditions win, so melee stays red.
            bands=[('<=',RANGE_CLOSE,RANGE_CLOSE_COLOR)]
            if cls=='WARLOCK': bands.append(('<=',RANGE_HELLFIRE,RANGE_HELLFIRE_COLOR))
            bands+=[('<=',danger,RANGE_DANGER_COLOR),('>=',reach,RANGE_FAR_COLOR)]
            dist['conditions']=[dict(check=dict(trigger=1,variable='range',op=op,value=value),changes=[dict(property='color',value=rgba(color))])
                for op,value,color in bands]
        # ForeverAuras compiles custom actions only for non-group displays and
        # fails when a group with an Init action is activated (for example by
        # a dynamic-group sort during import). The companion bind and the
        # version guard therefore live on this always-loaded class leaf.
        name_text=p.add(prefix+" | Class name","text",frame,cls,"base",y=79,displayText="",
            font="Friz Quadrata TT",fontSize=10,outline="OUTLINE",color=rgba(c['color']),justify="CENTER",
            automaticWidth="Auto",fixedWidth=200,wordWrap="WordWrap",shadowColor=[0,0,0,1],shadowXOffset=0,shadowYOffset=0)
        name_text['actions']['init']=dict(do_custom=True,custom="if ForeverHUD then ForeverHUD.Bind() end")
        primary=prefix+" | Primary"; p.group(primary,prefix,cls,"primary",y=PRIMARY_Y)
        # Cradles: 0.12 one spine, so each wing grows away from the seal. A
        # dynamic group puts its first icon's centre on the group origin; the
        # companion places the origin at x=±72 (inner edge ±52, SEAL_EDGE).
        for side in ('left','right'):
            wing_id=primary+' | Native '+side
            wing=p.group(wing_id,primary,cls,'primary',dynamic=True)
            wing.update(grow='LEFT' if side=='left' else 'RIGHT',align='CENTER',space=7,animate=True,sort='custom',sortOn='index',
                customSort='function(a,b) return ForeverHUD and ForeverHUD.SortCDM(a,b) or false end')
        for slot in range(1,9):
            # Entry IDs/UIDs are stable since v0.3.2. Their former empty
            # "Native N" slot groups are gone: Update removes them, and a
            # v0.3.2 layout that still has them uses the helper's fallback.
            wing=primary+' | Native '+('left' if slot<=4 else 'right')
            slot_icon=icon(p,f'{primary} | Native {slot} | Entry',wing,cls,'primary',dict(type='cdm',event='Blizzard Cooldown Manager',
                cdmSource='cooldown',cdmSpells=dict(multi={}),cdmShow='cooldown',use_cdmShowGCD=False,
                cdmTrack='auto',cdmHideGCDText=True,use_ignoreSpellKnown=False),40)
            # The wing is a group, so its layout bind rides on each entry.
            slot_icon['actions']['init']['custom']+=f'\nif ForeverHUD then ForeverHUD.BindAbility("{wing}") end'
            slot_icon['conditions']=[dict(check=dict(trigger=1,variable=variable,value=value),changes=[dict(property=prop,value=color)]) for variable,value,prop,color in [('onCooldown',1,'desaturate',True),('isUsable',0,'desaturate',True),('inRange',0,'color',[1,.3,.3,1])]]
            # 0.14.4 (user: "Wing combat-only"): the Utility wing (slots 5-8)
            # shows its entries always, so it loads only in combat (native
            # In Combat load). The damage wing stays cooldown-only.
            if slot>4: slot_icon['load']['use_combat']=True
            # 0.14.22 (user: "Death Coil why it's there?"): the right wing is
            # left out of the folded (Stay folded) combat view.
            if slot>4:
                gate=slot_icon['triggers'][2]['trigger']
                assert 'Gate("primary",' in gate['custom'],gate
                gate['custom']=gate['custom'].replace('Gate("primary"','Gate("rightWing"')
        for seed,name in candidates(cls):
            d=icon(p,primary+" | "+name,primary,cls,"primary",cooldown(seed),40,known=seed)
            d['actions']['init']['custom']+='\nif ForeverHUD then ForeverHUD.BindAbility(aura_env.id) end'
            p.eligibility[d['id']].update(key=name,seeds=RANKS.get(name,[seed]) if cls=='WARRIOR' else [seed])
            # 0.14.22: a class-plan spell placed on the right (support) wing
            # stays out of the folded combat view; the side is chosen at runtime.
            gate=d['triggers'][2]['trigger']
            assert gate['custom'].endswith(' or false end'),gate
            gate['custom']=gate['custom'][:-len(' or false end')]+f' and ForeverHUD.WingShown("{d["id"]}") or false end'
            d['conditions']=[dict(check=dict(trigger=1,variable="onCooldown",value=1),
                changes=[dict(property="desaturate",value=True)])]
            d['conditions'].append(dict(check=dict(trigger=1,variable="spellUsable",value=0),
                changes=[dict(property="desaturate",value=True)]))
            d['conditions'].append(dict(check=dict(trigger=1,variable="spellInRange",value=0),
                changes=[dict(property="color",value=[1,.3,.3,1])]))
            if cls=='WARRIOR' and name in {'Heroic Strike','Cleave','Overpower','Revenge','Execute','Victory Rush'}:
                d['subRegions'].append(dict(type="subglow",glow=False,useGlowColor=True,
                    glowColor=[1,.83,.25,1],glowType="Proc",glowFrequency=.25,glowDuration=1,glowLength=10,
                    glowThickness=1,glowScale=1,glowLines=8,glowXOffset=0,glowYOffset=0,glowBorder=False,
                    glowStartAnim=False))
                event='Queued Action' if name in {'Heroic Strike','Cleave'} else 'Spell Activation Overlay'
                d['triggers'][3]=dict(trigger=dict(type='spell',event=event,spellName=seed,
                    use_spellName=True,use_exact_spellName=False),untrigger={})
                d['triggers'].update(disjunctive='custom',customTriggerLogic='function(t) return t[1] and t[2] end')
                d['conditions'].append(dict(check=dict(trigger=3,variable='show',value=1),
                    changes=[dict(property='sub.5.glow',value=True)]))
                if event=='Spell Activation Overlay':
                    d['triggers'][4]=dict(trigger=dict(type='spell',event='Action Usable',spellName=seed,
                        use_spellName=True,use_exact_spellName=False,use_ignoreSpellCooldown=False,use_targetRequired=True),untrigger={})
                    d['conditions'].append(dict(check=dict(trigger=4,variable='show',value=1),
                        changes=[dict(property='sub.5.glow',value=True)]))
        utility=prefix+" | Utility";p.group(utility,prefix,cls,"utility",y=-57)
        for role in ('Defense','Offense','Control'):
            secondary=p.group(utility+" | "+role,utility,cls,"utility",x=ROLE_X[role],dynamic=True)
            secondary.update(grow='GRID',gridType='HD',gridWidth=4,rowSpace=8,columnSpace=8)
        for seed,name in candidates(cls)+[(seed,name) for seed,name in c['utility'] if seed in PREPARATION]:
            d=icon(p,utility+" | "+name,utility+" | "+combat_role(name),cls,"utility",cooldown(seed,True),28,known=seed)
            p.eligibility[d['id']].update(key=name,seeds=RANKS.get(name,[seed]) if cls=='WARRIOR' else [seed],prep=seed in PREPARATION)
            d['conditions']=[dict(check=dict(trigger=1,variable="onCooldown",value=1),changes=[dict(property="desaturate",value=True)])]
        # Modern aura slots stay fixed in combat. No Lua presence inspection,
        # inferred timers, refresh windows, or combat-dependent group reflow.
        auras=prefix+' | Auras'; p.group(auras,prefix,cls,'base')
        nameplates=prefix+' | Nameplates'; p.group(nameplates,prefix,cls,'base')
        # Damage sits on the left: the player's DoTs form a fixed row seated
        # on the frame over the Health bar, below the left (Essential) wing.
        # Fixed slots, never a combat reflow of modern aura buttons.
        # 0.12: the row grows left from the seal (one spine); ForeverAuras starts
        # a LEFT row at the first display's right edge.
        dots=prefix+" | Target effects"; p.group(dots,auras,cls,"dots",x=-SEAL_EDGE-DOT_SIZE//2,y=DOT_ROW_Y).update(SPINE_LEFT)
        count=len(c['dots'])
        for i,(seed,name) in enumerate(c['dots']):
            icon(p,dots+" | "+name,dots,cls,"dots",aura_trigger([seed],"target",True),DOT_SIZE,modern=True)
            # Native nameplate displays are opt-in and tied to live plates.
            d=icon(p,nameplates+" | "+name,nameplates,cls,"nameplates",aura_trigger([seed],"nameplate",True),22,
                x=(i-(count-1)/2)*26,y=26,modern=True)
            d.update(anchorFrameType="NAMEPLATE",anchorFrameParent=False)
        maintenance=prefix+' | Maintenance'
        # Only classes with an upkeep aura get this row; no empty groups.
        # Upkeep buffs are not damage: they sit right, beyond the resource bar.
        # 0.13.10: every class has one, for the weapon enchant reminders.
        p.group(maintenance,auras,cls,'maintenance',x=286,y=13,dynamic=True).update(grow='RIGHT',space=6)
        # The player's own buffs are not damage: a fixed row seated over the
        # resource bar, mirroring the DoT row over Health.
        effects=prefix+" | Player effects";p.group(effects,auras,cls,"buffs",x=SEAL_EDGE+DOT_SIZE//2,y=DOT_ROW_Y).update(SPINE_RIGHT)
        # 0.8.1: an upkeep buff that is up needs no icon; its missing and
        # expiring reminders (below) are the signal. Demon armor has no
        # always-on display any more.
        for i,(seed,name) in enumerate(c['buffs']):
            d=icon(p,effects+" | "+name,effects,cls,'buffs',
                aura_trigger(seed if isinstance(seed,list) else [seed]),DOT_SIZE,modern=True)
            stacks_centre(d)
            # Curated class buffs show only in Class plan mode; Cooldown
            # Manager mode shows the player's tracked buffs at the same spot.
            p.eligibility[d['id']].update(effect=True)

        def solo_only(d):
            # Native Group Type load option: Not in Group (0.14.42).
            d['load'].update(use_ingroup=True,ingroup=dict(single='solo',multi={}))
            return d
        def upkeep_reminders(seeds,name,expires=True,learned=None,solo=False):
            # Native Show On: Aura(s) Missing / Remaining Time; nothing inferred.
            # A buff with no duration (an aspect) gets no "expiring" reminder.
            # learned: the spell that grants the buff, when its ID differs.
            upkeep=aura_trigger(seeds);upkeep['nativeFilters']={}
            for expiring in ((False,True) if expires else (False,)):
                reminder=copy.deepcopy(upkeep)
                reminder.update(secretShowOn='showOnActive' if expiring else 'showOnMissing',
                    secretUseRem=expiring,secretRem=15,secretRemOperator='<=')
                d=icon(p,prefix+' | Upkeep reminder | '+name+(' expiring' if expiring else ' missing'),maintenance,cls,'maintenance',
                    reminder,24,modern=True)
                if learned: p.eligibility[d['id']]['seeds']=learned
                # 0.14.28 (user: "you don't have an option to set it"): one
                # Reminders switch, "Missing buff reminders", for every upkeep
                # reminder (expanded row and folded tray).
                p.eligibility[d['id']]['requires']='upkeep'
                if solo: solo_only(d)
                if not expiring: breathe(d)
        for i,(seeds,name,missing) in enumerate(UPKEEP.get(cls,[])):
            if missing:
                # Reminders cover it: no "it's up" icon (0.8.1).
                upkeep_reminders(seeds,name,missing is True)
            else:
                # No reminder for this buff, so its active icon is the only cue.
                upkeep=aura_trigger(seeds);upkeep['nativeFilters']={}
                icon(p,prefix+' | Upkeep | '+name,maintenance,cls,'maintenance',upkeep,20,modern=True)
        for seeds,name in SOLO_UPKEEP.get(cls,[]): upkeep_reminders(seeds,name,solo=True)
        if cls=='WARLOCK':
            # Demon Skin / Demon Armor / Fel Armor: shown only when none is up,
            # or in its last 15 seconds.
            upkeep_reminders([687,706,28176],'Demon armor')
            # 0.13.24 (user: "is Soul Link part of the notification too if
            # missing?"): no duration, so missing only. Its IDs share the name
            # in SpellNameData.lua; it loads once the talent puts it in the
            # spellbook.
            upkeep_reminders(SOUL_LINK,'Soul Link',False)
            # 2 hours, cancelled by any summon: missing only.
            upkeep_reminders(SACRIFICE_BUFFS,'Demonic Sacrifice',False,[DEMONIC_SACRIFICE])
        def quiet_after_sacrifice(d):
            # A sacrificed demon is not a missing pet: one more native trigger
            # (no sacrifice buff) before the gate, which stays last.
            if cls!='WARLOCK': return
            gate=max(k for k in d['triggers'] if isinstance(k,int))
            no_buff=aura_trigger(SACRIFICE_BUFFS);no_buff.update(nativeFilters={},secretShowOn='showOnMissing')
            d['triggers'][gate+1]=d['triggers'][gate]
            d['triggers'][gate]=dict(trigger=no_buff,untrigger={})
        def well_fed_reminder(name,parent,place,size):
            # 0.13.13 (user: "Yes, opt-in"): Well Fed missing, by aura name
            # (expanded natively to every ID with that name, as the tray's
            # Food/Drink/Well Fed icons are), any caster, Show On Missing.
            # Module "fedMissing", off by default for every class.
            trigger=aura_trigger(['Well Fed']);trigger.update(nativeFilters={},secretShowOn='showOnMissing')
            d=breathe(icon(p,name,parent,cls,'fedMissing',trigger,size,modern=True))
            # A name is not a learned spell: no discovery entry, only the switch.
            p.eligibility.pop(name,None);d['load']['loadFlag']=f'FOREVERHUD_{cls}_fedMissing'
            d['triggers'][2]['trigger']['custom']=(f'function() return ForeverHUD and ForeverHUD.Gate("{place}","{cls}") '
                f'and ForeverHUD.Gate("fedMissing","{cls}") or false end')
            return d
        def bag_reminder(name,parent,place,size):
            # 0.14.31 (user: "sleeping bag not here?"): Well-Rested missing,
            # native Show On Missing on the buff's spell ID, any caster.
            # Module "bagMissing", on by default. The companion's BagWanted()
            # keeps it to characters below level 60 who carry the bag.
            trigger=aura_trigger([SLEEPING_BAG_BUFF]);trigger.update(nativeFilters={},secretShowOn='showOnMissing')
            d=breathe(icon(p,name,parent,cls,'bagMissing',trigger,size,modern=True))
            # A buff from an item is not a learned spell: no discovery entry.
            p.eligibility.pop(name,None);d['load']['loadFlag']=f'FOREVERHUD_{cls}_bagMissing'
            d['triggers'][2]['trigger']['custom']=(f'function() return ForeverHUD and ForeverHUD.BagWanted and ForeverHUD.Gate("{place}","{cls}") '
                f'and ForeverHUD.Gate("bagMissing","{cls}") and ForeverHUD.BagWanted() or false end')
            return d
        def class_reminder(name,parent,module,place,trigger,known,art,size):
            d=icon(p,name,parent,cls,module,trigger,size,known=known)
            d.update(iconSource=0,displayIcon='Interface\\Icons\\'+art,cooldown=False)
            # Shown only where it sits (the expanded upkeep row or the folded
            # tray) and only while its own module is on.
            d['triggers'][2]['trigger']['custom']=(f'function() return ForeverHUD and ForeverHUD.Gate("{place}","{cls}") '
                f'and ForeverHUD.Gate("{module}","{cls}") or false end')
            if known:
                # 0.13.18 (user, showing the in-game Firestone art beside the
                # reminder: "this should be firestone icon?"): the icon is the
                # learned spell's own (Create Firestone, Rockbiter Weapon,
                # Poisons, Summon Imp, Call Pet) from a native always-active
                # spell trigger, so it matches the action bar on this client.
                # The path stays as the fallback for an unreadable icon.
                # Trigger 2, before the gate, which stays last.
                art_trigger=cooldown(known);art_trigger.update(use_showgcd=False)
                d['triggers'][3]=d['triggers'][2]
                d['triggers'][2]=dict(trigger=art_trigger,untrigger={})
                d['iconSource']=2
            if known: p.eligibility[name]['requires']=place
            return d
        def stone_reminders(parent,place,size,dress):
            if cls!='WARLOCK': return
            base=parent if parent!=maintenance else prefix
            # Soulstone: trigger 1 item cooldown ready, 2 the spell's icon,
            # 3 the buff missing from the player, 4 the gate.
            ready_stone=dict(type='item',event='Cooldown Progress (Item)',itemName=SOULSTONE_ITEM,use_itemName=True,
                use_showgcd=False,genericShowOn='showOnReady',use_genericShowOn=True)
            d=class_reminder(base+' | Soulstone missing',parent,'stones',place,ready_stone,CREATE_SOULSTONE,'Spell_Shadow_SoulGem',size)
            no_buff=aura_trigger(SOULSTONE_BUFFS);no_buff.update(nativeFilters={},secretShowOn='showOnMissing')
            d['triggers'][4]=d['triggers'][3]
            d['triggers'][3]=dict(trigger=no_buff,untrigger={})
            breathe_plain(dress(d))
            # Healthstone: the companion counts the bags (as BagWanted() does
            # for the sleeping bag); the gate also wakes on bag changes.
            d=class_reminder(base+' | Healthstone missing',parent,'stones',place,p.always(),CREATE_HEALTHSTONE,'INV_Stone_04',size)
            gate=d['triggers'][3]['trigger']
            gate.update(events=EVENTS+' BAG_UPDATE_DELAYED',custom=(f'function() return ForeverHUD and ForeverHUD.NoHealthstone and ForeverHUD.Gate("{place}","{cls}") '
                f'and ForeverHUD.Gate("stones","{cls}") and ForeverHUD.NoHealthstone() or false end'))
            breathe_plain(dress(d))
        def plain_look(d):
            for sub in d['subRegions']:
                if sub.get('type')=='subtext': sub['text_visible']=False
            return d
        for module,hand,kind,name,known,art in weapon_enchants(cls):
            d=class_reminder(prefix+' | Weapon reminder | '+name+' missing',maintenance,module,'maintenance',enchant_trigger(hand,kind),known,art,24)
            for sub in d['subRegions']:
                if sub.get('type')=='subtext': sub['text_visible']=False
            breathe_plain(d)
        if cls in PET_REMINDER:
            known,art=PET_REMINDER[cls]
            d=class_reminder(prefix+' | Pet missing',maintenance,'petMissing','maintenance',pet_missing_trigger(),known,art,24)
            for sub in d['subRegions']:
                if sub.get('type')=='subtext': sub['text_visible']=False
            quiet_after_sacrifice(d)
            breathe_plain(d)
        stone_reminders(maintenance,'maintenance',24,plain_look)
        well_fed_reminder(prefix+' | Well Fed missing',maintenance,'maintenance',24)
        bag_reminder(prefix+' | Sleeping bag missing',maintenance,'maintenance',24)
        if cls=='WARRIOR':
            # Rend (damage) joins the centred DoT row over Health; Battle Shout
            # (a buff) joins the centred buff row over the resource bar.
            for name,seed,unit,missing,remaining in (
                ('Rend missing',772,'target',True,False),
                ('Battle Shout missing',6673,'player',True,False),
                ('Battle Shout expiring',6673,'player',False,True)):
                trigger=aura_trigger([seed],unit,unit=='target')
                if unit=='player': trigger['nativeFilters']={}
                trigger.update(secretShowOn='showOnMissing' if missing else 'showOnActive',
                    secretUseRem=remaining,secretRem=15,secretRemOperator='<=')
                reminder=icon(p,prefix+' | '+name,dots if unit=='target' else effects,cls,'dots' if unit=='target' else 'buffs',trigger,DOT_SIZE,modern=True)
                if unit=='target':
                    reminder['triggers'][2]['trigger']['custom']='function() return ForeverHUD and ForeverHUD.Gate("dots","WARRIOR") and ForeverHUD.ReminderContext() or false end'
            # 0.13.6: the "Usable proc" row under the Health bar is gone; the
            # same four native Action Usable checks are Warrior suggestions.
        # FA's native Aura Start/Main settings bind playback to aura assignment
        # and lifetime. No helper hooks or alpha readback on native buttons.
        for tier,seeds in EFFECTS[cls].items():
            priority={'low':2,'blood':3,'eyes':4,'medium':5,'major':6,'defense':7}[tier]
            effect=texture(p,prefix+' | FX | '+tier,frame,cls,'fx',
                'crest-'+cls.lower() if tier in ('major','defense') else 'runes',
                110+priority*10,110+priority*10,y=13,color=rgba(c['accent'],.4),level=priority)
            if tier in ('major','defense'): effect['blendMode']='BLEND'
            else: effect['blendMode']='ADD'
            effect.update(inverse=True,blizzardAuraDisplay=dict(maxIcons=1,sharedDisplay=True,actionSounds=False,
                auraStart=dict(type='zoom' if tier in ('major','defense') else 'fade',duration=.35),
                auraMain=dict(type='pulse',duration=1.6)))
            p.triggers(effect,[aura_trigger(seeds)],cls,'fx')
            flag=f'FOREVERHUD_{cls}_fx_'+effect['uid'];effect['load']['loadFlag']=flag
            p.eligibility[effect['id']]=dict(cls=cls,module='fx',seeds=seeds,flag=flag,kind='aura')
            if tier in ('medium','major','defense'):
                # Coordinated resource trim is native too and folds with bars.
                trim=texture(p,prefix+' | FX trim | '+tier,frame,cls,'fx','divider',470,32,y=13,color=rgba(c['accent'],.5),level=priority)
                trim.update(inverse=True,blizzardAuraDisplay=copy.deepcopy(effect['blizzardAuraDisplay']))
                p.triggers(trim,[aura_trigger(seeds)],cls,'fx')
                trim['triggers'][2]['trigger']['custom']=f'function() return ForeverHUD and ForeverHUD.Gate("fx","{cls}") and ForeverHUD.Gate("resources","{cls}") or false end'
                flag=f'FOREVERHUD_{cls}_fx_'+trim['uid'];trim['load']['loadFlag']=flag
                p.eligibility[trim['id']]=dict(cls=cls,module='fx',requires='resources',seeds=seeds,flag=flag,kind='aura')
        powerfx=texture(p,prefix+' | FX resource intensity',frame,cls,'fx','runes',154,154,y=13,color=rgba(c['accent']),level=1)
        powerfx['alpha']=0
        powerfx['load']['loadFlag']=f'FOREVERHUD_{cls}_fx_power'
        p.triggers(powerfx,[dict(type='unit',event='Power',unit='player',use_unit=True)],cls,'fx')
        powerfx['triggers'][2]['trigger']['custom']=f'function() return ForeverHUD and ForeverHUD.Gate("fx","{cls}") and ForeverHUD.InCombat() or false end'
        powerfx['conditions']=[dict(check=dict(trigger=1,variable='percentpower',op='>=',value=threshold),
            changes=[dict(property='alpha',value=alpha)]) for threshold,alpha in ((65,.1),(80,.3),(95,.48))]
        # 0.8 retracted tray, shown only while folded (module "tray", gate
        # Retracted). Kept minimal (0.9.1: no health/resource percentages):
        # the class counter under the seal, then a centred Modern Aura Group
        # with missing upkeep and food, drink and Well Fed (matched by name).
        tray=prefix+' | Tray'; p.group(tray,prefix,cls,'tray')
        # 0.9.2: one centred horizontal row under the seal, every icon in the
        # same style. The counter is an ordinary display, which ForeverAuras
        # chains into a screen-mode Modern Aura Group like the aura icons.
        row=tray+' | Row'; p.group(row,tray,cls,'tray',y=TRAY_ROW1_Y).update(CENTRED_FLOW,blizzardFlowSpacing=TRAY_SPACING)
        # 0.14.31 (user: "icon can be smaller like similar size of buffs, maybe
        # on the left side follows by the missing buffs on the right"): in the
        # Minimal style the class seal is the row's first icon, the same size
        # as the others, and the large folded seal gives way (RowSeal()).
        # An ordinary icon like the shard counter; the companion puts its
        # click button on it.
        mark=icon(p,row+' | Seal',row,cls,'tray',p.always(),ROW_SEAL)
        # 0.14.33 (user: "just the class icon is spell size"): dressed like the
        # other tray icons (ring and frame), and zoomed past the crest art's
        # transparent margin (about 6% a side), so it fills the same square.
        mark.update(iconSource=0,displayIcon=MEDIA+'glyph-'+cls.lower(),cooldown=False,zoom=ROW_SEAL_ZOOM)
        # 0.14.34 (user: "the class icon should be just icon, no wrapper
        # line"): the crest alone, without the ring, the frame or text.
        # 0.14.37 (user, screenshot of the column: "basic alligning?"): a
        # Modern Aura Group lines its members up by their top-left corners
        # (ForeverAuras SecretAuraFlow GROWTH: start = "TOPLEFT"), so a 52 px
        # square sat 9 px right of the 34 px icons under it. The seal's box is
        # now TRAY_ICON across the row or column and ROW_SEAL along it; the
        # icon texture itself is clear and the crest is a texture sub-region
        # that overhangs the box evenly, so it stays square and centred.
        mark.update(height=TRAY_ICON,color=[1,1,1,0])
        for sub in mark['subRegions']:
            if sub.get('type')=='subtext': sub['text_visible']=False
            if sub.get('type')=='subtexture':
                # 0.14.38 (user: "it's too complicate in small icon"): the
                # simpler class icon here (0.14.39: a painted object with no
                # ring, same file name); the painted crest stays on the large
                # seals, the settings header and the minimap button.
                sub.update(textureTexture=MEDIA+'glyph-'+cls.lower(),xOffset=ROW_SEAL_PAD,yOffset=ROW_SEAL_PAD+(ROW_SEAL-TRAY_ICON)//2)
        mark['triggers'][2]['trigger']['custom']=(f'function() return ForeverHUD and ForeverHUD.Gate("tray","{cls}") '
            'and ForeverHUD.RowSeal and ForeverHUD.RowSeal() or false end')
        if c.get('extra')=='shards':
            # The carried reagent count on its own item icon (native Item Count).
            shards=icon(p,row+' | Soul Shards',row,cls,'tray',dict(type='item',event='Item Count',itemName=6265,
                use_itemName=True,use_exact_itemName=True,use_includeBank=False,use_includeWarBandBank=False,use_includeCharges=False),
                TRAY_ICON)
            # One count, in the corner like the other tray icons' stacks.
            for sub in shards['subRegions']:
                if sub.get('type')=='subtext' and sub.get('text_text')=='%p': sub['text_visible']=False
            # Same look as the Modern aura icons beside it: ForeverAuras draws
            # those as native aura buttons, art inset inside a dark ring that
            # cannot be restyled, so this ordinary icon copies the ring (under
            # the frame, above the art).
            shards['subRegions'].insert(1,dict(type='subborder',border_visible=True,border_color=TRAY_RING_COLOR,
                border_edge='Square Full White',border_size=TRAY_RING,border_offset=0))
            # 0.9.5: the native buttons carry our frame tight around the art
            # (measured in game: ~43 px against ~56 px for the 8 px outset),
            # so this ordinary icon uses the same tight frame.
            for sub in shards['subRegions']:
                if sub.get('type')=='subtexture': sub.update(xOffset=TRAY_FRAME_OUTSET,yOffset=TRAY_FRAME_OUTSET)
            # 0.14.3: a red glow while fewer than LOW_SHARDS are carried.
            shards['subRegions'].append(dict(LOW_SHARD_GLOW))
            shards.setdefault('conditions',[]).append(dict(check=dict(trigger=1,variable='stacks',op='<',value=LOW_SHARDS),
                changes=[dict(property=f'sub.{len(shards["subRegions"])}.glow',value=True)]))
        upkeeps=[(seeds,name,None) for seeds,name,missing in UPKEEP.get(cls,[]) if missing]
        solo_names={name for seeds,name in SOLO_UPKEEP.get(cls,[])}
        upkeeps+=[(seeds,name,None) for seeds,name in SOLO_UPKEEP.get(cls,[])]
        if cls=='WARLOCK': upkeeps+=[([687,706,28176],'Demon armor',None),(SOUL_LINK,'Soul Link',None),
            (SACRIFICE_BUFFS,'Demonic Sacrifice',[DEMONIC_SACRIFICE])]
        for seeds,name,learned in upkeeps:
            trigger=aura_trigger(seeds);trigger.update(nativeFilters={},secretShowOn='showOnMissing')
            d=breathe(icon(p,f'{row} | Upkeep reminder | {name} missing',row,cls,'tray',trigger,TRAY_ICON,modern=True))
            if learned: p.eligibility[d['id']]['seeds']=learned
            p.eligibility[d['id']]['requires']='upkeep'
            if name in solo_names: solo_only(d)
        for module,hand,kind,name,known,art in weapon_enchants(cls):
            breathe_plain(tray_look(class_reminder(f'{row} | Weapon reminder | {name} missing',row,module,'tray',enchant_trigger(hand,kind),known,art,TRAY_ICON)))
        if cls in PET_REMINDER:
            known,art=PET_REMINDER[cls]
            d=tray_look(class_reminder(f'{row} | Pet missing',row,'petMissing','tray',pet_missing_trigger(),known,art,TRAY_ICON))
            quiet_after_sacrifice(d);breathe_plain(d)
        stone_reminders(row,'tray',TRAY_ICON,tray_look)
        for name in ('Food','Drink','Well Fed'):
            # Aura names expand natively to every spell ID with that name
            # (ForeverAuras BlizzardAuraDisplay GetSpellIDs), so no ID list.
            d=icon(p,f'{row} | {name}',row,cls,'tray',aura_trigger([name]),TRAY_ICON,modern=True)
        # Removes its own discovery entry, so the name-matched loop below
        # leaves its switch alone; the install cue stays last in the row.
        well_fed_reminder(f'{row} | Well Fed missing',row,'tray',TRAY_ICON)
        bag_reminder(f'{row} | Sleeping bag missing',row,'tray',TRAY_ICON)
        # 0.13.5: the install cue is an icon in this row, not a line of its
        # own, so every notification sits on one horizontal line. It is an
        # ordinary icon like the shard counter; the companion only answers
        # NeedsAuras() (bundled build newer than the installed one) and lays
        # an invisible click area over the row.
        cue=icon(p,row+' | Install',row,cls,'tray',p.always(),TRAY_ICON)
        cue.update(iconSource=0,displayIcon=INSTALL_ICON,cooldown=False)
        for sub in cue['subRegions']:
            if sub.get('type')=='subtext': sub['text_visible']=False
            if sub.get('type')=='subtexture': sub.update(xOffset=TRAY_FRAME_OUTSET,yOffset=TRAY_FRAME_OUTSET)
        cue['subRegions'].insert(1,dict(type='subborder',border_visible=True,border_color=TRAY_RING_COLOR,
            border_edge='Square Full White',border_size=TRAY_RING,border_offset=0))
        cue['subRegions'].append(dict(MISSING_GLOW))
        cue['triggers'][2]['trigger']['custom']=(f'function() return ForeverHUD and ForeverHUD.Gate("tray","{cls}") '
            'and ForeverHUD.NeedsAuras and ForeverHUD.NeedsAuras() or false end')
        # Name-matched tray icons follow the tray module only: a name is not a
        # learned spell for discovery. Upkeep reminders keep their learned-
        # spell eligibility, so an unlearned buff never nags.
        for d in p.displays:
            entry=p.eligibility.get(d['id'])
            if d['id'].startswith(tray+' | ') and entry and any(isinstance(seed,str) for seed in entry['seeds']):
                p.eligibility.pop(d['id'])
                d['load']['loadFlag']=f'FOREVERHUD_{cls}_tray'
        # 0.14.34 (user: "should be vertical theme too"): the Vertical style
        # shows the same icons top to bottom, the class icon first. A Modern
        # Aura Group reads its growth from saved data, so the column is a
        # second group holding a copy of every row icon. Only the gate
        # differs ("trayColumn"); a copy shares its original's load flag and
        # discovery seeds. The companion's Gate shows one of them.
        # 0.14.35 (user: "should like any other theme, right click can open
        # config, movable, hints mouseover"): the Minimal style gets a third
        # copy, a line growing right from the class icon. An icon in a Modern
        # Aura Group is drawn as a copy while the display is parked off
        # screen, and the centred row's places depend on unreadable widths,
        # so the companion's button could not follow the class icon there. A
        # line and a column start at a fixed point: the HUD's anchor.
        def twin_group(name,flow,gate):
            group=tray+' | '+name; p.group(group,tray,cls,'tray',y=TRAY_COLUMN_Y).update(flow,blizzardFlowSpacing=TRAY_SPACING)
            def regate(value):
                if isinstance(value,str): return value.replace('Gate("tray"',f'Gate("{gate}"')
                if isinstance(value,dict): return {k:regate(v) for k,v in value.items()}
                if isinstance(value,list): return [regate(v) for v in value]
                return value
            for d in [d for d in p.displays if d.get('parent')==row]:
                twin=regate(copy.deepcopy(d))
                twin['id']=group+d['id'][len(row):]
                twin['uid']=hashlib.sha256(twin['id'].encode()).hexdigest()[:11]
                twin['parent']=group
                p.by_id[group]['controlledChildren'].append(twin['id'])
                p.displays.append(twin);p.by_id[twin['id']]=twin
                if d['id'] in p.eligibility: p.eligibility[twin['id']]=copy.deepcopy(p.eligibility[d['id']])
        twin_group('Column',COLUMN_FLOW,'trayColumn')
        # The column's seal is the row's turned on its side: narrow, tall.
        column_seal=p.by_id[tray+' | Column | Seal']
        column_seal.update(width=TRAY_ICON,height=ROW_SEAL)
        for sub in column_seal['subRegions']:
            if sub.get('type')=='subtexture': sub.update(xOffset=ROW_SEAL_PAD+(ROW_SEAL-TRAY_ICON)//2,yOffset=ROW_SEAL_PAD)
        twin_group('Line',LINE_FLOW,'trayLine')
        # 0.9 spell suggestions: a fixed row over Health. Each rule is a
        # native check (power/health curve, Show On Missing, aura active);
        # nothing is inferred in Lua. Protected percentages cannot be
        # combined natively, so each rule tests a single value.
        specs=SUGGESTIONS.get(cls,{})
        if specs:
            # 0.11: actions chain in the rotation row; threshold cues sit by their bar.
            suggest=prefix+' | Suggest'; p.group(suggest,prefix,cls,'suggest',x=SUGGEST_ROW_X,y=SUGGEST_Y).update(SUGGEST_FLOW)
            cues=prefix+' | Suggest cues'
            # No empty groups: only classes with a threshold cue get one.
            if any(r['kind']=='curve' for rules in specs.values() for r in rules): p.group(cues,prefix,cls,'suggest')
            in_target=f'function() return ForeverHUD and ForeverHUD.Gate("suggest","{cls}") and ForeverHUD.SuggestTarget() or false end'
            for spec,rules in specs.items():
                actions=[r for r in rules if r['kind']!='curve']
                spots=[{'player':MANA_CUE,'pet':PET_CUE,'target':EXECUTE_CUE}[r['unit']] for r in rules if r['kind']=='curve']
                assert len(set(spots))==len(spots),(cls,spec,'one cue per spot')
                # The execute slot is the row's fifth place, so it leaves four for actions.
                assert len(actions)<=SUGGEST_MAX-(EXECUTE_CUE in spots),(cls,spec)
                # Leveling keeps the 0.9 display IDs; each spec has its own.
                base=suggest if spec=='Leveling' else f'{suggest} | {spec}'
                for rule in rules:
                    name=f"{base} | {rule['name']}"
                    if rule['kind']=='curve':
                        t=dict(type='unit',event=rule['event'],unit=rule['unit'],use_unit=True)
                        if rule.get('powertype') is not None: t.update(use_powertype=True,powertype=rule['powertype'])
                        (cx,cy)={'player':MANA_CUE,'pet':PET_CUE,'target':EXECUTE_CUE}[rule['unit']]
                        size=SUGGEST_SIZE if rule['unit']=='target' else CUE_SIZE
                        d=icon(p,name,cues,cls,'suggest',t,size,x=cx,y=cy,known=rule['known'])
                        d.update(iconSource=0,displayIcon='Interface\\Icons\\'+rule['icon'],alpha=0)
                        d['subRegions'][2]['text_visible']=False;d['subRegions'][3]['text_visible']=False
                        # Hidden unless the native curve says the value is at or under the threshold.
                        d['conditions']=[dict(check=dict(trigger=1,variable=rule['variable'],op='<=',value=rule['at']),
                            changes=[dict(property='alpha',value=SUGGEST_ALPHA if rule['unit']=='target' else 1)])]
                        # 0.14.19: cues sit by the bars, so the mini (Stay
                        # folded) layout hides them: Gate("cue") is the
                        # suggest gate, off while that layout shows.
                        gate=d['triggers'][2]['trigger']['custom']
                        assert 'Gate("suggest",' in gate,gate
                        d['triggers'][2]['trigger']['custom']=(in_target if rule['unit']=='target' else gate).replace('Gate("suggest"','Gate("cue"')
                    elif rule['kind'] in ('missing','buff'):
                        target=rule['kind']=='missing'
                        # Own buffs (Slice and Dice, Shadowform...) only come from
                        # the player, so the default cast-by-you filter stays.
                        t=aura_trigger([rule['seed']],'target' if target else 'player',target);t['secretShowOn']='showOnMissing'
                        d=icon(p,name,suggest,cls,'suggest',t,SUGGEST_SIZE,known=rule.get('cast'),modern=True)
                        d['triggers'][2]['trigger']['custom']=in_target
                        if rule.get('talent'): p.eligibility[d['id']].update(seeds=rule['talent'])
                        if rule.get('icon'): d.update(iconSource=0,displayIcon='Interface\\Icons\\'+rule['icon'])
                    elif rule['kind']=='ready':
                        d=icon(p,name,suggest,cls,'suggest',dict(type='spell',event='Action Usable',spellName=rule['seed'],
                            use_spellName=True,use_exact_spellName=False,use_ignoreSpellCooldown=False,use_targetRequired=True),
                            SUGGEST_SIZE,known=rule['seed'])
                        d['subRegions'][2]['text_visible']=False;d['subRegions'][3]['text_visible']=False
                        d['triggers'][2]['trigger']['custom']=in_target
                    else:
                        t=aura_trigger(rule['seed'] if isinstance(rule['seed'],list) else [rule['seed']])
                        if rule.get('stacks'): t.update(secretUseStacks=True,secretStacks=rule['stacks'],secretStacksOperator='>=')
                        d=icon(p,name,suggest,cls,'suggest',t,SUGGEST_SIZE,modern=True)
                        if rule.get('talent'): p.eligibility[d['id']].update(seeds=rule['talent'])
                    if rule['kind']!='curve': d['alpha']=SUGGEST_ALPHA
                    d['subRegions'].append(dict(SUGGEST_GLOW))
                    # The companion loads only the list for the current spec.
                    p.eligibility[d['id']].update(spec=spec)
        alerts=prefix+' | Alerts'; p.group(alerts,prefix,cls,'base')
        for seed,priority in ALERTS[cls]:
            alert=p.add(prefix+f' | Ready alert | {seed}','empty',alerts,cls,'alerts',width=1,height=1)
            p.triggers(alert,[dict(type='spell',event='Cooldown Ready (Spell)',spellName=seed,
                use_spellName=True,use_exact_spellName=False,use_ignoreSpellKnown=False,use_ignoreoverride=False)],cls,'alerts')
            alert['triggers'][2]['trigger']['custom']=f'function() return ForeverHUD and ForeverHUD.AlertGate("{cls}") or false end'
            flag=f'FOREVERHUD_{cls}_alerts_'+alert['uid'];alert['load']['loadFlag']=flag
            p.eligibility[alert['id']]=dict(cls=cls,module='alerts',seeds=[seed],flag=flag,kind='ability')
            alert['actions']['start']=dict(do_custom=True,custom=f'if ForeverHUD then ForeverHUD.ReadyAlert("{alert["id"]}", {seed}, {priority}) end')
        # A second bar is optional; Blizzard's original cast bar is untouched.
        if c.get('pet'):
            pet_bar=bar(p,prefix+" | Pet health",resources,cls,"pet",dict(type="unit",event="Health",unit="pet",use_unit=True),
                x=-138,y=-13,width=180,height=7,color=rgba(PET_HEALTH_COLOR),text="%p",label='Pet')
            pet_bar['load']['loadFlag']=f'FOREVERHUD_{cls}_petBar'
            # 0.14.13 (user: "pet bar is invisiable to me, too small, maybe a
            # smaller globe under big globe? left bottom corner?"): a small pet
            # globe against the Health globe's lower left, same ID as the
            # 0.14.6 short pet bar it replaces.
            pet_globe=globe(p,prefix+" | Pet health | Globe",resources,cls,"pet",*PET_GLOBE_AT,PET_GLOBE_FILL,PET_GLOBE_SIZE,
                dict(type="unit",event="Health",unit="pet",use_unit=True),PET_HEALTH_COLOR,'%percenthealth%%',11)
            pet_globe['load']['loadFlag']=f'FOREVERHUD_{cls}_petGlobe'
            # 0.14.16 (user screenshot: the pet bar showing "inf" with no pet
            # out, the demon dismissed or sacrificed): both pet displays also
            # need a living pet, one more native Conditions trigger (Has Pet)
            # before the gate, which stays last.
            for d in (pet_bar,pet_globe):
                gate=max(k for k in d['triggers'] if isinstance(k,int))
                d['triggers'][gate+1]=d['triggers'][gate]
                d['triggers'][gate]=dict(trigger=dict(type='unit',event='Conditions',unit='player',use_HasPet=True),untrigger={})
        if c.get('extra')=="shards":
            d=p.add(prefix+" | Soul Shards","text",resources,cls,"pet",x=138,y=-13,displayText="%c: %s  |TInterface\\Icons\\INV_Misc_Gem_Amethyst_02:12|t",
                font="Friz Quadrata TT",fontSize=11,outline="OUTLINE",color=rgba(c['accent']),justify="CENTER",
                automaticWidth="Auto",fixedWidth=180,wordWrap="WordWrap",customTextUpdate='event',
                customText='function() return ForeverHUD and ForeverHUD.L("Soul Shards") or "Soul Shards" end')
            # Count the carried reagent, not a guessed modern Soul Shard power.
            p.triggers(d,[dict(type="item",event="Item Count",itemName=6265,use_itemName=True,use_exact_itemName=True,
                use_includeBank=False,use_includeWarBandBank=False,use_includeCharges=False)],cls,"pet")
            # 0.14.3: the count turns red while fewer than LOW_SHARDS are carried.
            d.setdefault('conditions',[]).append(dict(check=dict(trigger=1,variable='stacks',op='<',value=LOW_SHARDS),
                changes=[dict(property='color',value=LOW_SHARD_COLOR)]))
        elif c.get('extra')=="combo":
            combo=bar(p,prefix+" | Combo points",resources,cls,"pet",dict(type="unit",event="Power",unit="player",use_unit=True,
                use_powertype=True,powertype=4),width=100,height=5,y=-155,color=rgba(RESOURCE_STYLES[4]['color']),text='%p / %t')
            if cls=='DRUID':
                combo['triggers'][2]['trigger']['custom']='function() return ForeverHUD and ForeverHUD.Gate("pet","DRUID") and ForeverHUD.ComboAllowed() or false end'
        elif c.get('extra')=="swing":
            for i,hand in enumerate([0,2] if cls=="HUNTER" else [0,1]):
                swing=bar(p,prefix+f" | Swing {hand}",resources,cls,"pet",dict(type="unit",event="Swing Timer",swingType=hand,use_swingType=True),
                    width=100,height=4,x=-55+i*110,y=-153,color=rgba(c['accent']),text="%p")
                if hand==1: swing['load']['loadFlag']='FOREVERHUD_WARRIOR_pet_offhand'
        elif c.get('extra')=="totems":
            for slot in range(1,5):
                icon(p,prefix+f" | Totem {slot}",resources,cls,"pet",dict(type="spell",event="Totem",unit="player",
                    use_totemType=True,totemType=slot,use_inverse=False,use_clones=False),24,x=180+(slot-2.5)*32,y=-157)
        if cls in ('SHAMAN','ROGUE'):
            for i,hand in enumerate(('main','off') if cls=='ROGUE' else ('main',)):
                icon(p,prefix+' | Weapon coating | '+hand,auras,cls,'buffs',dict(type='item',event='Weapon Enchant',
                    weapon=hand,enchantKind='imbue' if cls=='SHAMAN' else 'temporary',showOn='showOnActive',use_enchant=False),DOT_SIZE,
                    # Not a Modern aura, so not in the centred row: fixed slots
                    # on the rim just past the resource bar's outer end.
                    x=BAR_X+90+16+i*DOT_STEP,y=DOT_ROW_Y)
        # FA computes frame levels from controlledChildren, not a display's
        # frameLevel field. Put ordered FX behind foreground bars/icons/seal.
        frame_group=p.by_id[frame]
        children=frame_group['controlledChildren']
        layers=[id for id in children if ' | FX' in id]
        layers.sort(key=lambda id:p.by_id[id]['information'].get('fxPriority',0))
        foreground=[id for id in children if id not in layers]
        seal=foreground.index(prefix+' | Seal')
        frame_group['controlledChildren']=foreground[:seal]+layers+foreground[seal:]
        # Organising sections only: no loose leaves at the class root.
        loose=[id for id in group['controlledChildren'] if 'controlledChildren' not in p.by_id[id]]
        assert not loose,f'Loose displays at {prefix}: {loose}'
    # A newer import must fail closed while an older helper is still loaded.
    # Checking the table alone allowed hundreds of missing-method errors.
    for display in p.displays:
        containers=[display]+[action for action in display['actions'].values()]
        containers += [entry['trigger'] for key,entry in display['triggers'].items() if isinstance(key,int)]
        for container in containers:
            for key in ('custom','customText','customSort'):
                code=container.get(key)
                if isinstance(code,str) and 'ForeverHUD' in code:
                    guard=f'ForeverHUD and ForeverHUD.importAPI == {IMPORT_API}'
                    container[key]=code.replace('if ForeverHUD then',f'if {guard} then').replace('return ForeverHUD and ',f'return {guard} and ')
    # Every class display carries its class's update tag, so FA links the
    # installed group to the build the companion offers.
    for display in p.displays[1:]:
        display['url']=update_url(owner_of(display))
    message='Companion update required: install ForeverHUD and /reload before importing.'
    for display in p.displays:
        if 'controlledChildren' in display:
            custom=[key for key,action in display['actions'].items() if action.get('do_custom')]
            assert not custom,f'Group {display["id"]} has custom {custom} actions ForeverAuras never compiles'
    for display in p.displays[1:]:
        if display['id'].endswith(' | Class name'):
            display['actions']['init']['custom']=(f'if ForeverHUD and ForeverHUD.importAPI == {IMPORT_API} then ForeverHUD.Bind() '
                f'else local message="{message}"; print("ForeverHUD {VERSION}: "..(ForeverHUD and ForeverHUD.L and ForeverHUD.L(message) or message)) end')
    return dict(m="d",v=2000,s="1.3.5",d=p.displays[0],c=p.displays[1:]),p.eligibility

def class_import(data, owner):
    """A native update is scoped to the Core or one class UID, never the
    combined root, so it cannot remove other installed groups."""
    selected=[copy.deepcopy(d) for d in data['c'] if owner_of(d)==owner]
    root=next(d for d in selected if d['id']==root_id(owner))
    root.pop('parent',None)
    # A standalone root follows the companion anchor like the combined root.
    root.update(anchorFrameType='SELECTFRAME',anchorFrameFrame='ForeverHUDAnchor',anchorFrameParent=True)
    root['desc']=('ForeverHUD '+VERSION+' Core, shared by every class. Install it with your class group; controls: /fhud.'
        if owner==CORE else
        'ForeverHUD '+VERSION+' / '+CLASSES[owner]['name']+' only. Needs the ForeverHUD Core group; controls: /fhud.')
    return dict(m=data['m'],v=data['v'],s=data['s'],d=root,c=[d for d in selected if d is not root])

def write_import(data, source, target):
    source.parent.mkdir(parents=True,exist_ok=True)
    target.parent.mkdir(parents=True,exist_ok=True)
    source.write_text('return '+lua(data)+'\n',**LF)
    subprocess.run(['lua',str(ROOT/'scripts/codec.lua'),'encode',str(source),str(target)],check=True)

def write_class_imports(data,dist):
    records=[]
    # Start clean so a renamed or removed class cannot leave a stale import
    # that would still be packaged.
    for folder in (dist/'classes',dist/'.build/classes'):
        if folder.exists(): shutil.rmtree(folder)
    for owner in [CORE]+list(CLASSES):
        value=class_import(data,owner)
        name='Core' if owner==CORE else CLASSES[owner]['name']
        target=dist/'classes'/('ForeverHUD-'+name+'.txt')
        write_import(value,dist/'.build/classes'/target.with_suffix('.lua').name,target)
        raw=target.read_bytes()
        records.append(dict(classToken=owner,name=name,file=target.name,characters=len(raw.rstrip(b'\n')),
            bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),displays=len(value['c'])+1,rootID=value['d']['id'],rootUID=value['d']['uid'],
            updateSlug=update_slug(owner),updateBuild=BUILD))
    (dist/'classes/manifest.json').write_text(json.dumps(dict(version=VERSION,imports=records),indent=2)+'\n',**LF)
    rows=['# Core and class imports','','## English','',
        'You normally do not need these files. Install the ForeverHUD addon, `/reload`, and open `/fa`: the Core and your class are listed under **ready to be installed** or **updates**, or type `/fhud install`. ForeverAuras shows its import window and you confirm.',
        'Every class needs `ForeverHUD-Core.txt` (health, resource, cast bar and the native cooldown and aura rows) plus its own class file (spells, effects and art).',
        'For manual import, paste the Core file, then one class file, into `/fa` → Import; choose **Update** for an existing group, not Import as Copy.',
        'Each file targets only its own group, preserving an existing combined parent and the other classes.',
        'Use the combined import for a fresh nine-class installation or to update an existing combined group.',
        '', '| Group | Import | Characters | Displays |','| --- | --- | ---: | ---: |']
    rows += [f"| {r['name']} | [{r['file']}]({r['file']}) | {r['characters']:,} | {r['displays']} |" for r in records]
    rows += ['', '## 简体中文', '',
        '通常无需使用这些文件。安装 ForeverHUD 插件后输入 `/reload` 并打开 `/fa`：核心和当前职业会出现在“待安装”或“更新”列表中，也可输入 `/fhud install`。ForeverAuras 会显示导入窗口，由你确认。',
        '每个职业都需要 `ForeverHUD-Core.txt`（生命、资源、施法条以及原生冷却和光环行）加上自己的职业文件（技能、特效和美术）。',
        '如需手动导入，先把核心文件、再把职业文件粘贴到 `/fa` → 导入；已有分组请选择“更新”，不要导入为副本。',
        '每份文件仅更新自身分组，保留原有合并父组和其他职业。',
        '合并文件用于首次安装九职业或更新已有合并组。',
        '', '| 分组 | 导入文件 | 字符数 | 显示数量 |', '| --- | --- | ---: | ---: |']
    rows += [f"| {'核心' if r['classToken']==CORE else CLASSES[r['classToken']]['zh']} | [{r['file']}]({r['file']}) | {r['characters']:,} | {r['displays']} |" for r in records]
    (dist/'classes/README.md').write_text('\n'.join(rows)+'\n',**LF)
    return records

def packaged_readme():
    return (ROOT/'README.md').read_text(**UTF8).replace('dist/classes/','imports/')

def zip_add(z,name,data):
    """Store one entry with fixed metadata, so equal bytes give an equal ZIP."""
    info=zipfile.ZipInfo(name,date_time=ZIP_DATE)
    info.compress_type=zipfile.ZIP_DEFLATED
    info.external_attr=0o644<<16
    z.writestr(info,data,compresslevel=9)

def write_package(target,dist):
    entries=[]
    for path in sorted((ROOT/'src/ForeverHUD').rglob('*')):
        if path.is_file() and path.suffix in ('.toc','.lua','.tga','.wav'):
            entries.append((path.relative_to(ROOT/'src').as_posix(),path.read_bytes()))
    entries.append(('ForeverHUD-All-Classes.txt',(dist/'ForeverHUD-All-Classes.txt').read_bytes()))
    for path in sorted((dist/'classes').iterdir()):
        if path.suffix in ('.txt','.json','.md'): entries.append(('imports/'+path.name,path.read_bytes()))
    entries.append(('README.md',packaged_readme().encode('utf-8')))
    for name in ('LICENSE','CHANGELOG.md'):
        if (ROOT/name).exists(): entries.append((name,(ROOT/name).read_bytes()))
    for path in sorted((ROOT/'docs').glob('*.md'))+[ROOT/'preview/foreverhud-warlock.png']:
        if path.exists(): entries.append((path.relative_to(ROOT).as_posix(),path.read_bytes()))
    for folder in ('docs/images','preview/classes','preview/states','preview/casting'):
        for path in sorted((ROOT/folder).glob('*.png')): entries.append((path.relative_to(ROOT).as_posix(),path.read_bytes()))
    with zipfile.ZipFile(target,'w') as z:
        for name,data in entries: zip_add(z,name,data)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--skip-media',action='store_true')
    args=parser.parse_args()
    dist=ROOT/'dist';dist.mkdir(exist_ok=True)
    if not args.skip_media:
        from media import build
        build(ROOT/'src/ForeverHUD/Media',CLASSES)
    from audio import build as build_audio
    build_audio(ROOT/'src/ForeverHUD/Audio')
    data,eligibility=generate()
    (dist/'ForeverHUD-All-Classes.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',**LF)
    write_import(data,dist/'ForeverHUD-All-Classes.lua',dist/'ForeverHUD-All-Classes.txt')
    records=write_class_imports(data,dist)
    # The encoded class imports ship inside the addon (no separate file, so the
    # TOC file list is unchanged), for ForeverAuras' companion install/update.
    bundled={r['classToken']:dict(slug=r['updateSlug'],build=BUILD,version=VERSION,rootID=r['rootID'],
        encoded=(dist/'classes'/r['file']).read_text(**UTF8).strip()) for r in records}
    resource_names={power:style['name'] for power,style in RESOURCE_STYLES.items()}
    class_colors={cls:dict(color=rgba(c['color']),accent=rgba(c['accent'])) for cls,c in CLASSES.items()}
    catalog=('-- Generated by scripts/build.py. Edit src/catalog.py or the generator.\nlocal _, E = ...\n'
        f'E.catalog = {lua(eligibility)}\nE.plans = {lua(PLANS)}\nE.schools = {lua(SCHOOLS)}\n'
        f'E.effectSpells = {lua(EFFECTS)}\nE.resourceNames = {lua(resource_names)}\n'
        f'E.classColors = {lua(class_colors)}\n'
        f'E.bundledImports = {lua(bundled)}\n')
    (ROOT/'src/ForeverHUD/Catalog.lua').write_text(catalog,**LF)
    target=dist/f'ForeverHUD-v{VERSION}.zip'
    write_package(target,dist)
    (dist/(target.name+'.sha256')).write_text(hashlib.sha256(target.read_bytes()).hexdigest()+'  '+target.name+'\n',**LF)
    print(f'Built {len(data["c"])+1} displays; {target.name} ({target.stat().st_size:,} bytes)')
if __name__=='__main__': main()
