import json
import re
import struct
import unittest
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
sys.path.insert(0,str(ROOT/'src'))
from build import generate, class_import, TITLE, UTF8, PRIMARY_Y, VERSION, CORE, CORE_ID, ART_STRATA, owner_of, root_id, SUGGESTIONS
from catalog import CLASSES, HEALTH_COLOR, PET_HEALTH_COLOR, UNKNOWN_RESOURCE_COLOR, RESOURCE_STYLES
from build import rgba, SLEEPING_BAG_BUFF, SLEEPING_BAG_ITEM, MEDIA, TRAY_ICON, ROW_SEAL, ROW_SEAL_PAD, HEALTHSTONES

def sections(c):
    """Class sections in draw order; Resources only for a pet or class extra."""
    return (['Frame']+(['Resources'] if c.get('pet') or c.get('extra') else [])+['Primary','Utility','Auras','Nameplates','Tray']
        +['Suggest']+(['Suggest cues'] if c['name'] in CUE_CLASSES else [])+['Alerts'])
# Classes whose suggestion lists include a threshold cue (mana, pet or execute).
CUE_CLASSES={'Warlock','Mage','Druid','Hunter','Shaman'}
# 0.14.6: Globes holds the Globes frame style's two shared globes.
CORE_SECTIONS=['Resources','Globes','Native rows','Native auras']

def subtree(by_id,root):
    """IDs reachable from root through controlledChildren, independent of load data."""
    found=[root]
    for child in by_id[root].get('controlledChildren',[]):found+=subtree(by_id,child)
    return found

class PackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pack,cls.eligibility=generate();cls.regions=[cls.pack['d']]+cls.pack['c']
    def test_restricted_alpha_is_never_animated(self):
        # 0.14.7: a condition on a restricted Health/Power value makes the
        # region's alpha a secret; FA's SetAnimAlpha then calls max() on it
        # when an alpha animation is cancelled with /fa open, which aborted
        # the 0.14.6 class import.
        checked=0
        for d in self.regions:
            restricted={k for k,t in d.get('triggers',{}).items() if isinstance(k,int) and t['trigger'].get('type')=='unit'
                and t['trigger'].get('event') in ('Health','Power')}
            secret=any(ch.get('property')=='alpha' and c.get('check',{}).get('trigger') in restricted
                for c in d.get('conditions',[]) for ch in c.get('changes',[]))
            if not secret: continue
            checked+=1
            for phase,anim in d.get('animation',{}).items():
                self.assertFalse(anim.get('type')!='none' and anim.get('use_alpha'),(d['id'],phase))
        self.assertGreater(checked,0)
    def test_class_switch_and_disabled_module_lifecycle(self):
        classes=set()
        for d in self.pack['c']:
            load=d['load']
            self.assertTrue(load['use_loadFlag'],d['id'])
            if d['id']==CORE_ID or d['id'].startswith(CORE_ID+' | '):
                # FA multi-select: loads for every supported class, gated at runtime.
                self.assertIs(load['use_class'],False,d['id'])
                self.assertEqual(load['class']['multi'],{cls:True for cls in CLASSES})
                self.assertTrue(load['loadFlag'].startswith('FOREVERHUD_CORE_'),d['id'])
                self.assertEqual(owner_of(d),CORE)
                continue
            self.assertTrue(load['use_class'],d['id'])
            classes.add(load['class']['single'])
            self.assertTrue(load['loadFlag'].startswith('FOREVERHUD_'+load['class']['single']+'_'))
        self.assertEqual(classes,set(CLASSES))
        self.assertEqual(self.pack['d']['controlledChildren'],[CORE_ID]+['ForeverHUD | '+c['name'] for c in CLASSES.values()])
    def test_class_import_scopes_preserve_ids_and_leave_other_classes_out(self):
        full={d['id']:d for d in self.pack['c']}
        seen=set()
        for cls in [CORE]+list(CLASSES):
            pack=class_import(self.pack,cls)
            rows=[pack['d']]+pack['c'];by_id={d['id']:d for d in rows}
            self.assertEqual(pack['d']['id'],root_id(cls))
            self.assertNotIn('parent',pack['d'])
            self.assertNotIn(TITLE,by_id,'Do not update a partial shared root')
            self.assertEqual(pack['d']['anchorFrameFrame'],'ForeverHUDAnchor','A standalone root follows the companion anchor')
            self.assertFalse(any(a.get('do_custom') for a in pack['d']['actions'].values()))
            if cls==CORE:
                for leaf in ('Health','Resource','Cast'):
                    init=by_id[CORE_ID+' | '+leaf]['actions']['init']['custom']
                    self.assertIn('importAPI == 2',init);self.assertIn('ForeverHUD.Bind()',init)
                self.assertFalse(any(d['regionType']=='texture' for d in rows),'Class art stays in class imports')
            else:
                guard=by_id[root_id(cls)+' | Class name']['actions']['init']['custom']
                self.assertIn('importAPI',guard);self.assertIn('ForeverHUD.Bind()',guard)
            # Independent of class_import's owner predicate: the file must be
            # exactly the root's reachable subtree.
            expected=set(subtree(full,root_id(cls)))
            self.assertEqual(set(by_id),expected)
            self.assertEqual(expected,{key for key,d in full.items() if owner_of(d)==cls})
            self.assertFalse(seen & expected,'Each class update must have a disjoint native UID scope')
            seen.update(expected)
            for d in rows:
                self.assertEqual(d['uid'],full[d['id']]['uid'])
                self.assertEqual(d['load'],full[d['id']]['load'])
                if d is not pack['d']:self.assertEqual(d,full[d['id']])
                if d.get('parent'):self.assertIn(d['parent'],by_id)
                for child in d.get('controlledChildren',[]):self.assertEqual(by_id[child]['parent'],d['id'])
        self.assertEqual(seen,set(full))
        self.assertTrue(all(d.get('parent') for d in self.pack['c']),'Class slicing must not mutate the combined pack')

    def test_readme_languages_configuration_and_screenshots(self):
        text=(ROOT/'README.md').read_text(**UTF8)
        english,chinese=text.split('## 简体中文',1)
        self.assertIn('## English',english)
        for section in (english,chinese):
            self.assertIn('Hide Blizzard',section)
            self.assertIn('Tracked Bars',section)
            self.assertIn('cdmsetup',section)
            self.assertIn('preview/casting/warlock-default.png',section)
            self.assertIn('preview/states/warlock-opening.png',section)
        images=re.findall(r'src="([^"]+)"',text)
        self.assertGreater(len(images),20)
        for name in images:self.assertTrue((ROOT/name).is_file(),name)

    def test_modern_auras_delegate_tracking_to_client(self):
        for d in self.regions:
            if d['triggers'][1]['trigger']['type']!='secretAura':continue
            t=d['triggers'][1]['trigger']
            self.assertEqual(t['auraTracking'],'native')
            self.assertIn(t['secretShowOn'],('showOnActive','showOnMissing'))
            self.assertEqual(t['nativeFilters'],{} if 'Battle Shout missing' in d['id'] or 'Battle Shout expiring' in d['id'] or ' | Upkeep' in d['id'] or d['id'].endswith((' | Well Fed missing',' | Sleeping bag missing')) else {'PLAYER':True})
            self.assertTrue(t['auraRankSpellIDs'])
            self.assertEqual(d['blizzardAuraDisplay']['maxIcons'],1)
            self.assertEqual(d['triggers']['secretFallback'],'none')
            self.assertNotIn('secretFallback',d)
            self.assertTrue(all(a['type']=='none' for a in d['animation'].values()))
            self.assertFalse(d['actions']['start']);self.assertFalse(d['actions']['finish'])
            self.assertEqual(d['conditions'],[])
            if t['unit']=='nameplate':
                self.assertEqual(d['anchorFrameType'],'NAMEPLATE')
                self.assertIn('_nameplates_',d['load']['loadFlag'])
    def test_localization_and_forever_seeds(self):
        warlock=CLASSES['WARLOCK']
        self.assertIn((1293817,'Conflagrate'),warlock['primary'])
        self.assertIn((1316697,'Wrack'),warlock['dots'])
        self.assertIn((980,'Bane of Agony'),warlock['dots'])
        self.assertIn((402174,'Penance'),CLASSES['PRIEST']['primary'])
        for d in self.regions:
            if d['id'].endswith(' | Class name'):self.assertEqual(d['displayText'],'')
        for c in CLASSES.values():
            ids=[id for id,name in c['primary']+c['utility']]
            self.assertEqual(len(ids),len(set(ids)),c['name'])
    def test_own_assets_and_no_combat_reconstruction(self):
        for d in self.regions:
            self.assertNotIn('Guos',json.dumps(d,ensure_ascii=False))
            for key in ('texture','groupIcon'):
                value=d.get(key,'')
                if value.startswith('Interface\\AddOns\\ForeverHUD\\'):
                    self.assertTrue((ROOT/'src/ForeverHUD'/value.split('ForeverHUD\\',1)[1].replace('\\','/')).is_file(),value)
        code=(ROOT/'src/ForeverHUD/Core.lua').read_text(**UTF8)
        for forbidden in ('COMBAT_LOG_EVENT_UNFILTERED','UnitAura(', 'GetAuraDataByIndex','GetSpellCooldown','SetScript("OnUpdate"'):
            self.assertNotIn(forbidden,code)
    def test_wow_texture_format(self):
        files=list((ROOT/'src/ForeverHUD/Media').glob('*.tga'))
        self.assertEqual(len(files),48,'0.14.38: nine small class icons; 0.14.14: nine class globe ornaments; 0.14.9: globe shade; 0.14.6: globe ring, band, liquid, shine and danger halo (0.12.1: the drawn shelf)')
        for path in files:
            header=path.read_bytes()[:18]
            self.assertEqual(header[2],2,'Uncompressed true-color TGA')
            width,height=struct.unpack('<HH',header[12:16])
            self.assertEqual(header[16],32,'RGBA')
            self.assertEqual(width & (width-1),0,'Power-of-two width')
            self.assertEqual(height & (height-1),0,'Power-of-two height')
    def test_hierarchy_and_wire_metadata(self):
        self.assertEqual(self.pack['m'],'d');self.assertEqual(self.pack['v'],2000)
        by_id={d['id']:d for d in self.regions}
        self.assertEqual(len(by_id),len(self.regions))
        self.assertEqual(len({d['uid'] for d in self.regions}),len(self.regions))
        self.assertEqual(by_id[TITLE]['anchorFrameFrame'],'ForeverHUDAnchor')
        listed=[]
        for d in self.regions:
            for child in d.get('controlledChildren',[]):
                self.assertEqual(by_id[child]['parent'],d['id'])
                listed.append(child)
        # Both directions, exactly once: nothing is detached or double-listed.
        self.assertEqual(sorted(listed),sorted(d['id'] for d in self.pack['c']))
        self.assertEqual(sorted(subtree(by_id,TITLE)),sorted(by_id))

    def test_update_tags_link_displays_to_bundled_build(self):
        build=sum(int(part)*scale for part,scale in zip(VERSION.split('.'),(10000,100,1)))
        self.assertNotIn('url',self.pack['d'],'The combined root is not a companion update target')
        for d in self.pack['c']:
            cls=owner_of(d)
            self.assertEqual(d['url'],f'https://wago.io/forever-hud-{cls.lower()}/{build}',d['id'])
            # FA's own parser: wago.io/<slug>/<number>
            self.assertRegex(d['url'],r'wago\.io/[^/]+/[0-9]+$')
        manifest=json.loads((ROOT/'dist/classes/manifest.json').read_text(**UTF8))
        for record in manifest['imports']:
            self.assertEqual(record['updateBuild'],build)
            self.assertEqual(record['updateSlug'],'forever-hud-'+record['classToken'].lower())

    def test_class_root_holds_only_sections(self):
        by_id={d['id']:d for d in self.regions}
        core=by_id[CORE_ID]['controlledChildren']
        self.assertEqual(core,[f'{CORE_ID} | {name}' for name in CORE_SECTIONS]+[CORE_ID+' | Cast'])
        for name in CORE_SECTIONS:
            section=by_id[f'{CORE_ID} | {name}']
            self.assertEqual((section['xOffset'],section['yOffset']),(0,0),'Sections must not move their displays')
            self.assertTrue(section['controlledChildren'],section['id'])
        for c in CLASSES.values():
            prefix='ForeverHUD | '+c['name']
            children=by_id[prefix]['controlledChildren']
            self.assertEqual(children,[f'{prefix} | {name}' for name in sections(c)])
            for name in ('Health','Resource','Cast','Native rows','Native cooldowns','Native tracked bars'):
                self.assertNotIn(f'{prefix} | {name}',by_id,'Shared displays live only in Core')
            for name in sections(c):
                section=by_id[f'{prefix} | {name}']
                self.assertIn(section['regionType'],('group','dynamicgroup'))
                self.assertTrue(section['controlledChildren'],section['id'])
            for name in ('Frame','Resources','Auras','Nameplates','Alerts'):
                if name not in sections(c): continue
                section=by_id[f'{prefix} | {name}']
                self.assertEqual((section['xOffset'],section['yOffset']),(0,0),'Sections must not move their displays')
            self.assertFalse(any(d['regionType'] in ('group','dynamicgroup') and not d['controlledChildren']
                for d in self.regions),'No empty placeholder groups')
            depth=lambda id:0 if id==prefix else 1+depth(by_id[id]['parent'])
            self.assertLessEqual(max(depth(id) for id in subtree(by_id,prefix)),3)
        # 0.13.6: Warrior reactive strikes are suggestions (glowing, in the
        # row), for every spec and without talents; the old unlit row is gone.
        self.assertFalse([d for d in self.regions if ' | Usable proc | ' in d['id']])
        for spec,first in (('Leveling','Overpower'),('Arms','Overpower'),('Fury','Execute'),('Protection','Revenge')):
            names=[r['name'] for r in SUGGESTIONS['WARRIOR'][spec]]
            self.assertEqual(names[0],first,spec)
            # 0.13.23: Protection trades Overpower for its target debuffs.
            if spec!='Protection': self.assertIn('Overpower',names,spec)
            self.assertIn('Victory Rush',names,spec)
        for name,seed in (('Overpower',7384),('Revenge',6572),('Execute',5308),('Victory Rush',402927)):
            d=by_id['ForeverHUD | Warrior | Suggest | '+name]
            t=d['triggers'][1]['trigger']
            self.assertEqual((t['event'],t['spellName'],t['use_targetRequired']),('Action Usable',seed,True))
            self.assertEqual(d['parent'],'ForeverHUD | Warrior | Suggest')
            self.assertEqual(self.eligibility[d['id']]['spec'],'Leveling')
            self.assertEqual([s['glowType'] for s in d['subRegions'] if s['type']=='subglow'],['buttonOverlay'])

    def test_native_effect_animation_and_resource_curve(self):
        effects=[d for d in self.regions if ' | FX | ' in d['id']]
        self.assertGreater(len(effects),30)
        for d in effects:
            self.assertEqual(d['triggers'][1]['trigger']['type'],'secretAura')
            self.assertIn(d['blizzardAuraDisplay']['auraStart']['type'],('fade','zoom'))
            self.assertEqual(d['blizzardAuraDisplay']['auraMain']['type'],'pulse')
        for cls,c in CLASSES.items():
            by_tier={d['id'].rsplit(' | ',1)[1]:d for d in effects if d['load']['class']['single']==cls}
            prefix=f"ForeverHUD | {c['name']}"
            frame=next(d for d in self.regions if d['id']==prefix+' | Frame')
            order=frame['controlledChildren']
            self.assertGreater(order.index(by_tier['defense']['id']),order.index(by_tier['major']['id']))
            # FA assigns frame levels depth-first in list order: FX stays behind the seal.
            self.assertLess(order.index(by_tier['defense']['id']),order.index(prefix+' | Seal'))
            self.assertLess(order.index(prefix+' | Living runes'),order.index(by_tier['major']['id']))
            resource=next(d for d in self.regions if d['id']==f"ForeverHUD | {c['name']} | FX resource intensity")
            self.assertEqual(resource['triggers'][1]['trigger']['event'],'Power')
            self.assertTrue(all(x['check']['variable']=='percentpower' for x in resource['conditions']))

    def test_native_cooldown_slots_and_maintenance_are_separate(self):
        by_id={d['id']:d for d in self.regions}
        for c in CLASSES.values():
            prefix='ForeverHUD | '+c['name']
            for slot in range(1,9):
                self.assertNotIn(f'{prefix} | Primary | Native {slot}',by_id,'Empty v0.3.2 slot groups are removed')
                icon=by_id[f'{prefix} | Primary | Native {slot} | Entry']
                self.assertEqual(icon['triggers'][1]['trigger']['event'],'Blizzard Cooldown Manager')
                self.assertEqual(icon['triggers'][1]['trigger']['cdmShow'],'cooldown')
                self.assertFalse(icon['triggers'][1]['trigger']['use_cdmShowGCD'])
                self.assertEqual(icon['parent'],prefix+' | Primary | Native '+('left' if slot<=4 else 'right'))
                self.assertEqual(by_id[icon['parent']]['regionType'],'dynamicgroup')
            if prefix+' | Maintenance' in by_id:
                self.assertIn('_maintenance',by_id[prefix+' | Maintenance']['load']['loadFlag'])
                # Upkeep is not damage: right of the resource bar, growing outward.
                self.assertGreater(by_id[prefix+' | Maintenance']['xOffset'],250)
                self.assertEqual(by_id[prefix+' | Maintenance']['grow'],'RIGHT')
            # 0.7: the DoT and buff rails are ForeverAuras Modern Aura Groups.
            # 0.12: one spine; they grow outward from the seal, the first icon's
            # inner edge at x=±52 (a 28 px icon centred at ±66).
            for name,x,growth in (('Target effects',-66,'LEFT'),('Player effects',66,'RIGHT')):
                rail=by_id[f'{prefix} | {name}']
                self.assertEqual((rail['xOffset'],rail['yOffset']),(x,40),rail['id'])
                self.assertEqual((rail['regionType'],rail['blizzardFlow'],rail['blizzardFlowGrowth']),('group',True,growth))
                for child in rail['controlledChildren']:
                    d=by_id[child]
                    self.assertEqual((d['xOffset'],d['yOffset']),(0,0),'Members take their place from the chain')
                    self.assertEqual(d['triggers'][1]['trigger']['type'],'secretAura','Only Aura (Modern) displays join the centred row')
            dots=by_id[prefix+' | Target effects']
            primary=by_id[prefix+' | Primary']
            self.assertGreaterEqual(primary['yOffset']-20,dots['yOffset']+12,'Wing icons clear the DoT row')
        tracked=by_id[CORE_ID+' | Native tracked bars | Entries']
        self.assertEqual(tracked['regionType'],'aurabar')
        self.assertEqual(tracked['triggers'][1]['trigger']['event'],'Blizzard CDM Buff')
        self.assertEqual(tracked['load']['loadFlag'],'FOREVERHUD_CORE_trackedBars')
        self.assertLess(by_id[CORE_ID+' | Native tracked bars']['xOffset'],-250,'Duration bars sit on the damage side')
        # 0.7.1: the native buff row mirrors the DoT row on the right rim.
        native=by_id[CORE_ID+' | Native player effects']
        # 0.12: grows right from the seal; a dynamic group centres its first icon on the origin.
        self.assertEqual((native['xOffset'],native['yOffset'],native['grow'],native['align']),(66,40,'RIGHT','CENTER'))
        # 0.12.1: thin shelf lines replace 0.12.0's groove slabs: under the rows
        # floating above the frame, starting at the seal, only in combat.
        for c in CLASSES.values():
            frame=f"ForeverHUD | {c['name']} | Frame"
            kids=by_id[frame]['controlledChildren']
            chassis=kids.index(f"ForeverHUD | {c['name']} | Chassis")
            self.assertFalse(any(' | Groove | ' in k for k in kids),'No groove slabs')
            for name,x,mirror in (('Left',-142,True),('Right',142,False)):
                g=by_id[f"ForeverHUD | {c['name']} | Shelf | {name}"]
                self.assertEqual((g['xOffset'],g['yOffset'],g['width'],g['height'],g['mirror']),(x,54,184,8,mirror),g['id'])
                self.assertTrue(g['texture'].endswith('shelf.tga'))
                self.assertGreater(kids.index(g['id']),chassis,'Drawn over the chassis')
                gate=g['triggers'][2]['trigger']['custom']
                self.assertIn('ForeverHUD.InCombat()',gate)
                self.assertIn('not ForeverHUD.Retracted()',gate)
        self.assertLessEqual(54+4,74-16,'Left shelf sits under the suggestion row')
        for side,growth in (('left','LEFT'),('right','RIGHT')):
            self.assertEqual(by_id[f'ForeverHUD | Warlock | Primary | Native {side}']['grow'],growth,'Wings grow out from the seal')
        self.assertEqual(by_id[CORE_ID+' | Native player effects | Entries']['width'],by_id['ForeverHUD | Warlock | Target effects | Immolate']['width'],'Same icon size as the DoT row')
        effects=[e for id,e in self.eligibility.items() if ' | Player effects | ' in id and not id.endswith('Demon armor')]
        self.assertTrue(effects and all(e.get('effect') for e in effects),'Curated class buffs give way to the native row in Forever mode')
        self.assertEqual(by_id[CORE_ID+' | Native items | Entries']['triggers'][1]['trigger']['event'],'Blizzard CDM Item')
        # 0.7.3: Demon armor warns natively when missing or in its last 15 s.
        for state,show,rem in (('missing','showOnMissing',False),('expiring','showOnActive',True)):
            reminder=by_id['ForeverHUD | Warlock | Upkeep reminder | Demon armor '+state]
            t=reminder['triggers'][1]['trigger']
            self.assertEqual(reminder['parent'],'ForeverHUD | Warlock | Maintenance')
            self.assertEqual((t['type'],t['secretShowOn'],t['secretUseRem']),('secretAura',show,rem))
            self.assertEqual(t['auraRankSpellIDs'],[687,706,28176])
            self.assertIn('_maintenance_',reminder['load']['loadFlag'])
        # 0.8.1: an upkeep buff covered by reminders has no "it's up" icon;
        # one without reminders keeps its active icon as the only cue.
        self.assertNotIn('ForeverHUD | Warlock | Player effects | Demon armor',by_id)
        # 0.13.4: every class's always-on self-buff reminds when missing;
        # none keeps a plain "it's up" icon.
        for cls,name in (('Mage','Arcane Intellect'),('Priest','Fortitude'),('Druid','Mark of the Wild'),
                ('Mage','Mage armor'),('Priest','Inner Fire'),('Hunter','Aspect'),('Paladin','Blessing'),('Shaman','Shield')):
            self.assertNotIn(f'ForeverHUD | {cls} | Upkeep | {name}',by_id)
            self.assertIn(f'ForeverHUD | {cls} | Upkeep reminder | {name} missing',by_id)
            self.assertIn(f'ForeverHUD | {cls} | Tray | Row | Upkeep reminder | {name} missing',by_id)
        self.assertFalse([d['id'] for d in self.regions if ' | Upkeep | ' in d['id']])
        # 0.14.42: Thorns reminds the Druid only outside a group, through the
        # native Group Type load option; Mark of the Wild reminds everywhere.
        for name in ('ForeverHUD | Druid | Upkeep reminder | Thorns missing','ForeverHUD | Druid | Upkeep reminder | Thorns expiring',
                'ForeverHUD | Druid | Tray | Row | Upkeep reminder | Thorns missing','ForeverHUD | Druid | Tray | Line | Upkeep reminder | Thorns missing',
                'ForeverHUD | Druid | Tray | Column | Upkeep reminder | Thorns missing'):
            load=by_id[name]['load']
            self.assertEqual((load['use_ingroup'],load['ingroup']),(True,dict(single='solo',multi={})))
            self.assertEqual(by_id[name]['triggers'][1]['trigger']['auraRankSpellIDs'],[467])
        self.assertNotIn('use_ingroup',by_id['ForeverHUD | Druid | Upkeep reminder | Mark of the Wild missing']['load'])
        self.assertEqual(len([d for d in self.regions if d['load'].get('use_ingroup')]),5)
        # An aspect has no duration, so it never gets an "expiring" reminder.
        self.assertNotIn('ForeverHUD | Hunter | Upkeep reminder | Aspect expiring',by_id)
        self.assertIn('ForeverHUD | Paladin | Upkeep reminder | Blessing expiring',by_id)
        # Raid-wide and alternative buffs count as present.
        aspect=by_id['ForeverHUD | Hunter | Upkeep reminder | Aspect missing']['triggers'][1]['trigger']['auraRankSpellIDs']
        self.assertTrue({13165,13163,5118}<=set(aspect))
        blessing=by_id['ForeverHUD | Paladin | Upkeep reminder | Blessing missing']['triggers'][1]['trigger']['auraRankSpellIDs']
        self.assertTrue({19740,25782,25898}<=set(blessing))

    def test_resource_colors_follow_native_type_across_classes(self):
        by_id={d['id']:d for d in self.regions}
        # One shared pair serves every class; the power type picks the colour.
        health=by_id[CORE_ID+' | Health']
        self.assertEqual(health['barColor'],rgba(HEALTH_COLOR))
        # 0.13: native absorb overlay (secret-safe in ForeverAuras), attached at
        # the full end and growing back, clipped to the bar, one translucent colour.
        t=health['triggers'][1]['trigger']
        self.assertEqual((t['use_showAbsorb'],t['absorbMode']),(True,'OVERLAY_FROM_END_REVERSE'))
        self.assertNotIn('use_showHealAbsorb',t)
        self.assertTrue(health['overlayclip'])
        self.assertEqual(len(health['overlays']),1)
        self.assertLess(health['overlays'][0][3],1,'Translucent over the health fill')
        self.assertFalse(any(d['triggers'][1]['trigger'].get('use_showAbsorb') for d in self.regions if d['id']!=health['id']),'Only the player Health bar')
        power=by_id[CORE_ID+' | Resource']
        self.assertEqual(power['barColor'],rgba(UNKNOWN_RESOURCE_COLOR))
        self.assertFalse(power['triggers'][1]['trigger'].get('use_powertype',False))
        mapping={rule['check']['value']:rule['changes'][0]['value'] for rule in power['conditions']}
        self.assertEqual(mapping,{kind:rgba(style['color']) for kind,style in RESOURCE_STYLES.items()})
        self.assertTrue(all(rule['check']['variable']=='powertype' for rule in power['conditions']))
        self.assertIn('ForeverHUD.ResourceLabel()',power['customText'])
        self.assertIn('ForeverHUD.StyleResource(',power['actions']['init']['custom'])
        self.assertIn('"CORE"',power['actions']['init']['custom'])
        for c in CLASSES.values():
            prefix='ForeverHUD | '+c['name']
            if c.get('pet'):
                self.assertEqual(by_id[prefix+' | Pet health']['barColor'],rgba(PET_HEALTH_COLOR))
            if c.get('extra')=='combo':
                number=by_id[prefix+' | Combo points']['subRegions'][2]
                self.assertEqual(number['text_text'],'%p / %t')
                self.assertEqual(number['text_text_format_t_decimal_precision'],0)

    def test_damage_left_everything_else_right(self):
        by_id={d['id']:d for d in self.regions}
        def screen(d):
            x,y=d['xOffset'],d['yOffset']
            while d.get('parent') in by_id and d['parent'] not in (TITLE,):
                d=by_id[d['parent']];x+=d['xOffset'];y+=d['yOffset']
            return x,y
        left=lambda id:(' | Target effects | ' in id or id.endswith(' | Rend missing') or ' | Usable proc | ' in id
            or id.endswith(' | Utility | Offense') or id in (CORE_ID+' | Native cooldowns',CORE_ID+' | Native tracked bars'))
        right=lambda id:((' | Player effects | ' in id and not id.endswith('Demon armor')) or ' | Battle Shout ' in id
            or ' | Weapon coating | ' in id or id.endswith(' | Maintenance') or ' | Totem ' in id or id.endswith(' | Utility | Defense')
            or id in (CORE_ID+' | Native player effects',CORE_ID+' | Native utility',CORE_ID+' | Native items'))
        seen={'left':0,'right':0}
        for d in self.regions:
            id=d['id']
            if left(id):
                self.assertLess(screen(d)[0],0,id);seen['left']+=1
            elif right(id):
                self.assertGreater(screen(d)[0],0,id);seen['right']+=1
            # Rows seated on the frame stay within their bar (Health -228..-48, resource 48..228).
            if (' | Player effects | ' in id and not id.endswith('Demon armor')) or ' | Battle Shout ' in id:
                x,y=screen(d);half=d['width']/2
                self.assertEqual(y,40,id);self.assertTrue(48<=x-half and x+half<=228,(id,x))
            if ' | Weapon coating | ' in id:
                # Not Modern auras, so fixed slots on the rim past the bar's end.
                x,y=screen(d);half=d['width']/2
                self.assertEqual(y,40,id);self.assertTrue(228<x-half and x+half<=300,(id,x))
            if id.endswith(' | Rend missing'):
                x,y=screen(d);half=d['width']/2
                self.assertEqual(y,40,id);self.assertTrue(-228<=x-half and x+half<=-48,(id,x))
        self.assertGreater(seen['left'],40);self.assertGreater(seen['right'],40)

    def test_retracted_seal_and_tray(self):
        by_id={d['id']:d for d in self.regions}
        for cls,c in CLASSES.items():
            prefix='ForeverHUD | '+c['name']
            seal,big=by_id[prefix+' | Seal'],by_id[prefix+' | Seal | Retracted']
            self.assertIn('not ForeverHUD.Retracted()',seal['triggers'][2]['trigger']['custom'])
            self.assertIn('and ForeverHUD.Retracted()',big['triggers'][2]['trigger']['custom'])
            self.assertGreater(big['width'],seal['width'],'The retracted seal is larger')
            self.assertEqual(big['parent'],prefix+' | Frame')
            tray=subtree(by_id,prefix+' | Tray')[1:]
            self.assertTrue(tray)
            for id in tray:
                d=by_id[id]
                # 0.13.10: weapon reminders follow their own switch (imbue/oil);
                # their gate adds the tray's.
                module='(imbue|oil)' if ' | Weapon reminder | ' in id else 'petMissing' if id.endswith(' | Pet missing') else 'fedMissing' if id.endswith(' | Well Fed missing') else 'bagMissing' if id.endswith(' | Sleeping bag missing') else 'stones' if id.endswith((' | Soulstone missing',' | Healthstone missing')) else 'tray'
                self.assertRegex(d['load']['loadFlag'],f'^FOREVERHUD_{cls}_{module}',id)
                gate=d['triggers'][max(k for k in d['triggers'] if isinstance(k,int))]['trigger'].get('custom','')
                column=' | Tray | Column' in id or ' | Tray | Line' in id
                if 'controlledChildren' not in d: self.assertIn('Gate("trayLine"' if ' | Tray | Line' in id else 'Gate("trayColumn"' if column else 'Gate("tray"',gate,id)
                # 0.14.34: the Vertical style's column starts on the seal's line.
                if not column: self.assertLess(d['yOffset']+by_id[d['parent']]['yOffset'],-40,'Tray hangs below the larger seal')
            row=by_id[prefix+' | Tray | Row']
            self.assertEqual((row['blizzardFlow'],row['blizzardFlowGrowth']),(True,'CENTER_HORIZONTAL'))
            names=[by_id[id]['triggers'][1]['trigger']['auraRankSpellIDs'] for id in row['controlledChildren'] if id.split(' | ')[-1] in ('Food','Drink','Well Fed')]
            self.assertEqual(names,[['Food'],['Drink'],['Well Fed']],'Matched by aura name, not an ID list')
            # 0.9.1 minimal tray: no health/resource percentages.
            for side in ('Health','Resource'):
                self.assertNotIn(f'{prefix} | Tray | {side}',by_id)
            # 0.9.2: one horizontal row right under the seal for every class.
            # 0.13.2: the folded seal shrank 10% (132 to 118); 0.13.6: another
            # 10% (106). The row keeps a 4 px gap under it, and the companion's
            # install cue repeats the row's y.
            self.assertEqual(big['width'],106)
            self.assertEqual(row['yOffset'],-61)
            self.assertIn(f"E.INSTALL_CUE = {{size=34, y={row['yOffset']},",(ROOT/'src/ForeverHUD/Core.lua').read_text(**UTF8))
            # The second child: the first is the larger class icon (0.14.36),
            # hidden while the large seal shows.
            icon_size=by_id[row['controlledChildren'][1]]['width']
            self.assertEqual(big['yOffset']-big['height']//2-(row['yOffset']+icon_size//2),4)
            self.assertEqual(by_id[prefix+' | Tray']['controlledChildren'],[row['id'],prefix+' | Tray | Column',prefix+' | Tray | Line'],'Everything in the tray sits in the row, or in its column or line copy')
            # 0.13.5: the install cue is the row's last icon, on the same
            # line as every other notification, shown only on NeedsAuras().
            cue=by_id[row['controlledChildren'][-1]]
            self.assertEqual(cue['id'],prefix+' | Tray | Row | Install')
            self.assertEqual((cue['regionType'],cue['yOffset'],cue['displayIcon']),('icon',0,'Interface\\Icons\\Trade_Engineering'))
            self.assertIn('ForeverHUD.NeedsAuras and ForeverHUD.NeedsAuras()',cue['triggers'][2]['trigger']['custom'])
            self.assertIn(f'Gate("tray","{cls}")',cue['triggers'][2]['trigger']['custom'])
            self.assertEqual([s['glowType'] for s in cue['subRegions'] if s['type']=='subglow'],['Pixel'])
            self.assertNotIn(cue['id'],self.eligibility,'The cue is not tied to a learned spell')
            sizes={by_id[id]['width'] for id in row['controlledChildren'][1:]}
            self.assertEqual(sizes,{TRAY_ICON},'Same icon size across the row, after the larger class icon')
        shards=by_id['ForeverHUD | Warlock | Tray | Row | Soul Shards']
        self.assertEqual(by_id['ForeverHUD | Warlock | Tray | Row']['controlledChildren'][:2],['ForeverHUD | Warlock | Tray | Row | Seal',shards['id']],'The row seal, then the counter, lead the row')
        # 0.14.31: the Minimal style's seal is the row's first icon, the same
        # size as the rest, and the large folded seal gives way to it.
        for cls,c in CLASSES.items():
            prefix=f"ForeverHUD | {c['name']}"
            mark=by_id[prefix+' | Tray | Row | Seal']
            self.assertEqual(by_id[prefix+' | Tray | Row']['controlledChildren'][0],mark['id'])
            self.assertEqual((mark['width'],mark['displayIcon'],mark['iconSource'],mark['zoom'],mark['cooldown']),(ROW_SEAL,MEDIA+'glyph-'+cls.lower(),0,0.12,False))
            # 0.14.34: the crest alone, no ring, frame or text. 0.14.37: the
            # crest is the texture sub-region, on a clear icon whose box is as
            # tall (row, line) or as wide (column) as the other icons, because
            # a Modern Aura Group lines members up by their top-left corners.
            self.assertEqual([s['type'] for s in mark['subRegions'] if s.get('text_visible',True) and s.get('textureVisible',True)],['subbackground','subtexture'],'Just the crest')
            for name,box in (('Row',(ROW_SEAL,TRAY_ICON)),('Line',(ROW_SEAL,TRAY_ICON)),('Column',(TRAY_ICON,ROW_SEAL))):
                seal=by_id[f'{prefix} | Tray | {name} | Seal']
                art=[s for s in seal['subRegions'] if s['type']=='subtexture'][0]
                self.assertEqual((seal['width'],seal['height'],seal['color'][3]),box+(0,),name)
                self.assertEqual(art['textureTexture'],MEDIA+'glyph-'+cls.lower(),'0.14.38: the simpler class icon (0.14.39: painted, no ring)')
                drawn=(seal['width']+2*art['xOffset'],seal['height']+2*art['yOffset'])
                self.assertEqual(drawn,(ROW_SEAL+2*ROW_SEAL_PAD,)*2,name+': a square crest centred on the box')
                others={(by_id[i]['width'],by_id[i]['height']) for i in by_id[f'{prefix} | Tray | {name}']['controlledChildren'][1:]}
                self.assertEqual(others,{(TRAY_ICON,TRAY_ICON)},name)
            self.assertIn(f'Gate("tray","{cls}") and ForeverHUD.RowSeal and ForeverHUD.RowSeal()',mark['triggers'][2]['trigger']['custom'])
            self.assertNotIn(mark['id'],self.eligibility)
            self.assertIn('ForeverHUD.Retracted() and not (ForeverHUD.RowSeal and ForeverHUD.RowSeal())',by_id[prefix+' | Seal | Retracted']['triggers'][2]['trigger']['custom'])
        # 0.14.34: the Vertical style's column holds a copy of every row icon,
        # growing down from the seal's line, gated "trayColumn". 0.14.35: the
        # Minimal style's line is the same, growing right, gated "trayLine".
        for cls,c in CLASSES.items():
            prefix=f"ForeverHUD | {c['name']}"
            row=by_id[prefix+' | Tray | Row']
            for name,growth,gate in (('Column','DOWN','trayColumn'),('Line','RIGHT','trayLine')):
                col=by_id[f'{prefix} | Tray | {name}'];mine=f' | Tray | {name} | '
                self.assertEqual((col['blizzardFlow'],col['blizzardFlowGrowth'],col['blizzardFlowSpacing'],col['xOffset'],col['yOffset'],col['parent']),
                    (True,growth,row['blizzardFlowSpacing'],0,13,prefix+' | Tray'))
                self.assertEqual([id.replace(mine,' | Tray | Row | ') for id in col['controlledChildren']],row['controlledChildren'])
                self.assertEqual(col['controlledChildren'][0],f'{prefix} | Tray | {name} | Seal','The class icon starts the line: a fixed place for its button')
                for id in col['controlledChildren']:
                    twin,d=by_id[id],by_id[id.replace(mine,' | Tray | Row | ')]
                    # The column's class icon is the row's turned on its side (0.14.37).
                    turned=name=='Column' and id.endswith(' | Seal')
                    self.assertEqual((twin['parent'],twin['load'],twin['width']),(col['id'],d['load'],d['height'] if turned else d['width']))
                    self.assertNotEqual(twin['uid'],d['uid'])
                    text,source=json.dumps(twin),json.dumps(d)
                    self.assertNotIn('Gate(\\"tray\\"',text);self.assertIn(f'Gate(\\"{gate}\\"',text)
                    self.assertEqual(text.count(gate),source.count('Gate(\\"tray\\"'))
                    self.assertEqual(self.eligibility.get(id),self.eligibility.get(d['id']))
        texts={s['text_text']:s['text_visible'] for s in shards['subRegions'] if s['type']=='subtext'}
        self.assertEqual(texts,{'%p':False,'%s':True},'One count, in the corner')
        # 0.9.3: the native buttons' dark inner ring, under the frame.
        kinds=[s['type'] for s in shards['subRegions']]
        self.assertLess(kinds.index('subborder'),kinds.index('subtexture'),'Ring under the ornate frame')
        ring=shards['subRegions'][kinds.index('subborder')]
        self.assertEqual((ring['border_size'],ring['border_offset']),(3,0))
        # 0.9.5: tight frame like the native buttons, and a wider tray gap.
        frame=shards['subRegions'][kinds.index('subtexture')]
        self.assertEqual((frame['xOffset'],frame['yOffset']),(3,3))
        self.assertEqual(by_id['ForeverHUD | Warlock | Tray | Row']['blizzardFlowSpacing'],8)
        self.assertIn('ForeverHUD | Warlock | Tray | Row | Upkeep reminder | Demon armor missing',by_id)
        self.assertNotIn('ForeverHUD | Warlock | Tray | Row | Food',self.eligibility,'Name-matched icons skip spell discovery')

    def test_low_health_flash(self):
        # 0.14.2 (user: "when 30% below health, you should flash"): the Core
        # Health bar's red glow turns on through one native condition at <= 30%.
        health=next(d for d in self.regions if d['id']==CORE_ID+' | Health')
        glows=[(i+1,s) for i,s in enumerate(health['subRegions']) if s['type']=='subglow']
        self.assertEqual(len(glows),1)
        index,glow=glows[0]
        self.assertIs(glow['glow'],False)
        self.assertEqual((glow['glowType'],glow['anchor_area']),('Pixel','bar'))
        self.assertGreater(glow['glowColor'][0],0.9);self.assertLess(glow['glowColor'][1],0.3)
        flash=[c for c in health['conditions'] if c['check'].get('variable')=='percenthealth']
        self.assertEqual(len(flash),1)
        self.assertEqual(flash[0]['check'],dict(trigger=1,variable='percenthealth',op='<=',value=30))
        self.assertEqual(flash[0]['changes'],[dict(property=f'sub.{index}.glow',value=True)])
        self.assertEqual(health['triggers'][1]['trigger']['unit'],'player')
    def test_low_shard_warning(self):
        # 0.14.3 (user: "shard warning when it's lower than 10"): the HUD
        # count turns red and the tray icon glows through one native
        # Item Count condition, stacks < 10.
        check=dict(trigger=1,variable='stacks',op='<',value=10)
        by_id={d['id']:d for d in self.regions}
        text=by_id['ForeverHUD | Warlock | Soul Shards']
        self.assertEqual(text['triggers'][1]['trigger']['event'],'Item Count')
        low=[c for c in text['conditions'] if c['check']==check]
        self.assertEqual(len(low),1)
        self.assertEqual(low[0]['changes'][0]['property'],'color')
        self.assertGreater(low[0]['changes'][0]['value'][0],0.9)
        tray=by_id['ForeverHUD | Warlock | Tray | Row | Soul Shards']
        self.assertEqual(tray['triggers'][1]['trigger']['event'],'Item Count')
        glows=[(i+1,s) for i,s in enumerate(tray['subRegions']) if s['type']=='subglow']
        self.assertEqual(len(glows),1)
        index,glow=glows[0]
        self.assertIs(glow['glow'],False)
        low=[c for c in tray['conditions'] if c['check']==check]
        self.assertEqual(len(low),1)
        self.assertEqual(low[0]['changes'],[dict(property=f'sub.{index}.glow',value=True)])
        # Only the Warlock carries the warning.
        others=[d['id'] for d in self.regions if any(c['check'].get('variable')=='stacks' and c['check'].get('value')==10
            for c in d.get('conditions',[])) and '| Warlock |' not in d['id']]
        self.assertEqual(others,[])
    def test_utility_wing_combat_only(self):
        # 0.14.4 (user: "Wing combat-only"): the always-shown Utility wing
        # (slots 5-8) and its overflow row load only in combat through the
        # native In Combat load; the damage wing and items stay as they were.
        by_id={d['id']:d for d in self.regions}
        for cls in ('Warlock','Warrior','Mage','Priest','Rogue','Druid','Hunter','Shaman','Paladin'):
            for slot in range(1,9):
                load=by_id[f'ForeverHUD | {cls} | Primary | Native {slot} | Entry']['load']
                self.assertEqual(load.get('use_combat'),True if slot>4 else None,(cls,slot))
        self.assertIs(by_id[CORE_ID+' | Native utility | Entries']['load']['use_combat'],True)
        for title in ('Native cooldowns','Native items'):
            self.assertNotIn('use_combat',by_id[CORE_ID+f' | {title} | Entries']['load'])
    def test_globe_frame_style(self):
        # 0.14.6 (user: "design a 2nd style of frame like diablo, with globe
        # types"): native vertical progress textures fill round globes in
        # Core, each carrying its glass shine and painted ring as sub-textures;
        # the band and the danger halo are class art. The bar chassis, shelves
        # and long pet bar move to their own flags.
        by_id={d['id']:d for d in self.regions}
        G=CORE_ID+' | Globes'
        self.assertEqual(by_id[G]['controlledChildren'],[f'{G} | Health',f'{G} | Resource'])
        for name,x,event in (('Health',-240,'Health'),('Resource',240,'Power')):
            globe=by_id[f'{G} | {name}']
            self.assertEqual((globe['regionType'],globe['orientation'],globe['xOffset'],globe['yOffset'],globe['frameStrata']),
                ('progresstexture','VERTICAL',x,0,1))
            # 0.14.10: FA's own 0.41 crop shows the whole round liquid (1 showed
            # its middle 71%, a square, in game).
            self.assertEqual((globe['crop_x'],globe['crop_y']),(0.41,0.41))
            self.assertTrue(globe['foregroundTexture'].endswith('globe-liquid.tga'))
            self.assertEqual(globe['load']['loadFlag'],'FOREVERHUD_CORE_globes')
            trig=globe['triggers'][1]['trigger']
            self.assertEqual((trig['event'],trig['unit']),(event,'player'))
            art=[(s['textureTexture'].rsplit('\\',1)[-1],s['xOffset']) for s in globe['subRegions'] if s['type']=='subtexture']
            # 0.14.15: the slim ring sits 5 px past the 110 px liquid (120 px globes).
            self.assertEqual(art,[('globe-shine.tga',0),('globe-frame.tga',5)],'Shine, then the ring 5 px past the liquid')
            self.assertEqual((globe['width'],globe['height']),(110,110))
            for s in globe['subRegions']:
                if s['type']=='subtexture':
                    self.assertTrue((ROOT/'src/ForeverHUD/Media'/s['textureTexture'].rsplit('\\',1)[-1]).is_file())
        # 0.14.9: one combined two-line text per globe, never a lone %p
        # (blank on the 0.14.6 globes in game).
        texts=[s['text_text'] for s in by_id[f'{G} | Health']['subRegions'] if s['type']=='subtext']
        self.assertEqual(texts,['%percenthealth%%\n%p'])
        resource=by_id[f'{G} | Resource']
        self.assertEqual([s['text_text'] for s in resource['subRegions'] if s['type']=='subtext'],['%p\n%c'])
        self.assertEqual({c['check']['value'] for c in resource['conditions']},set(RESOURCE_STYLES))
        self.assertTrue(all(c['changes'][0]['property']=='foregroundColor' for c in resource['conditions']))
        # The bars keep FOREVERHUD_CORE_resources, which the companion turns
        # off in the Globes style.
        for name in ('Health','Resource'):
            self.assertEqual(by_id[f'{CORE_ID} | {name}']['load']['loadFlag'],'FOREVERHUD_CORE_resources')
        for cls in ('Warlock','Warrior','Mage','Priest','Rogue','Druid','Hunter','Shaman','Paladin'):
            token=cls.upper(); prefix=f'ForeverHUD | {cls}'
            frame=by_id[prefix+' | Frame']['controlledChildren']
            band=by_id[prefix+' | Globe band']
            self.assertEqual((band['load']['loadFlag'],band['frameStrata'],band['yOffset']),(f'FOREVERHUD_{token}_globeArt',ART_STRATA,0))
            self.assertIn('LayoutVisible()',band['triggers'][2]['trigger']['custom'])
            self.assertLess(frame.index(prefix+' | Globe band'),frame.index(prefix+' | Seal'),'The band draws under the seal')
            # 0.14.9: a dark shade under everything between the globes.
            shade=by_id[prefix+' | Globe shade']
            self.assertEqual((shade['load']['loadFlag'],shade['frameStrata'],shade['width'],shade['yOffset']),
                (f'FOREVERHUD_{token}_globeArt',ART_STRATA,470,55))
            # 0.14.17: the rail ends tuck 11 px under the rings (4:1 art).
            self.assertEqual((band['width'],band['height']),(382,95))
            self.assertTrue(shade['texture'].endswith('globe-shade.tga') if 'texture' in shade else True)
            self.assertLess(frame.index(prefix+' | Globe shade'),frame.index(prefix+' | Globe band'),'The shade draws first')
            # 0.14.14: the class ornament behind each globe, mirrored on the
            # resource side, after the rail and before the seal.
            for side,x in (('Health',-240),('Resource',240)):
                orn=by_id[f'{prefix} | Globe ornament | {side}']
                self.assertTrue(orn['texture'].endswith(f'globe-ornament-{token.lower()}.tga'))
                self.assertTrue((ROOT/'src/ForeverHUD/Media'/f'globe-ornament-{token.lower()}.tga').is_file())
                self.assertEqual((orn['xOffset'],orn['yOffset'],orn['width'],orn['frameStrata'],orn['load']['loadFlag'],orn.get('mirror',False)),
                    (x,0,166,ART_STRATA,f'FOREVERHUD_{token}_globeArt',side=='Resource'))
                self.assertLess(frame.index(prefix+' | Globe band'),frame.index(orn['id']))
                self.assertLess(frame.index(orn['id']),frame.index(prefix+' | Seal'))
            danger=by_id[prefix+' | Globe danger']
            self.assertEqual((danger['load']['loadFlag'],danger['alpha'],danger['xOffset']),(f'FOREVERHUD_{token}_globes',0,-240))
            self.assertEqual(danger['conditions'],[dict(check=dict(trigger=1,variable='percenthealth',op='<=',value=30),
                changes=[dict(property='alpha',value=1)])])
            self.assertEqual(danger['triggers'][1]['trigger']['unit'],'player')
            self.assertFalse(danger['animation']['main'].get('use_alpha'),'0.14.7: the danger halo does not pulse')
            self.assertEqual(by_id[prefix+' | Chassis']['load']['loadFlag'],f'FOREVERHUD_{token}_chassis')
            for side in ('Left','Right'):
                self.assertEqual(by_id[f'{prefix} | Shelf | {side}']['load']['loadFlag'],f'FOREVERHUD_{token}_chassis')
        for cls in ('Warlock','Hunter'):
            token=cls.upper()
            self.assertEqual(by_id[f'ForeverHUD | {cls} | Pet health']['load']['loadFlag'],f'FOREVERHUD_{token}_petBar')
            pet=by_id[f'ForeverHUD | {cls} | Pet health | Globe']
            self.assertEqual((pet['load']['loadFlag'],pet['xOffset']),(f'FOREVERHUD_{token}_petGlobe',-297))
            # 0.14.16: both pet displays need a living pet (native Has Pet), and
            # the module gate stays the last trigger.
            for d in (pet,by_id[f'ForeverHUD | {cls} | Pet health']):
                ts=d['triggers']
                self.assertEqual((ts[1]['trigger']['unit'],ts[2]['trigger']['event'],ts[2]['trigger']['use_HasPet']),('pet','Conditions',True),d['id'])
                self.assertEqual((ts[3]['trigger']['type'],ts['disjunctive']),('custom','all'),d['id'])
                self.assertIn('Gate("pet"',ts[3]['trigger']['custom'])
            # 0.14.13: a small pet globe (native fill, slim ring) against the Health
            # globe's lower left, replacing the thin 0.14.6 pet bar.
            self.assertEqual((pet['regionType'],pet['orientation'],pet['yOffset'],pet['width'],pet['crop_x']),('progresstexture','VERTICAL',-57,55,0.41))
            self.assertEqual((pet['triggers'][1]['trigger']['event'],pet['triggers'][1]['trigger']['unit']),('Health','pet'))
            self.assertEqual([s['text_text'] for s in pet['subRegions'] if s['type']=='subtext'],['%percenthealth%%'])
            self.assertEqual([(s['textureTexture'].rsplit('\\',1)[-1],s['xOffset']) for s in pet['subRegions'] if s['type']=='subtexture'],
                [('globe-shine.tga',0),('globe-frame.tga',2)])
        # Outer cooldown icons (x=+-233) stay inside each ring's inner edge.
        from build import GLOBE_FILL, GLOBE_MAINT, GLOBE_WING_SHIFT, GLOBE_SEAL_Y, GLOBE_SIZE
        # 0.14.17: the wings close in on the centre in the Globes style, so a
        # fourth spell per side ends at the liquid edge (185 vs 185), and the
        # lifted 104 px seal clears the 40 px spells on the rail.
        self.assertEqual(GLOBE_SIZE,120)
        self.assertEqual(2*240-GLOBE_SIZE,360,'20% less rail between the rings than 0.14.15 (450)')
        self.assertLessEqual(72-GLOBE_WING_SHIFT+3*47+20,240-GLOBE_FILL//2,'Four spells per side stay out of the liquid')
        self.assertGreaterEqual(72-GLOBE_WING_SHIFT-20,4,'The wings keep 8 px apart at the centre')
        self.assertGreaterEqual(GLOBE_SEAL_Y-104//2,20+4,'The lifted seal clears the spells')
        lua=(ROOT/'src/ForeverHUD/Selection.lua').read_text(encoding='utf-8')
        self.assertIn(f'S.GLOBE_WING_SHIFT={GLOBE_WING_SHIFT}',lua)
        self.assertIn(f'S.SEAL_BARS,S.SEAL_GLOBES=13,{GLOBE_SEAL_Y}',lua)
        self.assertEqual(by_id['ForeverHUD | Warlock | Seal']['yOffset'],13,'Bars position stays in the data')
        # 0.14.10: the companion lowers both wings onto the rail and moves the
        # shard text under the resource globe, with the generator's numbers.
        from build import GLOBE_X, GLOBE_Y, PRIMARY_Y, GLOBE_SHARDS
        selection=(ROOT/'src/ForeverHUD/Selection.lua').read_text(encoding='utf-8')
        self.assertIn(f'S.PRIMARY_Y,S.GLOBE_X,S.GLOBE_Y={PRIMARY_Y},{GLOBE_X},{GLOBE_Y}',selection)
        self.assertIn(f'S.SHARDS_BARS,S.SHARDS_GLOBES={{138,-13}},{{{GLOBE_SHARDS[0]},{GLOBE_SHARDS[1]}}}',selection)
        shards=by_id['ForeverHUD | Warlock | Soul Shards']
        self.assertEqual((shards['xOffset'],shards['yOffset']),(138,-13),'Bars position stays in the data')
        # 0.14.11: the upkeep row moves above the resource globe (out of combat).
        self.assertIn(f'S.MAINT_BARS,S.MAINT_GLOBES={{286,13}},{{{GLOBE_MAINT[0]},{GLOBE_MAINT[1]}}}',selection)
        maint=by_id['ForeverHUD | Warlock | Maintenance']
        self.assertEqual((maint['xOffset'],maint['yOffset']),(286,13),'Bars position stays in the data')
    def test_missing_upkeep_breathes(self):
        # 0.13.1: missing upkeep reminders (tray and HUD) play the native
        # Pulse slowly; nothing else does, and no Gained flash suppresses it.
        breathing=[d for d in self.regions if (d.get('blizzardAuraDisplay') or {}).get('auraMain',{}).get('type')=='pulse'
            and 'Upkeep reminder' in d['id']]
        ids={d['id'] for d in breathing}
        for cls in ('Warlock','Mage','Priest','Druid'):
            self.assertIn(f'ForeverHUD | {cls} | Tray | Row | Upkeep reminder | '+{'Warlock':'Demon armor','Mage':'Arcane Intellect',
                'Priest':'Fortitude','Druid':'Mark of the Wild'}[cls]+' missing',ids)
        self.assertIn('ForeverHUD | Warlock | Upkeep reminder | Demon armor missing',ids)
        # 0.13.24: Soul Link reminds when missing (no duration, so no
        # "expiring" twin), in the row and the tray, once learned.
        by_id={d['id']:d for d in self.regions}
        for sid in ('ForeverHUD | Warlock | Upkeep reminder | Soul Link missing',
                    'ForeverHUD | Warlock | Tray | Row | Upkeep reminder | Soul Link missing'):
            self.assertIn(sid,ids)
            t=by_id[sid]['triggers'][1]['trigger']
            self.assertEqual((t['unit'],t['auraRankSpellIDs'],t['secretShowOn']),('player',[19028,25228],'showOnMissing'),sid)
            self.assertEqual((self.eligibility[sid]['seeds'],self.eligibility[sid]['kind']),([19028,25228],'aura'),'Loads once learned')
        self.assertEqual(by_id['ForeverHUD | Warlock | Upkeep reminder | Soul Link missing']['parent'],'ForeverHUD | Warlock | Maintenance')
        self.assertNotIn('ForeverHUD | Warlock | Upkeep reminder | Soul Link expiring',by_id)
        # 0.14.8: Demonic Sacrifice reminds when none of its four buffs is up,
        # once the talent (18788) is learned; a sacrificed demon is not a
        # missing pet.
        for sid in ('ForeverHUD | Warlock | Upkeep reminder | Demonic Sacrifice missing',
                    'ForeverHUD | Warlock | Tray | Row | Upkeep reminder | Demonic Sacrifice missing'):
            t=by_id[sid]['triggers'][1]['trigger']
            self.assertEqual((t['auraRankSpellIDs'],t['secretShowOn'],t['nativeFilters']),([18789,18790,18791,18792],'showOnMissing',{}),sid)
            self.assertEqual((self.eligibility[sid]['seeds'],self.eligibility[sid]['kind']),([18788],'aura'),sid)
        self.assertNotIn('ForeverHUD | Warlock | Upkeep reminder | Demonic Sacrifice expiring',by_id)
        for sid in ('ForeverHUD | Warlock | Pet missing','ForeverHUD | Warlock | Tray | Row | Pet missing'):
            ts=by_id[sid]['triggers']
            self.assertEqual((ts[3]['trigger']['auraRankSpellIDs'],ts[3]['trigger']['secretShowOn']),([18789,18790,18791,18792],'showOnMissing'),sid)
            self.assertEqual((ts[4]['trigger']['type'],ts['disjunctive']),('custom','all'),'The gate stays last')
        self.assertEqual(len([k for k in by_id['ForeverHUD | Hunter | Pet missing']['triggers'] if isinstance(k,int)]),3)
        for d in breathing:
            self.assertTrue(d['id'].endswith(' missing'),d['id'])
            self.assertEqual(d['blizzardAuraDisplay']['auraMain'],dict(type='pulse',duration=1.6))
            # 0.13.4: plus a gentle gold Pixel glow.
            glows=[s for s in d['subRegions'] if s['type']=='subglow']
            self.assertEqual(len(glows),1,d['id'])
            # 0.14.43: bolder, eight thick lines every two seconds.
            self.assertEqual((glows[0]['glow'],glows[0]['glowType'],glows[0]['glowLines'],glows[0]['glowThickness'],glows[0]['glowFrequency']),(True,'Pixel',8,3,0.5))
            trigger=d['triggers'][1]['trigger']
            self.assertEqual(trigger['secretShowOn'],'showOnMissing',d['id'])
            self.assertFalse(trigger.get('secretGained'),d['id'])
        for d in self.regions:
            if d['id'].endswith(' expiring'):
                self.assertNotIn('auraMain',d.get('blizzardAuraDisplay') or {},d['id'])
                self.assertFalse([s for s in d['subRegions'] if s['type']=='subglow'],d['id'])

    def test_suggestion_row_is_translucent(self):
        # 0.13.1: the rotation row and the execute cue at its end at 70%;
        # mana and pet cues under their bars stay fully opaque.
        by_id={d['id']:d for d in self.regions}
        row_icons=[by_id[id] for d in self.regions if d['id'].endswith(' | Suggest') for id in subtree(by_id,d['id'])[1:]
            if 'controlledChildren' not in by_id[id]]
        self.assertGreater(len(row_icons),30)
        for d in row_icons: self.assertEqual(d['alpha'],0.7,d['id'])
        # 0.13.4: every suggestion (row and cues) wears the Action Button Glow.
        suggestions=[d for d in self.regions if (' | Suggest | ' in d['id'] or ' | Suggest cues | ' in d['id']) and 'controlledChildren' not in d]
        self.assertGreater(len(suggestions),len(row_icons))
        for d in suggestions:
            glows=[s for s in d['subRegions'] if s['type']=='subglow']
            self.assertEqual([(g['glow'],g['glowType']) for g in glows],[(True,'buttonOverlay')],d['id'])
        # 0.13.9: Shadowburn is a usable rule in the row, no longer an execute cue.
        shadowburn=by_id['ForeverHUD | Warlock | Suggest | Destruction | Shadowburn']
        self.assertEqual((shadowburn['alpha'],shadowburn['parent']),(0.7,'ForeverHUD | Warlock | Suggest'))
        tap=by_id['ForeverHUD | Warlock | Suggest | Life Tap']
        self.assertEqual(tap['conditions'][0]['changes'][0]['value'],1)

    def test_reactive_suggestions_lead_every_list(self):
        # 0.13.6: a proc that is up, or a strike that only becomes usable on a
        # condition, sits before everything else in its list, for every class.
        by_id={d['id']:d for d in self.regions}
        for cls,lists in SUGGESTIONS.items():
            for spec,rules in lists.items():
                flags=[bool(r.get('reactive')) for r in rules if r['kind']!='curve']
                self.assertEqual(flags,sorted(flags,reverse=True),(cls,spec))
                for r in rules:
                    if r['kind']=='active': self.assertTrue(r.get('reactive'),(cls,spec,r['name']))
                # The row is built in list order, so its first shown slot is the top rule.
                prefix='ForeverHUD | '+CLASSES[cls]['name']+' | Suggest'
                base=prefix if spec=='Leveling' else f'{prefix} | {spec}'
                order=[id for id in by_id[prefix]['controlledChildren'] if self.eligibility[id]['spec']==spec]
                self.assertEqual(order,[f"{base} | {r['name']}" for r in rules if r['kind']!='curve'],(cls,spec))
        first=lambda cls,spec:[r['name'] for r in SUGGESTIONS[cls][spec] if r['kind']!='curve'][0]
        for cls,spec,name in (('WARLOCK','Affliction','Shadow Trance'),('WARLOCK','Destruction','Conflagrate'),
                ('MAGE','Fire','Heating Up'),('DRUID','Feral','Clearcasting'),('HUNTER','Beast Mastery','Mongoose Bite'),
                ('HUNTER','Survival','Counterattack'),('SHAMAN','Enhancement','Maelstrom Weapon'),('ROGUE','Combat','Riposte'),
                ('PALADIN','Retribution','Hammer of Wrath'),('WARRIOR','Fury','Execute')):
            self.assertEqual(first(cls,spec),name,(cls,spec))

    def test_research_rules_added(self):
        # 0.13.23: the research report's single-check rules, each a native
        # Action Usable or Show On Missing trigger loaded only once learned.
        by_id={d['id']:d for d in self.regions}
        usable=[('Warlock','Affliction','Amplify Curse',18288),('Mage','Arcane','Arcane Power',12042),
            ('Mage','Fire','Combustion',11129),('Priest','Discipline','Inner Focus',14751),
            ('Priest','Discipline','Power Infusion',10060),('Priest','Holy','Inner Focus',14751),
            ('Rogue','Assassination','Cold Blood',14177),('Rogue','Combat','Blade Flurry',13877),
            ('Rogue','Subtlety','Death Mark',1316709),('Druid','Feral','Shifting Power',1322605),
            ('Druid','Restoration','Swiftmend',18562),('Druid','Restoration',"Nature's Swiftness",17116),
            ('Druid','Restoration','Wild Growth',408120),('Hunter','Beast Mastery','Bestial Wrath',19574),
            ('Hunter','Beast Mastery','Rapid Fire',3045),('Hunter','Marksmanship','Sniper Shot',1310687),
            ('Hunter','Marksmanship','Rapid Fire',3045),('Hunter','Survival','Strider Kick',1317257),
            ('Shaman','Enhancement','Rage of the Farseer',425336),('Shaman','Restoration',"Nature's Swiftness",16188),
            ('Paladin','Holy',"Light's Vigil",1310911),('Paladin','Protection','Swift Judgement',1310994),
            ('Paladin','Protection','Holy Strike',679),('Paladin','Retribution','Holy Strike',679),
            ('Warrior','Arms','Spearing Strike',1310222)]
        for cls,spec,name,seed in usable:
            d=by_id[f'ForeverHUD | {cls} | Suggest | {spec} | {name}'];t=d['triggers'][1]['trigger']
            self.assertEqual((t['event'],t['spellName'],d['load']['spellknown']),('Action Usable',seed,seed),name)
            self.assertIn('ForeverHUD.SuggestTarget()',d['triggers'][2]['trigger']['custom'],name)
        for cls,spec,name,seed in (('Warlock','Destruction','Bane of Agony',980),('Warlock','Destruction','Corruption',172),
                ('Druid','Balance','Insect Swarm',5570),('Warrior','Protection','Thunder Clap',6343),
                ('Warrior','Protection','Demoralizing Shout',1160)):
            t=by_id[f'ForeverHUD | {cls} | Suggest | {spec} | {name}']['triggers'][1]['trigger']
            self.assertEqual((t['unit'],t['debuffType'],t['auraRankSpellIDs'],t['secretShowOn']),('target','HARMFUL',[seed],'showOnMissing'),name)
        names=lambda cls,spec:[r['name'] for r in SUGGESTIONS[cls][spec] if r['kind']!='curve']
        self.assertEqual(names('WARRIOR','Protection'),['Revenge','Victory Rush','Thunder Clap','Demoralizing Shout','Shield Slam'])
        self.assertNotEqual(names('HUNTER','Beast Mastery'),names('HUNTER','Marksmanship'),'Hunter specs differ')

    def test_buff_row_stacks_in_centre(self):
        # 0.13.20: on the player's buff row the stack/charge count is the big
        # centre number and the remaining time sits in the corner.
        rows=[d for d in self.regions if d['id']=='ForeverHUD | Core | Native player effects | Entries'
            or (d['regionType']=='icon' and ' | Player effects | ' in d['id'])]
        self.assertGreater(len(rows),1)
        for d in rows:
            texts={s['anchor_point']:(s['text_text'],s['text_fontSize']) for s in d['subRegions'] if s['type']=='subtext'}
            self.assertEqual(texts,{'CENTER':('%s',13),'BOTTOMRIGHT':('%p',10)},d['id'])
        # Other icons keep the time in the centre.
        primary=next(d for d in self.regions if d['regionType']=='icon' and ' | Primary | ' in d['id'])
        centre=[s['text_text'] for s in primary['subRegions'] if s['type']=='subtext' and s['anchor_point']=='CENTER']
        self.assertEqual(centre,['%p'],primary['id'])

    def test_cdm_buffs_flash_then_fade(self):
        # 0.13.11: native Finish animation on the right-side CDM buff icons.
        by_id={d['id']:d for d in self.regions}
        finish=by_id['ForeverHUD | Core | Native player effects | Entries']['animation']['finish']
        self.assertEqual((finish['type'],finish['use_alpha'],finish['alphaType'],finish['duration']),('custom',True,'custom',1.1))
        self.assertIn('ForeverHUD.Gate("buffs","CORE")',finish['alphaFunc'],'A closing row hides without the flash')
        # 0.13.20: and bursts larger as it fades.
        self.assertEqual((finish['use_scale'],finish['scaleType']),(True,'custom'))
        self.assertIn('ForeverHUD.Gate("buffs","CORE")',finish['scaleFunc'],'A closing row keeps its size')
        # Only that row flashes; the tracked bars and cooldowns do not.
        flashing=[d['id'] for d in self.regions if d['animation']['finish'].get('type')!='none']
        self.assertEqual(flashing,['ForeverHUD | Core | Native player effects | Entries'])
        # Evaluate the curve: two dips, then a fade to nothing.
        import shutil,subprocess
        lua=shutil.which('lua')
        if lua:
            script=('ForeverHUD={Gate=function() return gate end} gate=true local f=' + finish['alphaFunc'] +
                ' local out={} for _,p in ipairs({0,0.1125,0.225,0.3375,0.45,0.725,1}) do out[#out+1]=string.format("%.2f",f(p,1)) end'
                ' gate=false out[#out+1]=string.format("%.2f",f(0.1,1)) print(table.concat(out," "))')
            got=subprocess.run([lua,'-e',script],capture_output=True,text=True,check=True).stdout.split()
            self.assertEqual(got,['1.00','0.20','1.00','0.20','1.00','0.50','0.00','0.00'])
            # Scale: throbs to 1.3x on each dip, then bursts to 2.4x.
            script=('ForeverHUD={Gate=function() return gate end} gate=true local f=' + finish['scaleFunc'] +
                ' local out={} for _,p in ipairs({0,0.1125,0.225,0.3375,0.45,0.725,1}) do out[#out+1]=string.format("%.2f",(f(p,1,1,1,1))) end'
                ' gate=false out[#out+1]=string.format("%.2f",(f(0.9,1,1,1,1))) print(table.concat(out," "))')
            got=subprocess.run([lua,'-e',script],capture_output=True,text=True,check=True).stdout.split()
            self.assertEqual(got,['1.00','1.30','1.00','1.30','1.00','2.05','2.40','1.00'])

    def test_well_fed_reminder(self):
        # 0.13.13: opt-in Well Fed missing, by aura name, every class.
        by_id={d['id']:d for d in self.regions}
        for cls,c in CLASSES.items():
            for id,place in ((f"ForeverHUD | {c['name']} | Well Fed missing",'maintenance'),(f"ForeverHUD | {c['name']} | Tray | Row | Well Fed missing",'tray')):
                d=by_id[id];t=d['triggers'][1]['trigger']
                self.assertEqual((t['auraRankSpellIDs'],t['secretShowOn'],t['nativeFilters']),(['Well Fed'],'showOnMissing',{}),id)
                self.assertEqual(d['load']['loadFlag'],f'FOREVERHUD_{cls}_fedMissing',id)
                self.assertNotIn(id,self.eligibility,id)
                self.assertIn(f'Gate("{place}","{cls}") and ForeverHUD.Gate("fedMissing","{cls}")',d['triggers'][2]['trigger']['custom'],id)
                self.assertEqual(d['blizzardAuraDisplay']['auraMain']['type'],'pulse',id)

    def test_sleeping_bag_reminder(self):
        # 0.14.31: Well-Rested missing (Cozy Sleeping Bag), every class, in the
        # upkeep row and the folded tray; the companion limits it to
        # characters below 60 who carry the bag.
        by_id={d['id']:d for d in self.regions}
        self.assertEqual((SLEEPING_BAG_BUFF,SLEEPING_BAG_ITEM),(429959,211527))
        for cls,c in CLASSES.items():
            for id,place in ((f"ForeverHUD | {c['name']} | Sleeping bag missing",'maintenance'),(f"ForeverHUD | {c['name']} | Tray | Row | Sleeping bag missing",'tray')):
                d=by_id[id];t=d['triggers'][1]['trigger']
                self.assertEqual((t['auraRankSpellIDs'],t['secretShowOn'],t['nativeFilters']),([429959],'showOnMissing',{}),id)
                self.assertEqual(d['load']['loadFlag'],f'FOREVERHUD_{cls}_bagMissing',id)
                self.assertNotIn(id,self.eligibility,id)
                gate=d['triggers'][2]['trigger']['custom']
                self.assertIn(f'Gate("{place}","{cls}") and ForeverHUD.Gate("bagMissing","{cls}") and ForeverHUD.BagWanted()',gate,id)
                self.assertEqual(d['blizzardAuraDisplay']['auraMain']['type'],'pulse',id)
            row=by_id[f"ForeverHUD | {c['name']} | Tray | Row"]['controlledChildren']
            self.assertEqual([id.split(' | ')[-1] for id in row[-3:]],['Well Fed missing','Sleeping bag missing','Install'],'The install cue stays last')

    def test_warlock_stone_reminders(self):
        # 0.14.38: Soulstone (buff missing and item cooldown ready, both
        # native) and Healthstone (none carried, counted by the companion).
        by_id={d['id']:d for d in self.regions}
        places={'ForeverHUD | Warlock':'maintenance','ForeverHUD | Warlock | Tray | Row':'tray',
            'ForeverHUD | Warlock | Tray | Column':'trayColumn','ForeverHUD | Warlock | Tray | Line':'trayLine'}
        stones=sorted(id for id in by_id if id.endswith((' | Soulstone missing',' | Healthstone missing')))
        self.assertEqual(stones,sorted(f'{base} | {name} missing' for base in places for name in ('Soulstone','Healthstone')))
        for base,place in places.items():
            soul=by_id[base+' | Soulstone missing'];health=by_id[base+' | Healthstone missing']
            t=soul['triggers'][1]['trigger']
            self.assertEqual((t['type'],t['event'],t['itemName'],t['genericShowOn'],t['use_genericShowOn']),
                ('item','Cooldown Progress (Item)',5232,'showOnReady',True),base)
            self.assertEqual(soul['triggers'][2]['trigger']['spellName'],693,base)
            buff=soul['triggers'][3]['trigger']
            self.assertEqual((buff['type'],buff['secretShowOn'],buff['auraRankSpellIDs'],buff['nativeFilters']),
                ('secretAura','showOnMissing',[20707,20762,20763,20764,20765,27239],{}),base)
            self.assertIn(f'Gate("{place}","WARLOCK") and ForeverHUD.Gate("stones","WARLOCK")',soul['triggers'][4]['trigger']['custom'],base)
            self.assertEqual(health['triggers'][2]['trigger']['spellName'],6201,base)
            gate=health['triggers'][3]['trigger']
            self.assertIn(f'ForeverHUD.Gate("{place}","WARLOCK") and ForeverHUD.Gate("stones","WARLOCK") and ForeverHUD.NoHealthstone()',gate['custom'],base)
            self.assertIn('BAG_UPDATE_DELAYED',gate['events'].split(),base)
            for d,known in ((soul,693),(health,6201)):
                self.assertEqual((d['triggers']['disjunctive'],d['iconSource'],d['cooldown']),('all',2,False),d['id'])
                self.assertEqual((d['animation']['main']['alphaType'],d['animation']['main']['duration']),('alphaPulse',1.6),d['id'])
                e=self.eligibility[d['id']]
                self.assertEqual((e['module'],e['requires'],e['seeds']),('stones','tray' if place.startswith('tray') else place,[known]),d['id'])
        core=(ROOT/'src/ForeverHUD/Core.lua').read_text(encoding='utf-8')
        listed=re.search(r'E\.HEALTHSTONES = \{([^}]*)\}',core).group(1)
        self.assertEqual([int(n) for n in re.findall(r'\d+',listed)],HEALTHSTONES,'The companion counts the same Healthstones')

    def test_pet_missing_reminder(self):
        # 0.13.12: native Conditions trigger, no living pet and not mounted.
        by_id={d['id']:d for d in self.regions}
        pets=sorted(id for id in by_id if id.endswith(' | Pet missing'))
        self.assertEqual(pets,['ForeverHUD | Hunter | Pet missing','ForeverHUD | Hunter | Tray | Column | Pet missing','ForeverHUD | Hunter | Tray | Line | Pet missing','ForeverHUD | Hunter | Tray | Row | Pet missing',
            'ForeverHUD | Warlock | Pet missing','ForeverHUD | Warlock | Tray | Column | Pet missing','ForeverHUD | Warlock | Tray | Line | Pet missing','ForeverHUD | Warlock | Tray | Row | Pet missing'])
        for id in pets:
            d=by_id[id];cls=id.split(' | ')[1].upper()
            t=d['triggers'][1]['trigger']
            self.assertEqual((t['type'],t['event'],t['unit'],t['use_HasPet'],t['use_mounted']),('unit','Conditions','player',False,False),id)
            place='trayColumn' if ' | Tray | Column | ' in id else 'trayLine' if ' | Tray | Line | ' in id else 'tray' if ' | Tray | ' in id else 'maintenance'
            # 0.14.8: Warlocks have a "no sacrifice buff" trigger before the gate.
            gate=4 if cls=='WARLOCK' else 3
            self.assertIn(f'Gate("{place}","{cls}") and ForeverHUD.Gate("petMissing","{cls}")',d['triggers'][gate]['trigger']['custom'],id)
            self.assertEqual((self.eligibility[id]['module'],self.eligibility[id]['requires'],self.eligibility[id]['seeds']),
                ('petMissing','tray' if place.startswith('tray') else place,[{'WARLOCK':688,'HUNTER':883}[cls]]),id)
            self.assertEqual((d['animation']['main']['alphaType'],d['animation']['main']['duration']),('alphaPulse',1.6),id)
            self.assertEqual((d['iconSource'],d['triggers'][2]['trigger']['spellName']),(2,{'WARLOCK':688,'HUNTER':883}[cls]),id)

    def test_weapon_enchant_reminders(self):
        # 0.13.10: native Weapon Enchant trigger, Show On Enchant Missing; an
        # imbue (Firestone, Shaman imbue) and an oil/stone/poison are separate
        # checks, because Forever lets one weapon carry both.
        by_id={d['id']:d for d in self.regions}
        def reminders(cls):
            return sorted(id for id in by_id if id.startswith(f"ForeverHUD | {CLASSES[cls]['name']} | ") and ' | Weapon reminder | ' in id)
        for cls,c in CLASSES.items():
            ids=reminders(cls)
            self.assertTrue(ids,cls)
            for id in ids:
                d=by_id[id]
                t=d['triggers'][1]['trigger']
                self.assertEqual((t['type'],t['event'],t['showOn']),('item','Weapon Enchant','showOnMissing'),id)
                module='imbue' if t['enchantKind']=='imbue' else 'oil'
                self.assertEqual(t['enchantKind'],{'imbue':'imbue','oil':'temporary'}[module])
                self.assertRegex(d['load']['loadFlag'],f'^FOREVERHUD_{cls}_{module}',id)
                place='trayColumn' if ' | Tray | Column | ' in id else 'trayLine' if ' | Tray | Line | ' in id else 'tray' if ' | Tray | ' in id else 'maintenance'
                gate=d['triggers'][max(k for k in d['triggers'] if isinstance(k,int))]['trigger']['custom']
                self.assertIn(f'Gate("{place}","{cls}")',gate,id);self.assertIn(f'Gate("{module}","{cls}")',gate,id)
                main=d['animation']['main']
                # 0.13.18: a learned-spell reminder shows that spell's own icon
                # (trigger 3, always active); the generic oil reminder keeps its path.
                if id in self.eligibility:
                    art=d['triggers'][2]['trigger']
                    self.assertEqual((d['iconSource'],art['event'],art['spellName'],art['genericShowOn']),
                        (2,'Cooldown Progress (Spell)',self.eligibility[id]['seeds'][0],'showAlways'),id)
                else: self.assertEqual(d['iconSource'],0,id)
                # 0.13.11: a real breath (100% -> 40% over 2.4 s), not the 0.5 s Pulse preset.
                self.assertEqual((main['type'],main['alphaType'],main['alpha'],main['duration']),('custom','alphaPulse',0.4,1.6),id)
                self.assertTrue(d['displayIcon'].startswith('Interface\\Icons\\'),id)
                self.assertTrue([s for s in d['subRegions'] if s['type']=='subglow'],id)
        names=lambda cls:[id.split(' | ')[-1] for id in reminders(cls) if ' | Tray | Row | ' in id]
        self.assertEqual(names('WARLOCK'),['Firestone or Spellstone missing','Oil or stone missing'])
        self.assertEqual(names('SHAMAN'),['Oil or stone missing','Weapon imbue missing'])
        self.assertEqual(names('ROGUE'),['Main-hand poison missing','Off-hand poison missing'])
        self.assertEqual(names('MAGE'),['Oil or stone missing'])
        # Gated on the learned spell, so a low-level character is not nagged.
        firestone=self.eligibility['ForeverHUD | Warlock | Tray | Row | Weapon reminder | Firestone or Spellstone missing']
        self.assertEqual((firestone['module'],firestone['requires'],firestone['seeds']),('imbue','tray',[6366]))
        poison=self.eligibility['ForeverHUD | Rogue | Weapon reminder | Off-hand poison missing']
        self.assertEqual((poison['module'],poison['requires'],poison['seeds']),('oil','maintenance',[2842]))

    def test_proc_ids_come_from_the_client_name_table(self):
        # 0.13.9: checked against ForeverAuras SpellNameData.lua (client build
        # 70374). A proc carries every ID that shares its name; the Wrath-era
        # IDs that do not carry these names on Forever are gone everywhere.
        by_id={d['id']:d for d in self.regions}
        ids=lambda id:by_id[id]['triggers'][1]['trigger']['auraRankSpellIDs']
        self.assertEqual(ids('ForeverHUD | Mage | Suggest | Fire | Heating Up'),[400624,400625,460878])
        self.assertEqual(ids('ForeverHUD | Mage | Suggest | Frost | Fingers of Frost'),[400647,400669,400670,401741])
        self.assertEqual(ids('ForeverHUD | Mage | Suggest | Arcane | Missile Barrage'),[400588,400589,401736,467409])
        self.assertEqual(ids('ForeverHUD | Shaman | Suggest | Enhancement | Maelstrom Weapon'),[408498,408505,409946])
        self.assertEqual(ids('ForeverHUD | Shaman | Upkeep reminder | Shield missing'),[324,408510])
        self.assertEqual(ids('ForeverHUD | Mage | Upkeep reminder | Mage armor missing'),[168,7302,6117])
        self.assertNotIn('ForeverHUD | Mage | Suggest | Fire | Hot Streak',by_id)
        for gone in ('Surge of Light','Backlash'):
            self.assertFalse([id for id in by_id if ' | Suggest | ' in id and id.endswith(' | '+gone)],gone)
        self.assertEqual([r['name'] for r in SUGGESTIONS['PALADIN']['Holy']],['Holy Shock',"Light's Vigil"])
        dead={44445,44544,44401,53817,33151,31884,24398,30482,18095,12574,12575,12576,12577}
        import json
        used=set()
        def walk(value):
            if isinstance(value,dict):
                for v in value.values(): walk(v)
            elif isinstance(value,list):
                for v in value: walk(v)
            elif isinstance(value,int) and not isinstance(value,bool): used.add(value)
        for d in self.regions: walk(d.get('triggers'));walk(d.get('load'))
        for entry in self.eligibility.values(): walk(entry.get('seeds'))
        self.assertFalse(dead&used,'An ID the client does not know by that name is still referenced')
        # No rule uses the Stack Count gate until the client is known to support it.
        self.assertFalse([d['id'] for d in self.regions if d['triggers'][1]['trigger'].get('secretUseStacks')])

    def test_warlock_spell_suggestions(self):
        by_id={d['id']:d for d in self.regions}
        row=by_id['ForeverHUD | Warlock | Suggest']
        cues=by_id['ForeverHUD | Warlock | Suggest cues']
        # 0.14.19: cues use Gate("cue"), which the mini (Stay folded) layout turns off.
        for child in cues['controlledChildren']:
            gate=by_id[child]['triggers'][2]['trigger']['custom']
            self.assertIn('Gate("cue",',gate,child); self.assertNotIn('Gate("suggest"',gate,child)
        from build import SUGGEST_ROW_X, SUGGEST_Y, SUGGEST_SIZE, RETRACTED_SEAL
        lua=(ROOT/'src/ForeverHUD/Selection.lua').read_text(encoding='utf-8')
        self.assertIn(f'S.SUGGEST_ROW_X,S.SUGGEST_Y,S.SUGGEST_HALF={SUGGEST_ROW_X},{SUGGEST_Y},{SUGGEST_SIZE//2}',lua)
        self.assertIn(f'S.MINI_SCALE,S.MINI_EDGE,S.MINI_Y=0.6,{RETRACTED_SEAL//2+6},13',lua)
        # 0.14.22: the folded suggestion row is full size, centred, 4 px over the seal.
        self.assertIn(f'S.MINI_SUGGEST_SCALE,S.MINI_SUGGEST_LEAD,S.MINI_SUGGEST_Y=1,{SUGGEST_SIZE//2},{13+RETRACTED_SEAL//2+4+SUGGEST_SIZE//2}',lua)
        # 0.14.22: the right wing (native slots 5-8, class-plan spells by side)
        # stays out of the folded combat view.
        for slot in range(1,9):
            gate=by_id[f'ForeverHUD | Warlock | Primary | Native {slot} | Entry']['triggers'][2]['trigger']['custom']
            self.assertIn('Gate("rightWing",' if slot>4 else 'Gate("primary",',gate,slot)
        # 0.14.26: target distance on the seal for ranged classes, native Range Check.
        from build import RANGE_CLASSES, RANGE_CLOSE, RANGE_DROP, RANGE_HELLFIRE
        for cls,name in (('WARLOCK','Warlock'),('HUNTER','Hunter'),('MAGE','Mage'),('PRIEST','Priest'),('DRUID','Druid'),('SHAMAN','Shaman')):
            d=by_id[f'ForeverHUD | {name} | Target distance']
            self.assertEqual(d['triggers'][1]['trigger']['event'],'Range Check')
            self.assertEqual(d['triggers'][1]['trigger']['unit'],'target')
            self.assertIn(f'Gate("range", "{cls}")',d['triggers'][2]['trigger']['custom'])
            self.assertEqual(d['yOffset'] if 'yOffset' in d else None, 13-RANGE_DROP)
            reach,danger=RANGE_CLASSES[cls]
            hellfire=[('<=',RANGE_HELLFIRE)] if cls=='WARLOCK' else []
            self.assertEqual([(c['check']['op'],c['check']['value']) for c in d['conditions']],[('<=',RANGE_CLOSE)]+hellfire+[('<=',danger),('>=',reach)])
            self.assertEqual(f'maxRange,{RANGE_HELLFIRE})' in d['customText'],cls=='WARLOCK')
        for name in ('Warrior','Rogue','Paladin'):
            self.assertNotIn(f'ForeverHUD | {name} | Target distance',by_id)
        self.assertEqual(RANGE_CLASSES['HUNTER'],(35,8),'Hunter: 35 yd reach, 8 yd dead zone')
        lua_core=(ROOT/'src/ForeverHUD/Core.lua').read_text(encoding='utf-8')
        self.assertIn(f'E.RANGE_DROP = {RANGE_DROP}',lua_core)
        # 0.14.28: every upkeep reminder (row and tray) answers to one switch.
        upkeep=[id for id in self.eligibility if '| Upkeep reminder |' in id]
        self.assertGreater(len(upkeep),20)
        for id in upkeep: self.assertEqual(self.eligibility[id].get('requires'),'upkeep',id)
        self.assertIn('upkeep=true',lua_core)
        lua_locale=(ROOT/'src/ForeverHUD/Locale.lua').read_text(encoding='utf-8')
        self.assertIn('{"upkeep", "Missing buff reminders"}',lua_locale)
        self.assertIn('upkeep=true',(ROOT/'src/ForeverHUD/Options.lua').read_text(encoding='utf-8'))
        # 0.14.25: the overflow rows show only while the HUD is expanded.
        core={d['id']:d for d in self.regions}
        for overflow in ('Native cooldowns','Native utility','Native items'):
            gate=core[f'ForeverHUD | Core | {overflow} | Entries']['triggers'][2]['trigger']['custom']
            self.assertIn('and ForeverHUD.LayoutVisible() or false end',gate,overflow)
        shadowburn=by_id['ForeverHUD | Warlock | Primary | Shadowburn']['triggers'][2]['trigger']['custom']
        self.assertIn('Gate("primary", "WARLOCK") and ForeverHUD.WingShown("ForeverHUD | Warlock | Primary | Shadowburn") or false end',shadowburn)
        # 0.10: one list per spec; Leveling keeps the 0.9 display IDs.
        # 0.11: a list's actions chain in the row; its threshold cues sit by their bar.
        lists={}
        for id in [d['id'] for d in self.regions if d['id'].startswith('ForeverHUD | Warlock | Suggest | ')]:
            lists.setdefault(self.eligibility[id]['spec'],[]).append(id)
        self.assertEqual(set(lists),{'Leveling','Affliction','Demonology','Destruction'})
        names=lambda spec:[id.split(' | ')[-1] for id in lists[spec]]
        # 0.13.6: procs and conditional strikes lead (Shadow Trance, Backlash, Conflagrate).
        self.assertEqual(names('Leveling'),['Shadow Trance','Life Tap','Corruption','Immolate','Health Funnel'],'Priority order, left to right')
        self.assertTrue(all(id.count(' | ')==3 for id in lists['Leveling']),'Leveling keeps the 0.9 IDs')
        self.assertEqual(names('Affliction'),['Shadow Trance','Life Tap','Corruption','Bane of Agony','Siphon Life','Amplify Curse'])
        self.assertEqual(names('Demonology'),['Life Tap','Searing Pain','Corruption','Immolate','Bane of Agony','Health Funnel'])
        self.assertEqual(names('Destruction'),['Conflagrate','Life Tap','Immolate','Bane of Agony','Corruption','Shadowburn'])
        # 0.13.22: Searing Pain when Demonic Brand is missing on the target,
        # loaded only with the talent and Searing Pain learned. 0.13.23: the
        # five action slots keep it to Demonology.
        for spec in ('Demonology',):
            sid=f'ForeverHUD | Warlock | Suggest | {spec} | Searing Pain'
            sp=by_id[sid];trig=sp['triggers'][1]['trigger']
            self.assertEqual((trig['unit'],trig['debuffType'],trig['auraRankSpellIDs'],trig['secretShowOn']),('target','HARMFUL',[1293696],'showOnMissing'),spec)
            self.assertEqual(self.eligibility[sid]['seeds'],[1293695],'Shown once Demonic Brand is learned')
            self.assertEqual((sp['load']['spellknown'],sp['iconSource'],sp['displayIcon']),(5676,0,'Interface\\Icons\\Spell_Fire_SoulBurn'),'Shows Searing Pain to press')
            self.assertIn('ForeverHUD.SuggestTarget()',sp['triggers'][2]['trigger']['custom'])
        # The row grows left from the seal, its lead slot's right edge 4 px
        # outside the Health bar's inner end; actions sit at the row origin.
        self.assertEqual((row['blizzardFlow'],row['blizzardFlowGrowth'],row['blizzardFlowSpacing']),(True,'LEFT',4))
        # 0.14.9: 8 px above the DoT row (top y=54), so y=78.
        self.assertEqual((row['xOffset']+16,row['yOffset']),(-52,78))
        for spec,ids in lists.items():
            actions=[id for id in ids if by_id[id]['parent']==row['id']]
            self.assertEqual(actions,[id for id in row['controlledChildren'] if id in ids],f'{spec}: row in priority order')
            self.assertTrue(all((by_id[id]['xOffset'],by_id[id]['yOffset'])==(0,0) for id in actions),spec)
            self.assertLessEqual(len(actions)*32+(len(actions)-1)*4,180,'Fits over the Health bar')
            for id in ids:
                if by_id[id]['parent']==cues['id']:
                    self.assertEqual(by_id[id]['triggers'][1]['trigger']['type'],'unit','Only threshold cues leave the row')
        mana=by_id['ForeverHUD | Warlock | Suggest | Life Tap']
        pet=by_id['ForeverHUD | Warlock | Suggest | Health Funnel']
        burn=by_id['ForeverHUD | Warlock | Suggest | Destruction | Shadowburn']
        self.assertEqual((mana['parent'],mana['xOffset'],mana['yOffset'],mana['width']),(cues['id'],246,-36,22),'Life Tap past the Mana side')
        self.assertEqual((pet['parent'],pet['xOffset'],pet['yOffset'],pet['width']),(cues['id'],-246,-36,22),'Health Funnel past the Pet bar')
        # 0.13.21: the cue's painted frame (8 px past the icon) clears the Pet
        # bar and its label: outside the bar's outer end, below its row.
        bar=by_id['ForeverHUD | Warlock | Pet health']
        frame=pet['width']//2+8
        self.assertLessEqual(pet['xOffset']+frame,bar['xOffset']-bar['width']//2+1,'Frame ends at the bar end')
        self.assertLessEqual(pet['yOffset']+frame,bar['yOffset']-bar['height']/2,'Frame sits below the bar row')
        self.assertEqual((burn['parent'],burn['xOffset'],burn['yOffset']),(row['id'],0,0),'Shadowburn sits in the row')
        conflag=by_id['ForeverHUD | Warlock | Suggest | Destruction | Conflagrate']
        self.assertEqual((conflag['triggers'][1]['trigger']['event'],conflag['triggers'][1]['trigger']['spellName']),('Action Usable',1293817))
        self.assertIn('ForeverHUD.SuggestTarget()',conflag['triggers'][2]['trigger']['custom'])
        # 0.13.9: a 15 s cooldown nuke on Forever, so a native Action Usable rule.
        self.assertEqual((burn['triggers'][1]['trigger']['event'],burn['triggers'][1]['trigger']['spellName'],burn['conditions']),('Action Usable',17877,[]))
        self.assertIn('ForeverHUD.SuggestTarget()',burn['triggers'][2]['trigger']['custom'],'Only in combat on a hostile target')
        # 0.9.6: on the damage side, right above the DoT row.
        dots=by_id['ForeverHUD | Warlock | Target effects']
        # 0.14.9: 8 px gaps (user: "all stacking together").
        self.assertEqual(row['yOffset']-16,dots['yOffset']+14+8,'8 px above the 28 px DoT row')
        selection=(ROOT/'src/ForeverHUD/Selection.lua').read_text(encoding='utf-8')
        # 0.9.7: the left wing (40 px at y=80) rises clear of the suggestions (8 px since 0.14.9).
        lift=row['yOffset']+16+8+20-80
        self.assertEqual(lift,42)
        self.assertIn(f"S.WING_LIFT={lift}",selection,'Companion wing lift matches the generator')
        tap=by_id['ForeverHUD | Warlock | Suggest | Life Tap']
        self.assertEqual(tap['alpha'],0)
        self.assertEqual(tap['triggers'][1]['trigger']['event'],'Power')
        self.assertEqual(tap['conditions'],[dict(check=dict(trigger=1,variable='percentpower',op='<=',value=30),changes=[dict(property='alpha',value=1)])])
        funnel=by_id['ForeverHUD | Warlock | Suggest | Health Funnel']
        self.assertEqual((funnel['triggers'][1]['trigger']['unit'],funnel['conditions'][0]['check']['variable']),('pet','percenthealth'))
        for name in ('Corruption','Immolate'):
            d=by_id['ForeverHUD | Warlock | Suggest | '+name]
            self.assertEqual(d['triggers'][1]['trigger']['secretShowOn'],'showOnMissing')
            self.assertIn('ForeverHUD.SuggestTarget()',d['triggers'][2]['trigger']['custom'])
        self.assertEqual(self.eligibility['ForeverHUD | Warlock | Suggest | Shadow Trance']['seeds'],[18094],'Shown once Nightfall is learned')
        self.assertEqual(self.eligibility['ForeverHUD | Warlock | Suggest | Life Tap']['seeds'],[1454])
        for d in self.regions:
            if d['id'].startswith('ForeverHUD | Warlock | Suggest | '):
                self.assertTrue(d['load']['loadFlag'].startswith('FOREVERHUD_WARLOCK_suggest'),d['id'])

    def test_every_class_has_spec_suggestions(self):
        from build import SUGGESTIONS
        from catalog import SCHOOLS
        by_id={d['id']:d for d in self.regions}
        for cls,c in CLASSES.items():
            self.assertTrue(set(SCHOOLS[cls])<=set(SUGGESTIONS[cls]),f'{cls}: a list for every spec')
            row=by_id[f"ForeverHUD | {c['name']} | Suggest"]
            cues=by_id.get(f"ForeverHUD | {c['name']} | Suggest cues",{'controlledChildren':[]})
            for id in row['controlledChildren']+cues['controlledChildren']:
                entry=self.eligibility[id]
                self.assertEqual((entry['cls'],entry['module']),(cls,'suggest'),id)
                self.assertIn(entry['spec'],SUGGESTIONS[cls],id)
                self.assertTrue(entry['seeds'],f'{id}: loads only once learned')
                self.assertTrue(by_id[id]['load']['loadFlag'].startswith(f'FOREVERHUD_{cls}_suggest_'),id)
        innervate=by_id['ForeverHUD | Druid | Suggest | Balance | Innervate']['triggers'][1]['trigger']
        self.assertEqual((innervate.get('use_powertype'),innervate.get('powertype')),(True,0),'Innervate tests mana, not form energy')
        sdn=by_id['ForeverHUD | Rogue | Suggest | Combat | Slice and Dice']['triggers'][1]['trigger']
        self.assertEqual((sdn['unit'],sdn['secretShowOn'],sdn['nativeFilters']),('player','showOnMissing',{'PLAYER':True}),'Own buff missing')

    def test_class_art_draws_below_core(self):
        # Core and class roots get independent frame levels, so strata keeps
        # the shared bars above class art: textures LOW, everything else inherits.
        for d in self.regions:
            if d['regionType']=='texture':
                self.assertEqual(d['frameStrata'],ART_STRATA,d['id'])
                self.assertNotEqual(owner_of(d),CORE,d['id'])
            else:
                self.assertEqual(d['frameStrata'],1,d['id'])
        self.assertEqual(ART_STRATA,3,'FA strata index 3 is LOW')

    def test_painted_art_preserves_transparency_and_class_identity(self):
        from PIL import Image
        import hashlib
        media=ROOT/'src/ForeverHUD/Media'
        seals=[]
        for token in CLASSES:
            path=media/('crest-'+token.lower()+'.png')
            with Image.open(path) as image:
                self.assertEqual(image.size,(256,256))
                self.assertEqual(image.mode,'RGBA')
                self.assertEqual(image.getchannel('A').getextrema(),(0,255))
                seals.append(hashlib.sha256(image.tobytes()).hexdigest())
        self.assertEqual(len(set(seals)),9,'Classes must have distinct painted emblems')
        # 0.14.38: simpler class icons for the Minimal and Vertical styles;
        # 0.14.39: painted objects with no ring, under the same names.
        glyphs=[]
        for token in CLASSES:
            with Image.open(media/('glyph-'+token.lower()+'.png')) as image:
                self.assertEqual((image.size,image.mode),((256,256),'RGBA'))
                self.assertEqual(image.getchannel('A').getextrema(),(0,255))
                self.assertEqual(image.getpixel((0,0))[3],0,'Clear outside the glyph')
                glyphs.append(hashlib.sha256(image.tobytes()).hexdigest())
            self.assertTrue((media/('glyph-'+token.lower()+'.tga')).is_file())
        self.assertEqual(len(set(glyphs)),9,'Classes must have distinct glyphs')
        for name in ('class-emblems','class-emblems-source','warlock-emblem-options','warlock-emblem-options-source'):
            self.assertTrue((ROOT/'assets/ai'/(name+'.png')).is_file())
        with Image.open(media/'icon-frame.png') as image:
            self.assertEqual(image.getpixel((image.width//2,image.height//2))[3],0,'Spell artwork remains visible through the border')
        for name in ('warlock-seal','resource-frame','class-seals-atlas','icon-frame'):
            self.assertTrue((ROOT/'assets/ai'/(name+'.png')).is_file())
            self.assertIn('Built-in image_gen',(ROOT/'assets/ai'/(name+'.prompt.txt')).read_text(**UTF8))

if __name__=='__main__':unittest.main()
