## GERift - "разлом": землетрясение, после которого полоса суши от берега материка
## вглубь уходит под воду и становится побережьем (новый залив или пролив).
## Глобальное событие, см. GlobalEventsManager.
##
## Как ищется место (findSite):
##   1. Случайная клетка из кэша береговой суши (GEMapUtils.getCoastalLandPlotIndices),
##      на материке - массив суши не меньше RIFT_MIN_CONTINENT_TILES клеток.
##   2. Направление "вглубь суши" - против суммы направлений на соседнее море, округлённое
##      до одного из 8 направлений; затем случайный поворот к соседнему направлению
##      (до 45 градусов).
##   3. Длина - RIFT_MIN_LENGTH..RIFT_MAX_LENGTH шагов линии (начальная береговая клетка
##      включена). Линия толщиной в 1 клетку (Брезенхэм), только целые числа - без cos/sin,
##      чтобы в сетевой игре у всех получалась одна и та же линия.
##      Линия СПЛОШНАЯ: вода, соединённая только углами, для игры - разные водоёмы (углом
##      соединяется суша), и разлом рассыпался бы на озёра. Поэтому на каждом диагональном
##      шаге добавляется клетка-связка сбоку (какая из двух - случайно; если одна не годится,
##      пробуется другая) - канал на эти клетки длиннее. По той же причине у начальной
##      береговой клетки море должно быть сбоку, а не только по диагонали.
##   4. Если линия раньше конца упирается в другое море (не озеро) - там и останавливаемся,
##      получается пролив.
##   5. Отмена попытки, если на любой клетке линии город или ресурс (в т.ч. ещё не
##      открытый), или клетка линии - озеро или граничит с озером (озеро слилось бы с
##      морем и перестало давать пресную воду).
##
## Что происходит с клетками (apply): юниты гибнут, улучшения/дороги/лес и т.п. исчезают,
## грани рек вокруг клетки снимаются (реки, впадающие в разлом, остаются - это их новое
## устье), клетка становится побережьем.

from CvPythonExtensions import *
import GEMapUtils

gc = CyGlobalContext()

EVENT_ID = "RIFT"
NAME_KEY = "TXT_KEY_GLOBAL_EVENT_NAME_RIFT"
CHANCE_PER_10000 = 50                   # шанс в ход (из 10000, т.е. 50 = 0.5%)
MIN_TURN = 0
COOLDOWN_TURNS = 0
MAX_COUNT = -1

# ---- Параметры разлома ----
RIFT_MIN_CONTINENT_TILES = 25           # минимальный размер массива суши, который может расколоться
RIFT_MIN_LENGTH = 3                     # длина линии в клетках (вместе с начальной береговой)
RIFT_MAX_LENGTH = 7
RIFT_MIN_SUNK_TILES = 2                 # меньше клеток ушло бы под воду (упёрлись в море) - не считается
RIFT_SITE_ATTEMPTS = 20                 # попыток найти место за проход (техническая)

# 8 направлений по кругу - соседние в списке отличаются на 45 градусов
DIRECTIONS_8 = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]

def _isOpenSea(plot):
    return plot.isWater() and not plot.isLake()

def _touchesLake(plot):
    for iDX in range(-1, 2):
        for iDY in range(-1, 2):
            loopPlot = GEMapUtils.getPlot(plot.getX(), plot.getY(), iDX, iDY)
            if loopPlot is not None and loopPlot.isWater() and loopPlot.isLake():
                return True
    return False

def _pickInlandDirectionIndex(plot):
    # Индекс в DIRECTIONS_8, который ближе всего к направлению "от моря вглубь суши",
    # или -1, если направление не определить (море с противоположных сторон)
    iSumX = 0
    iSumY = 0
    for (iDX, iDY) in DIRECTIONS_8:
        loopPlot = GEMapUtils.getPlot(plot.getX(), plot.getY(), iDX, iDY)
        if loopPlot is not None and _isOpenSea(loopPlot):
            iSumX -= iDX
            iSumY -= iDY
    if iSumX == 0 and iSumY == 0:
        return -1
    iBest = -1
    iBestDot = 0
    for i in range(len(DIRECTIONS_8)):
        (iDX, iDY) = DIRECTIONS_8[i]
        iDot = iDX * iSumX + iDY * iSumY
        if iBest == -1 or iDot > iBestDot:
            iBest = i
            iBestDot = iDot
    return iBest

