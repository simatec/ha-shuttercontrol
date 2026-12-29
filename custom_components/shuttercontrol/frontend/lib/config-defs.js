/**
 * Description of the complete configuration: the settings of the areas, the general settings and the settings of a
 * single shutter.
 *
 * Field: {
 *   attr, label, type      attr can be the path of a setting of an own area, see areas.js
 *                          label is a translation key or a function (t, config) => text
 *   area                   the area this setting belongs to
 *   options (array or function of the configuration), step, unit, kind (entities), help,
 *   min, max               recommended range, other values cause a warning
 *   limits                 allowed range [min, max], the backend rejects other values
 *   coverMax               highest allowed value if the shutter is a cover, other entities have their own range
 *   visible(data)          the field is only shown if this returns true
 *   unitOf                 (number) setting with the sensor, the value has the unit of it
 *   awning, blind          properties that are different for a device of this type, see shownField()
 *   tilt                   (number) tilt of an awning or of slats: 0..100 unless a number entity (`unitOf`) with an own
 *                          range sets it
 *   warning(states, data)  (entity) translation key of a hint about the entity, `watches` are the settings it depends on
 *   optional               (time) may stay empty
 *   notAfter, after        (time) attr of the time this one must not be later than or must be later than
 *   problem(value, data, config)  additional check of a valid value, same result as checkField()
 *   strict                 (select) only the values of the options are allowed
 *   globalDefault          empty value = value of this global setting (shown as hint)
 *   check()                own check instead of checkField()
 * }
 */
import { areaText, areaTypes, checkAreaName, getAreas, getSetting, isSunProtectOnly, usesAssignedArea } from './areas.js';
import { isTrue, toStr } from './dom.js';
import { canTilt, contactDefaults, isEntityId, tiltedDefault } from './ha.js';

const option = (value, label = value) => ({ value, label });

export const isAwning = shutter => shutter?.deviceType === 'awning';
/** Venetian blind: a shutter with slats */
export const isBlind = shutter => shutter?.deviceType === 'blind';

/** The field with the texts for the type of the device */
export const shownField = (field, data) => {
    const own = isAwning(data) ? field.awning : isBlind(data) ? field.blind : null;
    return own ? { ...field, ...own } : field;
};

/** Label of the entity of a device */
export const ENTITY_LABEL = { label: 'Object-ID shutter', awning: { label: 'Entity of the awning' }, blind: { label: 'Entity of the blind' } };

const isEmpty = value => value === undefined || value === null || value === '';

/** Label of an option that contains the name of an area */
const areaLabel = (area, kind) => (t, config) => areaText(t, config, area, kind);

/** Text of a label: a translation key or a function */
export const labelText = (t, label, config) => (typeof label === 'function' ? label(t, config) : t(label));

/* ------------------------------------------------------------------ general settings and areas */

/** The times of an area: one row per entry, one column per entry of TIME_COLUMNS */
export const TIME_COLUMNS = [
    { prefix: 'W', title: 'Working week' },
    { prefix: 'WE', title: 'Weekend' },
];
export const TIME_ROWS = [
    // with fixed times there is only one time to open
    { key: 'shutterUpMin', title: () => 'Open at the earliest', visible: onlyTime => !onlyTime },
    { key: 'shutterUpMax', title: onlyTime => (onlyTime ? 'Open' : 'Open at the latest') },
    // a fixed time to close needs no limit, but the backend does not accept a wrong value there either
    { key: 'shutterDownMin', title: () => 'Close at the earliest', visible: onlyTime => !onlyTime, optional: true, notAfter: 'shutterDown' },
    { key: 'shutterDown', title: onlyTime => (onlyTime ? 'Close' : 'Close at the latest') },
];

/** The shutters of an area only follow the times, not the sun */
export const isOnlyTime = (config, area) => getSetting(config, area.attrs.automatic) === area.modes.Time;

/** A wrong value of a field that is hidden is shown, so the user decides about it */
const shownIfWrong = field => ({
    ...field,
    visible: config => field.visible(config) || !!checkField(field, getSetting(config, field.attr), config)?.blocking,
});

/** Settings that only concern the drive times: not used by an area without them, only shown there if wrong */
const scheduleOnly = (area, field) => ({
    ...field,
    visible: config =>
        isSunProtectOnly(config, area)
            ? !!checkField(field, getSetting(config, field.attr), config)?.blocking
            : !field.visible || field.visible(config),
});

