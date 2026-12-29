/**
 * The areas: living, sleep and children (built in, can be renamed) and the own areas of the user.
 *
 * This is the only place that knows where the settings of an area are stored. Settings of own areas are addressed
 * with a path: `area1.W_shutterDown` is the value `W_shutterDown` of the entry with the id `area1` in `config.areas`.
 */
import { toStr } from './dom.js';
import { haIcon, isIcon } from './icon-field.js';

export const MAX_AREAS = 20;
export const MAX_AREA_NAME = 50;

const AREA_ID = /^area[1-9]\d*$/;

/** Values of a new own area, also used for missing values */
export const NEW_AREA = {
    automatic: 'SunriseSunset',
    W_shutterUpMin: '06:00',
    W_shutterUpMax: '06:30',
    W_shutterDownMin: '',
    W_shutterDown: '20:00',
    WE_shutterUpMin: '06:00',
    WE_shutterUpMax: '06:30',
    WE_shutterDownMin: '',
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
        icon: `icon${token}`,
        automatic: `${id}Automatic`,
        W_shutterUpMin: `W_shutterUp${token}Min`,
        W_shutterUpMax: `W_shutterUp${token}Max`,
        W_shutterDownMin: `W_shutterDown${token}Min`,
        W_shutterDown: `W_shutterDown${token}`,
        WE_shutterUpMin: `WE_shutterUp${token}Min`,
        WE_shutterUpMax: `WE_shutterUp${token}Max`,
        WE_shutterDownMin: `WE_shutterDown${token}Min`,
        WE_shutterDown: `WE_shutterDown${token}`,
        driveDelayUp: `driveDelayUp${token}`,
        triggerAuto: `triggerAuto${token}`,
        schoolfree: `schoolfree${token}Area`,
    },
    /** Values of the setting `automatic` */
    modes: { Time: `${id}Time`, SunriseSunset: `${id}SunriseSunset`, GoldenHour: `${id}GoldenHour`, SunProtect: `${id}SunProtect` },
});

const LIVING = baseArea('living', 'Living', 'sofa');
const SLEEP = baseArea('sleep', 'Sleep', 'bed');
const CHILDREN = baseArea('children', 'Children', 'teddy-bear');

const BASE_AREAS = [LIVING, SLEEP, CHILDREN];

const ownArea = id => ({
    id,
    token: id[0].toUpperCase() + id.slice(1),
    icon: 'floor-plan',
    own: true,
    attrs: Object.fromEntries(['name', 'icon', ...Object.keys(NEW_AREA)].map(key => [key, `${id}.${key}`])),
    modes: { Time: 'Time', SunriseSunset: 'SunriseSunset', GoldenHour: 'GoldenHour', SunProtect: 'SunProtect' },
});

/** Icon of an area: the one the user chose or the default one */
export const areaIcon = (config, area) => haIcon(toStr(getSetting(config, area.attrs.icon)), area.icon);

/** All areas: `{ id, token, icon, own, attrs, modes }`. The token is the part of the state IDs. */
export function getAreas(config) {
    return [...BASE_AREAS, ...(config?.areas || []).map(area => ownArea(area.id))];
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

/** The area has no drive times, its shutters only do the sun protection (and follow buttons and alarms) */
export const isSunProtectOnly = (config, area) => getSetting(config, area.attrs.automatic) === area.modes.SunProtect;

/* ------------------------------------------------------------------ names and texts */

/** Texts of the areas: [living, sleep, children, text for renamed and own areas] */
export const AREA_TEXTS = {
    name: ['Living Area', 'Sleep Area', 'Children Area', '{area}'],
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
    type: ['living', 'sleep', 'children', '{area}'],
    typeAuto: ['living-auto', 'sleep-auto', 'children-auto', '{area} (automatic)'],
};

/** The name the user chose or an empty string */
const chosenName = (config, area) => toStr(getSetting(config, area.attrs.name)).trim();

/**
 * Text of an area. Built-in areas without own name have translated names.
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
    return t(texts[BASE_AREAS.indexOf(area)]);
}

/** Name of an own area as long as the user did not enter one */
const defaultAreaName = (t, id) => `${t('Area')} ${id.slice(4)}`;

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
    return { id, name, icon: '', ...NEW_AREA };
}

const AREA_TYPE = /^(living|sleep|children|area[1-9]\d*)(-auto)?$/;

/** The shutter opens or closes (`typeUp`, `typeDown`) with the times of an area */
export const isAreaType = type => AREA_TYPE.test(toStr(type));

/** Id of the area whose buttons drive the shutter for `typeUp` or `typeDown`: the one of the type or the assigned one */
export function areaIdOf(shutter, attr) {
    const type = toStr(shutter[attr]);
    return AREA_TYPE.exec(type)?.[1] ?? (type === 'manual-only' ? '' : toStr(shutter.area));
}

/** The area a shutter is shown in: the one that opens it, otherwise the one that closes it. Undefined without area. */
export function areaOfShutter(config, shutter) {
    const ids = [areaIdOf(shutter, 'typeUp'), areaIdOf(shutter, 'typeDown'), toStr(shutter.area)];
    return ids.map(id => getAreas(config).find(area => area.id === id)).find(Boolean);
}

/** The assigned area only counts for drives that do not follow an area */
export const usesAssignedArea = shutter => !isAreaType(shutter.typeUp) || !isAreaType(shutter.typeDown);

/** Indexes of the shutters that use an area for opening or closing or are assigned to it */
export function shuttersOfArea(shutters, id) {
    const uses = s => ['typeUp', 'typeDown'].some(attr => areaIdOf(s, attr) === id) || (usesAssignedArea(s) && s.area === id);
    return shutters.flatMap((s, index) => (uses(s) ? [index] : []));
}

/** Moves the shutters of an area into another one. The variant "automatic" is kept, `off` has no variants and no area. */
export function moveShutters(shutters, from, to) {
    const convert = type => {
        if (type === from) {
            return to;
        }
        return type === `${from}-auto` ? (to === 'off' ? to : `${to}-auto`) : type;
    };
    return shutters.map(s => {
        const [typeUp, typeDown] = [convert(s.typeUp), convert(s.typeDown)];
        const area = s.area === from ? (to === 'off' ? '' : to) : s.area;
        return typeUp === s.typeUp && typeDown === s.typeDown && area === s.area ? s : { ...s, typeUp, typeDown, area };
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
        const area = { id, name: toStr(entry.name), icon: isIcon(toStr(entry.icon)) ? entry.icon : '', ...NEW_AREA };
        for (const [key, value] of Object.entries(entry)) {
            if (key in NEW_AREA) {
                if (value !== null && value !== undefined) {
                    area[key] = value;
                }
            } else if (!['id', 'name', 'icon'].includes(key)) {
                ignored?.add(`areas.${key}`);
            }
        }
        if (!['Time', 'SunriseSunset', 'GoldenHour', 'SunProtect'].includes(area.automatic)) {
            area.automatic = NEW_AREA.automatic;
        }
        result.push(area);
    }
    return result;
}
