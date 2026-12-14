## GEIslandBuilder - общий построитель острова для глобальных событий (GEIsland, GETortuga).
## Остров - центральная клетка океана + часть её 8 соседей. Параметры - словарь cfg:
##   minTiles, maxTiles   - размер острова в клетках (не больше 9)
##   peakCount            - ровно столько клеток становятся горами
##   hillsCount           - ровно столько клеток становятся холмами
##   grassCount           - ровно столько клеток получают луга, остальные - равнина
##   minForest            - минимум клеток с лесом (кроме гор, ресурсов и города), дальше рандомно
##   maxForest            - (необязательно) не больше стольких клеток с лесом
##   islandBonusTypes     - ресурсы на самом острове (тип пробуется, пока не встанет);
##                          на горы и клетку города ресурсы не ставятся
##   islandBonusCount     - сколько из них поставить
##   forcePlaceBonusTypes - для этих ресурсов правила canHaveBonus не проверяются
##   coastalBonusTypes    - морские ресурсы вокруг (можно повторять, напр. две рыбы);
##                          не вставший краб/моллюск заменяется ещё одной рыбой
##   reserveCityPlot      - (необязательно) оставить клетку под город - не гора, без ресурса
##                          и леса: "edge" - любая клетка, кроме центра (значит у моря),
##                          "center" - центр острова. Холмом клетка города стать может.
## Возвращает {"plots": [клетки острова], "reserved": клетка под город или None}.
## onMapChanged() и сообщения - забота вызывающего события.

from CvPythonExtensions import *
import GEMapUtils

gc = CyGlobalContext()

