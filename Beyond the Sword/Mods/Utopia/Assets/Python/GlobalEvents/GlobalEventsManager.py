## GlobalEventsManager - глобальные события карты, независимые от игроков и от
## стандартной системы случайных событий (CIV4EventTriggerInfos.xml).
##
## Как работает ход (processTurn, из onBeginGameTurn):
##   1. Сначала продолжаются уже идущие многоходовые события (processOngoing).
##   2. Список событий перемешивается (SorenRand) - у первых в списке нет преимущества.
##   3. По очереди: бросаем шанс события; если выпал - ищем место (findSite);
##      нашлось - событие срабатывает, и на этом ходу больше событий нет;
##      не нашлось - пробуем следующее событие из списка.
##
## Интерфейс модуля-события (всё на уровне модуля):
##   EVENT_ID            - уникальная строка, ключ сохранения
##   NAME_KEY            - TXT_KEY с названием события (для меню тестирования)
##   CHANCE_PER_10000    - шанс в ход (100 = 1%)
##   MIN_TURN            - (необязательно) не раньше этого хода, по умолчанию 0
##   COOLDOWN_TURNS      - (необязательно) минимум ходов между срабатываниями, по умолчанию 0
##   MAX_COUNT           - (необязательно) максимум срабатываний за игру, -1 = без лимита
##   canHappen()         - (необязательно) общие условия мира (технологии и т.п.); False -
##                         событие в этот ход даже не бросается. Меню тестирования их не проверяет.
##   findSite(forcedPlot) -> site или None. forcedPlot - клетка из отладки, иначе None.
##                           site - что угодно сохраняемое pickle (числа, кортежи, списки).
##   apply(site)          -> состояние многоходового события или None, если всё сделано сразу
##   processOngoing(state)-> (необязательно) новое состояние или None, когда закончилось
##
## Пока событие "идёт" (есть состояние), новое такое же событие не запускается.
## Состояние хранится в ModGameData под ключом SAVE_KEY.
##
## Фоновые процессы (BACKGROUND_PROCESSES) - работают каждый ход до случайных событий,
## без броска "события" и без ограничения "одно за ход" (например, нахождение рыбы).
##
## Тестирование: только в одиночной игре у мини-карты есть кнопка, открывающая
## меню со списком событий (showDebugPopup). Выбранное событие запускается сразу,
## без броска шанса, кулдауна и лимитов, в случайном подходящем месте.

from CvPythonExtensions import *
import CvUtil
import ModGameData
import GEMapUtils
import GEIsland
import GERiver
import GERift
import GEFlood
import GETortuga
import GEResourceDiscovery

gc = CyGlobalContext()
localText = CyTranslator()

SAVE_KEY = "globalEvents"

# Порядок важен только для меню тестирования
EVENTS = [
    GEIsland,
    GERiver,
    GERift,
    GEFlood,
    GETortuga,
]

# Фоновые процессы - работают каждый ход, без броска "события" и без лимита "одно за ход".
# processTurn() - обязателен; getDebugActions() -> [(nameKey, функция -> (x, y) или None), ...]
# - необязателен, пункты для меню тестирования.
BACKGROUND_PROCESSES = [
    GEResourceDiscovery,
]

# ID всплывающего меню тестирования - ключ в CvEventManager.Events
DEBUG_POPUP_ID = 7810
DEBUG_SITE_SEARCH_TRIES = 10   # сколько раз меню тестирования повторяет поиск места

def getDebugButtonIcon():
    # Иконка кнопки меню у мини-карты - кнопка поймы (ванильная), запасная - климат
    iFeature = gc.getInfoTypeForString("FEATURE_FLOOD_PLAINS")
    if iFeature != -1:
        return gc.getFeatureInfo(iFeature).getButton()
    return "Art/Interface/Buttons/TechTree/climat.dds"

def onGameLoaded():
    # Из onGameStart/onLoadGame
    GEMapUtils.initCaches()

def _loadData():
    return ModGameData.getValue(SAVE_KEY, {})

def _saveData(data):
    ModGameData.setValue(SAVE_KEY, data)

def _getRecord(data, event):
    if not data.has_key(event.EVENT_ID):
        data[event.EVENT_ID] = {"lastTurn": -1, "count": 0, "ongoing": None}
    return data[event.EVENT_ID]

def _isAllowed(event, record, iGameTurn):
    if record["ongoing"] is not None:
        return False
    if iGameTurn < getattr(event, "MIN_TURN", 0):
        return False
    iMaxCount = getattr(event, "MAX_COUNT", -1)
    if iMaxCount >= 0 and record["count"] >= iMaxCount:
        return False
    iCooldown = getattr(event, "COOLDOWN_TURNS", 0)
    if record["lastTurn"] >= 0 and iGameTurn - record["lastTurn"] < iCooldown:
        return False
    if hasattr(event, "canHappen") and not event.canHappen():
        return False
    return True

def _fire(event, record, site, iGameTurn):
    record["ongoing"] = event.apply(site)
    record["lastTurn"] = iGameTurn
    record["count"] = record["count"] + 1
    CvUtil.pyPrint("GlobalEvents: fired %s on turn %d" % (event.EVENT_ID, iGameTurn))

