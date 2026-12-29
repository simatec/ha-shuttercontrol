/**
 * Access to Home Assistant entities: value conversion (same rules as the backend), level information of
 * shutters, search and formatting.
 */
import { h, icon } from './dom.js';

const COVER_SET_POSITION = 4;
const COVER_SET_TILT = 128;

export const domainOf = entityId => String(entityId).split('.')[0];

/** Domains of the entities, which can be used as a shutter */
export const LEVEL_DOMAINS = ['cover', 'number', 'input_number'];
const NUMBER_DOMAINS = ['sensor', 'number', 'input_number'];
const BOOLEAN_DOMAINS = ['binary_sensor', 'input_boolean', 'switch', 'calendar', 'schedule'];
const LOCK_DOMAINS = [...BOOLEAN_DOMAINS, 'lock'];
const CONTACT_DOMAINS = ['binary_sensor', 'sensor', 'input_boolean', 'switch', 'input_select', 'select'];
/** Covers that are a window or a door */
const CONTACT_COVERS = ['window', 'door', 'garage', 'gate'];

const hasUnit = (state, units) => units.includes(String(state.attributes.unit_of_measurement || '').toLowerCase());

/** Which entities are offered for a kind of field. All others can be shown with "Show all entities". */
export const ENTITY_KINDS = {
    level: state => LEVEL_DOMAINS.includes(domainOf(state.entity_id)),
    contact: state =>
        CONTACT_DOMAINS.includes(domainOf(state.entity_id)) ||
        (domainOf(state.entity_id) === 'cover' && CONTACT_COVERS.includes(state.attributes.device_class)),
    boolean: state => BOOLEAN_DOMAINS.includes(domainOf(state.entity_id)),
    lock: state => LOCK_DOMAINS.includes(domainOf(state.entity_id)),
    temperature: state => {
        const domain = domainOf(state.entity_id);
        return (
            (domain === 'sensor' &&
                (state.attributes.device_class === 'temperature' || hasUnit(state, ['°c', '°f', 'k']))) ||
            (domain !== 'sensor' && NUMBER_DOMAINS.includes(domain))
        );
    },
    light: state => {
        const domain = domainOf(state.entity_id);
        return (
            (domain === 'sensor' &&
                (['illuminance', 'irradiance'].includes(state.attributes.device_class) ||
                    hasUnit(state, ['lx', 'lux', 'klx', 'w/m²']))) ||
            (domain !== 'sensor' && NUMBER_DOMAINS.includes(domain))
        );
    },
};

/** Name of the area of an entity, or of its device */
function areaName(hass, entityId) {
    const entity = hass?.entities?.[entityId];
    const area = entity?.area_id || hass?.devices?.[entity?.device_id]?.area_id;
    return String(hass?.areas?.[area]?.name || '');
}

/** With `hass` the area is added if the name does not contain it: many devices are just called "Shutter" */
export function entityName(state, hass) {
    const name = String(state?.attributes?.friendly_name || state?.entity_id || '');
    const area = hass && state?.attributes?.friendly_name ? areaName(hass, state.entity_id) : '';
    return area && !name.toLowerCase().includes(area.toLowerCase()) ? `${name} ${area}` : name;
}

export function isUnavailable(state) {
    return !state || state.state === 'unavailable' || state.state === 'unknown';
}

/** The rule of Home Assistant for entity IDs */
export function isEntityId(text) {
    return /^(?!.+__)(?!_)[\da-z_]+(?<!_)\.(?!_)[\da-z_]+(?<!_)$/.test(text);
}

const DOMAIN_ICONS = { cover: 'window-shutter', number: 'tune', input_number: 'tune' };

/** Icon of an entity: the component of Home Assistant if it is available */
export function stateIcon(hass, state) {
    if (state && customElements.get('ha-state-icon')) {
        return h('ha-state-icon', { class: 'icon', '.hass': hass, '.stateObj': state });
    }
    return icon(state ? DOMAIN_ICONS[domainOf(state.entity_id)] || 'eye' : 'alert-circle-outline');
}