def buildIsland(iCenterX, iCenterY, cfg):
    centerPlot = CyMap().plot(iCenterX, iCenterY)

    listNeighbors = []
    for iDX in range(-1, 2):
        for iDY in range(-1, 2):
            if iDX == 0 and iDY == 0:
                continue
            loopPlot = GEMapUtils.getPlot(iCenterX, iCenterY, iDX, iDY)
            if loopPlot is not None:
                listNeighbors.append(loopPlot)

    iRange = cfg["maxTiles"] - cfg["minTiles"]
    iNumTiles = cfg["minTiles"] + GEMapUtils.randNum(iRange + 1, "Island builder: island size")
    iNumExtra = min(iNumTiles - 1, len(listNeighbors))  # -1, т.к. центр уже в острове

    listIslandPlots = [centerPlot]
    for i in range(iNumExtra):
        iPick = GEMapUtils.randNum(len(listNeighbors), "Island builder: pick island tile")
        listIslandPlots.append(listNeighbors[iPick])
        del listNeighbors[iPick]

    # Клетка под город. "edge" - не центр: центр может оказаться со всех сторон окружён
    # сушей. "center" - центр (при острове меньше 9 клеток он всё равно касается моря).
    reservedPlot = None
    szReserve = cfg.get("reserveCityPlot", None)
    if szReserve == "center":
        reservedPlot = centerPlot
    elif szReserve == "edge" and len(listIslandPlots) > 1:
        reservedPlot = listIslandPlots[1 + GEMapUtils.randNum(len(listIslandPlots) - 1, "Island builder: pick city plot")]

    # Извержение уничтожает любые юниты (свои и чужие) на клетках будущего острова
    for loopPlot in listIslandPlots:
        GEMapUtils.destroyUnitsOnPlot(loopPlot)

    # --- Рельеф: горы, холмы, остальное - равнинная суша. Клетка под город горой не станет ---
    listRolePool = []
    for loopPlot in listIslandPlots:
        if loopPlot is not reservedPlot:
            listRolePool.append(loopPlot)

    listPeakPlots = GEMapUtils.pickRandomSubset(listRolePool, cfg["peakCount"])
    for loopPlot in listPeakPlots:
        listRolePool.remove(loopPlot)
    if reservedPlot is not None:
        listRolePool.append(reservedPlot)  # холмом город стать может

    listHillPlots = GEMapUtils.pickRandomSubset(listRolePool, cfg["hillsCount"])
    for loopPlot in listHillPlots:
        listRolePool.remove(loopPlot)

    listFlatPlots = listRolePool  # всё, что осталось после гор и холмов

    # bRecalculate=False на каждой клетке, затем ровно один recalculateAreas() -
    # иначе движок может дёргать полный пересчёт областей по всей карте на каждой
    # клетке, что портит кэш урожая у ферм, орошаемых от озёр.
    for loopPlot in listPeakPlots:
        loopPlot.setPlotType(PlotTypes.PLOT_PEAK, False, True)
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

    # --- Террейн: grassCount лугов, остальное равнина - независимо от рельефа ---
    iGrass = gc.getInfoTypeForString("TERRAIN_GRASS")
    iPlains = gc.getInfoTypeForString("TERRAIN_PLAINS")

    listGrassPlots = GEMapUtils.pickRandomSubset(listIslandPlots, cfg["grassCount"])
    for loopPlot in listIslandPlots:
        if loopPlot in listGrassPlots:
            loopPlot.setTerrainType(iGrass, True, True)
        else:
            loopPlot.setTerrainType(iPlains, True, True)

    # --- Полезные ископаемые - раньше леса, пока свободны все клетки (включая холмы).
    # Типы перемешиваются и пробуются по одному, пока не наберётся нужное количество:
    # некоторые физически не могут встать на этом острове. Горы (непроходимы - ресурс там
    # бесполезен) и клетку под город не трогаем.
    listBonusPlots = []
    for loopPlot in listIslandPlots:
        if loopPlot is not reservedPlot and loopPlot not in listPeakPlots:
            listBonusPlots.append(loopPlot)

    listUsedForBonus = []
    listIslandBonusTypes = cfg["islandBonusTypes"]
    listShuffledIslandBonuses = GEMapUtils.pickRandomSubset(listIslandBonusTypes, len(listIslandBonusTypes))
    iIslandBonusesPlaced = 0
    for szBonusType in listShuffledIslandBonuses:
        if iIslandBonusesPlaced >= cfg["islandBonusCount"]:
            break
        iBonus = gc.getInfoTypeForString(szBonusType)
        listCandidates = list(listBonusPlots)
        while len(listCandidates) > 0:
            iPick = GEMapUtils.randNum(len(listCandidates), "Island builder: pick island bonus tile")
            bonusPlot = listCandidates[iPick]
            del listCandidates[iPick]
            if bonusPlot.getBonusType(-1) != -1:
                continue
            bForcePlace = szBonusType in cfg["forcePlaceBonusTypes"]
            if bForcePlace or bonusPlot.canHaveBonus(iBonus, False):
                bonusPlot.setBonusType(iBonus)
                listUsedForBonus.append(bonusPlot)
                iIslandBonusesPlaced += 1
                break

    # --- Лес: минимум minForest клеток, дальше рандомно.
    # Горы, клетки с ресурсом и клетка под город не участвуют. ---
    iForest = gc.getInfoTypeForString("FEATURE_FOREST")
    listForestCandidates = []
    for loopPlot in listIslandPlots:
        if loopPlot in listPeakPlots or loopPlot in listUsedForBonus or loopPlot is reservedPlot:
            continue
        if loopPlot.canHaveFeature(iForest):
            listForestCandidates.append(loopPlot)

    if len(listForestCandidates) > 0:
        iMinForest = min(cfg["minForest"], len(listForestCandidates))
        iForestRange = len(listForestCandidates) - iMinForest
        iNumForest = iMinForest
        if cfg.has_key("maxForest"):
            iForestRange = min(iForestRange, max(0, cfg["maxForest"] - iMinForest))
        if iForestRange > 0:
            iNumForest += GEMapUtils.randNum(iForestRange + 1, "Island builder: forest tile count")

        listForestPlots = GEMapUtils.pickRandomSubset(listForestCandidates, iNumForest)
        for loopPlot in listForestPlots:
            loopPlot.setFeatureType(iForest, -1)

    # --- Морские ресурсы на побережье. Краб и моллюск требуют почти противоположные
    # широты - один из них часто не встанет, это нормально. Вместо каждого не вставшего
    # краба/моллюска ставим ещё одну рыбу. ---
    iFish = gc.getInfoTypeForString("BONUS_FISH")
    iNumExtraFish = 0

    listCoastalBonusTypes = cfg["coastalBonusTypes"]
    listShuffledCoastalBonuses = GEMapUtils.pickRandomSubset(listCoastalBonusTypes, len(listCoastalBonusTypes))
    for szBonusType in listShuffledCoastalBonuses:
        iBonus = gc.getInfoTypeForString(szBonusType)
        bPlaced = False
        listCandidates = list(listCoastalCandidates)
        while len(listCandidates) > 0:
            iPick = GEMapUtils.randNum(len(listCandidates), "Island builder: pick coastal bonus tile")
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
            iPick = GEMapUtils.randNum(len(listCandidates), "Island builder: pick extra fish tile")
            bonusPlot = listCandidates[iPick]
            del listCandidates[iPick]
            if bonusPlot.getBonusType(-1) == -1 and bonusPlot.canHaveBonus(iFish, False):
                bonusPlot.setBonusType(iFish)
                break

    return {"plots": listIslandPlots, "reserved": reservedPlot}
