/**
 * The drives of today, calculated from the configuration and the times of the backend. Drives that depend on a
 * sensor or on the height of the sun have no time and are not part of it, except for the latest opening by brightness.
 */
import { areaText, getAreas, isSunProtectOnly } from './areas.js';
import { deviceName, parseNumber } from './config-defs.js';

/** Minutes since midnight of a time like `06:30`, null if there is none */
export function toMinutes(time) {
    const match = /^(\d{1,2}):(\d{2})/.exec(String(time ?? ''));
    return match ? Number(match[1]) * 60 + Number(match[2]) : null;
}

const pad = number => String(number).padStart(2, '0');
export const toTime = minutes => `${pad(Math.floor(minutes / 60))}:${pad(minutes % 60)}`;

/** Current date and time where Home Assistant is, the browser can be in another time zone */
export function getNow(hass, date = new Date()) {
    const options = { hourCycle: 'h23', month: 'numeric', day: 'numeric', hour: 'numeric', minute: 'numeric' };
    let parts;
    try {
        parts = new Intl.DateTimeFormat('en', { ...options, timeZone: hass?.config?.time_zone }).formatToParts(date);
    } catch {
        parts = new Intl.DateTimeFormat('en', options).formatToParts(date);
    }
    const value = Object.fromEntries(parts.map(part => [part.type, Number(part.value)]));
    return { minutes: value.hour * 60 + value.minute, monthDay: value.month * 100 + value.day };
}

/** The same rule as in the backend: `DD.MM.`, the period can include the turn of the year */
function isInPeriod(today, start, end) {
    const [from, to] = [start, end].map(text => {
        const match = /^\s*(\d+)\.\s*(\d+)/.exec(String(text ?? ''));
        return match ? Number(match[2]) * 100 + Number(match[1]) : null;
    });
    if (from === null || to === null) {
        return false;
    }
    return from <= to ? from <= today && today <= to : today >= from || today <= to;
}

/** Modes of a shutter that was closed for the night, and modes that rule this out */
const NIGHT_MODES = ['down', 'middle', 'Xmas', 'frost', 'OpenInSunProtect'];
const DAY_MODES = ['up', 'sunProtect', 'manu_sunProtect'];

/**
 * The shutter is still closed for the night, so it opens at the latest opening. After the nightly reset, with an open
 * window, during an alarm and in the manual mode the mode does not tell it, then the position decides.
 *
 * @param {string} mode state of the backend
 * @param {any} level current position
 * @param {any[]} dayLevels positions of the open shutter and of the sun protection
 */
export function isClosedForNight(mode, level, dayLevels) {
    if (NIGHT_MODES.includes(mode) || DAY_MODES.includes(mode)) {
        return NIGHT_MODES.includes(mode);
    }
    const position = parseNumber(level);
    return Number.isFinite(position) && !dayLevels.some(value => parseNumber(value) === position);
}

/** Drives that follow the sun: type of the shutter, state with the time, setting with the delay in minutes */
const SUN_TYPES = {
    up: { sunrise: 'info.Sunrise', 'goldenhour End': 'info.GoldenHourEnd', delay: 'astroDelayUp' },
    down: { sunset: 'info.Sunset', goldenhour: 'info.GoldenHour', delay: 'astroDelayDown' },
};

/**
 * Drives of today, sorted by time. The shutters of an area have the name of the area.
 *
 * @param {(key: string, ...args: any[]) => string} t translate function
 * @param {object} config saved configuration
 * @param {object} values states of the backend
 * @param {{ name: string, enabled: boolean, typeUp: string, typeDown: string, inSummerNotDown: boolean }[]} shutters
 * @param {{ monthDay: number, minutes: number }} now see getNow()
 * @param {object} [checks]
 * @param {(shutter: object, direction: 'up' | 'down') => boolean} [checks.isHeld] the automatic does not move the shutter
 *   at the moment. Drives in the past are kept.
 * @param {(shutter: object) => boolean} [checks.isNight] see isClosedForNight()
 * @returns {{ minutes: number, time: string, direction: 'up' | 'down', names: string[] }[]}
 */
export function getDrives(t, config, values, shutters, { monthDay, minutes: now }, { isHeld = () => false, isNight = () => true } = {}) {
    const areas = getAreas(config);
    const summer = isInPeriod(monthDay, config.SummerStart, config.SummerEnd);
    const drives = new Map();
    for (const shutter of shutters) {
        for (const direction of ['up', 'down']) {
            const [channel, type] = direction === 'up' ? ['autoUp', shutter.typeUp] : ['autoDown', shutter.typeDown];
            const isOff = values[`shutters.${channel}.${deviceName(shutter.name)}`]?.val === false;
            if (!shutter.enabled || isOff || (direction === 'down' && summer && shutter.inSummerNotDown)) {
                continue;
            }
            const area = areas.find(({ id }) => type === id || type === `${id}-auto`);
            let minutes = null;
            let name = shutter.name;
            if (area && isSunProtectOnly(config, area)) {
                continue;
            }
            if (area) {
                if (type === area.id || values[`control.auto${area.token}`]?.val) {
                    minutes = toMinutes(values[`info.${direction}Time${area.token}`]?.val);
                    name = areaText(t, config, area, 'name');
                }
            } else if (direction === 'up' && type === 'lightsensor') {
                // only if the light sensor does not open it before
                const latest = toMinutes(config.lightsensorUpMax);
                if (latest > now && isNight(shutter)) {
                    minutes = latest;
                    name = t('%s (at the latest)', name);
                }
            } else {
                minutes = toMinutes(values[SUN_TYPES[direction][type]]?.val);
                if (minutes !== null) {
                    minutes = (minutes + (Number(config[SUN_TYPES[direction].delay]) || 0) + 1440) % 1440;
                }
            }
            if (minutes === null || (minutes > now && isHeld(shutter, direction))) {
                continue;
            }
            const key = `${minutes}-${direction}`;
            if (!drives.has(key)) {
                drives.set(key, { minutes, time: toTime(minutes), direction, names: [] });
            }
            const { names } = drives.get(key);
            if (!names.includes(name)) {
                names.push(name);
            }
        }
    }
    return [...drives.values()].sort((a, b) => a.minutes - b.minutes);
}
