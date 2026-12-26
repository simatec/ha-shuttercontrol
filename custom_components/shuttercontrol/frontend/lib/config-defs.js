/**
 * Description of the complete configuration: the tabs "Time settings" and "Extra settings" (jsonConfig of the
 * adapter), the settings of the areas and the dialog of a single shutter. Keys, value types, limits and visibility rules are those of the
 * ioBroker adapter.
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
 *   strict                 (select) only the values of the options are allowed
 *   newLine                start a new row (boolean or function)
 *   full                   use the whole width
 *   globalDefault          empty value = value of this global setting (shown as hint)
 * }
 */
import { areaText, areaTypes, BASE_ORDER, checkAreaName, getAreas, getSetting } from './areas.js';
import { isTrue, toStr } from './dom.js';

const option = (value, label = value) => ({ value, label });

/* ------------------------------------------------------------------ settings of the instance */

/** Label of a field or an option that contains the name of an area */
const areaLabel = (area, kind) => (t, config) => areaText(t, config, area, kind);

/** Text of a label: a translation key or a function (names of areas) */
export const labelText = (t, label, config) => (typeof label === 'function' ? label(t, config) : t(label));

/** Settings of one area */
function areaSection(area) {
    const { attrs, modes } = area;
    const notOnlyTime = config => getSetting(config, attrs.automatic) !== modes.Time;
    const time = (key, label, extra) => ({ attr: attrs[key], label, type: 'time', area, ...extra });
    return {
        id: `_${area.id}`,
        area,
        title: areaLabel(area, 'settings'),
        fields: [
            {
                attr: attrs.name,
                label: 'Name of the area',
                type: 'areaName',
                area,
                help: area.own ? undefined : 'Empty: default name',
            },
            {
                attr: attrs.automatic,
                label: areaLabel(area, 'automatic'),
                type: 'select',
                area,
                options: ['Time', 'SunriseSunset', 'GoldenHour'].map(mode => option(modes[mode], areaLabel(area, mode))),
            },
            time('W_shutterDown', 'Shut down on the week', { newLine: true }),
            time('W_shutterUpMin', 'Min Time for Driving up on the week', { visible: notOnlyTime }),
            time('W_shutterUpMax', 'Max Time for Driving up on the week'),
            {
                attr: attrs.driveDelayUp,
                label: 'Time delay for driving the shutters (seconds)',
                type: 'number',
                area,
                limits: [0, Infinity],
            },
            time('WE_shutterDown', 'Shut down on the weekend', { newLine: true }),
            time('WE_shutterUpMin', 'Min Time for Driving up on the weekend', { visible: notOnlyTime }),
            time('WE_shutterUpMax', 'Max Time for Driving up on the weekend'),
            ...(area.own ? [{ type: 'areaActions', attr: `_${area.id}`, area, full: true }] : []),
        ],
    };
}

/** Sections of the tab "Time settings": one per area */
export const timeSections = config => getAreas(config).map(areaSection);

const dateField = attr => ({ attr, label: attr, type: 'date', help: 'Format: DD.MM.' });
const alarmFields = (name, levelLabel, idLabel) => [
    { attr: `alarm${name}Level`, label: levelLabel, type: 'number', max: 100, limits: [0, Infinity], unit: '%', newLine: true },
    { attr: `alarm${name}`, label: idLabel, type: 'entity', kind: 'boolean' },
];

