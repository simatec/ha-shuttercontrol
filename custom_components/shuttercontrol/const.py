"""Constants for the ShutterControl integration."""

from __future__ import annotations

from typing import Any, Final

from .core.areas import BASE_TOKENS, area_buttons, area_switches, area_times

DOMAIN: Final = "shuttercontrol"
NAME: Final = "ShutterControl"
MANUFACTURER: Final = "simatec"
DOCUMENTATION_URL: Final = "https://github.com/simatec/ha-shuttercontrol"

STORAGE_VERSION: Final = 1

# ---- sidebar panel ----------------------------------------------------------------------------------
PANEL_URL: Final = "shuttercontrol"
PANEL_ICON: Final = "mdi:window-shutter"
PANEL_ELEMENT: Final = "shuttercontrol-panel"
STATIC_URL: Final = "/shuttercontrol_static"

# ---- dispatcher signals -----------------------------------------------------------------------------
# an own state was written (relative id, State) or deleted (relative id, None)
SIGNAL_STATE: Final = f"{DOMAIN}_state"
# the runtime was loaded, started or stopped
SIGNAL_RUNTIME: Final = f"{DOMAIN}_runtime"
# a pause or a sleeping person starts or stops to hold a device
SIGNAL_HOLDS: Final = f"{DOMAIN}_holds"

# ---- events on the bus of Home Assistant ------------------------------------------------------------
EVENT_MOVED: Final = f"{DOMAIN}_moved"

# ---- own states -------------------------------------------------------------------------------------
CONTROL_PAUSE: Final = "pause"
CONTROL_SWITCHES: Final = ("Holiday", "schoolfree", "Xmas", CONTROL_PAUSE, *area_switches(BASE_TOKENS))
CONTROL_BUTTONS: Final = ("closeAll", "openAll", "sunProtect", "autoAll", *area_buttons(BASE_TOKENS))
INFO_TIMES: Final = (*area_times(BASE_TOKENS), "Sunrise", "Sunset", "GoldenHour", "GoldenHourEnd")
SHUTTER_SWITCHES: Final = ("autoUp", "autoDown", "autoSun")
# created, deleted and acknowledged by the host, the core only reads it
SHUTTER_PAUSE: Final = "pause"
SHUTTER_SENSORS: Final = ("autoState", "autoLevel")

# ---- configuration ----------------------------------------------------------------------------------
CONF_EVENTS: Final = "events"
CONF_AREAS: Final = "areas"
CONF_LAST_AREA: Final = "lastArea"
CONF_LAST_DEVICE: Final = "lastDevice"
CONF_PUBLIC_HOLIDAYS: Final = "publicHolidays"
CONF_PUBLIC_HOLIDAY_SOURCE: Final = "publicHolInstance"
CONF_PUBLIC_HOLIDAY_SOURCE_TOMORROW: Final = "publicHolInstanceTomorrow"
CONF_PUBLIC_HOLIDAY_INVERT: Final = "publicHolInvert"
CONF_SCHOOLFREE: Final = "schoolfree"
CONF_SCHOOLFREE_SOURCE: Final = "schoolfreeInstance"
CONF_SCHOOLFREE_SOURCE_TOMORROW: Final = "schoolfreeInstanceTomorrow"

# Domains whose entities can be driven as a shutter
LEVEL_DOMAINS: Final = ("cover", "number", "input_number")

