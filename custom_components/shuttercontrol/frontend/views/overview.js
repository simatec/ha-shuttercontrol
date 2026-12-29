/**
 * Overview: a summary with the next drives and the course of the day, below the areas with their shutters.
 */
import { button, h, icon, iconButton, isTrue, setText, switchInput } from '../lib/dom.js';
import { openDialog, toast } from '../lib/dialogs.js';
import { canTilt, domainOf, entityName, entityValue, formatLevel, formatNumber, isOn, isUnavailable, levelInfo } from '../lib/ha.js';
import { areaIcon, areaIdOf, areaOfShutter, areaText, getAreas, getSetting, isSunProtectOnly } from '../lib/areas.js';
import { splitColumns } from '../lib/columns.js';
import { deviceName, extendedLevel, isAwning, isBlind, labelText, retractedLevel, typeDownOptions, typeUpOptions } from '../lib/config-defs.js';
import { countText } from '../lib/plural.js';
import { getDrives, getNow, isClosedForNight, toMinutes, toTime } from '../lib/schedule.js';

/** Buttons for all shutters */
const ALL_ACTIONS = [
    { id: 'openAll', short: 'Open', label: 'Open all shutters', icon: 'arrow-up' },
    { id: 'closeAll', short: 'Close', label: 'Close all shutters', icon: 'arrow-down' },
    { id: 'sunProtect', short: 'Sun protection', label: 'Move shutters into the sun protection', icon: 'sun-angle' },
    { id: 'autoAll', short: 'Automatic mode', label: 'Automatic mode for all shutters', icon: 'refresh-auto' },
];

/** Buttons of an area, the ID ends with the token of the area */
const AREA_ACTIONS = [
    { id: 'open', icon: 'arrow-up' },
    { id: 'sunProtect', icon: 'sun-angle' },
    { id: 'close', icon: 'arrow-down' },
];

const MODES = [
    { id: 'control.Holiday', label: 'Holiday', icon: 'beach' },
    { id: 'control.schoolfree', label: 'Schoolfree', icon: 'school' },
    { id: 'control.Xmas', label: 'Christmas time', icon: 'pine-tree' },
    { id: 'control.pause', label: 'Pause', icon: 'pause' },
];

/** Entities of the alarms, the key is also the setting */
const ALARMS = [
    { id: 'alarmFire', label: 'status_fire' },
    { id: 'alarmWind1', label: 'status_wind1' },
    { id: 'alarmWind2', label: 'status_wind2' },
    { id: 'alarmRain', label: 'status_rain' },
    { id: 'alarmFrost', label: 'status_frost' },
];

const SUN_STATES = [
    { id: 'info.Sunrise', label: 'Sunrise Time', icon: 'weather-sunset-up' },
    { id: 'info.Sunset', label: 'Sunset Time', icon: 'weather-sunset-down' },
    { id: 'info.GoldenHourEnd', label: 'End GoldenHour', icon: 'weather-sunny' },
    { id: 'info.GoldenHour', label: 'Start GoldenHour', icon: 'weather-sunset' },
    { id: 'info.Elevation', label: 'current Elevation', unit: '°', icon: 'sun-angle-outline' },
    { id: 'info.Azimut', label: 'current Azimut', unit: '°', icon: 'sun-compass' },
];

/** Automatic of a single shutter */
const SWITCHES = [
    { channel: 'autoUp', title: 'Automatic opening', icon: 'arrow-up', type: 'typeUp', options: typeUpOptions, awning: { title: 'Automatic opening (retracting)' } },
    { channel: 'autoDown', title: 'Automatic closing', icon: 'arrow-down', type: 'typeDown', options: typeDownOptions, awning: { title: 'Automatic closing in the evening' } },
    { channel: 'autoSun', title: 'Automatic sun protection', icon: 'sun-angle' },
];

/** At most so many names of paused shutters are in the summary */
const MAX_PAUSED = 3;

/** All values the adapter writes to `shutters.autoState.<name>` */
const STATUS = {
    none: { label: 'status_none' },
    up: { label: 'status_up' },
    down: { label: 'status_down' },
    middle: { label: 'status_middle' },
    Xmas: { label: 'status_Xmas' },
    sunProtect: { label: 'status_sunProtect', sun: true },
    manu_sunProtect: { label: 'status_manu_sunProtect', sun: true },
    OpenInSunProtect: { label: 'status_OpenInSunProtect' },
    Manu_Mode: { label: 'status_Manu_Mode' },
    triggered: { label: 'status_triggered' },
    frost: { label: 'status_frost', alarm: true },
    alarmFrost: { label: 'status_frost', alarm: true },
    rain: { label: 'status_rain', alarm: true },
    alarmRain: { label: 'status_rain', alarm: true },
    fire: { label: 'status_fire', alarm: true },
    alarmFire: { label: 'status_fire', alarm: true },
    wind1: { label: 'status_wind1', alarm: true },
    wind2: { label: 'status_wind2', alarm: true },
};

/** Modes that say the same as the position of the shutter */
const PLAIN_MODES = ['none', 'up', 'down'];

/** Bit of `supported_features` of a cover */
const COVER_STOP = 8;

/** Smallest width (px) of the page for two and three columns */
const COLUMN_WIDTHS = [680, 1360];

/** Markers of the day line closer than this (minutes) share one arrow */
const MARKER_DISTANCE = 40;

const driveKey = drive => `${drive.minutes}-${drive.direction}`;

/** Fast level changes within this time (ms) are sent as one value */
const LEVEL_WRITE_DELAY = 400;

const isEmpty = value => value === undefined || value === null || value === '';

/** Range and value of a tilt or null if the device cannot be tilted. `isOwn`: the entity also drives the device. */
function tiltInfo(state, isOwn) {
    if (!state) {
        return null;
    }
    if (domainOf(state.entity_id) !== 'cover') {
        return isOwn ? null : { ...levelInfo(state), value: entityValue(state) };
    }
    const hasTilt = canTilt(state);
    if (!hasTilt && isOwn) {
        return null;
    }
    const value = state.attributes[hasTilt ? 'current_tilt_position' : 'current_position'];
    return { min: 0, max: 100, step: 1, unit: '%', writable: !isUnavailable(state), value: value ?? undefined };
}