/** Settings of one area. The times have the property `row`, they are shown in a table. */
export function areaFields(area) {
    const { attrs, modes } = area;
    return [
        {
            attr: attrs.name,
            label: 'Name',
            type: 'areaName',
            area,
            help: area.own ? undefined : 'Empty: default name',
        },
        { attr: attrs.icon, label: 'Icon', type: 'icon', area },
        {
            attr: attrs.automatic,
            label: 'Type of automatic control',
            type: 'select',
            area,
            options: [
                option(modes.Time, 'Only by time'),
                option(modes.SunriseSunset, 'Sunrise and sunset'),
                option(modes.GoldenHour, 'Golden hour'),
                option(modes.SunProtect, 'Only sun protection (no drive times)'),
            ],
        },
        ...TIME_ROWS.flatMap(row =>
            TIME_COLUMNS.map(column => ({
                attr: attrs[`${column.prefix}_${row.key}`],
                label: (t, config) => `${t(row.title(isOnlyTime(config, area)))} (${t(column.title)})`,
                type: 'time',
                area,
                row,
                optional: row.optional,
                notAfter: row.notAfter && attrs[`${column.prefix}_${row.notAfter}`],
                visible: row.visible && (config => row.visible(isOnlyTime(config, area))),
            })).map(field => scheduleOnly(area, row.notAfter ? shownIfWrong(field) : field)),
        ),
        // the delay of the living area is also used by the buttons and the late closing
        ...[
            {
                attr: attrs.driveDelayUp,
                label: 'Time delay for driving the shutters (seconds)',
                type: 'number',
                unit: 's',
                area,
                limits: [0, Infinity],
            },
        ].map(field => (area.id === 'living' ? field : scheduleOnly(area, field))),
        scheduleOnly(area, { attr: attrs.schoolfree, label: 'Use school holidays', type: 'checkbox', area }),
        scheduleOnly(area, {
            attr: attrs.triggerAuto,
            label: 'Entity that turns the automatic on and off',
            type: 'entity',
            kind: 'boolean',
            area,
        }),
    ];
}

const dateField = attr => ({ attr, label: attr, type: 'date', help: 'Format: DD.MM.' });
const alarmFields = (name, levelLabel, idLabel) => [
    { attr: `alarm${name}`, label: idLabel, type: 'entity', kind: 'boolean' },
    { attr: `alarm${name}Level`, label: levelLabel, type: 'number', max: 100, limits: [0, Infinity], unit: '%', help: 'alarm level help' },
];

/** Cards of the page "Settings", the most important ones first */
export const SETTINGS_SECTIONS = [
    {
        id: '_astro',
        icon: 'weather-sunset',
        title: 'Astro settings',
        fields: [
            { attr: 'astroDelayUp', label: 'Time delay for Driving up (minutes)', type: 'number', unit: 'min' },
            { attr: 'astroDelayDown', label: 'Time delay for Driving down (minutes)', type: 'number', unit: 'min' },
            {
                attr: 'driveDelayUpAstro',
                label: 'Time delay for driving the shutters (seconds)',
                type: 'number',
                unit: 's',
                limits: [0, Infinity],
            },
            {
                attr: 'sunProtEndElevation',
                label: 'Sun Protect End with Elevation',
                type: 'number',
                step: 0.1,
                unit: '°',
            },
        ],
    },
    {
        id: '_lightsensor',
        icon: 'brightness-5',
        title: 'lightsensor settings',
        fields: [
            {
                attr: 'lightsensorDown',
                label: 'Brightness value for down with lightsensor',
                help: 'Default for new shutters and for shutters without own value',
                type: 'number',
                unit: 'lux',
                unitOf: 'lightsensorUpDown',
            },
            {
                attr: 'lightsensorUp',
                label: 'Brightness value for up with lightsensor',
                help: 'Default for new shutters and for shutters without own value',
                type: 'number',
                unit: 'lux',
                unitOf: 'lightsensorUpDown',
            },
            { type: 'brightnessApply', attr: '_lightsensorApply' },
            {
                attr: 'lightsensorUpTime',
                label: 'earliest time for opening with light sensor',
                type: 'time',
            },
            {
                attr: 'lightsensorUpMax',
                label: 'Open at the latest',
                type: 'time',
                optional: true,
                after: 'lightsensorUpTime',
                help: 'light latest help',
            },
            { attr: 'lightsensorDownTime', label: 'earliest time for closing with light sensor', type: 'time' },
            {
                attr: 'lightsensorUpDown',
                label: 'Object ID for Lightsensor',
                type: 'entity',
                kind: 'light',
            },
        ],
    },
    {
        id: '_holiday',
        icon: 'beach',
        title: 'holiday settings',
        fields: [
            { attr: 'publicHolidays', label: 'Use public holidays', type: 'checkbox' },
            {
                attr: 'publicHolInstance',
                label: 'public holidays Instance',
                type: 'entity',
                kind: 'boolean',
                help: 'holiday entity help',
                visible: data => isTrue(data.publicHolidays),
            },
            {
                attr: 'publicHolInstanceTomorrow',
                label: 'public holidays tomorrow',
                type: 'entity',
                kind: 'boolean',
                help: 'tomorrow entity help',
                visible: data => isTrue(data.publicHolidays),
            },
            {
                attr: 'publicHolInvert',
                label: 'public holidays invert',
                type: 'checkbox',
                visible: data => isTrue(data.publicHolidays),
            },
            {
                attr: 'HolidayDP',
                label: 'Object ID for holiday today',
                type: 'entity',
                kind: 'boolean',
            },
        ],
    },
    {
        id: '_schoolfree',
        icon: 'school',
        title: 'schoolfree settings',
        fields: [
            { attr: 'schoolfree', label: 'Use the Schoolfree adapter', type: 'checkbox' },
            {
                attr: 'schoolfreeInstance',
                label: 'schoolfree Instance',
                type: 'entity',
                kind: 'boolean',
                help: 'schoolfree entity help',
                visible: data => isTrue(data.schoolfree),
            },
            {
                attr: 'schoolfreeInstanceTomorrow',
                label: 'schoolfree tomorrow',
                type: 'entity',
                kind: 'boolean',
                help: 'tomorrow entity help',
                visible: data => isTrue(data.schoolfree),
            },
            {
                attr: 'schoolfreeDP',
                label: 'Object ID to activate / deactivate the school holidays',
                type: 'entity',
                kind: 'boolean',
                visible: data => !isTrue(data.schoolfree),
            },
        ],
    },
    {
        id: '_special',
        icon: 'clock-outline',
        title: 'Special times',
        fields: [
            {
                attr: 'LateAllDown',
                label: 'close certain shutters later (the individual shutters must be activated in the shutter settings)',
                type: 'checkbox',
            },
            {
                attr: 'LateAllDownTime',
                label: 'Time at which the roller shutters configured for this should close late',
                type: 'time',
                visible: data => isTrue(data.LateAllDown),
            },
            {
                attr: 'betweenPositionTime',
                label: 'Time to completely close the shutters from the intermediate position',
                type: 'time',
            },
            {
                attr: 'noGoTime',
                label: 'Time left to detect second sleep (minutes)',
                type: 'number',
                unit: 'min',
                limits: [0, Infinity],
            },
            { attr: 'satIsWeek', label: 'Saturday is working week', type: 'checkbox' },
        ],
    },
    { id: '_summer', icon: 'weather-sunny', title: 'summer settings', fields: [dateField('SummerStart'), dateField('SummerEnd')] },
    { id: '_xmas', icon: 'pine-tree', title: 'xmas settings', fields: [dateField('XMasStart'), dateField('XMasEnd')] },
    {
        id: '_alarm',
        icon: 'bell-alert-outline',
        title: 'Alarm Settings',
        fields: [
            ...alarmFields('Wind1', 'Alarm Wind 1 Level', 'Object ID of alarm wind 1'),
            ...alarmFields('Wind2', 'Alarm Wind 2 Level', 'Object ID of alarm wind 2'),
            ...alarmFields('Rain', 'Alarm Rain Level', 'Object ID of alarm Rain'),
            ...alarmFields('Frost', 'Alarm Frost Level', 'Object ID of alarm Frost'),
            ...alarmFields('Fire', 'Alarm Fire Level', 'Object ID of alarm Fire'),
        ],
    },
    {
        id: '_pause',
        icon: 'pause',
        title: 'Pause and restart',
        fields: [
            { attr: 'pauseEntity', label: 'Entity for the pause', type: 'entity', kind: 'boolean', help: 'pause all help' },
            { attr: 'pauseCatchUp', label: 'Make up for missed drives after the pause', type: 'checkbox', help: 'pause catch up help' },
            { attr: 'catchUp', label: 'Make up for missed drives after a restart', type: 'checkbox', help: 'catch up help' },
        ],
    },
    {
        id: '_extraSettings',
        icon: 'tune',
        title: 'Extra Settings',
        fields: [
            { attr: 'currentShutterState', label: 'check current Shutter State', type: 'checkbox' },
            {
                attr: 'currentShutterStateTime',
                label: 'Waiting time for checking the shutter status (seconds)',
                type: 'number',
                unit: 's',
                limits: [0, Infinity],
                visible: data => isTrue(data.currentShutterState),
            },
            {
                attr: 'blockManuMode',
                label: 'Blocking the Manu mode for known shutter heights',
                type: 'checkbox',
            },
            {
                attr: 'shutterStateRound',
                label: 'Rounding up or down the current shutter heights',
                type: 'select',
                options: [option(1, 'off'), option(5, 'on 5s rounds'), option(10, 'on 10s rounds')],
            },
            { attr: 'logbook', label: 'Write drives to the logbook', type: 'checkbox', help: 'logbook help' },
        ],
    },
    {
        id: '_location',
        icon: 'map-marker',
        title: 'Location',
        fields: [
            { attr: 'latitude', label: 'latitude', type: 'coordinate', limit: 90 },
            { attr: 'longitude', label: 'longitude', type: 'coordinate', limit: 180 },
            { type: 'position', attr: '_position' },
        ],
    },
];