# Default values of all settings
DEFAULT_CONFIG: Final[dict[str, Any]] = {
    "UseAstro": True,
    "publicHolidays": True,
    "publicHolInstance": "",
    "HolidayDP": "",
    "schoolfreeDP": "",
    "UseSunMode": True,
    "currentShutterState": False,
    "currentShutterStateTime": 60,
    "blockManuMode": False,
    "shutterStateRound": 1,
    "satIsWeek": False,
    "W_shutterDownLiving": "22:00",
    "W_shutterUpLivingMin": "05:00",
    "W_shutterUpLivingMax": "06:00",
    "WE_shutterDownLiving": "22:00",
    "WE_shutterUpLivingMin": "05:00",
    "WE_shutterUpLivingMax": "06:00",
    "driveDelayUpLiving": 10,
    "driveHeightUpLiving": 100,
    "driveHeightDownLiving": 0,
    "triggerAutoLiving": "",
    "livingAutomatic": "livingSunriseSunset",
    "W_shutterUpSleepMax": "06:30",
    "W_shutterUpSleepMin": "06:00",
    "W_shutterDownSleep": "20:00",
    "WE_shutterUpSleepMax": "06:30",
    "WE_shutterUpSleepMin": "06:00",
    "WE_shutterDownSleep": "21:00",
    "driveDelayUpSleep": 10,
    "driveHeightUpSleep": 100,
    "driveHeightDownSleep": 0,
    "triggerAutoSleep": "",
    "sleepAutomatic": "sleepSunriseSunset",
    "W_shutterUpChildrenMax": "06:30",
    "W_shutterUpChildrenMin": "06:00",
    "W_shutterDownChildren": "20:00",
    "WE_shutterUpChildrenMax": "06:30",
    "WE_shutterUpChildrenMin": "06:00",
    "WE_shutterDownChildren": "21:00",
    "driveDelayUpChildren": 10,
    "driveHeightUpChildren": 100,
    "driveHeightDownChildren": 0,
    "triggerAutoChildren": "",
    "childrenAutomatic": "childrenSunriseSunset",
    "astroDelayUp": 30,
    "longitude": "",
    "latitude": "",
    "astroDelayDown": 30,
    "driveHeightUpAstro": 100,
    "driveHeightDownAstro": 0,
    "driveDelayUpAstro": 10,
    "sleepEnum": "",
    "livingEnum": "",
    "livingEnumAuto": "",
    "sleepEnumAuto": "",
    "sunMonthStart": 5,
    "sunMonthEnd": 9,
    "sun_shutterUp": "19:00",
    "sun_shutterDown": "10:00",
    "sunProtecEnum": "",
    "driveHeightSun": 30,
    "sunProtEndElevation": 10,
    "LateAllDown": False,
    "LateAllDownTime": "22:15",
    "SummerStart": "01.03.",
    "SummerEnd": "30.09.",
    "XMasStart": "01.12.",
    "XMasEnd": "06.01.",
    "useXmasLevel": False,
    "betweenPosition": False,
    "noGoTime": 0,
    "betweenPositionTime": "22:00",
    "schoolfree": False,
    "schoolfreeSleepArea": False,
    "schoolfreeLivingArea": False,
    "schoolfreeChildrenArea": True,
    "schoolfreeInstance": "",
    "lightsensorDown": 400,
    "lightsensorDownTime": "16:00",
    "lightsensorUp": 500,
    "lightsensorUpTime": "05:00",
    "lightsensorUpDown": "",
    "alarmWind1Level": 100,
    "alarmWind2Level": 100,
    "alarmRainLevel": 100,
    "alarmFrostLevel": 80,
    "alarmFireLevel": 100,
    "alarmWind1": "",
    "alarmWind2": "",
    "alarmRain": "",
    "alarmFrost": "",
    "alarmFire": "",
    "heatProtection": False,
    "events": [],
    # additional settings for Home Assistant
    "publicHolInstanceTomorrow": "",
    "publicHolInvert": False,
    "schoolfreeInstanceTomorrow": "",
    # names of the base areas (empty: the translated default name) and own areas, see DEFAULT_AREA
    "nameLiving": "",
    "nameSleep": "",
    "nameChildren": "",
    # icons of the base areas (empty: the default icon), only used by the panel
    "iconLiving": "",
    "iconSleep": "",
    "iconChildren": "",
    "areas": [],
    # highest number an own area ever had: a new area must not inherit the entities of a deleted one
    "lastArea": 0,
    # the same for the ids of the devices
    "lastDevice": 0,
    # entity that pauses the automatic of all devices; make up for missed drives at the end of the pause
    "pauseEntity": "",
    "pauseCatchUp": False,
    # latest opening by the light sensor (empty: none)
    "lightsensorUpMax": "",
    # earliest closing of the base areas (empty: none)
    "W_shutterDownLivingMin": "",
    "WE_shutterDownLivingMin": "",
    "W_shutterDownSleepMin": "",
    "WE_shutterDownSleepMin": "",
    "W_shutterDownChildrenMin": "",
    "WE_shutterDownChildrenMin": "",
    # make up for the last drive that was missed while the integration was not running
    "catchUp": False,
    # entry in the logbook of the cover for every movement
    "logbook": False,
}

# A new own area. The id ("area1") never changes, the name can.
DEFAULT_AREA: Final[dict[str, Any]] = {
    "id": "",
    "name": "",
    "icon": "",
    "automatic": "SunriseSunset",
    "W_shutterUpMin": "06:00",
    "W_shutterUpMax": "06:30",
    "W_shutterDown": "20:00",
    "WE_shutterUpMin": "06:00",
    "WE_shutterUpMax": "06:30",
    "WE_shutterDown": "21:00",
    "driveDelayUp": 10,
    "triggerAuto": "",
    "schoolfree": False,
    # earliest closing (empty: none)
    "W_shutterDownMin": "",
    "WE_shutterDownMin": "",
}
MAX_AREAS: Final = 20
MAX_AREA_NAME: Final = 50
MAX_ICON: Final = 100

# Values of typeUp and typeDown besides the areas
UP_TYPES: Final = ("off", "sunrise", "goldenhour End", "lightsensor", "manual-only")
DOWN_TYPES: Final = ("off", "sunset", "elevation", "goldenhour", "lightsensor", "manual-only")

