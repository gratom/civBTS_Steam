## GETortuga - пиратское логово: в далёком океане поднимается особый остров (горы,
## золото, серебро, самоцветы, рыба), на нём - варварский город "Тортуга" с охраной.
## Пока Тортуга у варваров, каждый ход рядом с ней могут появляться пиратские корабли.
## Глобальное событие, см. GlobalEventsManager.
##
## Окно появления: хоть один живой игрок знает Астрономию, и ещё никто не знает ни
## Двигателя внутреннего сгорания, ни Конвейера, ни Физики (позже пираты на парусниках
## против линкоров уже не интересны). Не больше одной Тортуги за игру. В игре без
## варваров не появляется.
##
## Многоходовое событие: apply возвращает состояние {"x", "y"} города - менеджер хранит его
## в ModGameData и каждый ход вызывает processOngoing. Как только в этой клетке больше нет
## варварского города (захвачен или разрушен), событие заканчивается и корабли не появляются.
##
## Корабли: один бросок 0..99 в ход - фрегат / каравелла / капер (см. TORTUGA_SHIPS), на
## случайной клетке воды в радиусе TORTUGA_SPAWN_RADIUS от города, где нет чужих юнитов.
## Если у варваров уже TORTUGA_MAX_BARBARIAN_SHIPS кораблей (любых, не только тортугских) -
## новые не появляются.

from CvPythonExtensions import *
import GEMapUtils
import GEIslandBuilder

gc = CyGlobalContext()
localText = CyTranslator()

EVENT_ID = "TORTUGA"
NAME_KEY = "TXT_KEY_GLOBAL_EVENT_NAME_TORTUGA"
CHANCE_PER_10000 = 300                  # шанс в ход (из 10000, т.е. 300 = 3%)
MIN_TURN = 0
COOLDOWN_TURNS = 0
MAX_COUNT = 1                           # одна Тортуга за игру

# ---- Окно появления ----
TORTUGA_REQUIRED_TECH = "TECH_ASTRONOMY"                                          # хоть у одного игрока
TORTUGA_BLOCKING_TECHS = ["TECH_COMBUSTION", "TECH_ASSEMBLY_LINE", "TECH_PHYSICS"]  # ни у кого

# ---- Остров ----
TORTUGA_ISOLATION_RADIUS = 4            # в этом радиусе не должно быть вообще никакой суши
TORTUGA_POLE_MARGIN = 5                 # от острова до верхнего/нижнего края карты - не меньше стольких рядов (там льды)
TORTUGA_OCEAN_PICK_ATTEMPTS = 30        # попыток найти пустое место в океане (техническая)
# 8 клеток: город в центре (на холме), 2 горы, остальное холмы; 3 ресурса и 2 леса
# делят между собой 5 оставшихся клеток (ресурсы - не на горах и не в городе, лес - не на ресурсах)
TORTUGA_ISLAND_CFG = {
    "minTiles": 8,
    "maxTiles": 8,
    "peakCount": 2,
    "hillsCount": 8,                    # все не-горы, включая клетку города
    "grassCount": 3,
    "minForest": 2,
    "maxForest": 2,
    "islandBonusTypes": ["BONUS_GOLD", "BONUS_SILVER", "BONUS_GEMS"],
    "islandBonusCount": 3,
    "forcePlaceBonusTypes": ["BONUS_GOLD", "BONUS_SILVER", "BONUS_GEMS"],
    "coastalBonusTypes": ["BONUS_FISH", "BONUS_FISH"],
    "reserveCityPlot": "center",
}

# ---- Город ----
TORTUGA_DEFENDER_UNIT = "UNIT_MUSKETMAN"
TORTUGA_DEFENDER_COUNT = 4

# ---- Корабли ----
# (тип, шанс в % за ход, роль ИИ) - один бросок 0..99 на ход, шансы идут подряд:
# 0-2 фрегат, 3-7 каравелла, 8-22 капер, остальное - ничего
TORTUGA_SHIPS = [
    ("UNIT_FRIGATE", 3, "UNITAI_ATTACK_SEA"),
    ("UNIT_CARAVEL", 5, "UNITAI_ATTACK_SEA"),
    ("UNIT_PRIVATEER", 15, "UNITAI_PIRATE_SEA"),
]
TORTUGA_SPAWN_RADIUS = 3                # корабль появляется в пределах стольких клеток от города
TORTUGA_MAX_BARBARIAN_SHIPS = 30        # предел кораблей у варваров на всей карте

def _anyAlivePlayerHasTech(szTech):
    iTech = gc.getInfoTypeForString(szTech)
    if iTech == -1:
        return False
    for iPlayer in range(gc.getMAX_CIV_PLAYERS()):
        loopPlayer = gc.getPlayer(iPlayer)
        if loopPlayer.isAlive() and gc.getTeam(loopPlayer.getTeam()).isHasTech(iTech):
            return True
    return False

def canHappen():
    if gc.getGame().isOption(GameOptionTypes.GAMEOPTION_NO_BARBARIANS):
        return False
    if not _anyAlivePlayerHasTech(TORTUGA_REQUIRED_TECH):
        return False
    for szTech in TORTUGA_BLOCKING_TECHS:
        if _anyAlivePlayerHasTech(szTech):
            return False
    return True

