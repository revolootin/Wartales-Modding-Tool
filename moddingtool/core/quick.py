"""The quick settings: one control for what is spread over many numbers of data.cdb.

A setting knows its places in the data (Doc) and what each one becomes. It writes ordinary changes of the mod, so they can be seen,
undone and adjusted one by one in Edit values. Multipliers always start from what was there before the changes (base)."""
import json

import cdb
from cdb import GONE, value
from i18n import N

GEAR = ('Axe Axe2H Bow Censer Crossbow Dagger FistWeapon Mace Mace2H Polearm Sword Sword2H ArmorLight ArmorMedium ArmorHeavy HelmetLight '
        'HelmetMedium HelmetHeavy Shield LeftHand Lance HorseArmor LightWarHorseArmor MediumWarHorseArmor HeavyWarHorseArmor').split()
XP, CAP = ('constant', 'LevelXpValues'), ('constant', 'MaxLevelLock')
MOST_LEVEL = 60


def num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def neat(x, whole=False):
    return int(x + .5) if whole else cdb.number(round(x, 4), False)


# ---- where things are: each gives [(table, row, path, value before the changes)]
def const(*names):
    def at(b, now):
        out = []
        for k in names:
            r = b.rows('constant').get(k) or {}
            if num(r.get('value')):
                out.append(('constant', k, ['value'], r['value']))
            for f in ('valueDifficulty', 'values'):
                out += [('constant', k, [f, i, 'value'], x['value']) for i, x in enumerate(r.get(f) or [])]
        return out
    return at


def column(s, *path, rows=None, but=()):
    def at(b, now):
        T = b.rows(s)
        return [(s, k, list(path), v) for k in (rows or T) if k in T and k not in but and num(v := value(T[k], list(path)))]
    return at


def bonus(item, name):
    def at(b, now):
        L = value(b.rows('item').get(item) or {}, ['props', 'bonuses'])
        return [('item', item, ['props', 'bonuses', i, 'value'], x['value']) for i, x in enumerate(L if isinstance(L, list) else []) if x.get('bonus') == name]
    return at


def loot(*names):
    def at(b, now):
        return [('loot', k, ['content', i, f], x[f]) for k in names for i, x in enumerate((b.rows('loot').get(k) or {}).get('content') or [])
                for f in ('min', 'max') if num(x.get(f))]
    return at


def attribute(cls, name):
    """An attribute that a class starts with."""
    def at(b, now):
        return [('unitClass', cls, ['stats', i, 'value'], x['value']) for i, x in enumerate((b.rows('unitClass').get(cls) or {}).get('stats') or [])
                if x.get('attribute') == name and num(x.get('value'))]
    return at


def finds(table, common):
    """How often each line of what a profession finds comes out, but not the common one."""
    def at(b, now):
        return [('loot', table, ['content', i, 'proba'], x['proba']) for i, x in enumerate((b.rows('loot').get(table) or {}).get('content') or [])
                if x.get('item') != common and num(x.get('proba'))]
    return at


def weights(components):
    def at(b, now):
        return [('item', k, ['weight'], r['weight']) for k, r in b.rows('item').items() if num(r.get('weight')) and (r.get('type') == 'Component') == components]
    return at


def both(*L):
    return lambda b, now: [x for f in L for x in f(b, now)]


def levels(b, now):
    """The XP of every level, also of the ones added to the table: those follow the last step of the game's own."""
    r = b.rows('constant').get('LevelXpValues') or {}
    v = [x['value'] for x in r.get('values') or []]
    n = len((now.rows('constant').get('LevelXpValues') or {}).get('values') or [])
    return [(*XP, ['values', i, 'value'], x) for i, x in enumerate(more_levels(v, n))]


def more_levels(v, n):
    v = list(v)
    step = max(v[-1] - v[-2], 0) if len(v) > 1 else 100
    while len(v) < n:
        v.append(v[-1] + step)
    return v


# ---- what a setting does: plan(base, now, v) -> [(table, row, path, new value or GONE)]
def times(at, whole=False, least=None, most=None, over=False):
    """Every number times v; over: divided by v (v = 0 makes it so big that it no longer counts)."""
    def plan(b, now, v):
        out = []
        for s, k, p, x in at(b, now):
            y = x if v == 1 else neat((x / v if v else 1000000) if over else x * v, whole)
            y = max(y, least) if least is not None and x > 0 else y
            out.append((s, k, p, min(y, max(most, x)) if most is not None else y))
        return out
    return plan