export class OverviewView {
    /**
     * @param {object} ctx context of the panel
     * @param {{ values: object, running: boolean, received: boolean, paused: boolean, held: object }} live states of the backend
     */
    constructor(ctx, live) {
        this.ctx = ctx;
        this.live = live;
        this.rows = [];
        this.updaters = [];
        this.columnCount = 1;
        const { t } = ctx;
        this.alert = h('div', { class: 'alert', role: 'alert', hidden: true }, icon('alert-outline'), t('Instance is not running'));
        this.summary = h('div');
        this.columns = h('div', { class: 'columns' });
        this.sections = h('div', { class: 'sections' }, this.summary, this.columns);
        this.empty = h(
            'div',
            { class: 'center empty' },
            icon('window-shutter'),
            h('h2', null, t('No shutters yet')),
            h('p', null, t('Add your first shutter. After that you choose when it opens and closes.')),
            button(t('Go to the shutters'), null, () => ctx.goto('shutters'), 'filled', { 'data-action': 'goto-shutters' }),
        );
        // has no height, so the change of the columns does not change the size of the observed element
        const ruler = h('div');
        this.el = h('div', { class: 'overview' }, ruler, this.alert, this.empty, this.sections);
        this.setConfig(ctx.store.saved);
        ctx.watch(this.el, {
            ids: () =>
                [
                    ...this.rows.map(row => row.entityId),
                    ...this.shutters.map(shutter => shutter.tilt?.entityId),
                    ...ALARMS.map(alarm => this.config[alarm.id]),
                ].filter(Boolean),
            update: () => this.updateLevels(),
        });
        new ResizeObserver(([{ contentRect }]) => {
            // the width is 0 while another page is shown
            if (contentRect.width) {
                this.setColumns(1 + COLUMN_WIDTHS.filter(width => contentRect.width >= width).length);
            }
        }).observe(ruler);
    }

    /** Shows the areas and the shutters of the saved configuration */
    setConfig(config) {
        const areas = getAreas(config);
        const shutters = (config.events || []).flatMap((event, index) =>
            event && typeof event.shutterName === 'string'
                ? [
                      {
                          index,
                          name: event.shutterName,
                          entityId: event.name || '',
                          enabled: isTrue(event.enabled),
                          typeUp: event.typeUp,
                          typeDown: event.typeDown,
                          awning: isAwning(event) ? { retracted: retractedLevel(event), extended: extendedLevel(event), wait: 2 * (Number(event.awningTiltWait) || 0) + 10 } : null,
                          tilt: isAwning(event)
                              ? { entityId: event.awningTiltEntity || event.name || '', label: 'Tilt', icon: 'awning' }
                              : isBlind(event)
                                ? { entityId: event.blindTiltEntity || event.name || '', label: 'Slats', icon: 'slats' }
                                : null,
                          inSummerNotDown: isTrue(event.inSummerNotDown),
                          pauseEntity: event.pauseEntity || '',
                          // a blind can have the same position at night and in the sun protection, with other slats
                          dayLevels: [event.heightUp, event.heightDownSun].filter(level => !isBlind(event) || Number(level) !== Number(event.heightDown)),
                          holds: { up: isTrue(event.manualHoldsUp), down: isTrue(event.manualHoldsDown) },
                          area: areaOfShutter(config, event)?.id,
                          closingArea: areaIdOf(event, 'typeDown'),
                      },
                  ]
                : [],
        );
        const key = JSON.stringify([areas.map(area => [area.id, ...['name', 'icon', 'automatic'].map(attr => getSetting(config, area.attrs[attr]))]), shutters]);
        this.config = config;
        if (key === this.key) {
            this.updateSummary();
            return;
        }
        this.key = key;
        this.flush();
        this.updaters = [];
        this.rows = [];
        this.shutters = shutters;
        this.summary.replaceChildren(this.renderSummary());
        const others = shutters.filter(shutter => !shutter.area);
        // areas that no shutter opens or closes with are only on the page "Areas"
        const used = areas.filter(area => this.shuttersOf(area).all.length);
        this.cards = [
            ...used.map(area => this.card(this.renderArea(area))),
            others.length ? this.card(this.section(icon('window-shutter'), this.ctx.t('Other shutters'), this.renderShutters(others))) : null,
        ].filter(Boolean);
        this.layout();
        this.sections.hidden = !shutters.length;
        this.empty.hidden = shutters.length > 0;
        this.update();
    }

    card(...children) {
        return h('div', { class: 'card' }, children);
    }

    /** Heading of an area with its shutters */
    section(symbol, title, ...children) {
        return h(
            'section',
            { class: 'section' },
            h('header', { class: 'section-head' }, h('div', { class: 'section-main' }, symbol, h('div', { class: 'section-text' }, h('h2', { class: 'section-title' }, title)))),
            children,
        );
    }

    setColumns(count) {
        if (count !== this.columnCount) {
            this.columnCount = count;
            this.layout();
        }
    }

    /** Divides the cards into columns, the heights are estimated from the number of rows */
    layout() {
        const weights = this.cards.map(card => 0.5 + card.querySelectorAll('.section, .shutter').length);
        const starts = splitColumns(weights, this.columnCount);
        this.columns.replaceChildren(...starts.map((start, i) => h('div', { class: 'cards' }, this.cards.slice(start, starts[i + 1]))));
        // e.g. only one card on a wide screen
        this.sections.style.setProperty('--columns', starts.length);
    }

    /* -------------------------------------------------------------- commands */

    async send(message) {
        try {
            await this.ctx.hass.callWS(message);
            return true;
        } catch (e) {
            toast(this.ctx, e?.code === 'alarm' ? this.ctx.t('awning alarm error') : `${this.ctx.t('Error')}: ${e?.message || e?.code || e}`, true);
            return false;
        }
    }

    /** Writes a state of the adapter. The switch goes back to the real value if this fails. */
    async setState(id, val, input) {
        const ok = await this.send({ type: 'shuttercontrol/state/set', state_id: id, val });
        if (!ok && input) {
            input.checked = !!this.live.values[id]?.val;
        }
    }

    /** Button that writes `true` into a control state */
    control(id, label, iconName, text) {
        const el = text
            ? h('button', { type: 'button', class: 'control', 'aria-label': label, title: label }, icon(iconName), h('span', null, text))
            : iconButton(iconName, label, null, { class: 'control' });
        el.dataset.action = id;
        el.addEventListener('click', () => void this.setState(`control.${id}`, true));
        this.updaters.push(() => (el.disabled = !this.live.running));
        return el;
    }

    /** Switch of a state. `updaters` is the list that keeps it up to date. */
    stateSwitch(id, label, updaters, onChange) {
        const input = switchInput(label, false, () => void this.setState(id, input.checked, input), { 'data-state': id });
        updaters.push(changed => {
            if (!changed || changed.has(id)) {
                input.checked = !!this.live.values[id]?.val;
                onChange?.(input.checked);
            }
        });
        return input;
    }

