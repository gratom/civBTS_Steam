## GERiver - подземные воды вырываются на поверхность: от берега вглубь суши
## прорастает новая река (несколько граней сразу, дальше по грани за ход).
## Глобальное событие, см. GlobalEventsManager.
##
## Геометрия рек Civ4 (по CvMapGenerator::doRiver в исходниках DLL):
##   Река идёт по ГРАНЯМ клеток, от вершины к вершине сетки.
##   Вершина (x, y) здесь = юго-восточный угол клетки (x, y).
##   Вокруг вершины 4 клетки: P(x,y), E(x+1,y), S(x,y-1), SE(x+1,y-1). Север = y+1.
##   P.setWOfRiver(True, NORTH/SOUTH) - река по ВОСТОЧНОЙ грани P, течёт на север/юг.
##   P.setNOfRiver(True, EAST/WEST)   - река по ЮЖНОЙ грани P, течёт на восток/запад.
##   Другие направления течения для этих граней недопустимы (FAssert в DLL).
##
## Река строится от устья (вершина у воды) вглубь суши, течение - к устью.
##
## Ограничение движка: бонус здоровья города от пресной воды считается ТОЛЬКО при
## основании города (CvCity::updateFreshWaterHealth, в Python не доступна). Поэтому
## река не идёт по граням клеток с городами - иначе город получил бы реку без бонуса.

from CvPythonExtensions import *
import GEMapUtils

gc = CyGlobalContext()

EVENT_ID = "NEW_RIVER"
NAME_KEY = "TXT_KEY_GLOBAL_EVENT_NAME_RIVER"
CHANCE_PER_10000 = 200                  # шанс в ход (из 10000, т.е. 100 = 1%)
MIN_TURN = 0
COOLDOWN_TURNS = 0
MAX_COUNT = -1

# ---- Параметры реки ----
RIVER_MIN_EDGES = 3                     # минимальная длина реки в гранях
RIVER_MAX_EDGES = 10                     # максимальная длина реки в гранях
RIVER_INITIAL_EDGES = 2                 # сколько граней появляется сразу, в ход события
RIVER_EDGES_PER_TURN = 1                # сколько граней дорастает каждый следующий ход
RIVER_AVOID_PEAKS = True                # не вести реку вдоль гор
RIVER_SITE_ATTEMPTS = 30                # попыток найти прибрежную клетку за проход (техническая)
RIVER_PATH_ATTEMPTS = 5                 # попыток проложить путь от одного устья (техническая)
RIVER_DEBUG_SEARCH_RADIUS = 3           # отладка: радиус поиска устья вокруг курсора

DIR_NORTH = int(CardinalDirectionTypes.CARDINALDIRECTION_NORTH)
DIR_EAST = int(CardinalDirectionTypes.CARDINALDIRECTION_EAST)
DIR_SOUTH = int(CardinalDirectionTypes.CARDINALDIRECTION_SOUTH)
DIR_WEST = int(CardinalDirectionTypes.CARDINALDIRECTION_WEST)
ALL_DIRS = [DIR_NORTH, DIR_EAST, DIR_SOUTH, DIR_WEST]

# Для шага от вершины (x, y) в направлении d:
#   step    - смещение следующей вершины
#   owner   - смещение клетки, которой принадлежит грань (на ней ставится флаг)
#   kind    - "W" (setWOfRiver, вертикальная грань) или "N" (setNOfRiver, горизонтальная)
#   flanks  - смещения двух клеток по сторонам грани
EDGE_TABLE = {
    DIR_NORTH: {"step": (0, 1),  "owner": (0, 0),  "kind": "W", "flanks": [(0, 0), (1, 0)]},
    DIR_EAST:  {"step": (1, 0),  "owner": (1, 0),  "kind": "N", "flanks": [(1, 0), (1, -1)]},
    DIR_SOUTH: {"step": (0, -1), "owner": (0, -1), "kind": "W", "flanks": [(0, -1), (1, -1)]},
    DIR_WEST:  {"step": (-1, 0), "owner": (0, 0),  "kind": "N", "flanks": [(0, 0), (0, -1)]},
}

OPPOSITE = {DIR_NORTH: DIR_SOUTH, DIR_SOUTH: DIR_NORTH, DIR_EAST: DIR_WEST, DIR_WEST: DIR_EAST}

# Четыре клетки вокруг вершины (x, y)
VERTEX_PLOT_OFFSETS = [(0, 0), (1, 0), (0, -1), (1, -1)]

# ---------------------------------------------------------------- геометрия

