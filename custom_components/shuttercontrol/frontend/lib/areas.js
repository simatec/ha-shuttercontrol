/**
 * The areas: living, sleep and children of the adapter (built in, can be renamed) and the own areas of the user.
 *
 * This is the only place that knows where the settings of an area are stored. Settings of own areas are addressed
 * with a path: `area1.W_shutterDown` is the value `W_shutterDown` of the entry with the id `area1` in `config.areas`.
 */
import { toStr } from './dom.js';

export const MAX_AREAS = 20;
export const MAX_AREA_NAME = 50;

const AREA_ID = /^area[1-9]\d*$/;

/** Values of a new own area, also used for missing values */
export const NEW_AREA = {
    automatic: 'SunriseSunset',
    W_shutterUpMin: '06:00',
    W_shutterUpMax: '06:30',
    W_shutterDown: '20:00',
    WE_shutterUpMin: '06:00',
    WE_shutterUpMax: '06:30',
    WE_shutterDown: '21:00',
    driveDelayUp: 10,
    triggerAuto: '',
    schoolfree: false,
};

const baseArea = (id, token, icon) => ({
    id,
    token,
    icon,
    own: false,
    attrs: {
        name: `name${token}`,
        automatic: `${id}Automatic`,
        W_shutterUpMin: `W_shutterUp${token}Min`,
        W_shutterUpMax: `W_shutterUp${token}Max`,
        W_shutterDown: `W_shutterDown${token}`,
        WE_shutterUpMin: `WE_shutterUp${token}Min`,
        WE_shutterUpMax: `WE_shutterUp${token}Max`,
        WE_shutterDown: `WE_shutterDown${token}`,
        driveDelayUp: `driveDelayUp${token}`,
        triggerAuto: `triggerAuto${token}`,
        schoolfree: `schoolfree${token}Area`,
    },
    /** Values of the setting `automatic` */
    modes: { Time: `${id}Time`, SunriseSunset: `${id}SunriseSunset`, GoldenHour: `${id}GoldenHour` },
});

const LIVING = baseArea('living', 'Living', 'Living');
const SLEEP = baseArea('sleep', 'Sleep', 'Hotel');
const CHILDREN = baseArea('children', 'Children', 'ChildCare');

/** The adapter does not use the same order everywhere */
export const BASE_ORDER = {
    default: [LIVING, SLEEP, CHILDREN],
    times: [CHILDREN, LIVING, SLEEP],
    schoolfree: [CHILDREN, SLEEP, LIVING],
    trigger: [SLEEP, LIVING, CHILDREN],
};

const ownArea = id => ({
    id,
    token: id[0].toUpperCase() + id.slice(1),
    icon: 'Blinds',
    own: true,
    attrs: Object.fromEntries(['name', ...Object.keys(NEW_AREA)].map(key => [key, `${id}.${key}`])),
    modes: { Time: 'Time', SunriseSunset: 'SunriseSunset', GoldenHour: 'GoldenHour' },
});

/**
 * All areas: `{ id, token, icon, own, attrs, modes }`. The token is the part of the state IDs.
 *
 * @param {object} config
 * @param {object[]} base order of the built-in areas, see BASE_ORDER
 */
export function getAreas(config, base = BASE_ORDER.default) {
    return [...base, ...(config?.areas || []).map(area => ownArea(area.id))];
}

/* ------------------------------------------------------------------ settings */

const splitPath = attr => (attr.includes('.') ? attr.split('.') : null);

/** Value of a setting, `attr` can be the path of a setting of an own area */
export function getSetting(config, attr) {
    const path = splitPath(attr);
    return path ? (config.areas || []).find(area => area.id === path[0])?.[path[1]] : config[attr];
}

export function setSetting(config, attr, value) {
    const path = splitPath(attr);
    if (path) {
        config.areas = config.areas.map(area => (area.id === path[0] ? { ...area, [path[1]]: value } : area));
    } else {
        config[attr] = value;
    }
}

/* ------------------------------------------------------------------ names and texts */

/** Texts of the areas: [living, sleep, children, text for renamed and own areas] */
export const AREA_TEXTS = {
    name: ['Living Area', 'Sleep Area', 'Children Area', '{area}'],
    settings: ['Settings for Livingarea', 'Settings for Sleeparea', 'Settings for Childrenarea', 'Settings for {area}'],
    automatic: [
        'Automatic for living area',
        'Automatic for sleep area',
        'Automatic for children area',
        'Type of automatic control for {area}',
    ],
    Time: ['only living area time', 'only sleep area time', 'only children area time', 'Only the time for {area}'],
    SunriseSunset: [
        'automatic living area time with sunrise and sunset',
        'automatic sleep area time with sunrise and sunset',
        'automatic children area time with sunrise and sunset',
        'Time {area} with sunrise and sunset',
    ],
    GoldenHour: [
        'automatic living area time with Golden hour',
        'automatic sleep area time with Golden hour',
        'automatic children area time with Golden hour',
        'Time {area} with golden hour',
    ],
    schoolfree: [
        'Use schoolfree for Living Area',
        'Use schoolfree for Sleep Area',
        'Use schoolfree for Children Area',
        'Use school holidays for {area}',
    ],
    triggerAuto: [
        'Object ID of trigger for Auto Living',
        'Object ID of trigger for Auto Sleep',
        'Object ID of trigger for Auto Children',
        'Entity to activate / deactivate the automatic: {area}',
    ],
    open: [
        'Open all shutters in the living area',
        'Open all shutters in sleeping area',
        "Open all shutters in children's area",
        'Open shutters {area}',
    ],
    close: [
        'Close all shutters in the living area',
        'Close all shutters in sleeping area',
        "Close all shutters in children's area",
        'Close shutters {area}',
    ],
    sunProtect: [
        'Move Living area into the sun protection',
        'Move Sleep area into the sun protection',
        "Move children's area into the sun protection",
        'Sun protection {area}',
    ],
    auto: ['Automatic living area', 'Automatic sleeping area', "Automatic children's area", 'Automatic {area}'],
    downTime: ['down Time Living Area', 'down Time Sleep Area', 'down Time Children Area', 'Closing time {area}'],
    upTime: ['Up Time Living Area', 'Up Time Sleep Area', 'Up Time Children Area', 'Opening time {area}'],
    type: ['living', 'sleep', 'children', '{area}'],
    typeAuto: ['living-auto', 'sleep-auto', 'children-auto', '{area} (automatic)'],
};

