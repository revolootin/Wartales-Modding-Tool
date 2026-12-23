"""A skill or a trait put together from effects that the game already has.

An effect is a passive skill of the game (its script, its numbers and its text) or a trait that only changes attributes. How the
game runs them, read in its code on 2026-12-23:
- a script answers events by name: onEndTurn is run at EndTurn. Two functions of one name: only the last one counts;
- BeginRound, EndRound and BeginBattle reach every skill. Any other event reaches the skills of the unit it is about and, of the
  other units, only the skills with props.globalEvents. So an effect without globalEvents that shares a skill with one that has
  it needs a guard, or it would answer for everybody (OWNER);
- vars.x is props.vars.x; ::x:: and ::percent_x:: in the text are the same number, [ATTR_0] the first of props.attributes."""
import copy
import re

from i18n import N

# What the player can pick from: every one was read, does what its text says and needs nothing else. load() still checks each one
# in the game that is installed, so one that an update changed too much just goes away.
MOMENTS = [
    (N('When it deals damage'), 'ReinforcedArrows PoisonedWeapon SweetSpot BowSpe5Skill3 FistSpe5Skill2 Camouflage VenimousTrumpet '
     'Cannibalism Lifesucker SharpTeeth ParalyzingVenom AnticoagulantVenom MoonHowl HunterSatisfaction BigHands S_Captured_7_2 '
     'Independence ExtremeResilience'),
    (N('More damage'), 'CoolBlood Madness Cruelty OathOfTheCowards CritOnEngaged DisgustForTheWeak MaceSpe5Skill2 HuntingDownEasyprey '
     'PrecisionStrategy ArmorBreaker Ecstasy TerrorAdvantage FoodBonus_DamageBonusNightDarkness FoodBonus_DamageAnimalAdjacent '
     'BeltAccBleedingCrit'),
    (N('When it is hit'), 'Penance DamageReturn ShaggyCreature SpikeSpine HotBlood MeasuredResponse PowerfulBackhand Outrage WildRage '
     'Rougneck ResilientMetabolism BeltAccPoisonResist'),
    (N('When somebody dies'), 'BraveVictory ChangeOfPace CarnivorousDiet PolearmSpe5Skill3 ForestGuardian BattleBrothers FieryLoyalty'),
    (N('At the end of a turn'), 'BraveSupport Subtlety Preparation InspiringPresence Fanatism S_Captured_7_1 MilitaryFormation AnimalLink '
     'DodgeEndTurn Mistrust WildPack Regeneration ValorBeast PerfectDodge Withdrawal'),
    (N('From the start, or while something is true'), 'ThirstForFreedom EliteMercenaries LastStand PrimalWrath AlphaAura KingOfTheForest '
     'KingOfTheMountain PredatorialSwiftness EagleEye RingleaderThreat SurvivalStrategy Exaltation AttackStrategy Promtpness GroupMind')]
ATTRIBUTES = N('Attributes'), ('Strong Nimble Robust GreatVitality HardSkin Fast Confident Bloodthirsty Heartless Opportunist EagleEyed '
                               'Sniper Laborious Horsy Sickly Bootleg Unlucky Merciful Squinting Slacker Depressive')
MOST = 6                                                     # effects in one: more would not fit on the game's tooltip

THEIR_TURN = 'isCurrentTurn(skill.unit)'
# event: what is true when it is about the skill's own unit ({} is the argument); None: it reaches everybody anyway
OWNER = {'onBeginRound': None, 'onEndRound': None, 'onBeginBattle': None,
         'onBeginAction': THEIR_TURN, 'onEndTurn': THEIR_TURN,
         'onDamageDealt': '{}.unit == skill.unit', 'onBeforeHit': '{}.unit == skill.unit', 'onSkillEval': '{}.unit == skill.unit',
         'onSkillPlayed': '{}.unit == skill.unit', 'onStatus': '{}.unit == skill.unit',
         'onDamageTaken': '{}.target == skill.unit', 'onDamageDone': '{}.target == skill.unit', 'onDeath': '{}.target == skill.unit'}