    /** The same switch as a chip */
    stateChip(id, label, iconName, text, props = {}) {
        const input = this.stateSwitch(id, label, this.updaters);
        input.className = 'chip-input';
        return h('label', { ...props, class: 'chip toggle' }, input, icon(iconName), h('span', null, text));
    }

    /* -------------------------------------------------------------- summary */

    renderSummary() {
        const { t } = this.ctx;
        this.headline = h('h2', { class: 'headline' });
        this.next = h('div', { class: 'next' });
        this.alarms = h('div', { class: 'chips', role: 'status', hidden: true });
        const marker = (id, iconName) => {
            const value = h('span', { 'data-state': id });
            return { id, value, el: h('span', { class: 'day-time' }, icon(iconName), value) };
        };
        const [sunrise, sunset] = [marker('info.Sunrise', 'weather-sunset-up'), marker('info.Sunset', 'weather-sunset-down')];
        this.day = {
            sunrise,
            sunset,
            drives: h('span', { class: 'day-drives' }),
            light: h('span', { class: 'day-light' }),
            now: h('span', { class: 'day-now', 'data-entries': 'now' }),
            tip: h('span', { class: 'day-tip', 'aria-hidden': 'true', hidden: true }),
        };
        sunrise.el.dataset.entries = 'sunrise';
        sunset.el.dataset.entries = 'sunset';
        this.day.light.dataset.entries = 'sunrise sunset';
        this.day.line = h('span', { class: 'day-line' }, this.day.light, this.day.now);
        this.day.el = h(
            'button',
            {
                type: 'button',
                class: 'day',
                'data-action': 'sun',
                onclick: e => {
                    this.showTip(null);
                    this.openDay(e.target.closest('[data-entries]')?.dataset.entries.split(' '));
                },
                // a finger opens the dialog
                onpointerover: e => this.showTip(e.pointerType === 'mouse' ? e.target.closest('[data-tip]') : null),
                onpointerleave: () => this.showTip(null),
            },
            this.day.drives,
            this.day.line,
            h('span', { class: 'day-times' }, sunrise.el, sunset.el),
            this.day.tip,
        );
        this.shown = {};
        return h(
            'section',
            { class: 'card summary' },
            h(
                'div',
                { class: 'summary-head' },
                h('div', { class: 'summary-text' }, this.headline, this.next, this.alarms),
                h('div', { class: 'actions', role: 'group', 'aria-label': t('All shutters') }, ALL_ACTIONS.map(action => this.control(action.id, t(action.label), action.icon, t(action.short)))),
            ),
            this.day.el,
            h('div', { class: 'chips' }, MODES.map(mode => this.stateChip(mode.id, t(mode.label), mode.icon, t(mode.label)))),
        );
    }

    /** What holds a shutter, as the backend decides it. A pause of all shutters is included. */
    heldOf(shutter) {
        return (this.live.running && this.live.held[deviceName(shutter.name)]) || { paused: false, sleep: false, locked: false };
    }

    /** Why it is paused: `{ by }` with the name of the entity if it is not the switch */
    pauseReason(stateId, entityId) {
        const isSwitch = !entityId || !!this.live.values[stateId]?.val;
        return { by: isSwitch ? '' : entityName(this.ctx.hass?.states?.[entityId]) || entityId };
    }

    /** The pause of all shutters or null */
    get paused() {
        return this.live.running && this.live.paused ? this.pauseReason('control.pause', this.config.pauseEntity) : null;
    }

    /** The pause of a single shutter or null, also null while all are paused */
    ownPause(shutter) {
        const isPaused = !this.paused && this.heldOf(shutter).paused;
        return isPaused ? this.pauseReason(`shutters.pause.${deviceName(shutter.name)}`, shutter.pauseEntity) : null;
    }

    /** What is paused at the moment, for the summary. Empty if nothing is. */
    pauseText() {
        const { t } = this.ctx;
        const { paused } = this;
        if (paused) {
            return paused.by ? t('Automatic paused by %s', paused.by) : t('Automatic paused');
        }
        const names = this.shutters.filter(shutter => shutter.enabled && this.ownPause(shutter)).map(({ name }) => name);
        const more = names.length - MAX_PAUSED;
        return names.length ? t('Paused: %s', names.slice(0, MAX_PAUSED).join(', ') + (more > 0 ? ` +${more}` : '')) : '';
    }

    /** The automatic does not open or close the shutter at the moment */
    isHeld(shutter, direction) {
        const manual = this.live.values[`shutters.autoState.${deviceName(shutter.name)}`]?.val === 'Manu_Mode';
        const { paused, sleep, locked } = this.heldOf(shutter);
        return paused || (sleep && direction === 'up') || (locked && direction === 'down') || (manual && shutter.holds[direction]);
    }

    isNight(shutter) {
        const mode = this.live.values[`shutters.autoState.${deviceName(shutter.name)}`]?.val;
        return isClosedForNight(mode, entityValue(this.ctx.hass?.states?.[shutter.entityId]), shutter.dayLevels);
    }

    /** Runs the function only if the values are different from the last time */
    refresh(name, values, show) {
        const key = JSON.stringify(values);
        if (this.shown[name] !== key) {
            this.shown[name] = key;
            show();
        }
    }

