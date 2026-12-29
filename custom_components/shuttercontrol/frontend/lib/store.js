/**
 * Configuration in the editor: the saved configuration, the draft of the user, checks, export and import.
 */
import { cleanAreas, getAreas, getSetting, MAX_AREAS, NEW_AREA, setSetting } from './areas.js';
import { isTrue, toStr } from './dom.js';
import { domainOf, LEVEL_DOMAINS } from './ha.js';
import {
    areaFields,
    checkField,
    deviceName,
    ENTITY_LABEL,
    EXTRA_KEYS,
    getNewShutter,
    padTime,
    RUNTIME_FIELDS,
    SETTINGS_SECTIONS,
    settingsFields,
    shownField,
    SHUTTER_ENTITY_FIELDS,
    SHUTTER_TABS,
} from './config-defs.js';

const SHUTTER_FIELDS = SHUTTER_TABS.flatMap(tab => tab.sections.flatMap(section => section.fields));

export const clone = value => JSON.parse(JSON.stringify(value));

const ROW_TEMPLATE = getNewShutter('');

/**
 * Copy without the runtime fields of the shutters and with the notation the backend expects: the values of a shutter
 * are strings (a numeric 0 would be replaced by a default value) and times have a leading zero.
 */
export function cleanConfig(config) {
    const result = clone(config || {});
    result.events = Array.isArray(result.events) ? result.events.filter(e => e && typeof e === 'object') : [];
    for (const event of result.events) {
        for (const field of RUNTIME_FIELDS) {
            delete event[field];
        }
        for (const [key, value] of Object.entries(event)) {
            if (typeof ROW_TEMPLATE[key] === 'string' && typeof value !== 'string') {
                event[key] = toStr(value);
            }
        }
    }
    if ('areas' in result) {
        result.areas = cleanAreas(result.areas);
    }
    for (const field of settingsFields(result)) {
        const value = getSetting(result, field.attr);
        if (field.type === 'time' && value !== undefined) {
            setSetting(result, field.attr, padTime(value));
        }
    }
    return result;
}

/** JSON with sorted keys, to compare two configurations */
function stableStringify(value) {
    return JSON.stringify(value, (_key, val) =>
        val && typeof val === 'object' && !Array.isArray(val)
            ? Object.fromEntries(Object.entries(val).sort(([a], [b]) => (a < b ? -1 : 1)))
            : val,
    );
}

export class ConfigStore {
    constructor() {
        this.saved = null;
        this.draft = null;
        this.defaults = {};
        this.savedJson = '';
        /** Called after every change of the draft */
        this.onChange = () => {};
        /** Access to the general settings for the fields, see fields.js */
        this.model = {
            get: () => this.draft,
            value: attr => getSetting(this.draft, attr),
            set: (attr, value) => this.set(attr, value),
            globals: () => this.draft,
        };
    }

    get loaded() {
        return this.draft !== null;
    }

    get shutters() {
        return this.draft?.events || [];
    }

    get dirty() {
        return this.loaded && stableStringify(this.draft) !== this.savedJson;
    }

    /** Takes over the stored configuration. Returns true if the draft was replaced by other values. */
    setSaved(config, keepDraft) {
        this.saved = cleanConfig(config);
        this.savedJson = stableStringify(this.saved);
        if (keepDraft && this.loaded) {
            return false;
        }
        const changed = !this.loaded || this.dirty;
        this.draft = clone(this.saved);
        return changed;
    }

    discard() {
        this.draft = clone(this.saved);
        this.onChange();
    }

    replaceDraft(draft) {
        this.draft = cleanConfig(draft);
        this.onChange();
    }

    set(attr, value) {
        setSetting(this.draft, attr, value);
        this.onChange();
    }

    setShutters(shutters) {
        this.set('events', shutters);
    }

    updateShutter(index, changes) {
        this.draft.events[index] = { ...this.draft.events[index], ...changes };
        this.onChange();
    }

