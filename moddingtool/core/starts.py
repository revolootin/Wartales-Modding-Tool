"""The starting groups: who a new campaign begins with, and with what (tables startChoice and unitPattern).

The game draws the four companions again and again until one of them has a shield, one knows First Aid, exactly one is a woman and
there are three different skills among them. A group that can never have all that stops the game at the screen of a new campaign,
so trouble() says it before."""
from cdb import kind_of, value
from i18n import N

S, P = 'startChoice', 'unitPattern'
LOCK = ['props', 'unlockConditions']                         # a text, not the condition itself: with it, the group has to be earned
RIDER, HORSE = 'Horseman', 'WarHorse'
NOTES = {'StartTire': N('Below 0 they begin tired: -50 is half way.'), 'StartWanted': N('How suspicious you already look to the Guards.'),
         'StartXP': N('XP that each companion begins with.')}
MOST = 100000


def lines(row, *path):
    v = value(row, list(path))
    return v if isinstance(v, list) else []


def groups(doc):
    """{group: its list of companions}, the ones with one companion in each of the four places. TroopDefault is not offered by the game."""
    if S not in doc.sheets:
        return {}
    out = {k: value(r, ['props', 'pattern']) for k, r in doc.rows(S).items() if k.startswith('Troop') and k != 'TroopDefault'}
    four = lambda L: len(L) == 4 and len({x.get('slot') for x in L}) == 4 and all(isinstance(x.get('unitClass'), str) for x in L)
    return {k: p for k, p in out.items() if isinstance(p, str) and p in doc.rows(P) and four(lines(doc.rows(P)[p], 'types'))}


def team(doc, k):
    L = doc.rows(P)[groups(doc)[k]].get('types') or []
    return [dict(cls=x.get('unitClass'), trait=x.get('trait'), rider=x.get('subClass') == RIDER) for x in sorted(L, key=lambda x: x.get('slot') or 0)]


def items(doc, k):
    return [dict(item=x['item'], count=x['count'], stolen=bool(x.get('stolen')), hidden=bool(x.get('hidden'))) for x in lines(doc.rows(S)[k], 'props', 'items')]


def locked(doc, k):
    return isinstance(value(doc.rows(S)[k], LOCK), str)


def classes(doc):
    """The classes that a companion can have at the start, and the horse of a Horseman."""
    bit = 1 << kind_of(doc.column('unitClass@props', 'flags'))[1].split(',').index('CanRecruit')
    f = lambda r: value(r, ['props', 'flags'])
    return [k for k, r in doc.rows('unitClass').items() if isinstance(f(r), int) and f(r) & bit] + [k for k in (HORSE,) if k in doc.rows('unitClass')]


def jobs(doc):
    return [k for k, r in doc.rows('trait').items() if value(r, ['props', 'hasLevel']) is True]


def shield(doc, c):
    """Whether a class may come with a shield: one of its sets of gear for no particular group or region has one."""
    I = doc.rows('item')
    return any(not x.get('group') and not x.get('regions') and (I.get(x.get('leftHand')) or {}).get('type') == 'Shield'
               for x in (doc.rows('unitClass').get(c) or {}).get('equipment') or [])


def early(doc, c):
    return {x.get('skill') for x in (doc.rows('unitClass').get(c) or {}).get('baseSkills') or [] if (x.get('minLevel') or 0) <= 1}


def trouble(doc, T):
    """Why a new campaign could not begin with these companions (a text and what goes in it), or None."""
    riders, horses = [x for x in T if x['rider']], [x for x in T if x['cls'] == HORSE]
    if len(T) != 4 or not all(x['cls'] in doc.rows('unitClass') for x in T):
        return N('It takes four companions.'), ()
    if len(horses) != len(riders) or len(riders) > 1:
        return N('A Horseman takes a Horse along, and the Horse takes one of the four places. Only one of them fits in a group.'), ()
    who = [x['cls'] for x in T if x['cls'] != HORSE]
    if not any(shield(doc, x['cls']) for x in T if x['cls'] != HORSE and not x['rider']):
        return N('Somebody has to be able to come with a shield, or the game stops at the screen of a new campaign. These can: %s.'), \
            ('shields',)
    if not any('FirstAid' in early(doc, c) for c in who) or len(set().union(*(early(doc, x['cls']) for x in T))) < 3:
        return N('These companions do not know enough skills at level 1. The game would stop at the screen of a new campaign.'), ()
    return None


def shields(doc):
    return [c for c in classes(doc) if shield(doc, c)]


def new_team(doc, k, T):
    """The rows of unitPattern with other companions: what the game keeps besides them stays."""
    out, L = [], doc.rows(P)[groups(doc)[k]]['types']
    order = sorted(range(len(L)), key=lambda i: L[i].get('slot') or 0)
    for i, x in enumerate(L):
        t = T[order.index(i)]
        y = dict(x, unitClass=t['cls'])
        for f, v in (('trait', t['trait']), ('subClass', RIDER if t['rider'] else None)):
            if v is None:
                y.pop(f, None)
            else:
                y[f] = v
        if t['trait'] != x.get('trait'):
            y.pop('traitLevel', None)
        out.append(y)
    return out