    updateSummary() {
        const { ctx, live } = this;
        const { t } = ctx;
        if (!this.rows.length) {
            return;
        }
        const count = kind => this.rows.filter(row => row.kind === kind).length;
        const counts = ['open', 'sun', 'closed', 'extended', 'retracted', 'unavailable', 'disabled'].map(count);
        this.refresh('headline', counts, () => {
            const [open, sun, closed, extended, retracted, unavailable, disabled] = counts;
            const total = open + sun + closed + extended + retracted + unavailable;
            const part = (key, number, className) => (number ? h('span', { class: className }, countText(ctx, key, number)) : null);
            let parts = [part('count open', open), part('count sun', sun), part('count closed', closed), part('count extended', extended), part('count retracted', retracted)];
            if (total > 1 && (open === total || closed === total)) {
                parts = [h('span', null, t(open ? 'All open' : 'All closed'))];
            }
            parts = [...parts, part('count unavailable', unavailable), part('count disabled', disabled, 'muted')].filter(Boolean);
            this.headline.replaceChildren(...parts.flatMap((el, i) => {
                if (i < parts.length - 1) {
                    el.append(',');
                }
                return i ? [' ', el] : [el];
            }));
        });

        const now = getNow(ctx.hass);
        const drives = this.getDrives(now);
        const upcoming = drives.filter(drive => drive.minutes > now.minutes).slice(0, 2);
        this.refresh('next', [upcoming, drives.length > 0], () => {
            const text = upcoming.length ? t('Next') : drives.length ? t('No more drives today') : '';
            this.next.hidden = !text;
            this.next.replaceChildren(h('span', { class: 'next-label' }, text), ...upcoming.map(drive => this.renderDrive(drive)));
        });

        const active = ALARMS.filter(alarm => {
            return (
                isOn(ctx.hass?.states?.[this.config[alarm.id]]) ||
                this.shutters.some(({ name, enabled }) => enabled && STATUS[live.values[`shutters.autoState.${deviceName(name)}`]?.val]?.label === alarm.label)
            );
        });
        const paused = this.pauseText();
        this.refresh('alarms', [active.map(alarm => alarm.id), paused], () => {
            const chip = (className, iconName, text) => h('span', { class: `chip ${className}` }, icon(iconName), h('span', null, text));
            this.alarms.hidden = !active.length && !paused;
            this.alarms.replaceChildren(...active.map(alarm => chip('alarm', 'alert-outline', t(alarm.label))), ...(paused ? [chip('paused', 'pause', paused)] : []));
        });

        this.updateDay(now.minutes, drives, upcoming[0]);
        // the time goes on without any message
        this.clock ??= setInterval(() => {
            if (this.el.isConnected) {
                this.updateSummary();
            } else {
                clearInterval(this.clock);
                this.clock = null;
            }
        }, 20000);
    }

    /** Drives of today, none if the backend is stopped */
    getDrives(now) {
        const checks = { isHeld: (shutter, direction) => this.isHeld(shutter, direction), isNight: shutter => this.isNight(shutter) };
        return this.live.running ? getDrives(this.ctx.t, this.config, this.live.values, this.shutters, now, checks) : [];
    }

    /** Text of a drive: direction, time and the first areas */
    renderDrive({ direction, time, names }) {
        const { t } = this.ctx;
        const label = t(direction === 'up' ? 'opens %s' : 'closes %s', time);
        const more = names.length - 3;
        return h(
            'span',
            { class: 'next-drive', title: `${names.join(', ')}: ${label}` },
            icon(direction === 'up' ? 'arrow-up' : 'arrow-down'),
            h('span', { class: 'visually-hidden' }, `${label}: `),
            h('strong', { 'aria-hidden': 'true' }, time),
            h('span', { class: 'next-names' }, names.slice(0, 3).join(', '), more > 0 ? ` +${more}` : ''),
        );
    }

    /** Line of the day with the daylight, the drives and the current time */
    updateDay(now, drives, next) {
        const { t } = this.ctx;
        const { el, sunrise, sunset, light, line, now: dot, drives: markers } = this.day;
        const position = minutes => `${(minutes / 1440) * 100}%`;
        const [rise, set] = [sunrise, sunset].map(({ id }) => toMinutes(this.live.values[id]?.val));
        const isDay = rise !== null && set !== null && now >= rise && now < set;
        dot.style.setProperty('--at', position(now));
        dot.classList.toggle('night', !isDay);
        dot.dataset.tip = `${t('Now')}: ${toTime(now)}`;
        this.refresh('sun', [rise, set], () => {
            light.hidden = rise === null || set === null || set <= rise;
            light.style.setProperty('--at', position(rise ?? 0));
            light.style.setProperty('--length', position((set ?? 0) - (rise ?? 0)));
            for (const [marker, minutes] of [[sunrise, rise], [sunset, set]]) {
                setText(marker.value, this.formatValue(marker.id));
                marker.el.style.setProperty('--at', position(minutes ?? (marker === sunrise ? 480 : 960)));
                marker.el.dataset.tip = `${t(marker === sunrise ? 'Sunrise Time' : 'Sunset Time')}: ${this.formatValue(marker.id)}`;
            }
            light.dataset.tip = `${t('Daylight')}: ${this.formatValue(sunrise.id)} – ${this.formatValue(sunset.id)}`;
            line.toggleAttribute('data-tip', !light.hidden);
            if (!light.hidden) {
                line.dataset.tip = t('Night');
            }
            const label = SUN_STATES.slice(0, 2).map(info => `${t(info.label)} ${this.formatValue(info.id)}`).join(', ');
            el.setAttribute('aria-label', `${t('Course of the day')}: ${label}`);
        });
        this.refresh('drives', [drives, next, drives.filter(drive => drive.minutes <= now).length], () => {
            // an arrow also stands for the drives shortly after it
            const shown = [];
            for (const drive of drives) {
                const last = shown.findLast(marker => marker.drive.direction === drive.direction);
                if (last && drive !== next && drive.minutes - last.drive.minutes < MARKER_DISTANCE) {
                    last.all.push(drive);
                } else {
                    shown.push({ drive, all: [drive] });
                }
            }
            markers.replaceChildren(
                ...shown.map(({ drive, all }) => {
                    const state = drive === next ? 'upcoming' : drive.minutes <= now ? 'past' : '';
                    const marker = h('span', { class: `day-drive ${state}`.trim() }, icon(drive.direction === 'up' ? 'arrow-up' : 'arrow-down'));
                    marker.style.setProperty('--at', position(drive.minutes));
                    marker.dataset.entries = all.map(driveKey).join(' ');
                    marker.dataset.tip = all
                        .map(({ direction, time, names }) => `${t(direction === 'up' ? 'opens %s' : 'closes %s', time)}: ${names.join(', ')}`)
                        .join('\n');
                    return marker;
                }),
            );
        });
        if (this.tipTarget) {
            this.showTip(this.tipTarget.isConnected ? this.tipTarget : null);
        }
    }

    /** Description of an entry of the line above it, null hides it */
    showTip(target) {
        const { el, tip } = this.day;
        this.tipTarget = target;
        tip.hidden = !target;
        if (target) {
            setText(tip, target.dataset.tip);
            const box = el.getBoundingClientRect();
            const rect = target.getBoundingClientRect();
            const middle = rect.left + rect.width / 2 - box.left;
            tip.style.left = `${Math.max(0, Math.min(middle - tip.offsetWidth / 2, box.width - tip.offsetWidth))}px`;
        }
    }

