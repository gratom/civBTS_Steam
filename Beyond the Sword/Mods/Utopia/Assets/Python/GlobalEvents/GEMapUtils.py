## GEMapUtils - общие помощники глобальных событий (GlobalEventsManager).
## Всё, что меняет карту, должно в конце вызвать onMapChanged().
## Только SorenRand (getSorenRandNum) - никакого random, иначе рассинхрон в сетевой игре.

from CvPythonExtensions import *
import CvUtil
import ClimatManager

gc = CyGlobalContext()
localText = CyTranslator()

# Кэш индексов клеток чистого глубокого океана (не озеро, без ресурса) - нужен
# острову: случайный выбор по всей карте тонет в промахах по суше.
# Кэш суши живёт в ClimatManager (он нужен климату) - здесь только вода.
_waterPlotIndices = []

def initWaterCache():
    global _waterPlotIndices
    mapObj = CyMap()
    _waterPlotIndices = []
    for i in range(mapObj.numPlots()):
        plot = mapObj.plotByIndex(i)
        if plot.isWater() and not plot.isLake() and plot.getBonusType(-1) == -1:
            _waterPlotIndices.append(i)

def getWaterPlotIndices():
    return _waterPlotIndices

# Кэш индексов клеток побережья (TERRAIN_COAST), кроме озёр - на них можно найти
# рыбу/моллюсков/крабов (GEResourceDiscovery). Есть ли уже ресурс - проверяется при броске.
_coastPlotIndices = []

def initCoastCache():
    global _coastPlotIndices
    mapObj = CyMap()
    iCoast = gc.getInfoTypeForString("TERRAIN_COAST")
    _coastPlotIndices = []
    for i in range(mapObj.numPlots()):
        plot = mapObj.plotByIndex(i)
        if plot.isWater() and not plot.isLake() and plot.getTerrainType() == iCoast:
            _coastPlotIndices.append(i)

def getCoastPlotIndices():
    return _coastPlotIndices

# Кэш индексов клеток "моря" - вода дальше побережья (не TERRAIN_COAST), не озеро, и
# террейн даёт хоть какой-то доход (служебные "водные" TERRAIN_PEAK/TERRAIN_HILL и
# любая пустая вода с нулевым доходом сюда не попадают). Здесь ищут китов.
_seaPlotIndices = []

def _terrainHasYield(iTerrain):
    terrainInfo = gc.getTerrainInfo(iTerrain)
    for iYield in range(YieldTypes.NUM_YIELD_TYPES):
        if terrainInfo.getYield(iYield) > 0:
            return True
    return False

def initSeaCache():
    global _seaPlotIndices
    mapObj = CyMap()
    iCoast = gc.getInfoTypeForString("TERRAIN_COAST")
    dictHasYield = {}
    _seaPlotIndices = []
    for i in range(mapObj.numPlots()):
        plot = mapObj.plotByIndex(i)
        if not plot.isWater() or plot.isLake():
            continue
        iTerrain = plot.getTerrainType()
        if iTerrain == iCoast or iTerrain == -1:
            continue
        if not dictHasYield.has_key(iTerrain):
            dictHasYield[iTerrain] = _terrainHasYield(iTerrain)
        if dictHasYield[iTerrain]:
            _seaPlotIndices.append(i)

def getSeaPlotIndices():
    return _seaPlotIndices

# Кэш индексов береговой суши - суша рядом с морем (не озером), по isCoastalLand().
# Здесь ищут место для разлома (GERift); размер материка проверяет само событие.
_coastalLandPlotIndices = []

def initCoastalLandCache():
    global _coastalLandPlotIndices
    mapObj = CyMap()
    _coastalLandPlotIndices = []
    for i in range(mapObj.numPlots()):
        plot = mapObj.plotByIndex(i)
        if not plot.isWater() and plot.isCoastalLand():
            _coastalLandPlotIndices.append(i)

def getCoastalLandPlotIndices():
    return _coastalLandPlotIndices

def getLandPlotIndices():
    # Суша без гор и оазисов - тот же кэш, что у климата
    return ClimatManager._landPlotIndices