/** All fields of the areas and the general settings that hold a value */
export const settingsFields = config =>
    [...getAreas(config).flatMap(areaFields), ...SETTINGS_SECTIONS.flatMap(section => section.fields)].filter(
        field => !field.attr.startsWith('_'),
    );

/** Settings that older backups do not contain */
export const EXTRA_KEYS = {
    lastArea: 0,
    lastDevice: 0,
    publicHolInstanceTomorrow: '',
    schoolfreeInstanceTomorrow: '',
    publicHolInvert: false,
    nameLiving: '',
    nameSleep: '',
    nameChildren: '',
    iconLiving: '',
    iconSleep: '',
    iconChildren: '',
    areas: [],
    ...Object.fromEntries(['Living', 'Sleep', 'Children'].flatMap(token => [`W_shutterDown${token}Min`, `WE_shutterDown${token}Min`]).map(key => [key, ''])),
    lightsensorUpMax: '',
    pauseEntity: '',
    pauseCatchUp: false,
    catchUp: false,
    logbook: false,
};

/* ------------------------------------------------------------------ settings of a shutter */

/** Fields, which are only used by the backend at runtime. They are neither shown nor saved. */
export const RUNTIME_FIELDS = [
    'currentAction',
    'currentHeight',
    'oldHeight',
    'firstCompleteUp',
    'triggerHeight',
    'triggerAction',
    'sunProtectEndtimerid',
    'alarmTriggerAction',
    'alarmTriggerLevel',
    'lastAutoAction',
    'awningHoldUntil',
    'awningPending',
    'dueAction',
    'dueLevel',
    'dueTime',
    'dueMissed',
    'manualSince',
];