/** Converts a plain state string the way the backend does: on/off -> boolean, numeric -> number */
export function convertValue(raw) {
    const text = String(raw);
    const word = text.toLowerCase();
    if (word === 'on' || word === 'true') {
        return true;
    }
    if (word === 'off' || word === 'false') {
        return false;
    }
    if (text.trim() !== '' && Number.isFinite(Number(text))) {
        return Number(text);
    }
    return text;
}

/** Value of an entity as the backend sees it. `undefined` if it has none at the moment. */
export function entityValue(state) {
    if (isUnavailable(state)) {
        return undefined;
    }
    if (domainOf(state.entity_id) === 'cover') {
        const position = state.attributes.current_position;
        if (typeof position === 'number') {
            return position;
        }
        return state.state === 'closed' || state.state === 'closing' ? 0 : 100;
    }
    return convertValue(state.state);
}

/* ------------------------------------------------------------------ window contacts */

const ON_OFF_DOMAINS = ['binary_sensor', 'input_boolean', 'switch', 'schedule'];

/** States a window contact can have, as Home Assistant stores them, or null if only the current one is known */
export function contactStates(entityId, state) {
    const domain = domainOf(entityId);
    if (ON_OFF_DOMAINS.includes(domain)) {
        return ['off', 'on'];
    }
    if (domain === 'cover') {
        return ['closed', 'open'];
    }
    if (domain === 'lock') {
        return ['locked', 'unlocked'];
    }
    const options = state?.attributes.options;
    // "none" means "not configured"
    return Array.isArray(options) ? options.map(String).filter(option => option !== 'none') : null;
}

/** Two states with the same key are the same for the backend, e.g. `off` and the `false` of older configurations */
export function contactKey(entityId, state) {
    const text = String(state).trim();
    if (domainOf(entityId) === 'cover') {
        return { closed: '0', closing: '100', open: '100', opening: '100' }[text] ?? String(convertValue(text));
    }
    return String(convertValue(text));
}

/** The states "closed" and "tilted" for a newly selected contact: those already chosen if it has them */
export function contactDefaults(entityId, state, { triggerState, triggerStateTilted } = {}) {
    const states = contactStates(entityId, state) || [];
    const keep = value => value && states.find(s => contactKey(entityId, s) === contactKey(entityId, value));
    const closed = states.filter(s => s.toLowerCase() === 'closed');
    const standard = domainOf(entityId) === 'binary_sensor' ? 'off' : closed.length === 1 ? closed[0] : 'none';
    return { triggerState: keep(triggerState) || standard, triggerStateTilted: (states.length > 2 && keep(triggerStateTilted)) || 'none' };
}

/** The state "tilted" of a newly selected second contact, `none` if it is not obvious */
export function tiltedDefault(entityId, state) {
    const states = contactStates(entityId, state) || [];
    const tilted = states.filter(s => s.toLowerCase() === 'tilted');
    return ON_OFF_DOMAINS.includes(domainOf(entityId)) ? 'on' : tilted.length === 1 ? tilted[0] : 'none';
}

/** Whether an entity like a switch is on, unavailable ones are off */
export const isOn = state => !isUnavailable(state) && !!convertValue(state.state);

/** Range, unit and access of the level of a shutter */
export function levelInfo(state) {
    const attributes = state?.attributes || {};
    if (state && domainOf(state.entity_id) === 'cover') {
        const canSet = (Number(attributes.supported_features) & COVER_SET_POSITION) !== 0;
        // without position the shutter only knows open and closed
        return { min: 0, max: 100, step: canSet ? 1 : 100, unit: '%', writable: !isUnavailable(state) };
    }
    return {
        min: typeof attributes.min === 'number' ? attributes.min : 0,
        max: typeof attributes.max === 'number' ? attributes.max : 100,
        step: typeof attributes.step === 'number' && attributes.step > 0 ? attributes.step : 1,
        unit: attributes.unit_of_measurement ?? '%',
        writable: !isUnavailable(state) && LEVEL_DOMAINS.includes(domainOf(state.entity_id)),
    };
}