    /**
     * The configuration to save. A hidden setting cannot be corrected by the user, so an invalid value of it
     * is replaced by the default.
     */
    getPayload() {
        const config = cleanConfig(this.draft);
        for (const field of settingsFields(config)) {
            const value = getSetting(config, field.attr);
            if (field.type === 'areaName') {
                setSetting(config, field.attr, toStr(value).trim());
            } else if (field.visible && !field.visible(config) && checkField(field, value, config)?.blocking) {
                const key = Object.keys(NEW_AREA).find(name => field.area?.attrs[name] === field.attr);
                setSetting(config, field.attr, field.area?.own ? NEW_AREA[key] : (this.defaults[field.attr] ?? ''));
            }
        }
        for (const shutter of config.events) {
            for (const field of SHUTTER_FIELDS) {
                if (field.visible && !field.visible(shutter) && checkField(field, shutter[field.attr], shutter, config)?.blocking) {
                    shutter[field.attr] = ROW_TEMPLATE[field.attr];
                }
            }
        }
        return config;
    }

    /** Problem of the name of a shutter as translation key or null. `shutter` can be one that is not added yet. */
    checkName(index, shutter = this.shutters[index]) {
        const name = toStr(shutter?.shutterName).trim();
        if (!name) {
            return 'The name must not be empty';
        }
        const others = this.shutters.filter((_, i) => i !== index).map(s => toStr(s.shutterName).trim());
        if (others.includes(name)) {
            return 'The name is used more than once';
        }
        if (others.some(other => deviceName(other) === deviceName(name))) {
            return 'similar name';
        }
        return null;
    }

    /** Problem of the entity of a shutter: `{ key, blocking }` or null */
    checkEntity(index, shutter = this.shutters[index] || {}) {
        const id = toStr(shutter.name);
        if (!id) {
            return { key: 'Please select an entity', blocking: isTrue(shutter.enabled) };
        }
        return (
            checkField({ type: 'entity' }, id) ||
            (LEVEL_DOMAINS.includes(domainOf(id)) ? null : { key: 'no shutter entity', blocking: true })
        );
    }

    /** A saved contact without the state "closed" must not prevent the change of other settings */
    isSavedContact(shutter) {
        return this.saved.events.some(row => ['shutterName', 'triggerID', 'triggerState'].every(key => row[key] === shutter[key]));
    }

    /** Problems of a shutter that prevent saving, see validate(). `shutter` can be one that is not added yet. */
    checkShutter(index, shutter = this.shutters[index]) {
        const problems = [];
        const name = toStr(shutter.shutterName) || `#${index + 1}`;
        const add = problem => problems.push({ page: 'shutters', index, name, ...problem });
        const key = this.checkName(index, shutter);
        if (key) {
            add({ attr: 'shutterName', label: 'Name', key });
        }
        const entity = this.checkEntity(index, shutter);
        if (entity?.blocking) {
            add({ attr: 'name', label: shownField(ENTITY_LABEL, shutter).label, key: entity.key });
        }
        for (const field of SHUTTER_FIELDS) {
            if (!field.visible || field.visible(shutter)) {
                const check = checkField(field, shutter[field.attr], shutter, this.draft);
                if (check?.blocking && !(field.attr === 'triggerState' && this.isSavedContact(shutter))) {
                    add({ attr: field.attr, label: shownField(field, shutter).label, key: check.key, value: check.value });
                }
            }
        }
        return problems;
    }

    /**
     * All problems that prevent saving.
     *
     * @returns {{ page: string, index?: number, attr: string, label: string | Function, key: string,
     *   value?: number, name?: string, area?: object }[]}
     */
    validate() {
        const problems = this.shutters.flatMap((_, index) => this.checkShutter(index));
        for (const [page, fields] of [
            ['areas', getAreas(this.draft).flatMap(areaFields)],
            ['settings', SETTINGS_SECTIONS.flatMap(section => section.fields)],
        ]) {
            for (const field of fields) {
                if (field.visible && !field.visible(this.draft)) {
                    continue;
                }
                const value = getSetting(this.draft, field.attr);
                const check = checkField(field, value, this.draft);
                // of two areas with the same name only the changed one is reported
                const unchanged =
                    field.type === 'areaName' &&
                    value === getSetting(this.saved, field.attr) &&
                    !checkField(field, value, this.saved);
                if (check?.blocking && !unchanged) {
                    problems.push({ page, attr: field.attr, label: field.label, key: check.key, value: check.value, area: field.area });
                }
            }
        }
        const { areas = [] } = this.draft;
        if (areas.length > MAX_AREAS) {
            problems.push({
                page: 'areas',
                attr: `${areas[MAX_AREAS].id}.name`,
                label: 'Name',
                key: 'At most 20 own areas are possible',
            });
        }
        return problems;
    }
}