def _processOngoing(data):
    bChanged = False
    for event in EVENTS:
        record = _getRecord(data, event)
        if record["ongoing"] is None:
            continue
        if hasattr(event, "processOngoing"):
            record["ongoing"] = event.processOngoing(record["ongoing"])
        else:
            record["ongoing"] = None
        bChanged = True
    return bChanged

def processTurn(iGameTurn):
    for process in BACKGROUND_PROCESSES:
        process.processTurn()

    data = _loadData()
    bChanged = _processOngoing(data)

    listOrder = GEMapUtils.pickRandomSubset(EVENTS, len(EVENTS))
    for event in listOrder:
        record = _getRecord(data, event)
        if not _isAllowed(event, record, iGameTurn):
            continue
        if GEMapUtils.randNum(10000, "Global events: chance roll " + event.EVENT_ID) >= event.CHANCE_PER_10000:
            continue
        site = event.findSite(None)
        if site is None:
            continue  # условия не сложились - даём шанс следующему событию
        _fire(event, record, site, iGameTurn)
        bChanged = True
        break  # не больше одного глобального события за ход

    if bChanged:
        _saveData(data)

def isDebugMenuAvailable():
    # Только одиночная игра: ни сетевой, ни hotseat, ни PBEM
    return not gc.getGame().isGameMultiPlayer()

def showDebugPopup():
    if not isDebugMenuAvailable():
        return
    popup = CyPopup(DEBUG_POPUP_ID, EventContextTypes.EVENTCONTEXT_ALL, True)
    popup.setHeaderString(localText.getText("TXT_KEY_GLOBAL_EVENTS_DEBUG_TITLE", ()), CvUtil.FONT_CENTER_JUSTIFY)
    popup.setBodyString(localText.getText("TXT_KEY_GLOBAL_EVENTS_DEBUG_BODY", ()), CvUtil.FONT_LEFT_JUSTIFY)
    # Номер кнопки = индекс в _getDebugEntries(), "Закрыть" - последняя
    for (szNameKey, action) in _getDebugEntries():
        popup.addButton(localText.getText(szNameKey, ()))
    popup.addButton(localText.getText("TXT_KEY_GLOBAL_EVENTS_DEBUG_CLOSE", ()))
    popup.launch(False, PopupStates.POPUPSTATE_IMMEDIATE)

def applyDebugPopup(popupReturn):
    # Из CvEventManager.applyEvent
    if not isDebugMenuAvailable():
        return
    iButton = popupReturn.getButtonClicked()
    listEntries = _getDebugEntries()
    if iButton >= 0 and iButton < len(listEntries):
        (szNameKey, action) = listEntries[iButton]
        action()

def _getDebugEntries():
    # [(nameKey, функция без аргументов), ...]: сначала все события, затем пункты фоновых процессов
    listEntries = []
    for i in range(len(EVENTS)):
        listEntries.append((EVENTS[i].NAME_KEY, _makeEventDebugAction(i)))
    for process in BACKGROUND_PROCESSES:
        if hasattr(process, "getDebugActions"):
            for (szNameKey, action) in process.getDebugActions():
                listEntries.append((szNameKey, _makeBackgroundDebugAction(szNameKey, action)))
    return listEntries

def _makeEventDebugAction(iIndex):
    def action():
        debugForceEvent(iIndex)
    return action

def _makeBackgroundDebugAction(szNameKey, processAction):
    def action():
        siteXY = processAction()
        if siteXY is None:
            szName = localText.getText(szNameKey, ())
            GEMapUtils.debugMessage(localText.getText("TXT_KEY_GLOBAL_EVENTS_DEBUG_NO_SITE", (szName, )))
            return
        CyCamera().JustLookAtPlot(CyMap().plot(siteXY[0], siteXY[1]))
    return action

def debugForceEvent(iIndex):
    # Принудительный запуск - без броска шанса, кулдауна и лимитов, место случайное.
    # Если событие уже "идёт" - старое состояние заменяется новым.
    event = EVENTS[iIndex]
    szName = localText.getText(event.NAME_KEY, ())
    # Обычный поиск места ограничен по попыткам - для теста пробуем несколько раз подряд
    site = None
    for iTry in range(DEBUG_SITE_SEARCH_TRIES):
        site = event.findSite(None)
        if site is not None:
            break
    if site is None:
        GEMapUtils.debugMessage(localText.getText("TXT_KEY_GLOBAL_EVENTS_DEBUG_NO_SITE", (szName, )))
        return
    GEMapUtils.resetLastNotifyXY()
    data = _loadData()
    record = _getRecord(data, event)
    _fire(event, record, site, gc.getGame().getGameTurn())
    _saveData(data)
    # Камера - туда, куда указало сообщение события
    lastXY = GEMapUtils.getLastNotifyXY()
    if lastXY is not None:
        CyCamera().JustLookAtPlot(CyMap().plot(lastXY[0], lastXY[1]))
