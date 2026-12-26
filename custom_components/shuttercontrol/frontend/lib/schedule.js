/**
 * The drives of today, calculated from the configuration and the times of the backend. Drives that depend on a
 * sensor or on the height of the sun have no time and are not part of it.
 */
import { areaText, getAreas } from './areas.js';
import { deviceName } from './config-defs.js';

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
 * @param {number} monthDay today, see getNow()
 * @returns {{ minutes: number, time: string, direction: 'up' | 'down', names: string[] }[]}
 */
export function getDrives(t, config, values, shutters, monthDay) {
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
            if (area) {
                if (type === area.id || values[`control.auto${area.token}`]?.val) {
                    minutes = toMinutes(values[`info.${direction}Time${area.token}`]?.val);
                    name = areaText(t, config, area, 'name');
                }
            } else {
                minutes = toMinutes(values[SUN_TYPES[direction][type]]?.val);
                if (minutes !== null) {
                    minutes = (minutes + (Number(config[SUN_TYPES[direction].delay]) || 0) + 1440) % 1440;
                }
            }
            if (minutes === null) {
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