/**
 * Default values of a new shutter. The numbers are strings: the backend relies
 * on that in some places (a height of `'0'` is truthy, a height of `0` is not).
 */
export function getNewShutter(shutterName, config = {}) {
    return {
        // permanent id, given by the backend when it is saved
        id: '',
        enabled: true,
        shutterName,
        name: '',
        triggerID: '',
        triggerState: 'none',
        triggerStateTilted: 'none',
        triggerIDTilted: '',
        triggerTiltedState: 'on',
        typeUp: 'sunrise',
        typeDown: 'sunset',
        area: '',
        heightUp: '100',
        heightDown: '0',
        triggerDrive: '100',
        triggerDriveTildet: '50',
        triggerChange: 'off',
        elevation: '8',
        type: 'in- & outside temperature and direction',
        heightDownSun: '30',
        direction: '120',
        directionRange: '50',
        tempInside: '23',
        tempSensor: '',
        outsideTempSensor: '',
        tempOutside: '23',
        lightSensor: '',
        valueLight: '15',
        autoDrive: 'off',
        hysteresisOutside: '5',
        hysteresisInside: '5',
        hysteresisLight: '5',
        XmasLevel: '0',
        betweenPositionLevel: '50',
        trigDelyUp: '0',
        trigDelyDown: '0',
        sunProtectEndDely: '0',
        sunProtectStartDely: '0',
        sunConditionEntity: '',
        sunElevationMin: '',
        sunElevationMax: '',
        tempHeatProtection: '30',
        LateDown: true,
        inSummerNotDown: false,
        KeepSunProtect: true,
        heatProtection: false,
        driveAfterClose: true,
        useXmasLevel: true,
        betweenPosition: false,
        useOpenWindowLevel: false,
        enableAlarmWind1: false,
        enableAlarmWind2: false,
        enableAlarmRain: false,
        enableAlarmFrost: false,
        enableAlarmFire: false,
        ignoreTriggerAutoState: false,
        neverRaiseOnClose: false,
        tolerance: '2',
        manualHoldsUp: false,
        manualHoldsDown: false,
        manualEnd: '0',
        pauseEntity: '',
        sleepEntity: '',
        closeLockEntity: '',
        deviceType: 'shutter',
        awningRetracted: '',
        awningTiltEntity: '',
        awningTiltMiddle: '50',
        awningTiltUp: '',
        awningTiltDown: '',
        awningTiltSun: '',
        awningTiltWait: '30',
        awningTravelTime: '120',
        awningAlarmHold: '15',
        // slats of a venetian blind, empty: they are not tilted
        blindTiltEntity: '',
        blindTiltDown: '0',
        blindTiltUp: '',
        blindTiltSun: '50',
        blindTiltVent: '',
        blindTiltWait: '60',
        // empty: the global value is used
        lightValueDown: toStr(config.lightsensorDown ?? ''),
        lightValueUp: toStr(config.lightsensorUp ?? ''),
    };
}

/** Values of an awning, the ones of a shutter would extend it at night or in a storm */
const AWNING_VALUES = {
    heightUp: '0',
    heightDown: '0',
    heightDownSun: '100',
    triggerDrive: '0',
    triggerDriveTildet: '0',
    // an open terrace door must not prevent the retraction
    autoDrive: 'upDown',
    KeepSunProtect: false,
    heatProtection: false,
    useXmasLevel: false,
    inSummerNotDown: false,
    betweenPosition: false,
    useOpenWindowLevel: false,
    enableAlarmWind1: true,
    enableAlarmWind2: true,
    enableAlarmRain: true,
    enableAlarmFrost: true,
};

/** Tilting changes the reported position of a blind a little */
const BLIND_TOLERANCE = '3';

/**
 * Changes of a shutter that gets another type. A shutter and a blind only differ in the slats, so everything else is
 * kept between these two.
 *
 * @param {string} deviceType the new type
 * @param {object} current the shutter with its old type
 * @param {string} [tolerance] value to go back to
 */
export function deviceTypeChanges(deviceType, current, tolerance) {
    const template = getNewShutter('');
    const changes = { deviceType };
    if (deviceType === 'awning') {
        Object.assign(changes, AWNING_VALUES);
    } else if (isAwning(current)) {
        Object.assign(changes, Object.fromEntries(Object.keys(AWNING_VALUES).map(key => [key, template[key]])));
    }
    // only the default value follows the type
    const value = toStr(current.tolerance ?? template.tolerance);
    if (deviceType === 'blind' && value === template.tolerance) {
        changes.tolerance = BLIND_TOLERANCE;
    } else if (deviceType !== 'blind' && isBlind(current) && value === BLIND_TOLERANCE) {
        changes.tolerance = tolerance ?? template.tolerance;
    }
    return changes;
}

const areaOptions = config => [
    option('off'),
    ...areaTypes(config).map(([value, area, kind]) => option(value, areaLabel(area, kind))),
];

export const typeDownOptions = config => [
    ...areaOptions(config),
    option('sunset'),
    option('elevation'),
    option('goldenhour'),
    option('lightsensor'),
    option('manual-only'),
];

export const typeUpOptions = config => [
    ...areaOptions(config),
    option('sunrise'),
    option('goldenhour End'),
    option('lightsensor'),
    option('manual-only'),
];

