## GEResourceDiscovery - нахождение ресурсов на обрабатываемых клетках БЕЗ улучшения
## (вода, чистые джунгли). Для ферм/шахт и т.п. это уже делает сам движок.
## Фоновый процесс: GlobalEventsManager вызывает processTurn() каждый ход, отдельно от
## случайных глобальных событий (правило "не больше одного события за ход" его не касается).
##
## Повторяет встроенный механизм ферм и шахт (CvPlot::doImprovement в DLL): каждый ход
## на обрабатываемой клетке без ресурса (город не в беспорядках) для каждого ресурса группы
## бросается getSorenRandNum(rand) == 0; если выпало - ресурс появляется, владельцу
## приходит то же сообщение, что и от фермы/шахты. Разница - улучшение не нужно,
## и учитывается canHaveBonus (террейн/фича/широта/холмы), чтобы ресурсы не появлялись
## там, где их не может быть по правилам карты.
##
## Группы (DISCOVERY_GROUPS):
##   побережье - рыба/моллюски/крабы на клетках побережья (кэш GEMapUtils.getCoastPlotIndices);
##   море      - киты на воде дальше побережья (GEMapUtils.getSeaPlotIndices). Как только
##               китов хоть у одного живого игрока сделала устаревшими технология
##               (TechObsolete в CIV4BonusInfos.xml), новые киты больше не находятся нигде;
##   джунгли   - бананы/красители/слоны/сахар в джунглях без улучшения;
##   тёплый лес - вино/пряности/шёлк в лесу без улучшения на лугах/равнинах;
##   зимний лес - олени/меха в лесу без улучшения на тундре/снегу (заснеженный лес).
##   Суша берётся из кэша суши (GEMapUtils.getLandPlotIndices), а лес/джунгли проверяются
##   при броске - они растут и вырубаются, отдельный кэш за ними не успевал бы.
##   Слоны и меха (как и киты) перестают находиться, как только устарели хоть у одного игрока.
##
## Вино по XML вообще не бывает в лесу (только голые равнины), поэтому для него
## (ignoreFeatureBonuses) проверка - та же, что canHaveBonus в DLL, но без требования
## к фиче: террейн, холм/равнина, река, размер области, широта.

from CvPythonExtensions import *
import GEMapUtils

gc = CyGlobalContext()
localText = CyTranslator()

# Шанс "1 из N" за ход, отдельно для каждого ресурса на каждой обрабатываемой клетке.
# Для сравнения, в этом моде у ферм 8000, у шахт 7000-8000 (iDiscoverRand в CIV4ImprovementInfos.xml).
SEA_DISCOVERY_RAND = 10000      # рыба/моллюски/крабы
WHALE_DISCOVERY_RAND = 4000     # киты
JUNGLE_DISCOVERY_RAND = 5000    # бананы/красители/слоны/сахар
WARM_FOREST_DISCOVERY_RAND = 10000    # вино/пряности/шёлк
WINTER_FOREST_DISCOVERY_RAND = 8000   # олени/меха

# Террейн под лесом, при котором лес "зимний" (заснеженный)
WINTER_FOREST_TERRAINS = ["TERRAIN_TUNDRA", "TERRAIN_SNOW"]

# ---- Условия клетки для групп (наличие ресурса и обработку проверяет общий код) ----

def _isOpenWaterPlot(plot):
    return plot.isWater() and not plot.isLake()

def _isWildJunglePlot(plot):
    # Просто джунгли: без улучшения (дороги улучшением не считаются)
    if plot.isWater():
        return False
    if plot.getFeatureType() != gc.getInfoTypeForString("FEATURE_JUNGLE"):
        return False
    return plot.getImprovementType() == -1

def _isWildForestPlot(plot):
    # Просто лес: без улучшения (дороги улучшением не считаются)
    if plot.isWater():
        return False
    if plot.getFeatureType() != gc.getInfoTypeForString("FEATURE_FOREST"):
        return False
    return plot.getImprovementType() == -1

def _isWinterTerrain(plot):
    iTerrain = plot.getTerrainType()
    for szTerrain in WINTER_FOREST_TERRAINS:
        if iTerrain == gc.getInfoTypeForString(szTerrain):
            return True
    return False