# A new shutter, as the "add shutter" button of the original creates it. Numbers are stored as strings on
# purpose: the logic relies on it ("0" is a value, an empty string is a missing value).
DEFAULT_SHUTTER: Final[dict[str, Any]] = {
    # never changes, unlike the name and the entity: "device1", given by the backend
    "id": "",
    "enabled": True,
    "shutterName": "",
    "name": "",
    "triggerID": "",
    "triggerState": "none",
    "triggerStateTilted": "none",
    "typeUp": "sunrise",
    "typeDown": "sunset",
    # area for drives that do not follow an area: only groups the device (overview, buttons), empty: none
    "area": "",
    "heightUp": "100",
    "heightDown": "0",
    "triggerDrive": "100",
    "triggerDriveTildet": "50",
    "triggerChange": "off",
    "elevation": "8",
    "type": "in- & outside temperature and direction",
    "heightDownSun": "30",
    "direction": "120",
    "directionRange": "50",
    "tempInside": "23",
    "tempSensor": "",
    "outsideTempSensor": "",
    "tempOutside": "23",
    "lightSensor": "",
    "valueLight": "15",
    "autoDrive": "off",
    "hysteresisOutside": "5",
    "hysteresisInside": "5",
    "hysteresisLight": "5",
    "XmasLevel": "0",
    "betweenPositionLevel": "50",
    "trigDelyUp": "0",
    "trigDelyDown": "0",
    "sunProtectEndDely": "0",
    "tempHeatProtection": "30",
    "LateDown": True,
    "inSummerNotDown": False,
    "KeepSunProtect": True,
    "heatProtection": False,
    "driveAfterClose": True,
    "useXmasLevel": True,
    "betweenPosition": False,
    "useOpenWindowLevel": False,
    "enableAlarmWind1": False,
    "enableAlarmWind2": False,
    "enableAlarmRain": False,
    "enableAlarmFrost": False,
    "enableAlarmFire": False,
    "ignoreTriggerAutoState": False,
    # "shutter", "blind" (a shutter with slats) or "awning"; the following settings are only used for an awning
    "deviceType": "shutter",
    # position during all alarms, empty: "heightUp", the retracted awning
    "awningRetracted": "",
    # empty: the tilt of the entity of the awning
    "awningTiltEntity": "",
    "awningTiltMiddle": "50",
    # tilt after the travel, empty: middle position
    "awningTiltUp": "",
    "awningTiltDown": "",
    "awningTiltSun": "",
    # longest time for tilting and for a complete travel in seconds
    "awningTiltWait": "30",
    "awningTravelTime": "120",
    # minutes after an alarm in which the sun protection does not extend the awning (gusts)
    "awningAlarmHold": "15",
    # difference between the requested and the reported position that still counts as reached
    "tolerance": "2",
    # additional conditions of the sun protection
    "sunConditionEntity": "",
    "sunElevationMin": "",
    "sunElevationMax": "",
    # minutes for which all conditions have to be met
    "sunProtectStartDely": "0",
    "neverRaiseOnClose": False,
    "pauseEntity": "",
    "sleepEntity": "",
    "closeLockEntity": "",
    # second window contact and its state that means "tilted"
    "triggerIDTilted": "",
    "triggerTiltedState": "on",
    # manual mode: schedules do not move the shutter; end after some minutes (0: never)
    "manualHoldsUp": False,
    "manualHoldsDown": False,
    "manualEnd": "0",
    # only for a blind. Entity of the slats, empty: the tilt of the cover itself
    "blindTiltEntity": "",
    # tilt of the slats after the travel, empty: they are not touched. Closed by a schedule, frost or a button, opened
    # (also by an alarm), sun protection, position for the window
    "blindTiltDown": "0",
    "blindTiltUp": "",
    "blindTiltSun": "50",
    "blindTiltVent": "",
    # longest time to wait for the end of the travel in seconds
    "blindTiltWait": "60",
}

DEVICE_TYPES: Final = ("shutter", "blind", "awning")

# Entity ids of a shutter row; a missing one reads as "not configured"
SHUTTER_ENTITY_FIELDS: Final = (
    "name",
    "triggerID",
    "tempSensor",
    "outsideTempSensor",
    "lightSensor",
    "awningTiltEntity",
    "blindTiltEntity",
    "sunConditionEntity",
    "pauseEntity",
    "sleepEntity",
    "closeLockEntity",
    "triggerIDTilted",
)

# States of the window contact that mean "closed" and "tilted", as Home Assistant states ("none": not configured)
CONTACT_STATE_FIELDS: Final = ("triggerState", "triggerStateTilted")
# Fields of the window contact that the copy for the core changes, see settings.runtime_config()
CONTACT_FIELDS: Final = ("triggerID", *CONTACT_STATE_FIELDS)

# Fields the running core stores in the shutter rows. They never belong into the stored configuration.
RUNTIME_FIELDS: Final = frozenset(
    {
        "currentAction",
        "currentHeight",
        "oldHeight",
        "firstCompleteUp",
        "triggerHeight",
        "triggerAction",
        "sunProtectEndtimerid",
        "alarmTriggerAction",
        "alarmTriggerLevel",
        "lastAutoAction",
        "awningHoldUntil",
        "awningPending",
        "dueAction",
        "dueLevel",
        "dueTime",
        "dueMissed",
        "manualSince",
    }
)
