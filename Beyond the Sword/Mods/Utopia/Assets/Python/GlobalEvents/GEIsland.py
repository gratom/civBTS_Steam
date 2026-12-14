## GEIsland - "тектонический сдвиг": в открытом океане рождается новый остров.
## Глобальное событие, см. GlobalEventsManager. Сам остров строит GEIslandBuilder
## (тот же построитель использует GETortuga).

from CvPythonExtensions import *
import GEMapUtils
import GEIslandBuilder

gc = CyGlobalContext()

EVENT_ID = "TECTONIC_ISLAND"
NAME_KEY = "TXT_KEY_GLOBAL_EVENT_NAME_ISLAND"
CHANCE_PER_10000 = 150                  # шанс в ход (из 10000, т.е. 100 = 1%)
MIN_TURN = 0
COOLDOWN_TURNS = 0
MAX_COUNT = -1

# ---- Параметры острова ----
TECTONIC_ISOLATION_RADIUS = 2          # в этом радиусе не должно быть вообще никакой суши
TECTONIC_POLE_MARGIN = 3               # от острова до верхнего/нижнего края карты - не меньше стольких рядов (там льды)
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
        if not GEMapUtils.isAwayFromPoles(loopPlot, TECTONIC_POLE_MARGIN, 1):
            continue  # остров - центр и соседи, т.е. радиус 1
        if GEMapUtils.isOceanSpotIsolated(loopPlot, TECTONIC_ISOLATION_RADIUS):
            return (loopPlot.getX(), loopPlot.getY())

    return None  # не нашли достаточно пустого места в океане в этот раз

def apply(site):
    (iCenterX, iCenterY) = site
    GEIslandBuilder.buildIsland(iCenterX, iCenterY, {
        "minTiles": TECTONIC_MIN_ISLAND_TILES,
        "maxTiles": TECTONIC_MAX_ISLAND_TILES,
        "peakCount": TECTONIC_PEAK_TILE_COUNT,
        "hillsCount": TECTONIC_HILLS_TILE_COUNT,
        "grassCount": TECTONIC_GRASS_TILE_COUNT,
        "minForest": TECTONIC_MIN_FOREST_TILES,
        "islandBonusTypes": TECTONIC_ISLAND_BONUS_TYPES,
        "islandBonusCount": TECTONIC_ISLAND_BONUS_COUNT,
        "forcePlaceBonusTypes": TECTONIC_FORCE_PLACE_BONUS_TYPES,
        "coastalBonusTypes": TECTONIC_COASTAL_BONUS_TYPES,
    })

    # Новые клетки суши - в кэши (климату и событиям), и починка орошения ферм
    GEMapUtils.onMapChanged()

    GEMapUtils.notifyAllPlayers("TXT_KEY_TECTONIC_SHIFT_ISLAND_FORMED", iCenterX, iCenterY)
    return None  # всё сделано за один ход
