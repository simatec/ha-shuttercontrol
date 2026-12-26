/**
 * Access to Home Assistant entities: value conversion (same rules as the backend), level information of
 * shutters, search and formatting.
 */
import { h, icon, toStr } from './dom.js';

const COVER_SET_POSITION = 4;

export const domainOf = entityId => String(entityId).split('.')[0];

/** Domains of the entities, which can be used as a shutter */
export const LEVEL_DOMAINS = ['cover', 'number', 'input_number'];
const NUMBER_DOMAINS = ['sensor', 'number', 'input_number'];
const BOOLEAN_DOMAINS = ['binary_sensor', 'input_boolean', 'switch', 'calendar', 'schedule'];
const CONTACT_DOMAINS = ['binary_sensor', 'sensor', 'input_boolean', 'switch', 'input_select', 'select'];

const hasUnit = (state, units) => units.includes(String(state.attributes.unit_of_measurement || '').toLowerCase());

/** Which entities are offered for a kind of field. All others can be shown with "Show all entities". */
export const ENTITY_KINDS = {
    level: state => LEVEL_DOMAINS.includes(domainOf(state.entity_id)),
    contact: state => CONTACT_DOMAINS.includes(domainOf(state.entity_id)),
    boolean: state => BOOLEAN_DOMAINS.includes(domainOf(state.entity_id)),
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

export function entityName(state) {
    return String(state?.attributes?.friendly_name || state?.entity_id || '');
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
    if (text === 'on' || text === 'true') {
        return true;
    }
    if (text === 'off' || text === 'false') {
        return false;
    }
    if (text.trim() !== '' && Number.isFinite(Number(text))) {
        return Number(text);
    }
    return text;
}

/** Value of an entity as the adapter sees it. `undefined` if it has none at the moment. */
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

/** Current value of an entity as help text: the state and, if it differs, the value the adapter works with */
export function describeValue(hass, state) {
    const shown = formatState(hass, state);
    const value = entityValue(state);
    if (value === undefined) {
        return shown;
    }
    if (domainOf(state.entity_id) === 'cover') {
        return `${shown} (${value} %)`;
    }
    const text = toStr(value);
    // "21,5 °C" and 21.5 are the same for the user
    return typeof value === 'number' || shown === text ? shown : `${shown} (${text})`;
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
        const name = entityName(state);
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
