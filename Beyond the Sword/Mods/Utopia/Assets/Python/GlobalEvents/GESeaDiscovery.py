## GESeaDiscovery - нахождение морских ресурсов на обрабатываемых клетках воды.
## Фоновый процесс: GlobalEventsManager вызывает processTurn() каждый ход, отдельно от
## случайных глобальных событий (правило "не больше одного события за ход" его не касается).
##
## Повторяет встроенный механизм ферм и шахт (CvPlot::doImprovement в DLL): каждый ход
## на обрабатываемой клетке без ресурса (город не в беспорядках) для каждого ресурса группы
## бросается getSorenRandNum(rand) == 0; если выпало - ресурс появляется, владельцу
## приходит то же сообщение, что и от фермы/шахты. Разница - улучшение не нужно
## (на воде его до ресурса не построить), и учитывается canHaveBonus (широта/террейн),
## чтобы ресурсы не появлялись там, где их не может быть по правилам карты.
##
## Группы (SEA_DISCOVERY_GROUPS):
##   побережье - рыба/моллюски/крабы на клетках побережья (GEMapUtils.getCoastPlotIndices);
##   море      - киты на воде дальше побережья (GEMapUtils.getSeaPlotIndices). Как только
##               китов хоть у одного живого игрока сделала устаревшими технология
##               (TechObsolete в CIV4BonusInfos.xml), новые киты больше не находятся нигде.

from CvPythonExtensions import *
import GEMapUtils

gc = CyGlobalContext()
localText = CyTranslator()

# Шанс "1 из N" за ход, отдельно для каждого ресурса на каждой обрабатываемой клетке.
# Для сравнения, в этом моде у ферм 8000, у шахт 7000-8000 (iDiscoverRand в CIV4ImprovementInfos.xml).
SEA_DISCOVERY_RAND = 10000      # рыба/моллюски/крабы
WHALE_DISCOVERY_RAND = 4000     # киты

# id         - для логов
# nameKey    - пункт меню тестирования
# terrain    - иконка и название группы в экране ресурсов
# bonuses    - что можно найти; порядок = порядок бросков на клетке
# rand       - шанс "1 из N"
# stopWhenObsolete - ресурс больше не находится, если устарел хоть у одного живого игрока
# plotIndices - функция, отдающая кэш клеток группы
SEA_DISCOVERY_GROUPS = [
    {
        "id": "COAST",
        "nameKey": "TXT_KEY_GLOBAL_EVENT_NAME_SEA_DISCOVERY",
        "terrain": "TERRAIN_COAST",
        "bonuses": ["BONUS_FISH", "BONUS_CLAM", "BONUS_CRAB"],
        "rand": SEA_DISCOVERY_RAND,
        "stopWhenObsolete": False,
        "plotIndices": GEMapUtils.getCoastPlotIndices,
    },
    {
        "id": "SEA",
        "nameKey": "TXT_KEY_GLOBAL_EVENT_NAME_WHALE_DISCOVERY",
        "terrain": "TERRAIN_OCEAN",
        "bonuses": ["BONUS_WHALE"],
        "rand": WHALE_DISCOVERY_RAND,
        "stopWhenObsolete": True,
        "plotIndices": GEMapUtils.getSeaPlotIndices,
    },
]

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

def _isEligiblePlot(plot):
    # Вода (не озеро), обрабатывается городом (не в беспорядках), ещё без ресурса
    if not plot.isWater() or plot.isLake():
        return False
    if not plot.isOwned() or plot.getBonusType(-1) != -1:
        return False
    return _isWorkedByCalmCity(plot)

def _canDiscover(plot, iBonus):
    iTechReveal = gc.getBonusInfo(iBonus).getTechReveal()
    if iTechReveal != -1 and not gc.getTeam(plot.getTeam()).isHasTech(iTechReveal):
        return False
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
        if _canDiscover(plot, iBonus):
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
        if plot.getOwner() != ePlayer or not plot.isWater() or plot.isLake():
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
    for group in SEA_DISCOVERY_GROUPS:
        listActiveBonuses = getActiveBonusList(group)
        if len(listActiveBonuses) == 0:
            continue
        for iIndex in group["plotIndices"]():
            plot = mapObj.plotByIndex(iIndex)
            if not _isEligiblePlot(plot):
                continue
            for iBonus in listActiveBonuses:
                if not _canDiscover(plot, iBonus):
                    continue
                if GEMapUtils.randNum(group["rand"], "Sea bonus discovery " + group["id"]) == 0:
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
        if not _isEligiblePlot(plot):
            continue
        listPossible = []
        for iBonus in listActiveBonuses:
            if _canDiscover(plot, iBonus):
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

    (plot, listPossible) = listCandidates[GEMapUtils.randNum(len(listCandidates), "Sea bonus discovery: debug pick plot")]
    iBonus = listPossible[GEMapUtils.randNum(len(listPossible), "Sea bonus discovery: debug pick bonus")]
    _placeBonus(plot, iBonus)
    return (plot.getX(), plot.getY())

def getDebugActions():
    # Для меню тестирования: [(nameKey, функция без аргументов -> (x, y) или None), ...]
    listActions = []
    for group in SEA_DISCOVERY_GROUPS:
        listActions.append((group["nameKey"], _makeDebugAction(group)))
    return listActions

def _makeDebugAction(group):
    def action():
        return debugForce(group)
    return action