/** Areas a device can be assigned to */
const assignedAreaOptions = config => [
    option('', 'Without an area'),
    ...getAreas(config).map(area => option(area.id, areaLabel(area, 'name'))),
];

const DRIVE_OPTIONS = [
    option('off'),
    option('onlyUp', 'only up'),
    option('onlyDown', 'only Down'),
    option('upDown', 'up and down'),
];

const SUN_TYPE_OPTIONS = [
    option('off'),
    option('in- & outside temperature', 'in and outside temperature'),
    option('only direction'),
    option('in- & outside temperature and direction', 'in and outside temperature and direction'),
    option('outside temperature and direction'),
    option('only outside temperature'),
    option('only inside temperature'),
];

const select = (attr, label, options, extra) => ({ attr, label, type: 'select', options, ...extra });
const number = (attr, label, min, max, extra) => ({ attr, label, type: 'number', min, max, asString: true, ...extra });
const percent = (attr, label, extra) => number(attr, label, 0, 100, { unit: '%', ...extra });
const level = (attr, label, extra) => percent(attr, label, { limits: [0, Infinity], coverMax: 100, ...extra });
const checkbox = (attr, label, extra) => ({ attr, label, type: 'checkbox', ...extra });
const entity = (attr, label, kind, extra) => ({ attr, label, type: 'entity', kind, ...extra });

const tilt = (attr, label, extra) => number(attr, label, undefined, undefined, { tilt: true, unitOf: 'awningTiltEntity', unit: '%', ...extra });
const slats = (attr, label, help) => tilt(attr, label, { unitOf: 'blindTiltEntity', help });
/** Settings that make no sense for an awning, the backend ignores them */
const isShutter = data => !isAwning(data);

export const DEVICE_TYPES = [option('shutter', 'Shutter'), option('blind', 'Venetian blind'), option('awning', 'Awning')];

const hasContact = data => !isEmpty(data.triggerID);
/** A contact of its own reports the tilted window */
export const hasTiltedContact = data => !isEmpty(data.triggerIDTilted);
const isTiltedKnown = data =>
    hasTiltedContact(data) || (hasContact(data) && !isEmpty(data.triggerStateTilted) && data.triggerStateTilted !== 'none');

/** Below and above these heights of the sun there is no sun protection, so there must be something in between */
function elevationProblem(value, data, config) {
    const own = parseNumber(data?.sunElevationMin);
    const lowest = Number.isFinite(own) ? own : parseNumber(config?.sunProtEndElevation);
    return parseNumber(value) <= lowest
        ? { key: 'Must be higher than the lowest elevation of the sun', value: lowest, blocking: Number.isFinite(own) }
        : null;
}

