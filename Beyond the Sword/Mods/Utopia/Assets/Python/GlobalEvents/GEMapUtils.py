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

# Кэш речных систем. Река - все речные грани, соединённые через общие вершины сетки
# (притоки - часть той же реки). Для каждой реки - список (x, y) клеток, у которых хотя
# бы одна СТОРОНА идёт по этой реке (касание углом не считается). Здесь выбирает реку
# разлив (GEFlood). Пересобирается в onMapChanged - туда приходят все, кто меняет реки.
#
# Геометрия (как в GERiver): вершина (x, y) - юго-восточный угол клетки (x, y), север = y+1.
#   NOfRiver клетки P(x, y) - её южная сторона: вершины (x-1, y) и (x, y), по бокам P и (x, y-1).
#   WOfRiver клетки P(x, y) - её восточная сторона: вершины (x, y) и (x, y+1), по бокам P и (x+1, y).
_rivers = []

def _vertexKey(iX, iY, iDX, iDY):
    # Вершина со сдвигом, с учётом сворачивания карты; у края карты - просто сырые координаты
    loopPlot = getPlot(iX, iY, iDX, iDY)
    if loopPlot is None:
        return ("edge", iX + iDX, iY + iDY)
    return (loopPlot.getX(), loopPlot.getY())

def _ufFind(dictParent, key):
    # Корень множества (с укорочением пути) - союз-поиск для склейки вершин в реки
    root = key
    while dictParent[root] != root:
        root = dictParent[root]
    while dictParent[key] != root:
        nextKey = dictParent[key]
        dictParent[key] = root
        key = nextKey
    return root

def initRiverCache():
    global _rivers
    mapObj = CyMap()
    listEdges = []      # (вершина1, вершина2, [боковые клетки (x, y)])
    for i in range(mapObj.numPlots()):
        plot = mapObj.plotByIndex(i)
        iX = plot.getX()
        iY = plot.getY()
        if plot.isNOfRiver():
            listFlanks = [(iX, iY)]
            southPlot = getPlot(iX, iY, 0, -1)
            if southPlot is not None:
                listFlanks.append((southPlot.getX(), southPlot.getY()))
            listEdges.append((_vertexKey(iX, iY, -1, 0), _vertexKey(iX, iY, 0, 0), listFlanks))
        if plot.isWOfRiver():
            listFlanks = [(iX, iY)]
            eastPlot = getPlot(iX, iY, 1, 0)
            if eastPlot is not None:
                listFlanks.append((eastPlot.getX(), eastPlot.getY()))
            listEdges.append((_vertexKey(iX, iY, 0, 0), _vertexKey(iX, iY, 0, 1), listFlanks))

    dictParent = {}
    for (v1, v2, listFlanks) in listEdges:
        if not dictParent.has_key(v1):
            dictParent[v1] = v1
        if not dictParent.has_key(v2):
            dictParent[v2] = v2
        r1 = _ufFind(dictParent, v1)
        r2 = _ufFind(dictParent, v2)
        if r1 != r2:
            dictParent[r1] = r2

    # Реки в порядке первой встреченной грани - порядок одинаков у всех игроков
    dictRiverIndex = {}
    _rivers = []
    listSeen = []
    for (v1, v2, listFlanks) in listEdges:
        root = _ufFind(dictParent, v1)
        if not dictRiverIndex.has_key(root):
            dictRiverIndex[root] = len(_rivers)
            _rivers.append([])
            listSeen.append({})
        iRiver = dictRiverIndex[root]
        for coord in listFlanks:
            if not listSeen[iRiver].has_key(coord):
                listSeen[iRiver][coord] = True
                _rivers[iRiver].append(coord)

def getRivers():
    # [[(x, y), ...], ...] - клетки у каждой речной системы (могут быть и вода - фильтрует потребитель)
    return _rivers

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
    initRiverCache()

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

def isAwayFromPoles(plot, iMargin, iRadius):
    # Между краем фигуры радиусом iRadius вокруг клетки и верхним/нижним краем карты
    # (там обычно полярные льды) - не меньше iMargin рядов клеток
    iY = plot.getY()
    iLastRow = CyMap().getGridHeight() - 1
    return (iY - iRadius >= iMargin) and (iLastRow - (iY + iRadius) >= iMargin)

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

def notifyAllPlayers(szTextKey, iX, iY, bShowLocation=True):
    # Сообщение всем живым игрокам, со стрелкой на место события. bShowLocation=False -
    # только текст, место не выдаётся (меню тестирования всё равно наведёт туда камеру).
    global _lastNotifyXY
    _lastNotifyXY = (iX, iY)
    szMessage = localText.getText(szTextKey, ())
    iMsgX = iX
    iMsgY = iY
    if not bShowLocation:
        iMsgX = -1
        iMsgY = -1
    for iPlayer in range(gc.getMAX_CIV_PLAYERS()):
        loopPlayer = gc.getPlayer(iPlayer)
        if loopPlayer.isAlive():
            CyInterface().addMessage(iPlayer, False, gc.getEVENT_MESSAGE_TIME(), szMessage, "",
                InterfaceMessageTypes.MESSAGE_TYPE_INFO, None, gc.getInfoTypeForString("COLOR_WHITE"),
                iMsgX, iMsgY, bShowLocation, bShowLocation)

def debugMessage(szText):
    # Сообщение меню тестирования - только активному игроку
    CyInterface().addMessage(gc.getGame().getActivePlayer(), True, 10, szText, "",
        InterfaceMessageTypes.MESSAGE_TYPE_INFO, None, gc.getInfoTypeForString("COLOR_YELLOW"),
        -1, -1, False, False)