    /** Dialog with everything the line of the day shows and the other values of the sun. The `selected` entries are marked. */
    openDay(selected = []) {
        const { t } = this.ctx;
        const updaters = [];
        const stateRow = info => {
            const value = h('span', { class: 'value', 'data-state': info.id });
            updaters.push(() => setText(value, this.formatValue(info.id, info.unit)));
            return h('div', { class: 'list-row' }, icon(info.icon), h('span', null, t(info.label)), value);
        };
        const list = h('div');
        const pauseNote = h('p', { class: 'info-note' }, t('Automatic paused'));
        updaters.push(() => (pauseNote.hidden = !this.paused));
        const sun = ['sunrise', 'sunset'].map((entry, i) => ({ entry, id: SUN_STATES[i].id, el: stateRow(SUN_STATES[i]) }));
        let shown;
        updaters.push(() => {
            const now = getNow(this.ctx.hass);
            const drives = this.getDrives(now);
            const times = sun.map(({ id }) => toMinutes(this.live.values[id]?.val));
            const key = JSON.stringify([now.minutes, drives, times]);
            if (key === shown) {
                return;
            }
            shown = key;
            const rows = [
                ...sun.map((row, i) => ({ ...row, minutes: times[i] ?? 1440 })),
                ...drives.map(drive => ({
                    entry: driveKey(drive),
                    minutes: drive.minutes,
                    el: h(
                        'div',
                        { class: 'list-row' },
                        icon(drive.direction === 'up' ? 'arrow-up' : 'arrow-down'),
                        h('span', null, drive.names.join(', '), h('small', null, t(drive.direction === 'up' ? 'Open' : 'Close'))),
                        h('span', { class: 'value' }, drive.time),
                    ),
                })),
                {
                    entry: 'now',
                    minutes: now.minutes,
                    el: h('div', { class: 'list-row now' }, icon('clock-outline'), h('span', null, t('Now')), h('span', { class: 'value' }, toTime(now.minutes))),
                },
            ].sort((a, b) => a.minutes - b.minutes);
            for (const { el, entry } of rows) {
                el.dataset.entry = entry;
                el.classList.toggle('selected', selected.includes(entry));
            }
            list.replaceChildren(...rows.map(row => row.el));
        });
        this.openInfo(
            {
                title: t('Course of the day'),
                content: [list, pauseNote, h('p', { class: 'info-note' }, t('day line help')), h('h3', { class: 'info-title' }, t('Sun')), SUN_STATES.slice(2).map(stateRow)],
            },
            updaters,
        );
        list.querySelector('.selected')?.scrollIntoView({ block: 'nearest' });
    }

    /** Dialog that is kept up to date. Returns the function to close it. */
    openInfo(options, updaters) {
        const { el, close } = openDialog(this.ctx, { ...options, className: 'small info-dialog', onCancel: () => (this.details = null) });
        updaters.forEach(update => update(null));
        this.details = { el, updaters };
        return close;
    }

    formatValue(id, unit = '') {
        const val = this.live.values[id]?.val;
        if (isEmpty(val)) {
            return '--';
        }
        return `${typeof val === 'number' ? formatNumber(this.ctx.hass, val) : val}${unit}`;
    }

    /* -------------------------------------------------------------- areas */

    /**
     * The shutters of an area: `own` are shown in it, `closing` are opened by another area and shown there, `automatic`
     * use the switch of the area, `hasTimes`: at least one uses the times of the area.
     */
    shuttersOf(area) {
        const automaticType = `${area.id}-auto`;
        const own = this.shutters.filter(shutter => shutter.area === area.id);
        const closing = this.shutters.filter(shutter => shutter.area !== area.id && shutter.closingArea === area.id);
        const all = [...own, ...closing];
        // devices can also only be assigned to the area
        const hasTimes = all.some(({ typeUp, typeDown }) => [typeUp, typeDown].some(type => [area.id, automaticType].includes(type)));
        return { own, closing, all, hasTimes, automatic: all.filter(({ typeUp, typeDown }) => [typeUp, typeDown].includes(automaticType)) };
    }

    closingNote(closing) {
        return closing.length ? h('p', { class: 'section-note' }, this.ctx.t('Also closes here: %s', closing.map(shutter => shutter.name).join(', '))) : null;
    }

    renderArea(area) {
        const { t } = this.ctx;
        const text = kind => areaText(t, this.config, area, kind);
        const { own, closing, hasTimes } = this.shuttersOf(area);
        const section = this.section(areaIcon(this.config, area), text('name'), own.length ? this.renderShutters(own) : null, this.closingNote(closing));
        section.dataset.area = area.id;
        const [head] = section.children;
        const [main] = head.children;
        const name = text('name');
        // without drive times there is nothing to show and no automatic to switch
        const sunOnly = isSunProtectOnly(this.config, area);
        main.lastChild.append(
            h(
                'div',
                { class: 'section-times' },
                !hasTimes
                    ? null
                    : sunOnly
                    ? h('span', { class: 'times-badge' }, icon('sun-angle'), t('Only sun protection'))
                    : [
                          this.areaTime(`info.upTime${area.token}`, 'opens %s', 'arrow-up'),
                          this.areaTime(`info.downTime${area.token}`, 'closes %s', 'arrow-down'),
                      ],
            ),
        );
        // the heading stays a heading, the button lies on top of it
        main.append(h('button', { type: 'button', class: 'cover', 'aria-label': name, title: name, 'data-action': 'area-details', onclick: () => this.openArea(area) }));
        if (hasTimes && !sunOnly) {
            head.append(this.stateChip(`control.auto${area.token}`, text('auto'), 'refresh-auto', t('Automatic'), { title: text('auto') }));
        }
        head.append(
            h('div', { class: 'section-actions' }, AREA_ACTIONS.map(action => this.control(`${action.id}${area.token}`, text(action.id), action.icon))),
        );
        return section;
    }

    /** Time an area opens or closes today */
    areaTime(id, label, iconName) {
        const value = h('span', { 'data-state': id });
        const el = h('span', { class: 'times-badge' }, icon(iconName), value);
        this.updaters.push(() => {
            const time = this.formatValue(id);
            setText(value, time);
            el.title = this.ctx.t(label, time);
        });
        return el;
    }