def _lineOffsets(iEndX, iEndY):
    # Брезенхэм от (0, 0) до (iEndX, iEndY): смещения всех клеток линии по порядку
    listOffsets = []
    iX = 0
    iY = 0
    iDX = abs(iEndX)
    iDY = -abs(iEndY)
    iStepX = 1
    if iEndX < 0:
        iStepX = -1
    iStepY = 1
    if iEndY < 0:
        iStepY = -1
    iErr = iDX + iDY
    while True:
        listOffsets.append((iX, iY))
        if iX == iEndX and iY == iEndY:
            break
        iErr2 = 2 * iErr
        if iErr2 >= iDY:
            iErr += iDY
            iX += iStepX
        if iErr2 <= iDX:
            iErr += iDX
            iY += iStepY
    return listOffsets

# Результат проверки клетки линии
CELL_OK = 0         # суша, уходит под воду
CELL_STOP = 1       # море или край карты - разлом заканчивается (пролив)
CELL_CANCEL = 2     # город, ресурс, озеро - здесь разлома быть не может

def _checkCell(plot):
    if plot is None:
        return CELL_STOP
    if plot.isWater():
        if plot.isLake():
            return CELL_CANCEL
        return CELL_STOP
    if plot.isCity() or plot.getBonusType(-1) != -1:
        return CELL_CANCEL
    if _touchesLake(plot):
        return CELL_CANCEL
    return CELL_OK

def _hasSideSea(plot):
    # Море по стороне клетки (не по диагонали) - иначе канал не соединится с морем
    for (iDX, iDY) in [(1, 0), (-1, 0), (0, 1), (0, -1)]:
        loopPlot = GEMapUtils.getPlot(plot.getX(), plot.getY(), iDX, iDY)
        if loopPlot is not None and _isOpenSea(loopPlot):
            return True
    return False

def _tryBuildRift(startPlot):
    # Список (x, y) клеток, которые уйдут под воду, или None, если здесь нельзя
    if startPlot.isWater() or not startPlot.isCoastalLand():
        return None
    if startPlot.area().getNumTiles() < RIFT_MIN_CONTINENT_TILES:
        return None
    if not _hasSideSea(startPlot):
        return None

    iDir = _pickInlandDirectionIndex(startPlot)
    if iDir == -1:
        return None

    # Случайный поворот к соседнему направлению: конец линии = смесь двух направлений,
    # длина по Чебышёву остаётся iSteps, т.е. в линии ровно iLength клеток
    iLength = RIFT_MIN_LENGTH + GEMapUtils.randNum(RIFT_MAX_LENGTH - RIFT_MIN_LENGTH + 1, "Rift: length")
    iSteps = iLength - 1
    iSide = 1
    if GEMapUtils.randNum(2, "Rift: turn side") == 0:
        iSide = -1
    (iDX1, iDY1) = DIRECTIONS_8[iDir]
    (iDX2, iDY2) = DIRECTIONS_8[(iDir + iSide) % len(DIRECTIONS_8)]
    iTurn = GEMapUtils.randNum(iSteps + 1, "Rift: turn amount")
    iEndX = (iSteps - iTurn) * iDX1 + iTurn * iDX2
    iEndY = (iSteps - iTurn) * iDY1 + iTurn * iDY2

    iStartX = startPlot.getX()
    iStartY = startPlot.getY()
    if _checkCell(startPlot) != CELL_OK:
        return None
    listCells = [(iStartX, iStartY)]

    listOffsets = _lineOffsets(iEndX, iEndY)
    for i in range(1, len(listOffsets)):
        (iPrevX, iPrevY) = listOffsets[i - 1]
        (iOffX, iOffY) = listOffsets[i]

        # Шаги этого участка: при диагональном - сначала клетка-связка сбоку
        listStepCandidates = []
        if iOffX != iPrevX and iOffY != iPrevY:
            listBridges = [(iOffX, iPrevY), (iPrevX, iOffY)]
            if GEMapUtils.randNum(2, "Rift: bridge cell side") == 0:
                listBridges.reverse()
            listStepCandidates.append(listBridges)
        listStepCandidates.append([(iOffX, iOffY)])

        bStop = False
        for listCandidates in listStepCandidates:
            iResult = CELL_CANCEL
            coord = None
            for (iCX, iCY) in listCandidates:
                loopPlot = GEMapUtils.getPlot(iStartX, iStartY, iCX, iCY)
                iResult = _checkCell(loopPlot)
                if iResult != CELL_CANCEL:
                    if loopPlot is not None:
                        coord = (loopPlot.getX(), loopPlot.getY())
                    break
            if iResult == CELL_CANCEL:
                return None
            if iResult == CELL_STOP or coord in listCells:
                # море (пролив), край карты, или линия вернулась к себе на маленькой карте
                bStop = True
                break
            listCells.append(coord)
        if bStop:
            break

    if len(listCells) < RIFT_MIN_SUNK_TILES:
        return None
    return listCells