def strength(b, now, v):
    """The strength of a group is a base times 1 + (GlobalFightDifficulty - 1) + PowerFactor_Level + (PowerDifficultyFactor - 1), the last one
    by how hard the group is (Group.getGenPowerTargetBonus). For v times the strength, each part of that sum has to grow v times."""
    return times(const('GlobalFightDifficulty', 'PowerFactor_Level'))(b, now, v) \
        + [(s, k, p, x if v == 1 else neat(1 + (x - 1) * v)) for s, k, p, x in const('PowerDifficultyFactor')(b, now)]


def exact(at, unit=1):
    """Every place gets v itself (v / unit: a share of 100). std: what it is before the changes, when it is the same in all."""
    def plan(b, now, v):
        return [(s, k, p, v if unit == 1 else neat(v / unit)) for s, k, p, _ in at(b, now)]

    def std(b):
        x = {x for *_, x in at(b, b)}
        return neat(x.pop() * unit) if len(x) == 1 else None
    plan.std = std
    return plan


def tiles(b, now, v):
    """How many moves mix the puzzle, and how many of its 8 tiles may be in place then: with few moves, more of them are."""
    return [(s, k, p, v) for s, k, p, _ in const('NinePuzzle_Start_MinShuffleMoves')(b, now)] \
        + [(s, k, p, max(x, 8 - v)) for s, k, p, x in const('NinePuzzle_Start_MaxWellPlaceTiles')(b, now)]


def plus(at):
    return lambda b, now, v: [(s, k, p, x + v) for s, k, p, x in at(b, now)]


def often(at):
    """One in every N units: v times as often. 0 and -1 mean never."""
    return lambda b, now, v: [(s, k, p, max(1, neat(x / v, True)) if x > 0 else x) for s, k, p, x in at(b, now)]


def percent(at):
    """Numbers that are a bonus in %: the whole (100 + bonus) times v."""
    return lambda b, now, v: [(s, k, p, max(0, neat((100 + x) * v - 100, True))) for s, k, p, x in at(b, now)]


def flag(s, which, name, on):
    """A yes or no inside props.flags; the other ones of the row stay as they are now."""
    def plan(b, now, v):
        c = b.column(s + '@props', 'flags')
        names = cdb.kind_of(c)[1].split(',')
        bit, out = 1 << names.index(name), []
        for k, r in b.rows(s).items():
            if which(k, r) and isinstance(r.get('props'), dict):
                x = value(now.rows(s)[k], ['props', 'flags'])
                x = 0 if x is GONE or x is None else x
                out.append((s, k, ['props', 'flags'], x | bit if on else x & ~bit))
        return out
    return plan


def flag_back(s, which, name, on):
    def back(b, now):
        bit, out = 1 << cdb.kind_of(b.column(s + '@props', 'flags'))[1].split(',').index(name), []
        for s_, k, p, x in flag(s, which, name, on)(b, now, True):
            o = value(b.rows(s)[k], p)
            out.append((s_, k, p, x & ~bit | ((0 if o is GONE or o is None else o) & bit)))
        return out
    return back


def flags(*a):
    return dict(plan=flag(*a), back=flag_back(*a))


def without(s, path, which, rows=None):
    """A list without some of its lines."""
    def plan(b, now, v):
        out = []
        for k in rows or b.rows(s):
            L = value(b.rows(s).get(k) or {}, path)
            if isinstance(L, list) and any(which(x) for x in L):
                out.append((s, k, path, [x for x in L if not which(x)]))
        return out
    return plan


def no_level(b, now, v):
    return [('item', k, ['props', 'requireLevel'], 1) for k, r in b.rows('item').items() if r.get('type') in GEAR and isinstance(r.get('props'), dict)]


def foals(which):
    """Bad or rare traits v times as likely; the good ones get what is left."""
    names = ('ProbBadTrait', 'ProbRareTrait')

    def plan(b, now, v):
        C, N_, out = b.rows('constant'), now.rows('constant'), []
        get = lambda D, k: [x['value'] for x in (D.get(k) or {}).get('values') or []]
        old, good = get(C, which), get(C, 'ProbGoodTrait')
        other = next(k for k in names if k != which)
        for i, (x, g, o, o0) in enumerate(zip(old, good, get(N_, other), get(C, other))):
            y = min(neat(x * v), neat(x + g + o0 - o))
            out += [('constant', which, ['values', i, 'value'], y), ('constant', 'ProbGoodTrait', ['values', i, 'value'], max(0, neat(x + g + o0 - o - y)))]
        return out
    return plan