/** The name the user chose or an empty string */
const chosenName = (config, area) => toStr(getSetting(config, area.attrs.name)).trim();

/**
 * Text of an area. Built-in areas without own name have the texts of the adapter.
 *
 * @param {(key: string, ...args: any[]) => string} t translate function
 * @param {object} config
 * @param {object} area entry of getAreas()
 * @param {string} kind key of AREA_TEXTS
 */
export function areaText(t, config, area, kind) {
    const name = chosenName(config, area) || (area.own ? defaultAreaName(t, area.id) : '');
    const texts = AREA_TEXTS[kind];
    if (name) {
        return texts[3] === '{area}' ? name : t(texts[3], { area: name });
    }
    return t(texts[BASE_ORDER.default.indexOf(area)]);
}

/** Name of an own area as long as the user did not enter one */
const defaultAreaName = (t, id) => `${t('Area')} ${id.slice(4)}`;

/** Name for messages: only if the area does not have the texts of the adapter */
export function ownAreaName(t, config, area) {
    return area.own || chosenName(config, area) ? areaText(t, config, area, 'name') : '';
}

/** Automatic types of the shutters that belong to an area: `[value, area, kind of text]` */
export function areaTypes(config) {
    return getAreas(config).flatMap(area => [
        [area.id, area, 'type'],
        [`${area.id}-auto`, area, 'typeAuto'],
    ]);
}

/* ------------------------------------------------------------------ changes */

/** Problem of the name of an area as translation key or null. Only names chosen by the user are compared. */
export function checkAreaName(config, area) {
    const name = chosenName(config, area);
    if (!name) {
        return area.own ? 'The name must not be empty' : null;
    }
    if ([...name].length > MAX_AREA_NAME) {
        return 'The name is too long (maximum 50 characters)';
    }
    const same = getAreas(config).some(
        other => other.id !== area.id && chosenName(config, other).toLowerCase() === name.toLowerCase(),
    );
    return same ? 'The name is used more than once' : null;
}

/**
 * Creates an own area. The id of a deleted area is never used again (`lastArea` is kept by the backend),
 * otherwise Home Assistant would restore the entities of the deleted area for the new one.
 */
export function createArea(t, draft, saved) {
    const numbers = [draft, saved].flatMap(config => [
        Number(config?.lastArea) || 0,
        ...(config?.areas || []).map(area => Number(area.id.slice(4))),
    ]);
    const id = `area${Math.max(0, ...numbers) + 1}`;
    const used = getAreas(draft).map(area => areaText(t, draft, area, 'name').toLowerCase());
    let name = defaultAreaName(t, id);
    for (let i = 2; used.includes(name.toLowerCase()); i++) {
        name = `${defaultAreaName(t, id)} (${i})`;
    }
    return { id, name, ...NEW_AREA };
}

/** Indexes of the shutters that use an area for opening or closing */
export function shuttersOfArea(shutters, id) {
    const types = [id, `${id}-auto`];
    return shutters.flatMap((s, index) => (types.includes(s.typeUp) || types.includes(s.typeDown) ? [index] : []));
}

/** Moves the shutters of an area into another one. The variant "automatic" is kept, `off` has no variants. */
export function moveShutters(shutters, from, to) {
    const convert = type => {
        if (type === from) {
            return to;
        }
        return type === `${from}-auto` ? (to === 'off' ? to : `${to}-auto`) : type;
    };
    return shutters.map(s => {
        const [typeUp, typeDown] = [convert(s.typeUp), convert(s.typeDown)];
        return typeUp === s.typeUp && typeDown === s.typeDown ? s : { ...s, typeUp, typeDown };
    });
}

/**
 * Takes over a stored or imported list of areas: only valid entries, all values present.
 *
 * @param {any} list
 * @param {Set<string>} [ignored] gets the names of ignored settings
 */
export function cleanAreas(list, ignored) {
    const ids = new Set();
    const result = [];
    for (const entry of Array.isArray(list) ? list : []) {
        const id = toStr(entry?.id);
        if (!AREA_ID.test(id) || ids.has(id)) {
            ignored?.add(`areas.${id || '?'}`);
            continue;
        }
        ids.add(id);
        const area = { id, name: toStr(entry.name), ...NEW_AREA };
        for (const [key, value] of Object.entries(entry)) {
            if (key in NEW_AREA) {
                if (value !== null && value !== undefined) {
                    area[key] = value;
                }
            } else if (key !== 'id' && key !== 'name') {
                ignored?.add(`areas.${key}`);
            }
        }
        if (!['Time', 'SunriseSunset', 'GoldenHour'].includes(area.automatic)) {
            area.automatic = NEW_AREA.automatic;
        }
        result.push(area);
    }
    return result;
}