/** The cover has slats or can be tilted */
export function canTilt(state) {
    return !!state && domainOf(state.entity_id) === 'cover' && (Number(state.attributes.supported_features) & COVER_SET_TILT) !== 0;
}

/** Type of the device an entity probably belongs to. Many roller blinds have the device class `blind`, so only the tilt counts. */
export function suggestedType(state) {
    return state?.attributes.device_class === 'awning' ? 'awning' : canTilt(state) ? 'blind' : 'shutter';
}

/** State of an entity as Home Assistant shows it */
export function formatState(hass, state, value) {
    try {
        const text = value === undefined ? hass.formatEntityState(state) : hass.formatEntityState(state, value);
        if (text) {
            return text;
        }
    } catch {
        // older frontend or not loaded yet
    }
    const unit = value === undefined ? state.attributes.unit_of_measurement : '';
    return `${value ?? state.state}${unit ? ` ${unit}` : ''}`;
}

/** Current value of an entity as help text, for a cover with its position */
export function describeValue(hass, state) {
    const shown = formatState(hass, state);
    const position = state.attributes.current_position;
    return domainOf(state.entity_id) === 'cover' && typeof position === 'number' && !isUnavailable(state) && !/\d/.test(shown)
        ? `${shown} (${position} %)`
        : shown;
}

/** The entity has a value but not the kind the field needs: translation key of the hint or null */
export function wrongKind(kind, state) {
    const value = entityValue(state);
    if (value === undefined) {
        return null;
    }
    if (kind === 'boolean' && typeof value !== 'boolean') {
        return 'no on off entity';
    }
    return ['temperature', 'light'].includes(kind) && typeof value !== 'number' ? 'no number entity' : null;
}

/** Entities matching a search text (all words must be found in the name or the ID), sorted by name */
export function findEntities(hass, kind, query, all) {
    const filter = ENTITY_KINDS[kind];
    const words = String(query || '')
        .toLowerCase()
        .split(/\s+/)
        .filter(Boolean);
    const result = [];
    for (const state of Object.values(hass?.states || {})) {
        if (!all && filter && !filter(state)) {
            continue;
        }
        const name = entityName(state, hass);
        const text = `${name} ${state.entity_id}`.toLowerCase();
        if (words.every(word => text.includes(word))) {
            result.push({ id: state.entity_id, name, state });
        }
    }
    return result.sort((a, b) => a.name.localeCompare(b.name) || a.id.localeCompare(b.id));
}

/** Locale for numbers, following the number format of the user profile */
export function numberLocale(hass) {
    switch (hass?.locale?.number_format) {
        case 'comma_decimal':
            return 'en-US';
        case 'decimal_comma':
            return 'de';
        case 'space_comma':
            return 'fr';
        case 'system':
            return undefined;
        case 'none':
            return 'en-US';
        default:
            return hass?.locale?.language || hass?.language || 'en';
    }
}

/** Number with at most two decimals */
export function formatNumber(hass, value) {
    try {
        return new Intl.NumberFormat(numberLocale(hass), { maximumFractionDigits: 2, useGrouping: false }).format(value);
    } catch {
        return String(Math.round(value * 100) / 100);
    }
}

/** Level with unit, e.g. `35 %` or `20 cm` */
export function formatLevel(hass, level, unit) {
    const text = formatNumber(hass, level);
    const noSpace = unit === '%' && !['cs', 'de', 'fi', 'fr', 'sk', 'sv'].includes((hass?.language || '').split('-')[0]);
    return noSpace ? `${text}%` : `${text}\u00a0${unit}`;
}
