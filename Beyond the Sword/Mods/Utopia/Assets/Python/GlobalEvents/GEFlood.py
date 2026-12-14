## GEFlood - разлив реки: одна речная система выходит из берегов.
## Глобальное событие, см. GlobalEventsManager. Заменяет стандартный EVENT_FLOOD.
##
## Выбор реки (findSite): из кэша речных систем (GEMapUtils.getRivers). Вес реки =
## FLOOD_RIVER_BASE_WEIGHT + число её береговых клеток суши, но не больше
## FLOOD_RIVER_MAX_WEIGHT - большие реки разливаются чаще, но у маленьких тоже есть шанс.
##
## Разлив (apply) - по всем клеткам, у которых хотя бы одна СТОРОНА идёт по реке:
##   город (даже на холме)       - +1 еды, больше ничего;
##   горы, холмы                 - не трогаем;
##   снег                        - не трогаем;
##   остальные ровные клетки     - пропадают дороги и улучшения (кроме улучшений великого
##                                 пророка: MIRACLE/PILGRIMAGE/SHRINE), лес/джунгли остаются;
##     тундра, равнина, луга     - +1 еды;
##     пустыня без фичи          - становится поймой (пойма сама даёт еду, +1 не добавляем);
##     пустыня с поймой/оазисом  - +1 еды.
## +1 еды - постоянный и складывается (CyGame.setPlotExtraYield в DLL прибавляет к старому).
## Юниты не трогаем.

from CvPythonExtensions import *
import GEMapUtils

gc = CyGlobalContext()

EVENT_ID = "RIVER_FLOOD"
NAME_KEY = "TXT_KEY_GLOBAL_EVENT_NAME_FLOOD"
CHANCE_PER_10000 = 200                  # шанс в ход (из 10000, т.е. 200 = 2%)
MIN_TURN = 0
COOLDOWN_TURNS = 0
MAX_COUNT = -1

# ---- Параметры разлива ----
FLOOD_RIVER_BASE_WEIGHT = 10            # вес реки = база + число береговых клеток суши...
FLOOD_RIVER_MAX_WEIGHT = 30             # ...но не больше этого
FLOOD_FOOD_BONUS = 1                    # +еды на затопленной клетке

# Улучшения, которые разлив не трогает (улучшения великого пророка и их развитие)
FLOOD_PROTECTED_IMPROVEMENTS = ["IMPROVEMENT_MIRACLE", "IMPROVEMENT_PILGRIMAGE", "IMPROVEMENT_SHRINE"]

# Террейн ровной клетки, который получает +еды
FLOOD_FERTILE_TERRAINS = ["TERRAIN_TUNDRA", "TERRAIN_PLAINS", "TERRAIN_GRASS"]

def _landCells(listCells):
    mapObj = CyMap()
    listLand = []
    for (iX, iY) in listCells:
        if not mapObj.plot(iX, iY).isWater():
            listLand.append((iX, iY))
    return listLand

def findSite(forcedPlot):
    # Клетки суши выбранной реки - [(x, y), ...] или None, если рек нет
    listCandidates = []
    listWeights = []
    iTotalWeight = 0
    for listCells in GEMapUtils.getRivers():
        listLand = _landCells(listCells)
        if len(listLand) == 0:
            continue
        iWeight = min(FLOOD_RIVER_BASE_WEIGHT + len(listLand), FLOOD_RIVER_MAX_WEIGHT)
        listCandidates.append(listLand)
        listWeights.append(iWeight)
        iTotalWeight += iWeight

    if iTotalWeight == 0:
        return None

    iRoll = GEMapUtils.randNum(iTotalWeight, "Flood: pick river")
    for i in range(len(listCandidates)):
        if iRoll < listWeights[i]:
            return listCandidates[i]
        iRoll -= listWeights[i]
    return listCandidates[-1]

def _addFood(plot):
    gc.getGame().setPlotExtraYield(plot.getX(), plot.getY(), YieldTypes.YIELD_FOOD, FLOOD_FOOD_BONUS)

def apply(site):
    listCells = site
    mapObj = CyMap()

    listProtected = []
    for szType in FLOOD_PROTECTED_IMPROVEMENTS:
        listProtected.append(gc.getInfoTypeForString(szType))
    listFertile = []
    for szType in FLOOD_FERTILE_TERRAINS:
        listFertile.append(gc.getInfoTypeForString(szType))
    iSnow = gc.getInfoTypeForString("TERRAIN_SNOW")
    iDesert = gc.getInfoTypeForString("TERRAIN_DESERT")
    iFloodPlains = gc.getInfoTypeForString("FEATURE_FLOOD_PLAINS")

    for (iX, iY) in listCells:
        plot = mapObj.plot(iX, iY)
        if plot.isWater():
            continue
        if plot.isCity():
            _addFood(plot)  # и на холме тоже; дорогу города не трогаем
            continue
        if plot.isHills() or plot.isPeak():
            continue
        iTerrain = plot.getTerrainType()
        if iTerrain == iSnow:
            continue

        # Вода смывает дороги и постройки - кроме святынь пророка
        iImprovement = plot.getImprovementType()
        if iImprovement != -1 and iImprovement not in listProtected:
            plot.setImprovementType(-1)
        if plot.getRouteType() != -1:
            plot.setRouteType(-1)

        if iTerrain in listFertile:
            _addFood(plot)
        elif iTerrain == iDesert:
            if plot.getFeatureType() == -1 and plot.canHaveFeature(iFloodPlains):
                plot.setFeatureType(iFloodPlains, -1)  # ил превратил пустыню в пойму
            else:
                _addFood(plot)  # уже пойма (или оазис) - ил добавляет ещё еды

    # Снесённые фермы/водяные мельницы и т.п. - починка орошения и кэшей
    GEMapUtils.onMapChanged()

    (iMidX, iMidY) = listCells[len(listCells) / 2]
    GEMapUtils.notifyAllPlayers("TXT_KEY_GLOBAL_EVENT_FLOOD_HAPPENED", iMidX, iMidY)
    return None  # всё сделано за один ход