def hardest(*names):
    """Every region with the three numbers of the last one."""
    def plan(b, now, v):
        out = []
        for k in names:
            L = (b.rows('constant').get(k) or {}).get('values') or []
            out += [('constant', k, ['values', i, 'value'], L[len(L) - 3 + i % 3]['value']) for i in range(len(L)) if not len(L) % 3]
        return out
    return plan


def upgrade_cost(b, now, v):
    """The game takes every bonus of this kind off the price: the campfires get one, and the Knowledge that has it keeps its share."""
    name, out = 'LegendaryWeaponUpdatePriceReduction', []
    out += [(s, k, p, neat(x * v, True)) for s, k, p, x in bonus('LegendCollectors', name)(b, now)]
    for k in ('Firecamp', 'FirecampT2', 'FirecampT3'):
        if k in b.rows('item'):
            L = value(b.rows('item')[k], ['props', 'bonuses'])
            more = [dict(bonus=name, value=neat((1 - v) * 100, True), hidden=3)] if v < 1 else []
            out.append(('item', k, ['props', 'bonuses'], (L if isinstance(L, list) else []) + more))
    return out


def level_cap(b, now, v):
    L = json.loads(json.dumps((now.rows('constant').get('LevelXpValues') or {}).get('values') or []))
    n0 = len((b.rows('constant').get('LevelXpValues') or {}).get('values') or [])
    have = [x['value'] for x in L]
    return [(*CAP, ['value'], v), (*XP, ['values'], [dict(value=x) for x in more_levels(have, v)[:max(v, n0)]])]


# ---- the settings: (id, name, help, kind, lowest, highest, step, as in the game, unit, plan, more)
# kinds: x multiplier, n number, on yes or no, pick one of options. more: warn, tried (in the game), back, go (where to look)
DIFFICULTIES = [N('Novice'), N('Experienced'), N('Expert'), N('Extreme')]      # Combat Difficulty, in the words of the game
CLEVER = [0, 1, 1, 2, 3]                                                       # how many enemies each option of AI makes clever
AI = [N('Nobody'), N('Seasoned enemies'), N('Leaders'), N('Seasoned enemies and leaders'), N('Everybody')]


def x(i, n, d, lo, hi, step, plan, **more):
    return dict(id=i, n=n, d=d, kind='x', lo=lo, hi=hi, step=step, std=1, plan=plan, **more)


def n(i, n, d, lo, hi, step, std, plan, unit='', **more):
    return dict(id=i, n=n, d=d, kind='n', lo=lo, hi=hi, step=step, std=std, plan=plan, unit=unit, **more)


def on(i, n, d, plan=None, **more):
    return dict(dict(id=i, n=n, d=d, kind='on', std=False, plan=plan), **more)


def pick(i, n, d, at):
    return dict(id=i, n=n, d=d, kind='pick', std=None, options=AI, plan=lambda b, now, v: [(s, k, p, v - 1) for s, k, p, _ in at(b, now)],
                each=lambda b: [x + 1 for *_, x in at(b, b)])