    /** Dialog with the times and the automatic of an area and what it is good for */
    openArea(area) {
        const { t } = this.ctx;
        const text = kind => areaText(t, this.config, area, kind);
        const { closing, all, automatic, hasTimes } = this.shuttersOf(area);
        const updaters = [];
        const time = (id, label, iconName) => {
            const value = h('span', { class: 'value' });
            updaters.push(() => setText(value, this.formatValue(id)));
            return h('div', { class: 'list-row' }, icon(iconName), h('span', null, t(label)), value);
        };
        const schedule = () => [
            time(`info.upTime${area.token}`, 'Opening today', 'arrow-up'),
            time(`info.downTime${area.token}`, 'Closing today', 'arrow-down'),
            h(
                'label',
                { class: 'list-row' },
                icon('refresh-auto'),
                h('span', null, t('Automatic'), h('small', null, t('for %s of %s shutters', automatic.length, all.length))),
                this.stateSwitch(`control.auto${area.token}`, text('auto'), updaters),
            ),
            h('p', { class: 'info-note' }, t('area automatic help')),
        ];
        const close = this.openInfo(
            {
                title: text('name'),
                content: [
                    hasTimes && !isSunProtectOnly(this.config, area)
                        ? schedule()
                        : h('p', { class: 'info-note' }, t(hasTimes ? 'area sun protection help' : 'area without times help')),
                    closing.length ? h('p', { class: 'info-note' }, this.closingNote(closing).textContent) : null,
                ],
                actions: [
                    button(t('Settings'), null, () => {
                        close();
                        this.ctx.goto('areas');
                    }, 'tonal', { 'data-action': 'area-settings' }),
                ],
            },
            updaters,
        );
    }

    /* -------------------------------------------------------------- shutters */

    renderShutters(shutters) {
        const rows = shutters.map(shutter => this.createRow(shutter));
        this.rows.push(...rows);
        return h('ul', { class: 'shutter-list' }, rows.map(row => row.el));
    }

    createRow(shutter) {
        const { t } = this.ctx;
        const device = deviceName(shutter.name);
        const row = { entityId: shutter.entityId, updaters: [], kind: null, level: null, levelText: '' };
        const symbol = shutter.awning
            ? h('span', { class: 'awning' }, icon('awning-outline'), icon('awning'), icon('alert-circle-outline'))
            : h('span', { class: `window${shutter.tilt ? ' slats' : ''}` }, h('span', { class: 'window-blind' }), icon('alert-circle-outline'));
        const state = h('span', { class: 'shutter-state', 'data-state': `shutters.autoState.${device}` });
        const off = h('span', { class: 'off', title: t('An automatic is switched off') }, icon('timer-off-outline'));
        const mark = (name, text) => h('span', { class: `held ${name}`, title: text }, icon(name), h('span', { class: 'visually-hidden' }, text));
        const pause = mark('pause', t('Paused'));
        const sleep = mark('power-sleep', t('sleep mark'));
        const lock = mark('lock', t('closing lock mark'));
        const stop = iconButton('stop', `${shutter.name}: ${t('Stop')}`, () => {
            row.cancel();
            void this.send(
                // also the rest of its sequence with the tilt
                shutter.tilt
                    ? { type: 'shuttercontrol/stop', name: shutter.entityId }
                    : { type: 'call_service', domain: 'cover', service: 'stop_cover', target: { entity_id: shutter.entityId } },
            );
        }, { class: 'stop', hidden: true });

        row.showState = () => {
            const entity = this.ctx.hass?.states?.[shutter.entityId];
            const { text, alarm, sun, closed, kind } = shutter.awning ? this.describeAwning(shutter, row, entity) : this.describe(shutter, row, entity);
            symbol.classList.toggle('extended', kind === 'extended');
            // the summary shows a pause of all shutters
            pause.hidden = !shutter.enabled || !this.ownPause(shutter);
            sleep.hidden = !shutter.enabled || !this.heldOf(shutter).sleep;
            lock.hidden = !shutter.enabled || !this.heldOf(shutter).locked;
            setText(state, text);
            state.classList.toggle('alarm', alarm);
            state.classList.toggle('sun', sun && shutter.enabled);
            row.kind = !shutter.enabled ? 'disabled' : row.level === null ? 'unavailable' : sun ? 'sun' : (kind ?? (closed ? 'closed' : 'open'));
            row.el?.classList.toggle('unavailable', row.level === null);
            symbol.style.setProperty('--closed', row.level === null ? 0 : 1 - row.level);
            if (shutter.tilt && !shutter.awning) {
                const slats = this.tiltOf(shutter);
                const open = (slats?.value - slats?.min) / (slats?.max - slats?.min);
                symbol.style.setProperty('--open', Number.isFinite(open) ? open : 0.5);
            }
            const moving = ['opening', 'closing'].includes(entity?.state) && domainOf(shutter.entityId) === 'cover';
            const focused = this.ctx.isFocused(stop);
            // an awning tilts before it travels
            const stoppable = moving || (row.waits && domainOf(shutter.entityId) === 'cover');
            stop.hidden = !stoppable || !(Number(entity?.attributes.supported_features) & COVER_STOP);
            if (focused && stop.hidden) {
                main.focus();
            }
        };
        row.updaters.push(row.showState, () => {
            const known = SWITCHES.map(sw => this.live.values[`shutters.${sw.channel}.${device}`]?.val);
            off.hidden = !shutter.enabled || !known.includes(false);
        });
        const controls = this.createLevel(shutter, row);
        const main = h(
            'button',
            { type: 'button', class: 'shutter-main', 'data-action': 'details', title: shutter.name, onclick: () => this.openDetails(shutter, row) },
            symbol,
            h('span', { class: 'shutter-text' }, h('span', { class: 'shutter-name' }, h('span', null, shutter.name), pause, sleep, lock, off), state),
        );
        row.el = h('li', { class: `shutter${shutter.enabled ? '' : ' disabled'}`, 'data-shutter': shutter.name }, main, stop, controls ? h('div', { class: 'level' }, controls) : null);
        return row;
    }

    /** What a shutter does at the moment, in plain words */
    describe(shutter, row, entity) {
        const { t } = this.ctx;
        const { raw, text, alarm, sun } = this.statusOf(deviceName(shutter.name));
        if (row.level === null) {
            const problem = !shutter.entityId ? 'Please select an entity' : entity ? 'status_unavailable' : 'Entity not found';
            return { text: t(problem), alarm: false, sun: false, closed: false };
        }
        const closed = row.level === 0;
        const partly = !closed && row.level < 1;
        const position = partly ? row.levelText : t(closed ? 'status_down' : 'status_up');
        let parts;
        if (entity?.state === 'opening' || entity?.state === 'closing') {
            parts = [t(entity.state), row.levelText];
        } else if (!shutter.enabled) {
            parts = [t('Disabled'), position];
        } else {
            const mode = PLAIN_MODES.includes(raw) ? '' : text;
            // the more important information first
            parts = alarm || partly ? [mode, position] : [position, mode];
        }
        // an open shutter does not protect, the mode changes a bit later than the position
        return { text: parts.filter(Boolean).join(' · '), alarm: alarm && shutter.enabled, sun: sun && row.level < 1, closed };
    }