export const SHUTTER_TABS = [
    {
        id: 'main',
        label: 'main settings',
        icon: 'window-shutter',
        sections: [
            {
                title: 'Automatic',
                fields: [
                    select('typeUp', 'type up', typeUpOptions, { strict: true }),
                    select('typeDown', 'type down', typeDownOptions, { strict: true }),
                    select('area', 'Area', assignedAreaOptions, { strict: true, visible: usesAssignedArea, help: 'device area help' }),
                    number('lightValueUp', 'Brightness value for up with lightsensor', 0, 100000, {
                        step: 1,
                        unit: 'lux',
                        visible: data => data.typeUp === 'lightsensor',
                        globalDefault: 'lightsensorUp',
                    }),
                    number('lightValueDown', 'Brightness value for down with lightsensor', 0, 100000, {
                        step: 1,
                        unit: 'lux',
                        visible: data => data.typeDown === 'lightsensor',
                        globalDefault: 'lightsensorDown',
                    }),
                    level('heightUp', 'height up', {
                        help: 'position help',
                        awning: { label: 'Retracted position', help: 'awning position help' },
                    }),
                    level('heightDown', 'height down', {
                        awning: { label: 'Position when closing in the evening', help: 'awning closing help' },
                    }),
                    number('elevation', 'Elevation', -50, 100, { step: 0.1, unit: '°' }),
                ],
            },
            {
                title: 'Awning and tilt',
                fields: [
                    level('awningRetracted', 'Alarm position', { help: 'awning alarm help' }),
                    number('awningAlarmHold', 'Waiting time after an alarm', 0, 999, { unit: 'min', limits: [0, Infinity], help: 'alarm hold help' }),
                    entity('awningTiltEntity', 'Tilt entity', 'level', { help: 'tilt entity help' }),
                    tilt('awningTiltMiddle', 'Middle tilt', { help: 'middle tilt help' }),
                    tilt('awningTiltUp', 'Tilt after opening', { help: 'Empty: middle tilt' }),
                    tilt('awningTiltDown', 'Tilt after closing', { help: 'Empty: middle tilt' }),
                    tilt('awningTiltSun', 'Tilt in sun protection', { help: 'Empty: middle tilt' }),
                    number('awningTiltWait', 'Maximum time for tilting', 1, 600, { unit: 's', limits: [1, Infinity], help: 'tilt time help' }),
                    number('awningTravelTime', 'Maximum time for a complete travel', 1, 600, { unit: 's', limits: [1, Infinity], help: 'travel time help' }),
                ].map(field => ({ ...field, visible: isAwning })),
            },
            {
                title: 'Slats',
                fields: [
                    entity('blindTiltEntity', 'Slats entity', 'level', {
                        help: 'slats entity help',
                        watches: ['name'],
                        // a device without this feature drives like a shutter
                        warning: (states, data) => (isEmpty(data.blindTiltEntity) && states[data.name] && !canTilt(states[data.name]) ? 'no slats' : null),
                    }),
                    slats('blindTiltUp', 'Slats after opening', 'slats up help'),
                    slats('blindTiltDown', 'Slats after closing', 'slats down help'),
                    slats('blindTiltSun', 'Slats in sun protection', 'Empty: slats stay'),
                    slats('blindTiltVent', 'Slats with an open window', 'Empty: slats stay'),
                    number('blindTiltWait', 'Longest wait for the end of the travel', 1, 600, { unit: 's', limits: [1, Infinity], help: 'slats wait help' }),
                ].map(field => ({ ...field, visible: isBlind })),
            },
            {
                title: 'Window contact / trigger',
                fields: [
                    entity('triggerID', 'Trigger ID', 'contact', {
                        changes: (id, state, shutter) => ({
                            triggerID: id,
                            ...(id ? contactDefaults(id, state, shutter) : { triggerState: 'none', triggerStateTilted: 'none' }),
                        }),
                    }),
                    {
                        attr: 'triggerState',
                        label: 'State from Trigger',
                        type: 'contactState',
                        source: 'triggerID',
                        required: true,
                        visible: hasContact,
                    },
                    {
                        attr: 'triggerStateTilted',
                        label: 'State from Trigger Tilted',
                        type: 'contactState',
                        source: 'triggerID',
                        visible: data => hasContact(data) && !hasTiltedContact(data),
                    },
                    entity('triggerIDTilted', 'Second contact for tilted', 'contact', {
                        help: 'second contact help',
                        changes: (id, state) => ({ triggerIDTilted: id, triggerTiltedState: id ? tiltedDefault(id, state) : 'on' }),
                        problem: (value, data) => (value === data?.triggerID ? { key: 'same contact', blocking: true } : null),
                    }),
                    {
                        attr: 'triggerTiltedState',
                        label: 'State from Trigger Tilted',
                        type: 'contactState',
                        source: 'triggerIDTilted',
                        required: true,
                        missing: 'tilted state missing',
                        visible: hasTiltedContact,
                    },
                    select('triggerChange', 'Drive by Trigger', DRIVE_OPTIONS, {
                        awning: { label: 'Awning moves when the window / door status changes', help: 'awning window help' },
                        blind: { label: 'Blind moves when the window / door status changes' },
                    }),
                    select('autoDrive', 'Automatic operation when trigger deviation', DRIVE_OPTIONS, {
                        awning: { label: 'Automatic also with an open window or door' },
                    }),
                    entity('closeLockEntity', 'Entity that locks the closing', 'lock', { visible: isShutter, help: 'closing lock help' }),
                    level('triggerDrive', 'height for trigger'),
                    level('triggerDriveTildet', 'height for trigger tildet', {
                        visible: isTiltedKnown,
                    }),
                    checkbox(
                        'useOpenWindowLevel',
                        'Also use these heights when an automatic closes with an open or tilted window',
                        { visible: isShutter },
                    ),
                ],
            },
        ],
    },
    {
        id: 'sun',
        label: 'sun protection settings',
        icon: 'sun-angle',
        sections: [
            {
                title: 'sun protection settings',
                fields: [
                    select('type', 'Type of control', SUN_TYPE_OPTIONS),
                    level('heightDownSun', 'shutter height for sun protection (percent)', {
                        awning: { label: 'Extended position for sun protection', help: 'awning sun help' },
                    }),
                    number('direction', 'direction', 0, 400, { unit: '°', awning: { label: 'Compass direction of the awning' } }),
                    number('directionRange', '+/- range direction', 0, 400, { unit: '°' }),
                    number('sunElevationMin', 'Lowest elevation of the sun', -90, 90, {
                        step: 0.1,
                        unit: '°',
                        limits: [-90, 90],
                        globalDefault: 'sunProtEndElevation',
                        help: 'lowest elevation help',
                    }),
                    number('sunElevationMax', 'Highest elevation of the sun', -90, 90, {
                        step: 0.1,
                        unit: '°',
                        limits: [-90, 90],
                        help: 'highest elevation help',
                        problem: elevationProblem,
                    }),
                ],
            },
            {
                title: 'Outside temperature',
                fields: [
                    number('tempOutside', 'setpoint of the sun protection temperature', 0, 40, {
                        step: 0.1,
                        unitOf: 'outsideTempSensor',
                        unit: '°C',
                    }),
                    percent('hysteresisOutside', 'hysteresis Outsidetemperature (percent)', { step: 0.1 }),
                    entity(
                        'outsideTempSensor',
                        'Object ID Actual value of the sun protection temperature',
                        'temperature',
                    ),
                ],
            },
            {
                title: 'Light sensor',
                fields: [
                    number('valueLight', 'setpoint of the sun protection Lightsensor', 0, 20000, {
                        step: 1,
                        unitOf: 'lightSensor',
                        unit: 'lux',
                    }),
                    percent('hysteresisLight', 'hysteresis Lightsensor (percent)', { step: 0.1 }),
                    entity('lightSensor', 'Object ID of the sun protection Lightsensor', 'light'),
                ],
            },
            {
                title: 'Inside temperature',
                fields: [
                    number('tempInside', 'Temp Inside', 0, 40, { step: 0.1, unitOf: 'tempSensor', unit: '°C' }),
                    percent('hysteresisInside', 'hysteresis Insidetemperature (percent)', { step: 0.1 }),
                    entity('tempSensor', 'Object ID of the Inside Temperature', 'temperature'),
                ],
            },
            {
                title: 'More conditions',
                fields: [
                    entity('sunConditionEntity', 'Additional condition', 'boolean', { help: 'additional condition help' }),
                    number('sunProtectStartDely', 'Waiting time before the start', 0, 1440, { unit: 'min', limits: [0, Infinity], help: 'start delay help' }),
                ],
            },
        ],
    },
    {
        id: 'extra',
        label: 'Extra Settings',
        icon: 'tune',
        sections: [
            {
                title: 'Shutter config',
                fields: [
                    checkbox('LateDown', 'late_down', { awning: { label: 'late_down_awning' }, blind: { label: 'late_down_blind' } }),
                    checkbox('inSummerNotDown', 'inSummerNotDown', { visible: isShutter }),
                    checkbox('driveAfterClose', 'DriveAfterClose'),
                    checkbox('neverRaiseOnClose', 'Never move up when closing', { visible: isShutter, help: 'never raise help', blind: { help: 'blind never raise help' } }),
                ],
            },
            {
                title: 'xmas settings',
                fields: [
                    checkbox('useXmasLevel', 'useXmasLevel', { visible: isShutter }),
                    level('XmasLevel', 'XmasLevel', { visible: data => isShutter(data) && isTrue(data.useXmasLevel) }),
                ],
            },
            {
                title: 'sun protection settings',
                fields: [
                    checkbox('KeepSunProtect', 'KeepSunProtect', { awning: { label: 'Keep the awning extended until it closes' }, blind: { label: 'Keep the blind in sun protection' } }),
                    checkbox('heatProtection', 'Heat protection (completely close the roller shutter in the heat)', { visible: isShutter, blind: { label: 'Heat protection (completely close the blind in the heat)' } }),
                    number('sunProtectEndDely', 'sunProtectEndDely', 0, 999, { unit: 'min' }),
                    number(
                        'tempHeatProtection',
                        'Outdoor temperature upper limit for activating thermal protection',
                        0,
                        40,
                        {
                            step: 0.1,
                            unitOf: 'outsideTempSensor',
                            unit: '°C',
                            visible: data => isShutter(data) && isTrue(data.heatProtection),
                        },
                    ),
                ],
            },
            {
                title: 'status_Manu_Mode',
                fields: [
                    checkbox('manualHoldsUp', 'No automatic opening in manual mode', { awning: { help: 'awning manual hold help' } }),
                    checkbox('manualHoldsDown', 'No automatic closing in manual mode', { help: 'manual hold help' }),
                    number('manualEnd', 'End manual mode after', 0, 1440, { unit: 'min', limits: [0, Infinity], help: 'manual end help' }),
                ],
            },
            {
                title: 'Pause and sleep',
                awning: { title: 'Pause' },
                fields: [
                    entity('pauseEntity', 'Entity for the pause', 'boolean', { help: 'pause device help' }),
                    entity('sleepEntity', 'Entity for sleep', 'boolean', { visible: isShutter, help: 'sleep help' }),
                ],
            },
            {
                title: 'Extra Settings',
                fields: [
                    checkbox(
                        'ignoreTriggerAutoState',
                        'Ignore the status of autoUp and autoDown when opening the window',
                        { help: 'ignore auto help' },
                    ),
                    checkbox('betweenPosition', 'First move to an intermediate position and close later', { visible: isShutter }),
                    level('betweenPositionLevel', 'shutter height in the intermediate position', {
                        visible: data => isShutter(data) && isTrue(data.betweenPosition),
                    }),
                    number('trigDelyUp', 'trigDelyUp', 0, 999, { unit: 's' }),
                    number('trigDelyDown', 'trigDelyDown', 0, 999, { unit: 's' }),
                    number('tolerance', 'Tolerance of the reported position', 0, 20, { unit: '%', limits: [0, 100], visible: isShutter, help: 'tolerance help', blind: { help: 'blind tolerance help' } }),
                ],
            },
            {
                title: 'Alarm Settings',
                fields: [
                    checkbox('enableAlarmWind1', 'enableAlarmWind1'),
                    checkbox('enableAlarmWind2', 'enableAlarmWind2'),
                    checkbox('enableAlarmRain', 'enableAlarmRain'),
                    checkbox('enableAlarmFrost', 'enableAlarmFrost'),
                    checkbox('enableAlarmFire', 'enableAlarmFire'),
                ],
            },
        ],
    },
];