def _vertexPlots(iX, iY):
    # Четыре клетки вокруг вершины, или None, если вершина на краю карты
    listPlots = []
    for (iDX, iDY) in VERTEX_PLOT_OFFSETS:
        loopPlot = GEMapUtils.getPlot(iX, iY, iDX, iDY)
        if loopPlot is None:
            return None
        listPlots.append(loopPlot)
    return listPlots

def _vertexTouchesWater(iX, iY):
    listPlots = _vertexPlots(iX, iY)
    if listPlots is None:
        return False
    for loopPlot in listPlots:
        if loopPlot.isWater():
            return True
    return False

def _isEdgeRiver(iX, iY, iDir):
    edge = EDGE_TABLE[iDir]
    ownerPlot = GEMapUtils.getPlot(iX, iY, edge["owner"][0], edge["owner"][1])
    if ownerPlot is None:
        return False
    if edge["kind"] == "W":
        return ownerPlot.isWOfRiver()
    return ownerPlot.isNOfRiver()

def _vertexTouchesRiver(iX, iY):
    for iDir in ALL_DIRS:
        if _isEdgeRiver(iX, iY, iDir):
            return True
    return False

def _nextVertex(iX, iY, iDir):
    # Координаты следующей вершины (с учётом сворачивания карты) или None
    (iDX, iDY) = EDGE_TABLE[iDir]["step"]
    loopPlot = GEMapUtils.getPlot(iX, iY, iDX, iDY)
    if loopPlot is None:
        return None
    return (loopPlot.getX(), loopPlot.getY())

def _isEdgeBuildable(iX, iY, iDir):
    # Грань можно сделать рекой: обе клетки по сторонам - суша, без городов
    # (и без гор, если так настроено), и грань ещё не река.
    for (iDX, iDY) in EDGE_TABLE[iDir]["flanks"]:
        flankPlot = GEMapUtils.getPlot(iX, iY, iDX, iDY)
        if flankPlot is None:
            return False
        if flankPlot.isWater() or flankPlot.isCity():
            return False
        if RIVER_AVOID_PEAKS and flankPlot.isPeak():
            return False
    if _isEdgeRiver(iX, iY, iDir):
        return False
    return True

def _setRiverEdge(iX, iY, iWalkDir):
    # Ставит грань, по которой шли от вершины (iX, iY) в направлении iWalkDir.
    # Течение - обратно шагу, к устью.
    edge = EDGE_TABLE[iWalkDir]
    ownerPlot = GEMapUtils.getPlot(iX, iY, edge["owner"][0], edge["owner"][1])
    eFlow = CardinalDirectionTypes(OPPOSITE[iWalkDir])
    if edge["kind"] == "W":
        ownerPlot.setWOfRiver(True, eFlow)
    else:
        ownerPlot.setNOfRiver(True, eFlow)

# ---------------------------------------------------------------- поиск пути

def _isValidMouth(iX, iY):
    if _vertexPlots(iX, iY) is None:
        return False
    if not _vertexTouchesWater(iX, iY):
        return False
    if _vertexTouchesRiver(iX, iY):
        return False
    return True

def _tryBuildPath(iMouthX, iMouthY):
    # Случайное блуждание от устья вглубь суши. Возвращает список шагов
    # [(x, y, walkDir), ...] от устья, или None, если не вышло RIVER_MIN_EDGES.
    iTargetLen = RIVER_MIN_EDGES + GEMapUtils.randNum(RIVER_MAX_EDGES - RIVER_MIN_EDGES + 1, "New river: length")

    listPath = []
    setVisited = set()
    setVisited.add((iMouthX, iMouthY))
    (iX, iY) = (iMouthX, iMouthY)
    iLastDir = -1

    while len(listPath) < iTargetLen:
        listCandidates = []
        for iDir in ALL_DIRS:
            if iLastDir != -1 and iDir == OPPOSITE[iLastDir]:
                continue
            if not _isEdgeBuildable(iX, iY, iDir):
                continue
            nextVertex = _nextVertex(iX, iY, iDir)
            if nextVertex is None or nextVertex in setVisited:
                continue
            (iNX, iNY) = nextVertex
            if _vertexPlots(iNX, iNY) is None:
                continue
            # Дальше устья река не касается воды (не ползёт вдоль берега)
            # и не касается чужих рек (никаких слияний и развилок).
            if _vertexTouchesWater(iNX, iNY) or _vertexTouchesRiver(iNX, iNY):
                continue
            listCandidates.append(iDir)
            # Прямо - вдвое вероятнее, чтобы река не петляла слишком сильно
            if iDir == iLastDir:
                listCandidates.append(iDir)

        if len(listCandidates) == 0:
            break

        iDir = listCandidates[GEMapUtils.randNum(len(listCandidates), "New river: pick direction")]
        listPath.append((iX, iY, iDir))
        (iX, iY) = _nextVertex(iX, iY, iDir)
        setVisited.add((iX, iY))
        iLastDir = iDir

    if len(listPath) < RIVER_MIN_EDGES:
        return None
    return listPath