FUN = re.compile(r'^function[ \t]+(\w+)[ \t]*\(([^)]*)\)', re.M)
IDLE = {'descPassiveGroup', 'strategyTier', 'targetAlly', 'unlockLevel', 'specialAnim', 'useWithoutWeapon'}    # nothing for a script
CODE = re.compile(r'::(.*?)::')


def functions(script):
    """[(name, arguments, whole text)] of a script, or None when something in it is outside a function."""
    s, out, p = script.replace('\r\n', '\n').strip(), [], 0
    while p < len(s):
        m = FUN.match(s, p)
        if not m:
            return None
        i = s.find('{', m.end())
        if i < 0 or s[m.end():i].strip():
            return None
        n, j = 0, i
        for t in re.finditer(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|//[^\n]*|/\*.*?\*/|[{}]', s[i:], re.S):
            n += {'{': 1, '}': -1}.get(t[0], 0)
            j = i + t.end()
            if n == 0:
                break
        if n:
            return None
        out.append((m[1], m[2].strip(), s[p:j]))
        p = j + len(re.match(r'\s*', s[j:])[0])
    return out


def _level(fs, level):
    """The functions as they work at one level of the skill. One that is only for the upgraded skill goes away."""
    out = []
    for n, a, t in fs:
        body = t[t.index('{') + 1:-1].strip()
        only = re.match(r'if\s*\(\s*skill\.level\s*(?:==\s*2|>=\s*2|>\s*1)\s*(?:&&[^\n]*)?\)', body)
        if level == 1 and only and not re.search(r'\n(?:\t| {1,4})(?:[^\s}]|\}[ \t]*\S)', body[only.end():]):
            continue
        out.append((n, a, re.sub(r'\bskill\.level\b', str(level), t)))
    return out


def load(doc, table, k, level=1):
    """What an effect brings: dict(funs, vars, global, status, attributes), or None when it cannot be used."""
    row = doc.rows(table).get(k)
    P = row.get('props') if row else None
    if not isinstance(P, dict) or not row.get('desc'):
        return None
    if table == 'trait':
        A = P.get('attributes')
        plain = isinstance(A, list) and len(A) == 1 and all(set(a) <= {'kind', 'value', 'isPercentage'} for a in A)
        busy = {'skill', 'condition', 'levels', 'scaleWith', 'kingdomCondition', 'vars', 'contentBonuses', 'feature'} & set(P)
        if not plain or busy or level != 1:
            return None
        return dict(funs=[], vars={}, glob=False, status=[], attributes=copy.deepcopy(A))
    s = str(row.get('script') or '')
    up = row.get('levels') or []
    if level not in (1, 2) or level == 2 and not up or row.get('mode') != 2 or row.get('minDmg') or row.get('maxDmg'):
        return None
    if set(P) - {'vars', 'tooltipStatus', 'globalEvents'} - IDLE:
        return None
    fs = functions(s)
    if not fs or re.search(r'\b(?:Skill|Status|Trait)\.%s\b|["\']%s["\']' % (re.escape(k), re.escape(k)), s):
        return None                                          # it looks for itself by name
    # it counts something from one event to the next, or needs something of its own row
    if re.search(r'\bvars\.\w+\s*(?:\+\+|--|[-+*/]?=(?!=))|(?:\+\+|--)\s*vars\.|\bskill\.(?!unit\b|level\b)|\bvars\b(?!\.)', s):
        return None
    if any(n.startswith(('on', 'get')) and n not in OWNER for n, _, _ in fs) or len({n for n, _, _ in fs}) < len(fs):
        return None
    if any(OWNER.get(n) and '{}' in OWNER[n] and not re.fullmatch(r'\w+', a) for n, a, _ in fs):
        return None
    P2 = (up[0].get('props') or {}) if level == 2 else {}
    V = {**(P.get('vars') or {}), **(P2.get('vars') or {})}
    fs = _level(fs, level)
    code = '\n'.join(t for _, _, t in fs)
    desc = up[0].get('desc') if level == 2 else row['desc']
    used = set(re.findall(r'\bvars\.(\w+)', code))
    told = {re.sub(r'^percent_', '', c) for c in CODE.findall(desc or '')}
    if not fs or not desc or 'value' in used | told or not used | told <= set(V) or any(isinstance(V[x], (dict, list)) for x in used | told):
        return None
    st = [x['st'] for x in (P2.get('tooltipStatus') or P.get('tooltipStatus') or []) if isinstance(x, dict) and isinstance(x.get('st'), str)]
    return dict(funs=fs, vars={x: V[x] for x in V if x in used | told}, glob=bool(P.get('globalEvents')), status=st, attributes=[])


def clash(parts):
    """The places of two effects that give a status "as long as" something is true and would take it away from each other."""
    give = [set(re.findall(r'addStatusPersist\(\s*Status\.(\w+)', ' '.join(t for _, _, t in p['funs']))) for p in parts]
    take = [set(re.findall(r'cancelStatus\(\s*Status\.(\w+)', ' '.join(t for _, _, t in p['funs']))) for p in parts]
    return next(((i, j) for i in range(len(parts)) for j in range(len(parts)) if i != j and give[i] & take[j]), None)


def join(parts):
    """Several effects in one: ({props, script}, [{old name of a number: new name}], [the place of its attribute])."""
    glob = any(p['glob'] for p in parts)
    names = [n for p in parts for n, _, _ in p['funs']]
    V, st, A, turned, firsts, head, code = {}, [], [], [], [], {}, []
    for i, p in enumerate(parts, 1):
        new = {}
        for x, v in p['vars'].items():
            n = x
            if n in V:
                base = re.sub(r'\d+$', '', x)
                n = next('%s%d' % (base, j) for j in range(1, 1000) if '%s%d' % (base, j) not in V
                         and '%s%d' % (base, j) not in p['vars'])
            new[x] = n
            V[n] = v
        turned.append(new)
        calls = {}
        for n, a, _ in p['funs']:
            guard = OWNER.get(n) if glob and not p['glob'] else None
            if names.count(n) > 1 or guard:
                calls[n] = 'fx%d_%s' % (i, n)
                if n in OWNER:
                    head.setdefault(n, []).append((guard, calls[n], bool(a)))
        for n, a, t in p['funs']:
            t = re.sub(r'\bvars\.(\w+)', lambda m: 'vars.' + new.get(m[1], m[1]), t)
            code.append(re.sub(r'(?<![\w.])(%s)(?=\s*\()' % '|'.join(calls), lambda m: calls[m[1]], t) if calls else t)
        st += [x for x in p['status'] if x not in st]
        firsts.append(len(A))
        A += p['attributes']
    for n, L in head.items():
        arg = 'a' if L[0][2] else ''
        code.append('function %s(%s) {\n%s}' % (n, arg, ''.join(
            '\t%s%s(%s);\n' % ('if (%s) ' % g.format('a') if g else '', f, arg) for g, f, _ in L)))
    props = {}
    if A:
        props['attributes'] = A
    if glob:
        props['globalEvents'] = True
    if st:
        props['tooltipStatus'] = [{'st': x} for x in st]
    if V:
        props['vars'] = V
    return dict(props=props, script='\n\n'.join(code) + '\n' if code else ''), turned, firsts


def text(raw, new):
    """The text of an effect with the new names of its numbers."""
    def go(m):
        pre = 'percent_' if m[1].startswith('percent_') else ''
        return '::%s%s::' % (pre, new.get(m[1][len(pre):], m[1][len(pre):]))
    return CODE.sub(go, raw)


def text_of_attribute(raw, i, trait):
    """The text of a trait that changes one attribute, for the attribute at place i of a skill or of a trait. A trait only tells
    its first attribute by itself; the others are told with a number of their own, a2, a3... (api keeps the two equal)."""
    if not trait:
        return CODE.sub('[ATTR_%d]' % i, raw)
    return CODE.sub(lambda m: '::a%d::%s' % (i + 1, '%' if 'percent' in m[1] else ''), raw) if i else raw


def for_trait(raw):
    """The text of a skill in a trait: there the game only knows the plain name of a number."""
    return re.sub(r'::percent_(\w+)::', r'::\1::%', raw)