C, X = const, times
GROUPS = [
 (N('Battles'), 'sword', [
  x('enemies', N('Strength of enemy groups'), N('Lower means fewer and weaker enemies, higher means more and stronger ones. For Adaptive Exploration.'), .2, 3, .05, strength),
  x('regions', N('Least strength in each region'), N('In Region-locked Exploration, enemies are never weaker than a share of your own strength. 0 takes that away.'), 0, 1.5, .05, X(C('RegionMinPower'))),
  n('most', N('Most enemies for each of yours'), N('The limit of enemies in a battle, for each one in your company.'), .5, 4, .1, 2, exact(C('MaxEnemiesFactor')), '×'),
  x('health', N('Health of enemies'), N('Each point of Constitution gives enemies this much more Health. Yours does not change.'), .5, 4, .1, X(C('ConstitutionToHealth'))),
  x('stats', N('Strength, Dexterity and Constitution of enemies'), N('It comes in with the bonus that enemies get for their level, so it cannot go below their normal attributes.'), .7, 2, .05, percent(C('EnemyStatBonusLevels', 'EnemyStatBonusLevelsEasy', 'EnemyStatBonusLevelsHard', 'EnemyStatBonusLevelsExtreme'))),
  n('level', N('Level of enemies compared with yours'), N('Adds levels to the enemies of Adaptive Exploration, or takes them off.'), -3, 3, 1, 0, plus(C('MinLevelDiff', 'MaxLevelDiff'))),
  on('hardest', N('Every region as hard as the last one'), N('In Region-locked Exploration, all regions get the enemy levels of the hardest one.'), hardest(*[a + b for a in ('FixedDifficultyReferenceLevels', 'FixedDifficultyPowers') for b in ('', 'Easy', 'Hard', 'Extreme')]), warn=N('A new company can hardly win like this. The level of the gear in shops and loot goes up too.')),
  n('early', N('Weaker enemies at the beginning'), N('Takes this much more off the Strength, Dexterity and Constitution of enemies of level 1 and 2. The easier difficulties already take some.'), 0, 50, 5, 0, plus(C('EnemyEarlyStatMalus')), '%'),
  x('seasoned', N('Seasoned enemies and enemies with a Helmet'), N('How often they appear in a group.'), .5, 4, .25, often(C('SkilledUnit_Ratio', 'HelmetUnit_Ratio'))),
  x('riders', N('Enemies on horseback'), N('The chance of an enemy to ride. Bandit Wrongdoers ride always, whatever the number here.'), 0, 4, .1, X(C('HorseUnit_ProbaByLevelValues'), most=1)),
  on('wrongdoers', N('Bandit Wrongdoers do not always ride'), N('They get the same chance as the others.'), without('groupType', ['props', 'horse', 'forceClassAssign'], lambda a: a.get('allow'))),
  x('start', N('Enemies at the start of the battle'), N('How many are there from the beginning, compared with your company. The others of the group come later, as reinforcements.'), .5, 3, .05, X(C('EnemiesRenfortFactor'))),
  x('help', N('Reinforcements in each round'), N('How many of them come at a time. Higher brings them sooner, not more of them. Your own reinforcements follow it too.'), .25, 2, .05, X(C('RenfortsBattleFactor'))),
  x('guards', N('Reinforcements of the Guards'), N('The chance of more Guards when you are Wanted.'), 0, 2, .05, X(C('GuardRenfort_FirstRound', 'GuardRenfort_SecondRound'), most=1)),
  on('troop', N('Guards without their troop traits'), N('The Guards, the ones of Belerion and the noble ones lose the traits that they get by level.'), without('unitPattern', ['passiveSkills'], lambda a: True, ('Guard', 'GuardBelerion', 'NobleGuard'))),
  n('flee', N('Morale at which enemies flee'), N('Higher makes them flee sooner, so battles end earlier.'), 20, 100, 1, 85, exact(C('MoraleForEnemyFlee'))),
  pick('think', N('Enemies that think before acting'), N('Who looks for the best move in the battle. Your choice counts for every Combat Difficulty.'), C('EnemyReasoning')),
  pick('avoid', N('Enemies that avoid danger'), N('Who walks around traps and burning ground. Your choice counts for every Combat Difficulty.'), C('EnemyAvoidZone')),
  n('injury', N('Health below which a companion is injured'), N('Lower means fewer injuries.'), 0, 80, 5, 50, exact(C('InjurySmallHpPercent')), '%'),
  x('grief', N('Morale lost when somebody falls'), N('Also the part that grows with each death.'), 0, 2, .1, X(C('MoraleLostOnDie', 'MoraleLostIncreaseOnEachDeath'), True)),
  x('torch', N('Light of torches'), N('How far they show the way in dark places.'), 1, 4, .25, X(both(bonus('Torch', 'LightVision'), bonus('TorchRuins', 'LightVision'), bonus('BackAccTorch', 'LightVisionBonus')), True)),
  n('camera', N('How far the camera goes in battle'), N('Higher shows more of the battlefield, but the game blurs what is more than 50 away from the camera. Up to 45, the middle of the battle stays sharp.'), 30, 50, 5, 40, exact(C('CameraMaxDistance')))]),
 (N('Loot and money'), 'chest', [
  x('drops', N('Gear from defeated enemies'), N('The chance of an enemy to leave a weapon or a piece of armour.'), 0, 10, .25, X(C('LootEquipDropProba', 'LootEquipDropProbaProgression'), most=1)),
  n('caravan', N('Chest of a defeated caravan'), N('The chance that it is left for you.'), 0, 100, 5, 70, exact(C('CaravanDropChestProba'), 100), '%'),
  x('contracts', N('Reward of contracts'), N('In Krowns.'), .5, 3, .1, X(C('MissionGoldMinDifficulty', 'MissionGoldMaxDifficulty'), True)),
  x('sell', N('Selling price'), N('The share of the value that merchants pay you. Never more than the item is worth.'), .5, 2, .05, X(both(C('ItemPriceDefaultSellFactor', 'ItemPriceMaximumSellFactor'), column('itemType', 'props', 'sellPriceFactor')), most=1)),
  x('stock', N('Merchants get new goods'), N('How much of their stock comes back each day.'), .5, 5, .25, X(C('MerchantRefillPerDaySlow', 'MerchantRefillPerDayNormal', 'MerchantRefillPerDayFast'))),
  n('restock', N('Days until a shop has all new goods'), N('Then everything in it is drawn again. On Extreme it takes three times as long.'), 1, 30, 1, 15, exact(C('MerchantFullRefillDays'))),
  x('wages', N('Wages'), N('What the whole company is paid.'), 0, 4, .05, X(C('GlobalSalaryDifficulty')), tried=1),
  n('payday', N('More rests between paydays'), N('Added to the 3 or 4 rests of the game.'), -2, 10, 1, 0, plus(C('SalarySleeps'))),
  x('hire', N('Wages of new recruits'), N('What they ask for when they join.'), .25, 2, .05, X(C('DailySalaryMin', 'DailySalaryMax'), True, 1)),
  x('raise', N('Wages that go up with the level'), N('0 means that a level brings no raise.'), 0, 2, .25, X(C('SalaryCoefPerLevel'), over=True)),
  x('upgrade', N('Price of upgrading gear'), N('0 makes it free.'), 0, 1, .05, upgrade_cost),
  x('coins', N('Exchange rate of the Tavern'), N('How many Krowns its Copper Coins give, and how fast the rate goes up with the rests. For the Tavern DLC.'), .5, 5, .25, X(C('Tavern_GoldRate', 'Tavern_MinGoldRate', 'Tavern_RestRate'), True, 1))]),
 (N('Travel and camp'), 'bolt', [
  x('speed', N('Walking speed on the map'), N('Also inside cities.'), .5, 2.5, .1, X(C('PlayerBaseSpeed', 'PlayerCityBaseSpeed'))),
  x('dash', N('Running speed on the map'), N('Also inside cities.'), .5, 2.5, .1, X(C('PlayerRunSpeed', 'PlayerCityRunSpeed'))),
  x('forest', N('Speed in forests'), N('Forests slow you down: 1.25 makes the common ones like open ground.'), .5, 2, .05, X(C('ForestSpeedCoeff', 'A2_ForestSpeedCoeff'))),
  x('run', N('Time you can run'), N('Before the company needs to catch its breath.'), .5, 5, .25, X(C('RunStaminaHours')), tried=1),
  x('breath', N('Speed at which breath comes back'), N('After running.'), .25, 4, .25, X(C('RunStaminaRecovery', 'RunStaminaLowRecovery'), over=True)),
  x('tired', N('Fatigue'), N('From travelling and nearly everything else.'), .2, 2, .05, X(C('GlobalTiredDifficulty'))),
  x('fight', N('Fatigue from battles'), N('At the start and in each round.'), 0, 2, .1, X(C('FightTirenessBase', 'FightTirenessPerRound'))),
  n('slow', N('Speed when exhausted'), N('100% means that you do not slow down.'), 30, 100, 5, 70, exact(C('PlayerTiredSpeedFactor'), 100), '%'),
  x('weight', N('Weight of items'), N('0.5 makes them weigh half. Components have a control of their own.'), .1, 2, .05, X(weights(False))),
  x('parts', N('Weight of Components'), N('Wood, Iron Ore, Leather and everything else that recipes ask for.'), 0, 2, .05, X(weights(True))),
  x('carry', N('Carrying capacity from Constitution'), N('What each point adds.'), .5, 5, .25, X(C('ConstitutionTransportBonus'))),
  n('bags', N('Saddlebags'), N('What a pair adds to the carrying capacity.'), 0, 500, 5, 10, exact(column('item', 'baseBonus', 0, 'value', rows=('AnimAccCarriage',)))),
  n('pony', N('Carrying capacity of a Pony'), N('What each Pony starts with.'), 5, 500, 5, 55, exact(attribute('Pony', 'Transport'))),
  n('shoe', N('Horseshoe'), N('What it adds to the speed on the map.'), 0, 30, 1, 3, exact(bonus('AnimAccAnimalWalkSpeed', 'WalkSpeed')), '%'),
  x('food', N('Servings of food'), N('How many each food gives. Bread has a control of its own.'), .5, 5, .25, X(column('item', 'props', 'foodQuantity', but=('Bread',)), True, 1)),
  n('bread', N('Servings of Bread'), N('How many each one gives.'), 1, 50, 1, 4, exact(column('item', 'props', 'foodQuantity', rows=('Bread',)))),
  x('boat', N('Speed of the boat'), N('With the wind and with the oars.'), .5, 3, .1, X(C('PlayerBoatWindAcc', 'PlayerBoatOarsAcc'))),
  x('row', N('Fatigue from rowing'), N('For each rower at work.'), 0, 2, .1, X(C('TirednessOarsmen'))),
  x('ambush', N('Time to prepare an ambush'), N('How long you wait in the forest.'), .2, 3, .1, X(C('PlayerAmbushDelay'))),
  x('rain', N('Rain'), N('The rainy days of each month, in every region.'), 0, 3, .25, X(column('region', 'props', 'meteo', 'rainDaysPerMonth'), True)),
  x('noise', N('Noise in Abandoned Villages'), N('What each companion and each animal makes.'), 0, 2, .1, X(C('ForsakenUnitBaseNoise', 'ForsakenAnimalBaseNoise')))]),
 (N('Levels and gear'), 'star', [
  n('cap', N('Highest level of companions'), N('The levels above 15 ask for a little more XP each time. The XP table lets you choose how much.'), 15, MOST_LEVEL, 1, 15, level_cap, back=lambda b, now: level_cap(b, now, neat(b.rows('constant')['MaxLevelLock']['value'])), xp=1, warn=N('Not tried in long games yet. A save with a companion above level 15 may not open without the mod: try it on a copy of the save.')),
  x('xp', N('XP needed for each level'), N('0.5 means half. The XP table shows the numbers.'), .25, 3, .05, X(levels, True), xp=1),
  x('gain', N('XP from battles'), N('For each enemy, and for each one defeated.'), .25, 5, .25, X(C('XpWinBasePerEnemy', 'XpWinBasePerEnemyKilled'))),
  x('dummy', N('XP from the Training Dummy'), N('For each rest with a companion at it.'), .5, 10, .5, X(C('TrainingDummy_BaseXpMin', 'TrainingDummy_BaseXpMax'), True, 1)),
  x('jobs', N('XP needed in professions'), N('0.5 means half.'), .1, 3, .05, X(C('JobXpLevels'), True, 1), xp=1),
  x('xpgather', N('XP from mining, woodcutting and fishing'), N('For each time.'), .25, 10, .25, X(C('MiningXp', 'WoodcuttingXp', 'FishingXp'), True, 1)),
  x('xpcraft', N('XP from crafting'), N('For Blacksmiths, Alchemists, Cooks, Tinkerers and Brewers. What is used in the recipe gives the XP.'), .25, 10, .25, X(C('GoldXpComponent', 'CommonXpComponent', 'UncommonXpComponent', 'RareXpComponent', 'LegendaryXpComponent', 'DefaultXpComponent'))),
  x('xpscholar', N('XP of Scholars'), N('From puzzles, Antiquities and rests at the Lectern.'), .25, 10, .25, X(C('PuzzleXpScholar', 'MastermindXpScholar', 'RestXpScholar', 'SmallAntiquityXpScholar', 'BigAntiquityXpScholar', 'AntiquityXpScholar'), True, 1)),
  x('xpothers', N('XP of Bards, Thieves and Huntsmen'), N('From singing, picking locks, following tracks, snares and captured animals.'), .25, 10, .25, X(C('SingXpBard', 'LockpickBaseXp', 'TrapperSnareXp', 'TrapperTrackXp', 'TrapperCaptureXp'), True, 1)),
  x('lectern', N('Knowledge from the Lectern'), N('For each rest with a Scholar at it.'), 0, 10, .5, X(C('GainOnLecternRest'))),
  x('study', N('Rests to study an Antiquity'), N('At the Lectern. Never less than one.'), .1, 2, .1, X(C('Lectern_RestCount_SmallAntiquity', 'Lectern_RestCount_BigAntiquity', 'Lectern_RestCount_Antiquity'), True, 1)),
  x('banner', N('Levels to unlock Lieutenants and the Banner'), N('The levels of the whole company, added up.'), .25, 2, .05, X(C('UnlockLieutenantLevels', 'UnlockLieutenant2Levels', 'UnlockBannerLevels'), True, 1)),
  on('specs', N('Every specialization unlocked'), N('The ones that have to be earned can be chosen from the start.'), **flags('unitClass', lambda k, r: (value(r, ['props', 'flags']) if num(value(r, ['props', 'flags'])) else 0) >> 11 & 1, 'IsLocked', False)),
  on('upgradable', N('Every weapon and armour can be upgraded'), N('Also shields, lances, plain clothes and the armour of horses.'), **flags('item', lambda k, r: r.get('type') in [*GEAR, 'Armor', 'Helmet'] and r['type'] != 'LeftHand', 'Upgradable', True), tried=1),
  on('anylevel', N('Gear without a level requirement'), N('Everybody can use everything.'), no_level, tried=1, warn=N('Some gear that the game keeps for later can then show up early in shops and loot.')),
  n('legendary', N('Attributes of Legendary gear'), N('Compared with common gear of the same level.'), 1, 3, .1, 1.5, exact(C('ItemRarityBonusL')), '×')]),
 (N('Company and prisoners'), 'user', [
  x('bad', N('New recruits with a good and a bad trait'), N('The chance of coming with one of each. Some get a bad trait in another way.'), 0, 2, .1, X(C('RandomTrait1Positive1Negative'), most=1)),
  x('drunk', N('Becoming a Drunkard'), N('The chance when somebody keeps drinking.'), 0, 4, .25, X(C('BecomeAlcoholicChance'), most=1)),
  n('loyal', N('Loyalty of the oldest companions'), N('Higher makes those who have been with you longer less likely to leave.'), 0, 2, .1, .2, exact(C('LeaverSeniorityFactor'))),
  x('stories', N('Rests until confessions and personal quests'), N('Before the first ones begin.'), .25, 3, .25, X(C('Confession_MinStartRest', 'PersonalQuest_MinStartRest'), True, 1)),
  n('capture', N('Lowest chance of a Capture'), N('100% never fails.'), 0, 100, 5, 50, exact(C('KnockOutChanceMin')), '%'),
  x('weak', N('Health for a Capture'), N('Higher lets you capture enemies that still have more Health.'), 1, 3, .1, X(C('KnockOutChanceMinHealthPercent', 'KnockOutChanceMaxHealthPercent'), True, most=100)),
  on('arena', N('Capture in arenas and pits'), N('The champions still cannot be captured.'), **flags('battle', lambda k, r: k in ('Arena', 'Pit'), 'NoCapture', False)),
  on('noble', N('Capture of nobles'), N('The nobles in groups of noble guards lose the status that protects them.'), without('unitClass', ['props', 'status'], lambda a: a.get('kind') == 'Noble')),
  on('escape', N('Prisoners hardly ever escape'), N('The chance no longer grows with each rest.'), lambda b, now, v: [('counter', k, ['props', 'custom', 'escapeBonus'], -100) for k in ('EscapeTries', 'RestSinceLastEscape') if k in b.rows('counter')]),
  x('wanted', N('Speed at which you are forgotten'), N('How much the Wanted level goes down each day.'), .25, 20, .25, X(C('WantedRecupPerDay')))]),
 (N('Gathering and horses'), 'box', [
  x('gather', N('What mining and woodcutting give'), N('For each time. Herbs and flowers do not change.'), 1, 20, .25, X(loot('IronOreMining', 'ToothMining', 'WoodMining', 'WoodCutting'), True)),
  x('ores', N('Rare finds when mining'), N('How often Gems, Grey Clusters and Etherite come out of iron veins. The miner still needs the level for them.'), 0, 10, .25, X(finds('IronOreMining', 'IronOre'), True, most=100)),
  x('forage', N('Wood and Mushrooms on the ground'), N('What each pile gives.'), 1, 20, .25, X(loot('Wood', 'Mushrooms'), True)),
  x('grow', N('Resources grow back'), N('How fast an empty place fills again.'), .5, 4, .25, X(C('GatherRefillSlow', 'GatherRefillNormal', 'GatherRefillFast'))),
  x('foalbad', N('Foals with a bad trait'), N('What it loses goes to the good traits.'), 0, 2, .1, foals('ProbBadTrait')),
  x('foalrare', N('Foals with a rare trait'), N('What it gains comes from the good traits.'), 0, 3, .1, foals('ProbRareTrait')),
  n('twins', N('Twin foals'), N('The chance of two at once.'), 0, 100, 5, 5, exact(C('FoalTwinPercent'), 100), '%'),
  x('breed', N('Price of breeding'), N('In Krowns.'), 0, 3, .1, X(C('BreedingPrice'), True)),
  x('birth', N('Time of breeding'), N('Never less than one rest for each part.'), .5, 3, .5, X(C('HorseBreedingStepDelay'), True, 1))]),
 (N('Minigames'), 'dice', [
  x('hits', N('Easier hits when mining and woodcutting'), N('How big the moment is in which a click counts. With 11× every click counts.'), .5, 11, .5, X(C('MiningRangeTorusMin', 'MiningRangeTorusMax'), most=2.2)),
  x('heat', N('Time that the metal stays at the perfect heat'), N('In the Forge. With 12× there is time to spare for each hit.'), 1, 20, 1, X(C('ForgeDurationPerfectHeatMin', 'ForgeDurationPerfectHeatMax'))),
  n('master', N('Highest quality in the Forge'), N('The chance of it when all four hits are perfect.'), 0, 100, 5, 5, exact(C('ForgetPercentageQuality3')), '%'),
  x('fish', N('Time to tire a fish'), N('How long you have to keep it inside the circle.'), .1, 2, .1, X(C('FishingDurationControl'))),
  x('lock', N('Easier locks'), N('How much of the turn opens a lock. With 40× any place opens it.'), 1, 40, 1, X(C('LockpickMinRangeRatio', 'LockpickMaxRangeRatio'), most=1)),
  n('tiles', N('Moves that mix a sliding puzzle'), N('In the tombs. With 2 it is two moves away from the end.'), 2, 40, 1, 12, tiles),
  x('slide', N('Speed of tiles and wheels'), N('In the puzzles of the tombs and when Gambling.'), .5, 20, .5, X(C('NinePuzzle_TileMoveDuration'), over=True))]),
]
ALL = {s['id']: s for _, _, L in GROUPS for s in L}
# one switch for all the minigames: these settings, as far as each one goes
AUTO = dict(id='auto', group='dice', n=N('Automatic minigames'), d=N('Every click, lock and fish works, and the puzzles are two moves from the end. You still open and click: only the program of the game could play them alone.'),
            v=dict(hits=11, heat=20, fish=.1, lock=40, tiles=2, slide=20))