def findSite(forcedPlot):
    # Центр будущего острова - (x, y) клетки океана вдали от любой суши
    if gc.getGame().isOption(GameOptionTypes.GAMEOPTION_NO_BARBARIANS):
        return None  # даже из меню тестирования - варваров в этой игре нет
    listWater = GEMapUtils.getWaterPlotIndices()
    if len(listWater) == 0:
        return None
    mapObj = CyMap()
    for i in range(TORTUGA_OCEAN_PICK_ATTEMPTS):
        iIndex = listWater[GEMapUtils.randNum(len(listWater), "Tortuga: pick ocean plot")]
        loopPlot = mapObj.plotByIndex(iIndex)
        if not GEMapUtils.isAwayFromPoles(loopPlot, TORTUGA_POLE_MARGIN, 1):
            continue  # остров - центр и соседи, т.е. радиус 1
        if GEMapUtils.isOceanSpotIsolated(loopPlot, TORTUGA_ISOLATION_RADIUS):
            return (loopPlot.getX(), loopPlot.getY())
    return None

def apply(site):
    (iCenterX, iCenterY) = site
    result = GEIslandBuilder.buildIsland(iCenterX, iCenterY, TORTUGA_ISLAND_CFG)
    cityPlot = result["reserved"]
    if cityPlot is None:
        cityPlot = CyMap().plot(iCenterX, iCenterY)  # на всякий случай - остров из одной клетки

    # Новые клетки суши - в кэши, починка орошения ферм. До города - он должен
    # появиться уже на готовой суше.
    GEMapUtils.onMapChanged()

    iX = cityPlot.getX()
    iY = cityPlot.getY()
    barbPlayer = gc.getPlayer(gc.getBARBARIAN_PLAYER())
    city = barbPlayer.initCity(iX, iY)
    if city is not None and not city.isNone():
        city.setName(localText.getText("TXT_KEY_GLOBAL_EVENT_TORTUGA_CITY_NAME", ()), False)

    iDefender = gc.getInfoTypeForString(TORTUGA_DEFENDER_UNIT)
    for i in range(TORTUGA_DEFENDER_COUNT):
        barbPlayer.initUnit(iDefender, iX, iY, UnitAITypes.UNITAI_CITY_DEFENSE, DirectionTypes.DIRECTION_SOUTH)

    # Только слухи - где остров, не говорим
    GEMapUtils.notifyAllPlayers("TXT_KEY_GLOBAL_EVENT_TORTUGA_FOUNDED", iX, iY, False)
    return {"x": iX, "y": iY}

def _isTortugaAlive(state):
    plot = CyMap().plot(state["x"], state["y"])
    if plot is None or plot.isNone() or not plot.isCity():
        return False
    return plot.getPlotCity().getOwner() == gc.getBARBARIAN_PLAYER()

def _countBarbarianShips():
    barbPlayer = gc.getPlayer(gc.getBARBARIAN_PLAYER())
    iCount = 0
    (loopUnit, iIter) = barbPlayer.firstUnit(False)
    while loopUnit:
        if loopUnit.getDomainType() == DomainTypes.DOMAIN_SEA:
            iCount += 1
        (loopUnit, iIter) = barbPlayer.nextUnit(iIter, False)
    return iCount

def _hasForeignUnits(plot):
    iBarbarian = gc.getBARBARIAN_PLAYER()
    for i in range(plot.getNumUnits()):
        if plot.getUnit(i).getOwner() != iBarbarian:
            return True
    return False

def _pickSpawnPlot(state):
    listCandidates = []
    for iDX in range(-TORTUGA_SPAWN_RADIUS, TORTUGA_SPAWN_RADIUS + 1):
        for iDY in range(-TORTUGA_SPAWN_RADIUS, TORTUGA_SPAWN_RADIUS + 1):
            loopPlot = GEMapUtils.getPlot(state["x"], state["y"], iDX, iDY)
            if loopPlot is None or not loopPlot.isWater() or loopPlot.isLake():
                continue
            if _hasForeignUnits(loopPlot):
                continue
            listCandidates.append(loopPlot)
    if len(listCandidates) == 0:
        return None
    return listCandidates[GEMapUtils.randNum(len(listCandidates), "Tortuga: pick spawn plot")]

def processOngoing(state):
    if not _isTortugaAlive(state):
        return None  # город захвачен или разрушен - пиратская эпоха закончилась

    if _countBarbarianShips() >= TORTUGA_MAX_BARBARIAN_SHIPS:
        return state

    iRoll = GEMapUtils.randNum(100, "Tortuga: ship roll")
    szUnit = None
    szUnitAI = None
    for (szType, iChance, szAI) in TORTUGA_SHIPS:
        if iRoll < iChance:
            szUnit = szType
            szUnitAI = szAI
            break
        iRoll -= iChance
    if szUnit is None:
        return state

    spawnPlot = _pickSpawnPlot(state)
    if spawnPlot is None:
        return state
    iUnit = gc.getInfoTypeForString(szUnit)
    if iUnit == -1:
        return state
    gc.getPlayer(gc.getBARBARIAN_PLAYER()).initUnit(iUnit, spawnPlot.getX(), spawnPlot.getY(),
        getattr(UnitAITypes, szUnitAI), DirectionTypes.DIRECTION_SOUTH)
    return state
