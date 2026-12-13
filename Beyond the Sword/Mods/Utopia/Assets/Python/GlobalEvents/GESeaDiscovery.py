## GESeaDiscovery - нахождение рыбы/моллюсков/крабов на обрабатываемых клетках побережья.
## Фоновый процесс: GlobalEventsManager вызывает processTurn() каждый ход, отдельно от
## случайных глобальных событий (правило "не больше одного события за ход" его не касается).
##
## Повторяет встроенный механизм ферм и шахт (CvPlot::doImprovement в DLL): каждый ход
## на обрабатываемой клетке без ресурса для каждого ресурса из списка бросается
## getSorenRandNum(SEA_DISCOVERY_RAND) == 0; если выпало - ресурс появляется, владельцу
## приходит то же сообщение, что и от фермы/шахты. Разница - улучшение не нужно
## (на воде его до ресурса не построить), и учитывается canHaveBonus (широта/террейн),
## чтобы крабы и моллюски не появлялись там, где их не может быть по правилам карты.

from CvPythonExtensions import *
import GEMapUtils

gc = CyGlobalContext()
localText = CyTranslator()

NAME_KEY = "TXT_KEY_GLOBAL_EVENT_NAME_SEA_DISCOVERY"   # для меню тестирования

# Ресурсы, которые можно найти, - порядок = порядок бросков на клетке
SEA_DISCOVERY_BONUS_TYPES = ["BONUS_FISH", "BONUS_CLAM", "BONUS_CRAB"]

# Шанс "1 из N" за ход, отдельно для каждого ресурса на каждой обрабатываемой клетке.
# Для сравнения, в этом моде у ферм 8000, у шахт 7000-8000 (iDiscoverRand в CIV4ImprovementInfos.xml).
SEA_DISCOVERY_RAND = 10000

def getBonusList():
    listBonuses = []
    for szBonusType in SEA_DISCOVERY_BONUS_TYPES:
        iBonus = gc.getInfoTypeForString(szBonusType)
        if iBonus != -1:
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
    # Клетка побережья, обрабатывается городом (не в беспорядках), ещё без ресурса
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

def getDiscoveryCandidates(plot):
    # [(eBonus, iRand), ...] в порядке бросков - что ещё можно найти на этой клетке
    listCandidates = []
    for iBonus in getBonusList():
        if _canDiscover(plot, iBonus):
            listCandidates.append((iBonus, SEA_DISCOVERY_RAND))
    return listCandidates

def getPlayerCoastStats(ePlayer):
    # Для экрана ресурсов. Клетки побережья игрока (без озёр):
    #   counts - {"total", "withBonus", "withoutBonus", "worked"} как у улучшений;
    #   plots  - [(bWorked, candidates), ...] по клеткам без ресурса, где что-то ещё можно найти.
    counts = {"total": 0, "withBonus": 0, "withoutBonus": 0, "worked": 0}
    listPlots = []
    mapObj = CyMap()
    for iIndex in GEMapUtils.getCoastPlotIndices():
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
        listCandidates = getDiscoveryCandidates(plot)
        if len(listCandidates) > 0:
            listPlots.append((bWorked, listCandidates))
    return (counts, listPlots)

def processTurn():
    listBonuses = getBonusList()
    mapObj = CyMap()
    for iIndex in GEMapUtils.getCoastPlotIndices():
        plot = mapObj.plotByIndex(iIndex)
        if not _isEligiblePlot(plot):
            continue
        for iBonus in listBonuses:
            if not _canDiscover(plot, iBonus):
                continue
            if GEMapUtils.randNum(SEA_DISCOVERY_RAND, "Sea bonus discovery") == 0:
                _placeBonus(plot, iBonus)
                break  # на клетке может быть только один ресурс

def debugForce():
    # Меню тестирования: сразу находит ресурс на случайной подходящей клетке, без броска.
    # Сначала клетки активного игрока, если таких нет - любого. Возвращает (x, y) или None.
    listBonuses = getBonusList()
    iActivePlayer = gc.getGame().getActivePlayer()
    mapObj = CyMap()
    listOwn = []
    listOther = []
    for iIndex in GEMapUtils.getCoastPlotIndices():
        plot = mapObj.plotByIndex(iIndex)
        if not _isEligiblePlot(plot):
            continue
        listPossible = []
        for iBonus in listBonuses:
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