def initCaches():
    # Вызывается из onGameStart/onLoadGame
    ClimatManager.initLandPlotsCache()
    initWaterCache()
    initCoastCache()
    initSeaCache()
    initCoastalLandCache()

def onMapChanged():
    # После любого изменения рельефа/рек: пересобрать кэши и починить орошение ферм
    initCaches()
    refreshAllFarmsIrrigation()

def randNum(iMax, szLog):
    if iMax <= 0:
        return 0
    return gc.getGame().getSorenRandNum(iMax, szLog)

def pickRandomSubset(listItems, iCount):
    # До iCount случайных ЭЛЕМЕНТОВ без повторов. С iCount=len(list) - это просто
    # перемешивание списка.
    listPool = list(listItems)
    iCount = min(iCount, len(listPool))
    listPicked = []
    for i in range(iCount):
        iIndex = randNum(len(listPool), "Global events: pick random subset")
        listPicked.append(listPool[iIndex])
        del listPool[iIndex]
    return listPicked

def getPlot(iX, iY, iDX, iDY):
    # plotXY с учётом сворачивания карты; None, если клетки нет (край карты)
    loopPlot = plotXY(iX, iY, iDX, iDY)
    if not loopPlot or loopPlot.isNone():
        return None
    return loopPlot

def isOceanSpotIsolated(plot, iRadius):
    # В этом радиусе не должно быть вообще никакой суши
    iX = plot.getX()
    iY = plot.getY()
    for iDX in range(-iRadius, iRadius + 1):
        for iDY in range(-iRadius, iRadius + 1):
            loopPlot = getPlot(iX, iY, iDX, iDY)
            if loopPlot is None:
                continue
            if not loopPlot.isWater():
                return False
    return True

def destroyUnitsOnPlot(plot):
    # Индексы сдвигаются при каждой смерти - всегда берём текущий 0-й юнит
    iSafety = plot.getNumUnits() + 5
    while plot.getNumUnits() > 0 and iSafety > 0:
        loopUnit = plot.getUnit(0)
        loopUnit.kill(False, -1)
        iSafety -= 1

def refreshAllFarmsIrrigation():
    # CvPlot.isIrrigated() - закэшированный флаг, движок пересчитывает его только по
    # явным триггерам вроде setImprovementType. После изменения суши/рек ферма может
    # "залипнуть" со старым орошением - снимаем и ставим обратно каждую ферму.
    iFarm = gc.getInfoTypeForString("IMPROVEMENT_FARM")
    mapObj = CyMap()
    for i in range(mapObj.numPlots()):
        plot = mapObj.plotByIndex(i)
        if plot.getImprovementType() == iFarm:
            plot.setImprovementType(-1)
            plot.setImprovementType(iFarm)

# Куда указало последнее сообщение о событии - меню тестирования наводит туда камеру
_lastNotifyXY = None

def getLastNotifyXY():
    return _lastNotifyXY

def resetLastNotifyXY():
    global _lastNotifyXY
    _lastNotifyXY = None

def notifyAllPlayers(szTextKey, iX, iY):
    # Сообщение всем живым игрокам, со стрелкой на место события
    global _lastNotifyXY
    _lastNotifyXY = (iX, iY)
    szMessage = localText.getText(szTextKey, ())
    for iPlayer in range(gc.getMAX_CIV_PLAYERS()):
        loopPlayer = gc.getPlayer(iPlayer)
        if loopPlayer.isAlive():
            CyInterface().addMessage(iPlayer, False, gc.getEVENT_MESSAGE_TIME(), szMessage, "",
                InterfaceMessageTypes.MESSAGE_TYPE_INFO, None, gc.getInfoTypeForString("COLOR_WHITE"),
                iX, iY, True, True)

def debugMessage(szText):
    # Сообщение меню тестирования - только активному игроку
    CyInterface().addMessage(gc.getGame().getActivePlayer(), True, 10, szText, "",
        InterfaceMessageTypes.MESSAGE_TYPE_INFO, None, gc.getInfoTypeForString("COLOR_YELLOW"),
        -1, -1, False, False)