/* ------------------------------------------------------------------ export and import */

/** The configuration as JSON text: `{ "native": { … } }` */
export function exportConfig(config) {
    return `${JSON.stringify({ native: cleanConfig(config) }, null, 4)}\n`;
}

/** The configuration in an export of this page, also without the frame `native` */
function findConfig(data) {
    const config = data?.native ?? data;
    return Array.isArray(config?.events) ? config : null;
}

const toBoolean = value => value === true || value === 'true' || value === 1;

/**
 * Converts an export of this page, also of an older version, into a complete configuration.
 *
 * @param {string} text JSON text
 * @param {object} defaults default configuration of the backend
 * @returns {{ config: object, ignored: string[] }}
 * @throws {Error} with a translation key as message
 */
export function importConfig(text, defaults, current = []) {
    let data;
    try {
        data = JSON.parse(text.replace(/^\uFEFF/, ''));
    } catch {
        throw new Error('Invalid JSON');
    }
    const native = findConfig(data);
    if (!native) {
        throw new Error('No Shuttercontrol configuration found');
    }

    const ignored = new Set();
    const base = { ...EXTRA_KEYS, ...clone(defaults) };
    const config = { ...base, events: [], areas: cleanAreas(native.areas, ignored) };
    const convert = (type, value, fallback) => {
        if (type === 'checkbox') {
            return toBoolean(value);
        }
        if (type === 'number') {
            const num = parseFloat(toStr(value).trim().replace(',', '.'));
            return Number.isFinite(num) ? num : fallback;
        }
        return value;
    };
    for (const field of settingsFields(config)) {
        if (field.area?.own) {
            const value = getSetting(config, field.attr);
            setSetting(config, field.attr, convert(field.type, value, NEW_AREA.driveDelayUp));
        }
    }
    const fields = new Map(settingsFields(config).map(field => [field.attr, field]));
    for (const [key, value] of Object.entries(native)) {
        if (key === 'events' || key === 'areas') {
            continue;
        }
        if (!(key in base)) {
            ignored.add(key);
            continue;
        }
        if (value === null || value === undefined) {
            continue;
        }
        const type = key === 'shutterStateRound' ? 'number' : fields.get(key)?.type;
        config[key] = convert(type, value, base[key]);
    }

    const template = getNewShutter('', config);
    for (const event of Array.isArray(native.events) ? native.events : []) {
        if (!event || typeof event !== 'object') {
            continue;
        }
        const shutter = {};
        for (const [key, value] of Object.entries(event)) {
            if (key in template) {
                if (value !== null && value !== undefined) {
                    shutter[key] = typeof template[key] === 'boolean' ? toBoolean(value) : value;
                }
            } else if (!RUNTIME_FIELDS.includes(key)) {
                ignored.add(`events.${key}`);
            }
        }
        for (const [key, value] of Object.entries(template)) {
            if (!(key in shutter)) {
                // a missing option is not active, whatever the default of a new shutter is
                shutter[key] = typeof value === 'boolean' ? false : value;
            }
        }
        shutter.shutterName = toStr(shutter.shutterName);
        // the file of another installation has the same ids for other devices
        const isSame = ({ id, shutterName, name }) => id === shutter.id && (shutterName === shutter.shutterName || (name && name === shutter.name));
        if (!current.some(isSame)) {
            shutter.id = '';
        }
        config.events.push(shutter);
    }
    return { config, ignored: [...ignored] };
}

/** Number of fields with an entity ID that does not exist in Home Assistant */
export function countUnknownEntities(config, states) {
    const ids = [
        ...settingsFields(config)
            .filter(field => field.type === 'entity')
            .map(field => getSetting(config, field.attr)),
        ...config.events.flatMap(event => SHUTTER_ENTITY_FIELDS.map(attr => event[attr])),
    ];
    return ids.filter(id => id && !states?.[id]).length;
}
