## GEIsland - "тектонический сдвиг": в открытом океане рождается новый остров.
## Глобальное событие, см. GlobalEventsManager. Логика перенесена из
## ClimatManager.processTectonicShift без изменений.

from CvPythonExtensions import *
import GEMapUtils

gc = CyGlobalContext()

EVENT_ID = "TECTONIC_ISLAND"
NAME_KEY = "TXT_KEY_GLOBAL_EVENT_NAME_ISLAND"
CHANCE_PER_10000 = 100                  # шанс в ход (из 10000, т.е. 100 = 1%)
MIN_TURN = 0
COOLDOWN_TURNS = 0
MAX_COUNT = -1

# ---- Параметры острова ----
TECTONIC_ISOLATION_RADIUS = 2          # в этом радиусе не должно быть вообще никакой суши
TECTONIC_MIN_ISLAND_TILES = 5
TECTONIC_MAX_ISLAND_TILES = 8
TECTONIC_PEAK_TILE_COUNT = 0            # ровно столько клеток острова становятся горой
TECTONIC_HILLS_TILE_COUNT = 3           # ровно столько клеток становятся холмами
TECTONIC_GRASS_TILE_COUNT = 2           # ровно столько клеток получают террейн "луга", остальные - равнина
TECTONIC_MIN_FOREST_TILES = 2           # минимум клеток (кроме горы) с лесом - дальше рандомно
TECTONIC_ISLAND_BONUS_TYPES = ["BONUS_COPPER", "BONUS_IRON", "BONUS_GOLD", "BONUS_SILVER", "BONUS_GEMS", "BONUS_ALUMINUM"]
TECTONIC_ISLAND_BONUS_COUNT = 2         # сколько разных ресурсов из списка выше появится на самом острове
# Серебро/самоцветы в реальной игре встречаются и не по "положенному" рельефу
# (серебро в шахте на равнине, самоцветы на лугах) - для них правила canHaveBonus
# игнорируем совсем, ставим на любую свободную клетку острова.
TECTONIC_FORCE_PLACE_BONUS_TYPES = ["BONUS_SILVER", "BONUS_GEMS"]
TECTONIC_COASTAL_BONUS_TYPES = ["BONUS_FISH", "BONUS_CLAM", "BONUS_CRAB"]  # по 1 каждого на побережье вокруг
TECTONIC_OCEAN_PICK_ATTEMPTS = 20      # попыток найти достаточно пустое место в океане за проход (техническая)

def findSite(forcedPlot):
    # Центр будущего острова - (x, y) клетки океана
    if forcedPlot is not None:
        # Отладка: остров прямо под курсором, изоляцию не требуем - только вода
        if not forcedPlot.isWater():
            return None
        return (forcedPlot.getX(), forcedPlot.getY())

    listWater = GEMapUtils.getWaterPlotIndices()
    if len(listWater) == 0:
        return None

    mapObj = CyMap()
    for i in range(TECTONIC_OCEAN_PICK_ATTEMPTS):
        iIndex = listWater[GEMapUtils.randNum(len(listWater), "Tectonic shift: pick ocean plot")]
        loopPlot = mapObj.plotByIndex(iIndex)
        # Кэш мог устареть (там уже суша) - изоляция это отсеет
        if GEMapUtils.isOceanSpotIsolated(loopPlot, TECTONIC_ISOLATION_RADIUS):
            return (loopPlot.getX(), loopPlot.getY())

    return None  # не нашли достаточно пустого места в океане в этот раз