def _isWarmForestPlot(plot):
    return _isWildForestPlot(plot) and not _isWinterTerrain(plot)

def _isWinterForestPlot(plot):
    return _isWildForestPlot(plot) and _isWinterTerrain(plot)

# id          - для логов
# nameKey     - пункт меню тестирования
# displayType - иконка и название группы в экране ресурсов (TERRAIN_* или FEATURE_*)
# displayNameKey - (необязательно) своё название группы в экране ресурсов вместо названия displayType
# bonuses     - что можно найти; порядок = порядок бросков на клетке
# rand        - шанс "1 из N"
# stopWhenObsolete - ресурс больше не находится, если устарел хоть у одного живого игрока
# plotIndices - функция, отдающая кэш клеток, среди которых искать
# plotFilter  - функция: подходит ли клетка группе (без учёта ресурса и обработки)
# ignoreFeatureBonuses - (необязательно) ресурсы, для которых фича клетки не проверяется
DISCOVERY_GROUPS = [
    {
        "id": "COAST",
        "nameKey": "TXT_KEY_GLOBAL_EVENT_NAME_SEA_DISCOVERY",
        "displayType": "TERRAIN_COAST",
        "bonuses": ["BONUS_FISH", "BONUS_CLAM", "BONUS_CRAB"],
        "rand": SEA_DISCOVERY_RAND,
        "stopWhenObsolete": False,
        "plotIndices": GEMapUtils.getCoastPlotIndices,
        "plotFilter": _isOpenWaterPlot,
    },
    {
        "id": "SEA",
        "nameKey": "TXT_KEY_GLOBAL_EVENT_NAME_WHALE_DISCOVERY",
        "displayType": "TERRAIN_OCEAN",
        "bonuses": ["BONUS_WHALE"],
        "rand": WHALE_DISCOVERY_RAND,
        "stopWhenObsolete": True,
        "plotIndices": GEMapUtils.getSeaPlotIndices,
        "plotFilter": _isOpenWaterPlot,
    },
    {
        "id": "JUNGLE",
        "nameKey": "TXT_KEY_GLOBAL_EVENT_NAME_JUNGLE_DISCOVERY",
        "displayType": "FEATURE_JUNGLE",
        "bonuses": ["BONUS_BANANA", "BONUS_DYE", "BONUS_IVORY", "BONUS_SUGAR"],
        "rand": JUNGLE_DISCOVERY_RAND,
        "stopWhenObsolete": True,       # слоны (TECH_PLASTICS)
        "plotIndices": GEMapUtils.getLandPlotIndices,
        "plotFilter": _isWildJunglePlot,
    },
    {
        "id": "WARM_FOREST",
        "nameKey": "TXT_KEY_GLOBAL_EVENT_NAME_WARM_FOREST_DISCOVERY",
        "displayType": "FEATURE_FOREST",
        "displayNameKey": "TXT_KEY_GLOBAL_EVENT_GROUP_WARM_FOREST",
        "bonuses": ["BONUS_WINE", "BONUS_SPICES", "BONUS_SILK"],
        "rand": WARM_FOREST_DISCOVERY_RAND,
        "stopWhenObsolete": True,
        "plotIndices": GEMapUtils.getLandPlotIndices,
        "plotFilter": _isWarmForestPlot,
        "ignoreFeatureBonuses": ["BONUS_WINE"],
    },
    {
        "id": "WINTER_FOREST",
        "nameKey": "TXT_KEY_GLOBAL_EVENT_NAME_WINTER_FOREST_DISCOVERY",
        "displayType": "FEATURE_FOREST",
        "displayNameKey": "TXT_KEY_GLOBAL_EVENT_GROUP_WINTER_FOREST",
        "bonuses": ["BONUS_DEER", "BONUS_FUR"],
        "rand": WINTER_FOREST_DISCOVERY_RAND,
        "stopWhenObsolete": True,       # меха (TECH_PLASTICS)
        "plotIndices": GEMapUtils.getLandPlotIndices,
        "plotFilter": _isWinterForestPlot,
    },
]

def getDisplayInfo(group):
    # Info-объект для иконки/названия группы в экране ресурсов
    szType = group["displayType"]
    if szType.startswith("FEATURE_"):
        return gc.getFeatureInfo(gc.getInfoTypeForString(szType))
    return gc.getTerrainInfo(gc.getInfoTypeForString(szType))