def fits(i, v):
    """Whether v is something the setting can be."""
    s = ALL.get(i)
    if not s:
        return False
    if s['kind'] == 'on':
        return isinstance(v, bool)
    if s['kind'] == 'pick':
        return v is None or type(v) is int and 0 <= v < len(s['options'])
    return num(v) and s['lo'] <= v <= s['hi'] and (s['step'] != 1 or v == int(v))


def plan(i, b, now, v):
    return ALL[i]['plan'](b, now, v)


def other(i):
    """Some value of a setting that is not the game's own."""
    s = ALL[i]
    return True if s['kind'] == 'on' else 0 if s['kind'] == 'pick' else s['hi']


def found(i, b, now):
    """The value of a setting that gives exactly the numbers that are there now, whoever wrote them; None when there is none."""
    s = ALL[i]
    same = lambda v: fits(i, v) and all(value(now.rows(t).get(k) or {}, p) == x for t, k, p, x in s['plan'](b, now, v))
    if s['kind'] == 'on':
        return True if same(True) else None
    if s['kind'] == 'pick':
        return next((v for v in range(len(s['options'])) if same(v)), None)
    # the steps of the control, and what the numbers themselves say
    L = {round(s['lo'] + j * s['step'], 4) for j in range(int((s['hi'] - s['lo']) / s['step'] + 1.5))}
    for t, k, p, x in back(i, b, now)[:40]:
        y = value(now.rows(t).get(k) or {}, p)
        if num(x) and num(y) and x != y:
            L |= {round(z, d) for d in (0, 1, 2, 3) for z in ([y / x] if x else []) + ([x / y] if y else []) + [y, y * 100, y - x]}
    L = sorted((neat(v) for v in L if s['lo'] <= v <= s['hi']), key=lambda v: (len('%g' % v), v))
    return next((v for v in L if same(v)), None)


def back(i, b, now):
    """What puts every place of a setting back."""
    s = ALL[i]
    if s.get('back'):
        return s['back'](b, now)
    if s['kind'] == 'x':
        return s['plan'](b, now, 1)
    return [(t, k, p, value(b.rows(t)[k], p)) for t, k, p, _ in s['plan'](b, now, other(i))]