def findSite(forcedPlot):
    listCoastalLand = GEMapUtils.getCoastalLandPlotIndices()
    if len(listCoastalLand) == 0:
        return None
    mapObj = CyMap()
    for i in range(RIFT_SITE_ATTEMPTS):
        iIndex = listCoastalLand[GEMapUtils.randNum(len(listCoastalLand), "Rift: pick coastal land plot")]
        listCells = _tryBuildRift(mapObj.plotByIndex(iIndex))
        if listCells is not None:
            return listCells
    return None

def _clearRiversAround(plot):
    # Грани рек по четырём сторонам клетки: южная/восточная хранятся на ней самой,
    # северная - на северном соседе (его NOfRiver), западная - на западном (его WOfRiver)
    eNone = CardinalDirectionTypes.NO_CARDINALDIRECTION
    if plot.isNOfRiver():
        plot.setNOfRiver(False, eNone)
    if plot.isWOfRiver():
        plot.setWOfRiver(False, eNone)
    northPlot = GEMapUtils.getPlot(plot.getX(), plot.getY(), 0, 1)
    if northPlot is not None and northPlot.isNOfRiver():
        northPlot.setNOfRiver(False, eNone)
    westPlot = GEMapUtils.getPlot(plot.getX(), plot.getY(), -1, 0)
    if westPlot is not None and westPlot.isWOfRiver():
        westPlot.setWOfRiver(False, eNone)

def apply(site):
    listCells = site
    mapObj = CyMap()
    listPlots = []
    for (iX, iY) in listCells:
        listPlots.append(mapObj.plot(iX, iY))

    for plot in listPlots:
        GEMapUtils.destroyUnitsOnPlot(plot)
        _clearRiversAround(plot)
        plot.setImprovementType(-1)
        plot.setRouteType(-1)
        plot.setFeatureType(-1, -1)

    # Как у острова: все клетки без пересчёта, затем ровно один recalculateAreas()
    for plot in listPlots:
        plot.setPlotType(PlotTypes.PLOT_OCEAN, False, True)
    mapObj.recalculateAreas()

    iCoastTerrain = gc.getDefineINT("SHALLOW_WATER_TERRAIN")
    for plot in listPlots:
        plot.setTerrainType(iCoastTerrain, True, True)

    # Новый берег, новое побережье - в кэши; починка орошения ферм
    GEMapUtils.onMapChanged()

    (iMidX, iMidY) = listCells[len(listCells) / 2]
    GEMapUtils.notifyAllPlayers("TXT_KEY_GLOBAL_EVENT_RIFT_FORMED", iMidX, iMidY)
    return None  # всё сделано за один ход