def _tryMouthsOfPlot(plot):
    # Четыре угла прибрежной клетки - кандидаты в устье (в случайном порядке)
    iX = plot.getX()
    iY = plot.getY()
    listCorners = [(0, 0), (-1, 0), (0, 1), (-1, 1)]  # SE, SW, NE, NW
    for (iDX, iDY) in GEMapUtils.pickRandomSubset(listCorners, len(listCorners)):
        cornerPlot = GEMapUtils.getPlot(iX, iY, iDX, iDY)
        if cornerPlot is None:
            continue
        iVX = cornerPlot.getX()
        iVY = cornerPlot.getY()
        if not _isValidMouth(iVX, iVY):
            continue
        for iAttempt in range(RIVER_PATH_ATTEMPTS):
            listPath = _tryBuildPath(iVX, iVY)
            if listPath is not None:
                return listPath
    return None

def findSite(forcedPlot):
    if forcedPlot is not None:
        # Отладка: ищем устье на прибрежной суше вокруг курсора, от ближних колец к дальним
        for iRadius in range(0, RIVER_DEBUG_SEARCH_RADIUS + 1):
            for iDX in range(-iRadius, iRadius + 1):
                for iDY in range(-iRadius, iRadius + 1):
                    if max(abs(iDX), abs(iDY)) != iRadius:
                        continue
                    loopPlot = GEMapUtils.getPlot(forcedPlot.getX(), forcedPlot.getY(), iDX, iDY)
                    if loopPlot is None or loopPlot.isWater():
                        continue
                    listPath = _tryMouthsOfPlot(loopPlot)
                    if listPath is not None:
                        return listPath
        return None

    listLand = GEMapUtils.getLandPlotIndices()
    if len(listLand) == 0:
        return None

    mapObj = CyMap()
    for i in range(RIVER_SITE_ATTEMPTS):
        iIndex = listLand[GEMapUtils.randNum(len(listLand), "New river: pick land plot")]
        loopPlot = mapObj.plotByIndex(iIndex)
        if loopPlot.isWater() or not loopPlot.isCoastalLand():
            continue
        listPath = _tryMouthsOfPlot(loopPlot)
        if listPath is not None:
            return listPath

    return None

# ---------------------------------------------------------------- применение

def _growRiver(state, iNumEdges):
    # Достраивает до iNumEdges следующих граней. Возвращает новое состояние или
    # None, если река закончилась (дошла до конца пути или упёрлась в изменившуюся карту).
    listPath = state["path"]
    iBuilt = state["built"]
    iAdded = 0

    while iAdded < iNumEdges and iBuilt < len(listPath):
        (iX, iY, iDir) = listPath[iBuilt]
        if not _isEdgeBuildable(iX, iY, iDir):
            # Карта изменилась за это время (город, вода, другая река) - река останавливается
            iBuilt = len(listPath)
            break
        _setRiverEdge(iX, iY, iDir)
        iBuilt += 1
        iAdded += 1

    if iAdded > 0:
        GEMapUtils.onMapChanged()  # пресная вода -> орошение ферм

    if iBuilt >= len(listPath):
        return None
    state["built"] = iBuilt
    return state

def apply(site):
    listPath = site
    (iMouthX, iMouthY, iFirstDir) = listPath[0]
    state = {"path": listPath, "built": 0}
    state = _growRiver(state, RIVER_INITIAL_EDGES)

    # Стрелка - на клетку у устья, по которой пошла река
    (iFX, iFY) = EDGE_TABLE[iFirstDir]["flanks"][0]
    flankPlot = GEMapUtils.getPlot(iMouthX, iMouthY, iFX, iFY)
    if flankPlot is not None:
        GEMapUtils.notifyAllPlayers("TXT_KEY_GLOBAL_EVENT_RIVER_FORMED", flankPlot.getX(), flankPlot.getY())
    return state

def processOngoing(state):
    return _growRiver(state, RIVER_EDGES_PER_TURN)