    /** The same for an awning: it is retracted or extended, whichever number its device uses for that */
    describeAwning(shutter, row, entity) {
        const { t } = this.ctx;
        if (row.level === null) {
            return this.describe(shutter, row, entity);
        }
        const { retracted, extended } = shutter.awning;
        const { raw, text, alarm, sun } = this.statusOf(deviceName(shutter.name));
        // tilting changes the position of some awnings a little
        const real = Number(row.sent ? entityValue(entity) : row.value);
        // the slider shows the requested level, the awning tilts before it travels
        row.waits = Math.abs(real - row.value) > 3;
        const isAt = level => Math.abs(real - level) <= 3;
        const kind = isAt(retracted) ? 'retracted' : 'extended';
        const position = kind === 'retracted' ? t('status_retracted') : isAt(extended) ? t('status_extended') : row.levelText;
        let parts;
        if (entity?.state === 'opening' || entity?.state === 'closing') {
            parts = [t((entity.state === 'opening') === extended > retracted ? 'extending' : 'retracting'), row.levelText];
        } else if (row.waits) {
            parts = [t(row.value > real === extended > retracted ? 'extending' : 'retracting'), row.levelText];
        } else if (!shutter.enabled) {
            parts = [t('Disabled'), position];
        } else {
            const mode = PLAIN_MODES.includes(raw) ? '' : text;
            parts = alarm ? [mode, position] : [position, mode];
        }
        // the mode for the dialog, it shows the level itself
        const mode = parts.filter(part => part && part !== row.levelText).join(' · ');
        return { text: parts.filter(Boolean).join(' · '), mode, alarm: alarm && shutter.enabled, sun: sun && kind === 'extended', kind };
    }

    /** Text of the mode of a shutter */
    statusOf(device) {
        const raw = this.live.values[`shutters.autoState.${device}`]?.val;
        if (isEmpty(raw)) {
            return { raw, text: '', alarm: false, sun: false };
        }
        const status = STATUS[raw];
        return { raw, text: status ? this.ctx.t(status.label) : String(raw), alarm: !!status?.alarm, sun: !!status?.sun };
    }

    /** Dialog with the automatic of a shutter and links to its settings */
    openDetails(shutter, row) {
        const { ctx } = this;
        const { t } = ctx;
        const device = deviceName(shutter.name);
        const updaters = [];
        const text = h('div');
        const mode = h('div', { class: 'help' });
        updaters.push(() => {
            const status = shutter.awning && row.level !== null ? this.describeAwning(shutter, row, ctx.hass.states[shutter.entityId]).mode : this.statusOf(device).text;
            setText(text, row.levelText || status || '--');
            setText(mode, row.levelText ? status : '');
        });
        const pauseId = `shutters.pause.${device}`;
        const pauseHelp = h('small');
        updaters.push(() => {
            const own = this.ownPause(shutter);
            const isSwitch = !!this.live.values[pauseId]?.val;
            setText(pauseHelp, own?.by ? t('Paused by %s', own.by) : t(this.paused && !isSwitch ? 'All devices are paused' : 'pause switch help'));
        });
        const known = !!ctx.hass.states[shutter.entityId];
        const tilt = shutter.tilt ? this.createTilt(shutter, updaters) : null;
        const close = this.openInfo({
            title: shutter.name,
            content: [
                h('div', { class: 'info-state' }, text, mode),
                tilt,
                SWITCHES.map(sw => {
                    const title = t((shutter.awning && sw.awning?.title) || sw.title);
                    const input = this.stateSwitch(`shutters.${sw.channel}.${device}`, `${shutter.name}: ${title}`, updaters);
                    // e.g. "Sunrise" or the name of the area
                    const type = sw.options?.(this.config).find(option => option.value === shutter[sw.type]);
                    const control = type ? h('small', null, labelText(t, type.label, this.config)) : null;
                    return h('label', { class: 'list-row' }, icon(sw.icon), h('span', null, title, control), input);
                }),
                h(
                    'label',
                    { class: 'list-row' },
                    icon('pause'),
                    h('span', null, t('Pause'), pauseHelp),
                    this.stateSwitch(pauseId, `${shutter.name}: ${t('Pause')}`, updaters),
                ),
            ],
            actions: [
                known
                    ? button(t('Show entity'), null, () => {
                          close();
                          ctx.root.host.dispatchEvent(
                              new CustomEvent('hass-more-info', { detail: { entityId: shutter.entityId }, bubbles: true, composed: true }),
                          );
                      }, '', { 'data-action': 'more-info' })
                    : null,
                button(t('Edit shutter settings'), null, () => {
                    close();
                    this.editShutter(shutter);
                }, 'tonal', { 'data-action': 'edit-shutter' }),
            ],
        }, updaters);
    }

    tiltOf({ entityId, tilt }) {
        return tiltInfo(this.ctx.hass?.states?.[tilt.entityId], tilt.entityId === entityId);
    }

    /** Slider for the tilt of an awning or the slats of a blind, hidden if there is none. The backend waits until it has stopped. */
    createTilt(shutter, updaters) {
        const { t } = this.ctx;
        const { label, icon: iconName } = shutter.tilt;
        let pending = null;
        let before;
        const value = h('small');
        const slider = h('input', {
            type: 'range',
            class: 'slider plain',
            'aria-label': `${shutter.name}: ${t(label)}`,
            'data-action': 'tilt',
            oninput: () => {
                pending = Number(slider.value);
                show();
            },
            onchange: async () => {
                pending = Number(slider.value);
                if (!(await this.send({ type: 'shuttercontrol/tilt', name: shutter.entityId, tilt: pending }))) {
                    pending = null;
                    show();
                }
            },
        });
        const el = h('div', { class: 'list-row tilt' }, icon(iconName), h('span', null, t(label), value), slider);
        const show = () => {
            const info = this.tiltOf(shutter);
            // while the awning travels its tilt has to wait
            const travels = ['opening', 'closing'].includes(this.ctx.hass?.states?.[shutter.entityId]?.state);
            if (info?.value !== before) {
                before = info?.value;
                if (!travels && !slider.matches(':active')) {
                    pending = null;
                }
            }
            el.hidden = !info;
            if (!info) {
                return;
            }
            const current = pending ?? info.value;
            for (const attr of ['min', 'max', 'step']) {
                slider[attr] = String(info[attr]);
            }
            slider.disabled = !info.writable;
            // an entity without feedback: the middle of the slider
            slider.value = String(current ?? (info.min + info.max) / 2);
            slider.style.setProperty('--closed', (Number(slider.value) - info.min) / (info.max - info.min || 1));
            const shown = current === undefined ? '--' : formatLevel(this.ctx.hass, current, info.unit);
            setText(value, shown);
            slider.setAttribute('aria-valuetext', shown);
        };
        updaters.push(show);
        return el;
    }