/** Sections of the tab "Extra settings" */
export const extraSections = config => [
    {
        id: '_astro',
        title: 'Astro settings',
        fields: [
            { attr: 'latitude', label: 'latitude', type: 'coordinate', limit: 90 },
            { attr: 'longitude', label: 'longitude', type: 'coordinate', limit: 180 },
            { type: 'position', attr: '_position' },
            {
                attr: 'sunProtEndElevation',
                label: 'Sun Protect End with Elevation',
                type: 'number',
                step: 0.1,
                unit: '°',
                newLine: true,
            },
            { attr: 'astroDelayUp', label: 'Time delay for Driving up (minutes)', type: 'number', newLine: true },
            { attr: 'astroDelayDown', label: 'Time delay for Driving down (minutes)', type: 'number' },
            {
                attr: 'driveDelayUpAstro',
                label: 'Time delay for driving the shutters (seconds)',
                type: 'number',
                limits: [0, Infinity],
            },
        ],
    },
    { id: '_summer', title: 'summer settings', fields: [dateField('SummerStart'), dateField('SummerEnd')] },
    { id: '_xmas', title: 'xmas settings', fields: [dateField('XMasStart'), dateField('XMasEnd')] },
    {
        id: '_holiday',
        title: 'holiday settings',
        fields: [
            { attr: 'publicHolidays', label: 'Use public holidays', type: 'checkbox', full: true },
            {
                attr: 'publicHolInstance',
                label: 'public holidays Instance',
                type: 'entity',
                kind: 'boolean',
                help: 'holiday entity help',
                visible: data => isTrue(data.publicHolidays),
                newLine: true,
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
                newLine: true,
            },
        ],
    },
    {
        id: '_lightsensor',
        title: 'lightsensor settings',
        fields: [
            {
                attr: 'lightsensorDown',
                label: 'Brightness value for down with lightsensor',
                help: 'Default for new shutters and for shutters without own value',
                type: 'number',
                unit: 'lux',
            },
            {
                attr: 'lightsensorUp',
                label: 'Brightness value for up with lightsensor',
                help: 'Default for new shutters and for shutters without own value',
                type: 'number',
                unit: 'lux',
            },
            { type: 'brightnessApply', attr: '_lightsensorApply' },
            {
                attr: 'lightsensorUpTime',
                label: 'earliest time for opening with light sensor',
                type: 'time',
                newLine: true,
            },
            { attr: 'lightsensorDownTime', label: 'earliest time for closing with light sensor', type: 'time' },
            {
                attr: 'lightsensorUpDown',
                label: 'Object ID for Lightsensor',
                type: 'entity',
                kind: 'light',
                newLine: true,
            },
        ],
    },
    {
        id: '_schoolfree',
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
            ...getAreas(config, BASE_ORDER.schoolfree).map((area, index) => ({
                attr: area.attrs.schoolfree,
                label: areaLabel(area, 'schoolfree'),
                type: 'checkbox',
                area,
                newLine: index === 0,
            })),
        ],
    },
    {
        id: '_special',
        title: 'Special times',
        fields: [
            {
                attr: 'LateAllDown',
                label: 'close certain shutters later (the individual shutters must be activated in the shutter settings)',
                type: 'checkbox',
                full: true,
            },
            {
                attr: 'LateAllDownTime',
                label: 'Time at which the roller shutters configured for this should close late',
                type: 'time',
                visible: data => isTrue(data.LateAllDown),
                newLine: true,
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
                limits: [0, Infinity],
            },
            { attr: 'satIsWeek', label: 'Saturday is working week', type: 'checkbox', newLine: true },
        ],
    },
    {
        id: '_extraSettings',
        title: 'Extra Settings',
        fields: [
            { attr: 'currentShutterState', label: 'check current Shutter State', type: 'checkbox' },
            {
                attr: 'currentShutterStateTime',
                label: 'Waiting time for checking the shutter status (seconds)',
                type: 'number',
                limits: [0, Infinity],
                visible: data => isTrue(data.currentShutterState),
            },
            {
                attr: 'blockManuMode',
                label: 'Blocking the Manu mode for known shutter heights',
                type: 'checkbox',
                newLine: true,
            },
            {
                attr: 'shutterStateRound',
                label: 'Rounding up or down the current shutter heights',
                type: 'select',
                options: [option(1, 'off'), option(5, 'on 5s rounds'), option(10, 'on 10s rounds')],
                newLine: true,
            },
            ...getAreas(config, BASE_ORDER.trigger).map((area, index) => ({
                attr: area.attrs.triggerAuto,
                label: areaLabel(area, 'triggerAuto'),
                type: 'entity',
                kind: 'boolean',
                area,
                newLine: index === 0,
            })),
        ],
    },
    {
        id: '_alarm',
        title: 'Alarm Settings',
        fields: [
            ...alarmFields('Wind1', 'Alarm Wind 1 Level', 'Object ID of alarm wind 1'),
            ...alarmFields('Wind2', 'Alarm Wind 2 Level', 'Object ID of alarm wind 2'),
            ...alarmFields('Rain', 'Alarm Rain Level', 'Object ID of alarm Rain'),
            ...alarmFields('Frost', 'Alarm Frost Level', 'Object ID of alarm Frost'),
            ...alarmFields('Fire', 'Alarm Fire Level', 'Object ID of alarm Fire'),
        ],
    },
];

/** All fields of the instance settings that hold a value */
export const settingsFields = config =>
    [...timeSections(config), ...extraSections(config)]
        .flatMap(section => section.fields)
        .filter(field => !field.attr.startsWith('_'));

/** Keys, which do not exist in the adapter (Home Assistant only) */
export const EXTRA_KEYS = {
    lastArea: 0,
    publicHolInstanceTomorrow: '',
    schoolfreeInstanceTomorrow: '',
    publicHolInvert: false,
    nameLiving: '',
    nameSleep: '',
    nameChildren: '',
    areas: [],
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
];