/** Fields of a shutter that hold an entity ID */
export const SHUTTER_ENTITY_FIELDS = [
    'name',
    'triggerID',
    'triggerIDTilted',
    'outsideTempSensor',
    'lightSensor',
    'tempSensor',
    'sunConditionEntity',
    'pauseEntity',
    'sleepEntity',
    'closeLockEntity',
    'awningTiltEntity',
    'blindTiltEntity',
];

/* ------------------------------------------------------------------ checks */

/** The part of the state ID, which belongs to a shutter - the same rule as in the backend */
export function deviceName(shutterName) {
    return String(shutterName).replace(/[.;, ]/g, '_');
}

/** Times are compared as text by the backend, so they need the leading zero: `5:00` -> `05:00` */
export function padTime(value) {
    const match = /^\s*(\d{1,2}):(\d{2})(:\d{2})?\s*$/.exec(toStr(value));
    return match ? `${match[1].padStart(2, '0')}:${match[2]}` : toStr(value);
}

const isTime = value => /^([01]?\d|2[0-3]):[0-5]\d$/.test(toStr(value));

/** Number of a stored value, a decimal comma is accepted */
export function parseNumber(value) {
    return typeof value === 'number' ? value : parseFloat(toStr(value).trim().replace(',', '.'));
}

/** Position of an awning during an alarm, `NaN` for an invalid value */
export const retractedLevel = shutter => parseNumber(toStr(shutter.awningRetracted) || toStr(shutter.heightUp) || '0');
export const extendedLevel = shutter => parseNumber(toStr(shutter.heightDownSun) || '100');
const isSamePosition = shutter => [retractedLevel(shutter), parseNumber(toStr(shutter.heightUp) || '0')].includes(extendedLevel(shutter));

