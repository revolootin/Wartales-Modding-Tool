"""Variations of weapons and armour: the same item with one more attribute, or with the skill of another one of its kind.

Each is a row of its own, with the name and the text of the first one (props.refItemLoca, which the game itself uses). A small loot
table draws between an item and its variations, and takes the place of the item where a loot table gives it: nothing changes weight."""
import json

import cdb

VAR = 'Variations_'                                          # the loot table of an item and its variations
MOST = 1000
FAMILIES = [('Sword', 'Axe', 'Mace', 'Dagger'), ('Sword2H', 'Axe2H', 'Mace2H'), ('Armor', 'ArmorLight', 'ArmorMedium', 'ArmorHeavy'),
            ('Helmet', 'HelmetLight', 'HelmetMedium', 'HelmetHeavy'), ('LightWarHorseArmor', 'MediumWarHorseArmor', 'HeavyWarHorseArmor')]
ALONE = ('Polearm', 'Bow', 'FistWeapon', 'Crossbow', 'Censer', 'Lance', 'Shield', 'LeftHand', 'ArmorLayer', 'BeltAccessory', 'BackPackAccessory',
         'CollarAccessory', 'SaddleAccessory')
FAMILY = {t: f for f in FAMILIES + [(t,) for t in ALONE] for t in f}
PLAIN = ('Armor', 'Guard')                                   # what armour is measured by: not something extra
SWITCH = 9                                                   # skills that change the weapon in the hand are made for one weapon only


def props(r):
    return r.get('props') if isinstance(r.get('props'), dict) else {}


def fits(r):
    return r.get('type') in FAMILY


def bonuses(doc, r):
    """The attributes of an item. One without any has those of its type: with a new one it would lose them, so they are written out."""
    if r.get('baseBonus'):
        return r['baseBonus']
    t = props(doc.rows('itemType').get(r.get('type')) or {}).get('baseBonusDefault')
    return (doc.rows('item').get(t) or {}).get('baseBonus') or []


def pools(van):
    """{family: ({attribute: its best line}, {(place, skill): the items that have it})} in the game."""
    out = {f: ({}, {}) for f in set(FAMILY.values())}
    S = van.rows('skill')
    for k, r in van.rows('item').items():
        P = props(r)
        if not fits(r) or P.get('hideInCheatMenu'):
            continue
        A, K = out[FAMILY[r['type']]]
        for b in r.get('baseBonus') or []:
            a, v = b.get('attribute'), b.get('value') or 0
            if a and a not in PLAIN and v > 0 and v > (A.get(a) or {}).get('value', 0):
                A[a] = b
        for p in ('skill', 'passiveSkill'):
            s = S.get(P.get(p))
            if s and s.get('name') and s.get('mode') != SWITCH and not (p == 'skill' and (r['type'] == 'LeftHand' or props(s).get('specialAnim') == 'AttackShield')) \
                    and not (P.get('refItemLoca') and P.get('disableLoot')):
                K.setdefault((p, P[p]), []).append(k)
    return out


def choices(doc, van, P, k):
    """What an item can still get: ([attributes], [(place, skill)])."""
    r = doc.rows('item')[k]
    if not fits(r):
        return [], []
    A, K = P[FAMILY[r['type']]]
    I, have, mine = van.rows('item'), {b.get('attribute') for b in bonuses(doc, r)}, props(r)
    there = lambda x: x in doc.rows('item')
    skills = []
    for (p, s), of in K.items():
        # a skill that only comes with a DLC goes to gear of the same DLC
        f = {props(I[i]).get('feature') for i in of}
        # a skill that is made for its own weapon (a switch, a shield attack) is not taken away either
        if mine.get(p) and mine[p] != s and (p, mine[p]) in K and (None in f or mine.get('feature') in f) and not there(key(k, s)):
            skills.append((p, s))
    return [a for a in A if a not in have and not there(key(k, a))], skills


def key(k, what):
    return '%s_%s' % (k, what)


def rows(doc, van, keys, attributes, skills, random):
    """[(the item, its new rows)]"""
    P, out = pools(van), []
    for k in keys:
        r = doc.rows('item')[k]
        A, S = choices(doc, van, P, k)
        new = []

        def one(what):
            n = json.loads(json.dumps(r))
            n.update(id=key(k, what), name='')
            n.pop('desc', None)
            n['props'] = dict(props(n), refItemLoca=props(r).get('refItemLoca') or k)
            if not random:
                n['props']['disableLoot'] = True
            new.append(n)
            return n
        for a in A:
            if a in attributes:
                n = one(a)
                n['baseBonus'] = json.loads(json.dumps(bonuses(doc, r) + [P[FAMILY[r['type']]][0][a]]))
        for p, s in S:
            if s in skills:
                n = one(s)
                n['props'][p] = s
                n['props'].pop('skillFxColor', None)
        if new:
            out.append((k, new))
    return out


def of(doc, k, own):
    """The variations of an item that are in the mod. own: the keys of the new items."""
    return [i for i in own if i.startswith(k + '_') and props(doc.rows('item').get(i) or {}).get('refItemLoca') in (k, props(doc.rows('item').get(k) or {}).get('refItemLoca') or k)]


def swap(lines, keys, on):
    """The lines of a loot table with the small tables in the place of the items (on), or the items back."""
    out = []
    for x in lines or []:
        i = x.get('item') if on else (x.get('loot') or '')[len(VAR):] if str(x.get('loot')).startswith(VAR) else None
        if i in keys and not x.get('type') and not (on and x.get('loot')):
            x = {'loot' if n == 'item' and on else 'item' if n == 'loot' and not on else n: (VAR + i if on else i) if n in ('item', 'loot') else v for n, v in x.items()}
        out.append(x)
    return out


def tables(doc, keys):
    """The loot tables that give one of the items by its name."""
    return [t for t, r in doc.rows('loot').items() if not t.startswith(VAR) and swap(r.get('content'), keys, True) != (r.get('content') or [])]


def givers(doc, keys):
    """How many loot tables give one of the items by its name, by itself or together with its variations."""
    small = {VAR + k for k in keys}
    return len(set(tables(doc, keys)) | {t for t, r in doc.rows('loot').items() if any(x.get('loot') in small for x in r.get('content') or [])})


def difference(doc, k):
    """(item it comes from, table, row) that tells a variation from it, or None."""
    I = doc.rows('item')
    i, _, _ = k.rpartition('_')
    if i not in I or k not in I or not props(I[k]).get('refItemLoca'):
        return None
    for p in ('skill', 'passiveSkill'):
        if props(I[k]).get(p) and props(I[k])[p] != props(I[i]).get(p):
            return i, 'skill', props(I[k])[p]
    have = {b.get('attribute') for b in bonuses(doc, I[i])}
    return next(((i, 'attribute', b['attribute']) for b in I[k].get('baseBonus') or [] if b.get('attribute') and b['attribute'] not in have), None)