/**
 * Default values of a new shutter - the same values as in the adapter. The numbers are strings: the backend relies
 * on that in some places (a height of `'0'` is truthy, a height of `0` is not).
 */
export function getNewShutter(shutterName, config = {}) {
    return {
        enabled: true,
        shutterName,
        name: '',
        triggerID: '',
        triggerState: 'none',
        triggerStateTilted: 'none',
        typeUp: 'sunrise',
        typeDown: 'sunset',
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
        // empty: the global value is used
        lightValueDown: toStr(config.lightsensorDown ?? ''),
        lightValueUp: toStr(config.lightsensorUp ?? ''),
    };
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

export const TRIGGER_STATE_OPTIONS = [
    option('none', 'unavailable'),
    option('true'),
    option('false'),
    option('0'),
    option('1'),
    option('2'),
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

export const SHUTTER_TABS = [
    {
        id: 'main',
        label: 'main settings',
        icon: 'Settings',
        sections: [
            {
                title: 'Automatic',
                fields: [
                    select('typeUp', 'type up', typeUpOptions, { strict: true }),
                    select('typeDown', 'type down', typeDownOptions, { strict: true }),
                    number('lightValueUp', 'Brightness value for up with lightsensor', 0, 100000, {
                        step: 1,
                        unit: 'lux',
                        newLine: true,
                        visible: data => data.typeUp === 'lightsensor',
                        globalDefault: 'lightsensorUp',
                    }),
                    number('lightValueDown', 'Brightness value for down with lightsensor', 0, 100000, {
                        step: 1,
                        unit: 'lux',
                        // new row, if the field for up is hidden
                        newLine: data => data.typeUp !== 'lightsensor',
                        visible: data => data.typeDown === 'lightsensor',
                        globalDefault: 'lightsensorDown',
                    }),
                    level('heightUp', 'height up', { newLine: true }),
                    level('heightDown', 'height down'),
                    number('elevation', 'Elevation', -50, 100, { step: 0.1, unit: '°' }),
                ],
            },
            {
                title: 'Window contact / trigger',
                fields: [
                    entity('triggerID', 'Trigger ID', 'contact'),
                    {
                        attr: 'triggerState',
                        label: 'State from Trigger',
                        type: 'sensorValue',
                        source: 'triggerID',
                        options: TRIGGER_STATE_OPTIONS,
                        newLine: true,
                    },
                    {
                        attr: 'triggerStateTilted',
                        label: 'State from Trigger Tilted',
                        type: 'sensorValue',
                        source: 'triggerID',
                        options: TRIGGER_STATE_OPTIONS,
                    },
                    select('triggerChange', 'Drive by Trigger', DRIVE_OPTIONS),
                    select('autoDrive', 'Automatic operation when trigger deviation', DRIVE_OPTIONS),
                    level('triggerDrive', 'height for trigger', { newLine: true }),
                    level('triggerDriveTildet', 'height for trigger tildet'),
                    checkbox(
                        'useOpenWindowLevel',
                        'Also use these heights when an automatic closes with an open or tilted window',
                        { full: true, newLine: true },
                    ),
                ],
            },
        ],
    },
    {
        id: 'sun',
        label: 'sun protection settings',
        icon: 'WbSunny',
        sections: [
            {
                title: 'sun protection settings',
                fields: [
                    select('type', 'Type of control', SUN_TYPE_OPTIONS),
                    level('heightDownSun', 'shutter height for sun protection (percent)', { newLine: true }),
                    number('direction', 'direction', 0, 400, { unit: '°' }),
                    number('directionRange', '+/- range direction', 0, 400, { unit: '°' }),
                ],
            },
            {
                title: 'Outside temperature',
                fields: [
                    number('tempOutside', 'setpoint of the sun protection temperature', 0, 40, {
                        step: 0.1,
                        unit: '°C',
                    }),
                    percent('hysteresisOutside', 'hysteresis Outsidetemperature (percent)', { step: 0.1 }),
                    entity(
                        'outsideTempSensor',
                        'Object ID Actual value of the sun protection temperature',
                        'temperature',
                        { newLine: true },
                    ),
                ],
            },
            {
                title: 'Light sensor',
                fields: [
                    number('valueLight', 'setpoint of the sun protection Lightsensor', 0, 20000, {
                        step: 1,
                        unit: 'lux',
                    }),
                    percent('hysteresisLight', 'hysteresis Lightsensor (percent)', { step: 0.1 }),
                    entity('lightSensor', 'Object ID of the sun protection Lightsensor', 'light', { newLine: true }),
                ],
            },
            {
                title: 'Inside temperature',
                fields: [
                    number('tempInside', 'Temp Inside', 0, 40, { step: 0.1, unit: '°C' }),
                    percent('hysteresisInside', 'hysteresis Insidetemperature (percent)', { step: 0.1 }),
                    entity('tempSensor', 'Object ID of the Inside Temperature', 'temperature', { newLine: true }),
                ],
            },
        ],
    },
    {
        id: 'extra',
        label: 'Extra Settings',
        icon: 'Tune',
        sections: [
            {
                title: 'Shutter config',
                fields: [
                    checkbox('LateDown', 'late_down'),
                    checkbox('inSummerNotDown', 'inSummerNotDown'),
                    checkbox('driveAfterClose', 'DriveAfterClose'),
                ],
            },
            {
                title: 'xmas settings',
                fields: [
                    checkbox('useXmasLevel', 'useXmasLevel'),
                    level('XmasLevel', 'XmasLevel', { visible: data => isTrue(data.useXmasLevel) }),
                ],
            },
            {
                title: 'sun protection settings',
                fields: [
                    checkbox('KeepSunProtect', 'KeepSunProtect'),
                    checkbox('heatProtection', 'Heat protection (completely close the roller shutter in the heat)'),
                    number('sunProtectEndDely', 'sunProtectEndDely', 0, 999, { newLine: true }),
                    number(
                        'tempHeatProtection',
                        'Outdoor temperature upper limit for activating thermal protection',
                        0,
                        40,
                        { step: 0.1, unit: '°C', visible: data => isTrue(data.heatProtection) },
                    ),
                ],
            },
            {
                title: 'Extra Settings',
                fields: [
                    checkbox(
                        'ignoreTriggerAutoState',
                        'Ignore the status of autoUp and autoDown when opening the window',
                        { full: true },
                    ),
                    checkbox('betweenPosition', 'First move to an intermediate position and close later', {
                        newLine: true,
                    }),
                    level('betweenPositionLevel', 'shutter height in the intermediate position', {
                        visible: data => isTrue(data.betweenPosition),
                    }),
                    number('trigDelyUp', 'trigDelyUp', 0, 999, { newLine: true }),
                    number('trigDelyDown', 'trigDelyDown', 0, 999),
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
export const SHUTTER_ENTITY_FIELDS = ['name', 'triggerID', 'outsideTempSensor', 'lightSensor', 'tempSensor'];

/* ------------------------------------------------------------------ checks */

/** The part of the state ID, which belongs to a shutter - the same rule as in the backend */
export function deviceName(shutterName) {
    return String(shutterName).replace(/[.;, ]/g, '_');
}

/** The rule of Home Assistant for entity IDs */
const ENTITY_ID = /^(?!.+__)(?!_)[\da-z_]+(?<!_)\.(?!_)[\da-z_]+(?<!_)$/;

const isEmpty = value => value === undefined || value === null || value === '';

/** Times are compared as text by the backend, so they need the leading zero: `5:00` -> `05:00` */
export function padTime(value) {
    const match = /^\s*(\d{1,2}):(\d{2})(:\d{2})?\s*$/.exec(toStr(value));
    return match ? `${match[1].padStart(2, '0')}:${match[2]}` : toStr(value);
}

/** Number of a stored value, a decimal comma is accepted */
export function parseNumber(value) {
    return typeof value === 'number' ? value : parseFloat(toStr(value).trim().replace(',', '.'));
}

/**
 * Checks the value of a field.
 *
 * @param {object} field description of the field
 * @param {any} value value to check
 * @param {object} [data] the settings the field belongs to, i.e. the shutter for the fields of the dialog
 * @param {object} [config] the complete configuration
 * @returns {{ key: string, value?: any, blocking: boolean } | null} translation key of the problem
 */
export function checkField(field, value, data, config = data) {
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
            return null;
        }
        case 'time':
            return /^([01]?\d|2[0-3]):[0-5]\d$/.test(toStr(value)) ? null : { key: 'Format: HH:MM', blocking: true };
        case 'date': {
            const [, day, month] = /^(\d{2})\.(\d{2})\.?$/.exec(toStr(value)) || [];
            const valid = day >= 1 && day <= 31 && month >= 1 && month <= 12;
            return valid ? null : { key: 'Format: DD.MM.', blocking: true };
        }
        case 'entity':
            return isEmpty(value) || ENTITY_ID.test(toStr(value)) ? null : { key: 'Invalid entity ID', blocking: true };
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