def apply(site):
    (iCenterX, iCenterY) = site
    centerPlot = CyMap().plot(iCenterX, iCenterY)

    listNeighbors = []
    for iDX in range(-1, 2):
        for iDY in range(-1, 2):
            if iDX == 0 and iDY == 0:
                continue
            loopPlot = GEMapUtils.getPlot(iCenterX, iCenterY, iDX, iDY)
            if loopPlot is not None:
                listNeighbors.append(loopPlot)

    iRange = TECTONIC_MAX_ISLAND_TILES - TECTONIC_MIN_ISLAND_TILES
    iNumTiles = TECTONIC_MIN_ISLAND_TILES + GEMapUtils.randNum(iRange + 1, "Tectonic shift: island size")
    iNumExtra = min(iNumTiles - 1, len(listNeighbors))  # -1, т.к. центр уже в острове

    listIslandPlots = [centerPlot]
    for i in range(iNumExtra):
        iPick = GEMapUtils.randNum(len(listNeighbors), "Tectonic shift: pick island tile")
        listIslandPlots.append(listNeighbors[iPick])
        del listNeighbors[iPick]

    # Извержение уничтожает любые юниты (свои и чужие) на клетках будущего острова
    for loopPlot in listIslandPlots:
        GEMapUtils.destroyUnitsOnPlot(loopPlot)

    # --- Рельеф: TECTONIC_PEAK_TILE_COUNT гор, TECTONIC_HILLS_TILE_COUNT холмов, остальное - равнинная суша ---
    listRolePool = list(listIslandPlots)

    listPeakPlots = GEMapUtils.pickRandomSubset(listRolePool, TECTONIC_PEAK_TILE_COUNT)
    for loopPlot in listPeakPlots:
        listRolePool.remove(loopPlot)
    peakPlot = None
    if len(listPeakPlots) > 0:
        peakPlot = listPeakPlots[0]

    listHillPlots = GEMapUtils.pickRandomSubset(listRolePool, TECTONIC_HILLS_TILE_COUNT)
    for loopPlot in listHillPlots:
        listRolePool.remove(loopPlot)

    listFlatPlots = listRolePool  # всё, что осталось после горы и холмов

    # bRecalculate=False на каждой клетке, затем ровно один recalculateAreas() -
    # иначе движок может дёргать полный пересчёт областей по всей карте на каждой
    # клетке, что портит кэш урожая у ферм, орошаемых от озёр.
    if peakPlot is not None:
        peakPlot.setPlotType(PlotTypes.PLOT_PEAK, False, True)
    for loopPlot in listHillPlots:
        loopPlot.setPlotType(PlotTypes.PLOT_HILLS, False, True)
    for loopPlot in listFlatPlots:
        loopPlot.setPlotType(PlotTypes.PLOT_LAND, False, True)

    CyMap().recalculateAreas()

    # Без bRecalculate движок не перекрасит соседний океан в побережье - делаем сами
    iCoastTerrain = gc.getDefineINT("SHALLOW_WATER_TERRAIN")
    listCoastalCandidates = []
    setSeenCoords = set()
    for loopPlot in listIslandPlots:
        for iDX in range(-1, 2):
            for iDY in range(-1, 2):
                if iDX == 0 and iDY == 0:
                    continue
                neighborPlot = GEMapUtils.getPlot(loopPlot.getX(), loopPlot.getY(), iDX, iDY)
                if neighborPlot is None or not neighborPlot.isWater():
                    continue
                coordKey = (neighborPlot.getX(), neighborPlot.getY())
                if coordKey in setSeenCoords:
                    continue
                setSeenCoords.add(coordKey)
                listCoastalCandidates.append(neighborPlot)
                neighborPlot.setTerrainType(iCoastTerrain, True, True)

    # --- Террейн: TECTONIC_GRASS_TILE_COUNT лугов, остальное равнина - независимо от рельефа ---
    iGrass = gc.getInfoTypeForString("TERRAIN_GRASS")
    iPlains = gc.getInfoTypeForString("TERRAIN_PLAINS")

    listGrassPlots = GEMapUtils.pickRandomSubset(listIslandPlots, TECTONIC_GRASS_TILE_COUNT)
    for loopPlot in listIslandPlots:
        if loopPlot in listGrassPlots:
            loopPlot.setTerrainType(iGrass, True, True)
        else:
            loopPlot.setTerrainType(iPlains, True, True)

    # --- Полезные ископаемые - раньше леса, пока свободны все клетки (включая холмы).
    # Типы перемешиваются и пробуются по одному, пока не наберётся нужное количество:
    # некоторые физически не могут встать на этом острове.
    listUsedForBonus = []
    listShuffledIslandBonuses = GEMapUtils.pickRandomSubset(TECTONIC_ISLAND_BONUS_TYPES, len(TECTONIC_ISLAND_BONUS_TYPES))
    iIslandBonusesPlaced = 0
    for szBonusType in listShuffledIslandBonuses:
        if iIslandBonusesPlaced >= TECTONIC_ISLAND_BONUS_COUNT:
            break
        iBonus = gc.getInfoTypeForString(szBonusType)
        listCandidates = list(listIslandPlots)
        while len(listCandidates) > 0:
            iPick = GEMapUtils.randNum(len(listCandidates), "Tectonic shift: pick island bonus tile")
            bonusPlot = listCandidates[iPick]
            del listCandidates[iPick]
            if bonusPlot.getBonusType(-1) != -1:
                continue
            bForcePlace = szBonusType in TECTONIC_FORCE_PLACE_BONUS_TYPES
            if bForcePlace or bonusPlot.canHaveBonus(iBonus, False):
                bonusPlot.setBonusType(iBonus)
                listUsedForBonus.append(bonusPlot)
                iIslandBonusesPlaced += 1
                break

    # --- Лес: минимум TECTONIC_MIN_FOREST_TILES клеток, дальше рандомно.
    # Гора и клетки с полезным ископаемым не участвуют. ---
    iForest = gc.getInfoTypeForString("FEATURE_FOREST")
    listForestCandidates = []
    for loopPlot in listIslandPlots:
        if loopPlot is peakPlot:
            continue
        if loopPlot in listUsedForBonus:
            continue
        if loopPlot.canHaveFeature(iForest):
            listForestCandidates.append(loopPlot)

    if len(listForestCandidates) > 0:
        iMinForest = min(TECTONIC_MIN_FOREST_TILES, len(listForestCandidates))
        iForestRange = len(listForestCandidates) - iMinForest
        iNumForest = iMinForest
        if iForestRange > 0:
            iNumForest += GEMapUtils.randNum(iForestRange + 1, "Tectonic shift: forest tile count")

        listForestPlots = GEMapUtils.pickRandomSubset(listForestCandidates, iNumForest)
        for loopPlot in listForestPlots:
            loopPlot.setFeatureType(iForest, -1)

    # --- Морские ресурсы на побережье: рыба/моллюск/краб. Краб и моллюск требуют
    # почти противоположные широты - один из них часто не встанет, это нормально.
    # Вместо каждого не вставшего краба/моллюска ставим ещё одну рыбу. ---
    iFish = gc.getInfoTypeForString("BONUS_FISH")
    iNumExtraFish = 0

    listShuffledCoastalBonuses = GEMapUtils.pickRandomSubset(TECTONIC_COASTAL_BONUS_TYPES, len(TECTONIC_COASTAL_BONUS_TYPES))
    for szBonusType in listShuffledCoastalBonuses:
        iBonus = gc.getInfoTypeForString(szBonusType)
        bPlaced = False
        listCandidates = list(listCoastalCandidates)
        while len(listCandidates) > 0:
            iPick = GEMapUtils.randNum(len(listCandidates), "Tectonic shift: pick coastal bonus tile")
            bonusPlot = listCandidates[iPick]
            del listCandidates[iPick]
            if bonusPlot.getBonusType(-1) == -1 and bonusPlot.canHaveBonus(iBonus, False):
                bonusPlot.setBonusType(iBonus)
                bPlaced = True
                break

        if not bPlaced and szBonusType != "BONUS_FISH":
            iNumExtraFish += 1

    for i in range(iNumExtraFish):
        listCandidates = list(listCoastalCandidates)
        while len(listCandidates) > 0:
            iPick = GEMapUtils.randNum(len(listCandidates), "Tectonic shift: pick extra fish tile")
            bonusPlot = listCandidates[iPick]
            del listCandidates[iPick]
            if bonusPlot.getBonusType(-1) == -1 and bonusPlot.canHaveBonus(iFish, False):
                bonusPlot.setBonusType(iFish)
                break

    # Новые клетки суши - в кэши (климату и событиям), и починка орошения ферм
    GEMapUtils.onMapChanged()

    GEMapUtils.notifyAllPlayers("TXT_KEY_TECTONIC_SHIFT_ISLAND_FORMED", iCenterX, iCenterY)
    return None  # всё сделано за один ход