def getDisplayName(group):
    # Название группы в экране ресурсов
    if group.has_key("displayNameKey"):
        return localText.getText(group["displayNameKey"], ())
    return getDisplayInfo(group).getDescription()

def _isBonusObsoleteForAnyone(iBonus):
    iTechObsolete = gc.getBonusInfo(iBonus).getTechObsolete()
    if iTechObsolete == -1:
        return False
    for iPlayer in range(gc.getMAX_CIV_PLAYERS()):
        loopPlayer = gc.getPlayer(iPlayer)
        if loopPlayer.isAlive() and gc.getTeam(loopPlayer.getTeam()).isHasTech(iTechObsolete):
            return True
    return False

def getBonusList(group):
    # Все ресурсы группы, что есть в XML (без проверки устаревания)
    listBonuses = []
    for szBonusType in group["bonuses"]:
        iBonus = gc.getInfoTypeForString(szBonusType)
        if iBonus != -1:
            listBonuses.append(iBonus)
    return listBonuses

def getActiveBonusList(group):
    # Ресурсы группы, которые сейчас вообще могут находиться
    listBonuses = []
    for iBonus in getBonusList(group):
        if group["stopWhenObsolete"] and _isBonusObsoleteForAnyone(iBonus):
            continue
        listBonuses.append(iBonus)
    return listBonuses

def _isWorkedByCalmCity(plot):
    # Как в DLL (CvCity::doTurn): город в беспорядках ресурсы не ищет
    if not plot.isBeingWorked():
        return False
    city = plot.getWorkingCity()
    if city is None or city.isNone() or city.isDisorder():
        return False
    return True

def _isEligiblePlot(group, plot):
    # Клетка группы, своя, ещё без ресурса, обрабатывается городом (не в беспорядках)
    if not group["plotFilter"](plot):
        return False
    if not plot.isOwned() or plot.getBonusType(-1) != -1:
        return False
    return _isWorkedByCalmCity(plot)

def _canHaveBonusIgnoringFeature(plot, iBonus):
    # CvPlot::canHaveBonus из DLL, но фича клетки не учитывается (как будто её нет)
    bonusInfo = gc.getBonusInfo(iBonus)
    if plot.getBonusType(-1) != -1 or plot.isPeak():
        return False
    if not bonusInfo.isTerrain(plot.getTerrainType()):
        return False
    if plot.isHills():
        if not bonusInfo.isHills():
            return False
    elif plot.isFlatlands():
        if not bonusInfo.isFlatlands():
            return False
    if bonusInfo.isNoRiverSide() and plot.isRiverSide():
        return False
    if bonusInfo.getMinAreaSize() != -1 and plot.area().getNumTiles() < bonusInfo.getMinAreaSize():
        return False
    if plot.getLatitude() > bonusInfo.getMaxLatitude() or plot.getLatitude() < bonusInfo.getMinLatitude():
        return False
    return plot.isPotentialCityWork()

def _canDiscover(group, plot, iBonus):
    iTechReveal = gc.getBonusInfo(iBonus).getTechReveal()
    if iTechReveal != -1 and not gc.getTeam(plot.getTeam()).isHasTech(iTechReveal):
        return False
    if group.has_key("ignoreFeatureBonuses") and gc.getBonusInfo(iBonus).getType() in group["ignoreFeatureBonuses"]:
        return _canHaveBonusIgnoringFeature(plot, iBonus)
    return plot.canHaveBonus(iBonus, False)

def _placeBonus(plot, iBonus):
    plot.setBonusType(iBonus)
    # То же сообщение, что у ферм/шахт (ванильный TXT_KEY_MISC_DISCOVERED_NEW_RESOURCE)
    city = plot.getWorkingCity()
    if city is not None and not city.isNone():
        bonusInfo = gc.getBonusInfo(iBonus)
        szBuffer = localText.getText("TXT_KEY_MISC_DISCOVERED_NEW_RESOURCE", (bonusInfo.getTextKey(), city.getNameKey()))
        CyInterface().addMessage(plot.getOwner(), False, gc.getEVENT_MESSAGE_TIME(), szBuffer, "AS2D_DISCOVERBONUS",
            InterfaceMessageTypes.MESSAGE_TYPE_MINOR_EVENT, bonusInfo.getButton(), gc.getInfoTypeForString("COLOR_WHITE"),
            plot.getX(), plot.getY(), True, True)