    /** The overview shows the saved shutters, the order of the changed ones can be different */
    editShutter({ name, index }) {
        const { shutters } = this.ctx.store;
        const current = shutters[index]?.shutterName === name ? index : shutters.findIndex(entry => entry.shutterName === name);
        if (current < 0) {
            this.ctx.goto('shutters');
        } else {
            this.ctx.editShutter(current);
        }
    }

    /** Slider with the real level of the shutter, buttons if it only knows open and closed */
    createLevel(shutter, row) {
        if (!shutter.entityId) {
            row.updateLevel = () => row.showState();
            return null;
        }
        const { t } = this.ctx;
        // the value of the user until the shutter reports something new
        let pending = null;
        let timer = null;
        let moving = false;
        // the command was sent and the shutter did not answer yet
        let writing = false;
        let waiting = null;
        let seen;
        // the slider moves to the right to close a shutter and to extend an awning
        const rising = !!shutter.awning && shutter.awning.extended > shutter.awning.retracted;
        const slider = h('input', {
            type: 'range',
            class: rising ? 'slider plain' : 'slider',
            'aria-label': `${shutter.name}: ${t('Shutter level')}`,
            oninput: () => {
                moving = true;
                pending = Number(slider.value);
                show();
            },
            onchange: () => commit(),
            // there is no change event, if the slider was moved back to its old value
            onpointerup: () => setTimeout(() => release()),
            onblur: () => release(),
        });
        const buttons = [
            ['arrow-up', shutter.awning ? 'Retract' : 'Open', rising ? 'min' : 'max'],
            ['arrow-down', shutter.awning ? 'Extend' : 'Close', rising ? 'max' : 'min'],
        ].map(([iconName, label, limit]) =>
            h(
                'button',
                { type: 'button', class: 'icon-btn', 'aria-label': `${shutter.name}: ${t(label)}`, title: t(label), onclick: () => commit(Number(slider[limit])) },
                icon(iconName),
            ),
        );
        const release = () => {
            moving = false;
            if (timer === null && !writing) {
                pending = null;
                show();
            }
        };

        const write = async () => {
            timer = null;
            writing = true;
            const level = pending;
            if (shutter.awning) {
                // nothing happened, e.g. the tilt did not reach the middle
                clearTimeout(waiting);
                waiting = setTimeout(() => {
                    if (writing) {
                        writing = false;
                        release();
                    }
                }, shutter.awning.wait * 1000);
            }
            const ok = await this.send({ type: 'shuttercontrol/drive', name: shutter.entityId, level });
            if (!ok && timer === null) {
                writing = false;
                pending = null;
                show();
            }
        };
        const commit = (level = Number(slider.value)) => {
            moving = false;
            pending = level;
            clearTimeout(timer);
            timer = setTimeout(() => void write(), LEVEL_WRITE_DELAY);
            show();
        };
        const show = () => {
            const state = this.ctx.hass?.states?.[shutter.entityId];
            const info = levelInfo(state);
            const value = pending ?? entityValue(state);
            const known = !isEmpty(value) && typeof value !== 'boolean' && Number.isFinite(Number(value));
            const level = Math.min(info.max, Math.max(info.min, known ? Number(value) : 0));
            for (const attr of ['min', 'max', 'step']) {
                if (slider[attr] !== String(info[attr])) {
                    slider[attr] = String(info[attr]);
                }
            }
            slider.disabled = !info.writable;
            if (Number(slider.value) !== level) {
                slider.value = String(level);
            }
            const range = info.max - info.min || 1;
            row.level = known ? (level - info.min) / range : null;
            row.value = known ? Math.round(level) : null;
            row.sent = pending !== null && !moving && (writing || timer !== null);
            slider.style.setProperty('--closed', known ? (rising ? row.level : 1 - row.level) : 0);
            row.levelText = known ? formatLevel(this.ctx.hass, Math.round(level), info.unit) : '';
            slider.setAttribute('aria-valuetext', row.levelText || '--');
            for (const el of buttons) {
                el.disabled = !info.writable;
            }
            // without the position of the shutter there is nothing to set with a slider
            const simple = info.step >= range;
            slider.hidden = simple || !info.writable;
            buttons.forEach(el => (el.hidden = !simple || !info.writable));
            row.showState();
        };
        row.updateLevel = () => {
            const state = this.ctx.hass?.states?.[shutter.entityId];
            // the tilt of an awning changes first, this does not answer the request
            const current = shutter.awning ? `${state?.state} ${entityValue(state)}` : state;
            if (current !== seen) {
                seen = current;
                // a change of the shutter wins, except while the user moves the slider or a value waits for sending
                if (timer === null && !moving) {
                    writing = false;
                    pending = null;
                }
            }
            show();
        };
        /** Forgets a level that was not sent yet */
        row.cancel = () => {
            clearTimeout(timer);
            timer = null;
            pending = null;
            writing = false;
            show();
        };
        row.flush = () => {
            if (timer !== null) {
                clearTimeout(timer);
                void write();
            }
        };
        return [slider, buttons];
    }

    /* -------------------------------------------------------------- updates */

    /** Sends the pending levels, so no change gets lost when the page is closed */
    flush() {
        for (const row of this.rows) {
            row.flush?.();
        }
    }

    updateLevels(changed = null) {
        for (const row of this.rows) {
            row.updateLevel();
        }
        this.updateSummary();
        if (this.details?.el.isConnected) {
            this.details.updaters.forEach(update => update(changed));
        }
    }

    /**
     * Shows the current states.
     *
     * @param {Set<string> | null} changed changed state IDs, null for all
     */
    update(changed = null) {
        this.alert.hidden = this.live.running || !this.live.received;
        for (const update of [...this.updaters, ...this.rows.flatMap(row => row.updaters)]) {
            update(changed);
        }
        this.updateLevels(changed);
    }
}