/**
 * Checks the value of a field.
 *
 * @param {object} field description of the field
 * @param {any} value value to check
 * @param {object} [data] the settings the field belongs to, i.e. the shutter for the fields of a shutter
 * @param {object} [config] the complete configuration
 * @returns {{ key: string, value?: any, blocking: boolean } | null} translation key of the problem
 */
export function checkField(field, value, data, config = data) {
    if (field.check) {
        return field.check();
    }
    switch (field.type) {
        case 'areaName': {
            const key = checkAreaName(config, field.area);
            return key && { key, blocking: true };
        }
        case 'select': {
            // e.g. the area of the shutter does not exist
            const valid = !field.strict || field.options(config).some(opt => opt.value === toStr(value));
            return valid ? null : { key: 'Please select a value', blocking: true };
        }
        case 'number': {
            if (field.attr === 'heightDownSun' && isAwning(data) && isSamePosition(data)) {
                return { key: 'Retracted and extended must be different positions', blocking: true };
            }
            if (field.attr === 'heightDown' && isAwning(data) && parseNumber(toStr(value) || '0') === extendedLevel(data) && !isSamePosition(data)) {
                return { key: 'The awning stays extended at night', blocking: false };
            }
            if (isEmpty(value)) {
                // the numbers of a shutter may be empty, the global ones not
                return field.asString ? null : { key: 'Invalid number', blocking: true };
            }
            const num = parseNumber(value);
            if (!Number.isFinite(num)) {
                return { key: 'Invalid number', blocking: true };
            }
            if (field.limits && num < field.limits[0]) {
                return { key: 'Allowed minimum', value: field.limits[0], blocking: true };
            }
            if (field.limits && num > field.limits[1]) {
                return { key: 'Allowed maximum', value: field.limits[1], blocking: true };
            }
            if (field.tilt && !/^(input_)?number\./.test(toStr(data?.[field.unitOf])) && (num < 0 || num > 100)) {
                const isLow = num < 0;
                return { key: isLow ? 'Allowed minimum' : 'Allowed maximum', value: isLow ? 0 : 100, blocking: true };
            }
            if (field.coverMax !== undefined && num > field.coverMax && toStr(data?.name).startsWith('cover.')) {
                return { key: 'Allowed maximum', value: field.coverMax, blocking: true };
            }
            // only a warning: existing configurations may contain such values
            if (field.min !== undefined && num < field.min) {
                return { key: 'Recommended minimum', value: field.min, blocking: false };
            }
            if (field.max !== undefined && num > field.max) {
                return { key: 'Recommended maximum', value: field.max, blocking: false };
            }
            return field.problem?.(value, data, config) ?? null;
        }
        case 'time': {
            if (field.optional && isEmpty(value)) {
                return null;
            }
            if (!isTime(value)) {
                return { key: 'Format: HH:MM', blocking: true };
            }
            const other = attr => attr && data && getSetting(data, attr);
            if (isTime(other(field.notAfter)) && padTime(value) > padTime(other(field.notAfter))) {
                return { key: isOnlyTime(data, field.area) ? 'Later than the closing' : 'Not later than the latest closing', blocking: true };
            }
            if (isTime(other(field.after)) && padTime(value) <= padTime(other(field.after))) {
                return { key: 'Must be later than the earliest opening', blocking: true };
            }
            return null;
        }
        case 'date': {
            const [, day, month] = /^(\d{2})\.(\d{2})\.?$/.exec(toStr(value)) || [];
            const valid = day >= 1 && day <= 31 && month >= 1 && month <= 12;
            return valid ? null : { key: 'Format: DD.MM.', blocking: true };
        }
        case 'entity':
            if (isEmpty(value)) {
                return null;
            }
            return isEntityId(toStr(value)) ? (field.problem?.(value, data, config) ?? null) : { key: 'Invalid entity ID', blocking: true };
        case 'contactState':
            // without the state "closed" the backend takes the window for open all the time
            return field.required && !isEmpty(data?.[field.source]) && (isEmpty(value) || toStr(value) === 'none')
                ? { key: field.missing ?? 'closed state missing', blocking: true }
                : null;
        case 'coordinate': {
            if (toStr(value).trim() === '') {
                return null;
            }
            const text = toStr(value).trim().replace(',', '.');
            const num = Number(text);
            return Number.isFinite(num) && Math.abs(num) <= field.limit ? null : { key: 'Invalid value', blocking: true };
        }
        default:
            return null;
    }
}