def getDiscoveryCandidates(group, plot, listActiveBonuses):
    # [(eBonus, iRand), ...] в порядке бросков - что ещё можно найти на этой клетке
    listCandidates = []
    for iBonus in listActiveBonuses:
        if _canDiscover(group, plot, iBonus):
            listCandidates.append((iBonus, group["rand"]))
    return listCandidates

def getPlayerGroupStats(group, ePlayer):
    # Для экрана ресурсов. Клетки группы, принадлежащие игроку:
    #   counts - {"total", "withBonus", "withoutBonus", "worked"} как у улучшений;
    #   plots  - [(bWorked, candidates), ...] по клеткам без ресурса, где что-то ещё можно найти.
    counts = {"total": 0, "withBonus": 0, "withoutBonus": 0, "worked": 0}
    listPlots = []
    listActiveBonuses = getActiveBonusList(group)
    mapObj = CyMap()
    for iIndex in group["plotIndices"]():
        plot = mapObj.plotByIndex(iIndex)
        if plot.getOwner() != ePlayer or not group["plotFilter"](plot):
            continue
        counts["total"] += 1
        if plot.getBonusType(-1) != -1:
            counts["withBonus"] += 1
            continue
        counts["withoutBonus"] += 1
        bWorked = _isWorkedByCalmCity(plot)
        if bWorked:
            counts["worked"] += 1
        listCandidates = getDiscoveryCandidates(group, plot, listActiveBonuses)
        if len(listCandidates) > 0:
            listPlots.append((bWorked, listCandidates))
    return (counts, listPlots)

def processTurn():
    mapObj = CyMap()
    for group in DISCOVERY_GROUPS:
        listActiveBonuses = getActiveBonusList(group)
        if len(listActiveBonuses) == 0:
            continue
        for iIndex in group["plotIndices"]():
            plot = mapObj.plotByIndex(iIndex)
            if not _isEligiblePlot(group, plot):
                continue
            for iBonus in listActiveBonuses:
                if not _canDiscover(group, plot, iBonus):
                    continue
                if GEMapUtils.randNum(group["rand"], "Resource discovery " + group["id"]) == 0:
                    _placeBonus(plot, iBonus)
                    break  # на клетке может быть только один ресурс

def debugForce(group):
    # Меню тестирования: сразу находит ресурс группы на случайной подходящей клетке, без
    # броска (правило устаревания соблюдается). Сначала клетки активного игрока, если таких
    # нет - любого. Возвращает (x, y) или None.
    listActiveBonuses = getActiveBonusList(group)
    if len(listActiveBonuses) == 0:
        return None
    iActivePlayer = gc.getGame().getActivePlayer()
    mapObj = CyMap()
    listOwn = []
    listOther = []
    for iIndex in group["plotIndices"]():
        plot = mapObj.plotByIndex(iIndex)
        if not _isEligiblePlot(group, plot):
            continue
        listPossible = []
        for iBonus in listActiveBonuses:
            if _canDiscover(group, plot, iBonus):
                listPossible.append(iBonus)
        if len(listPossible) == 0:
            continue
        if plot.getOwner() == iActivePlayer:
            listOwn.append((plot, listPossible))
        else:
            listOther.append((plot, listPossible))

    listCandidates = listOwn
    if len(listCandidates) == 0:
        listCandidates = listOther
    if len(listCandidates) == 0:
        return None

    (plot, listPossible) = listCandidates[GEMapUtils.randNum(len(listCandidates), "Resource discovery: debug pick plot")]
    iBonus = listPossible[GEMapUtils.randNum(len(listPossible), "Resource discovery: debug pick bonus")]
    _placeBonus(plot, iBonus)
    return (plot.getX(), plot.getY())

def getDebugActions():
    # Для меню тестирования: [(nameKey, функция без аргументов -> (x, y) или None), ...]
    listActions = []
    for group in DISCOVERY_GROUPS:
        listActions.append((group["nameKey"], _makeDebugAction(group)))
    return listActions

def _makeDebugAction(group):
    def action():
        return debugForce(group)
    return action
