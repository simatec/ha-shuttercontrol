/**
 * Overview: all shutters, the sun and the areas with their shutters, built like a dashboard of Home Assistant.
 */
import { button, h, icon, isTrue, setText, switchInput } from '../lib/dom.js';
import { openDialog, toast } from '../lib/dialogs.js';
import { entityValue, formatLevel, formatNumber, levelInfo, stateIcon } from '../lib/ha.js';
import { areaOfShutter, areaText, getAreas, getSetting } from '../lib/areas.js';
import { deviceName, labelText, typeDownOptions, typeUpOptions } from '../lib/config-defs.js';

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
    { channel: 'autoUp', title: 'Automatic opening', icon: 'arrow-up', type: 'typeUp', options: typeUpOptions },
    { channel: 'autoDown', title: 'Automatic closing', icon: 'arrow-down', type: 'typeDown', options: typeDownOptions },
    { channel: 'autoSun', title: 'Automatic sun protection', icon: 'sun-angle' },
];

/** All values the adapter writes to `shutters.autoState.<name>` */
const STATUS = {
    none: { label: 'status_none' },
    up: { label: 'status_up' },
    down: { label: 'status_down' },
    middle: { label: 'status_middle' },
    Xmas: { label: 'status_Xmas' },
    sunProtect: { label: 'status_sunProtect' },
    manu_sunProtect: { label: 'status_manu_sunProtect' },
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

/** Fast level changes within this time (ms) are sent as one value */
const LEVEL_WRITE_DELAY = 400;

const isEmpty = value => value === undefined || value === null || value === '';

export class OverviewView {
    /**
     * @param {object} ctx context of the panel
     * @param {{ values: object, running: boolean, received: boolean }} live states of the backend
     */
    constructor(ctx, live) {
        this.ctx = ctx;
        this.live = live;
        this.rows = [];
        this.updaters = [];
        const { t } = ctx;
        this.alert = h('div', { class: 'alert', role: 'alert', hidden: true }, icon('alert-outline'), t('Instance is not running'));
        this.sections = h('div', { class: 'sections' });
        this.empty = h(
            'div',
            { class: 'center empty' },
            icon('window-shutter'),
            h('h2', null, t('No shutters yet')),
            h('p', null, t('Add your first shutter. After that you choose when it opens and closes.')),
            button(t('Go to the shutters'), null, () => ctx.goto('shutters'), 'filled', { 'data-action': 'goto-shutters' }),
        );
        this.el = h('div', { class: 'overview' }, this.alert, this.empty, this.sections);
        this.setConfig(ctx.store.saved);
        ctx.watch(this.el, { ids: () => this.rows.map(row => row.entityId), update: () => this.updateLevels() });
    }

    /** Shows the areas and the shutters of the saved configuration */
    setConfig(config) {
        const areas = getAreas(config);
        const shutters = (config.events || []).flatMap((event, index) =>
            event && typeof event.shutterName === 'string'
                ? [{ index, name: event.shutterName, entityId: event.name || '', enabled: isTrue(event.enabled), typeUp: event.typeUp, typeDown: event.typeDown, area: areaOfShutter(config, event)?.id }]
                : [],
        );
        const key = JSON.stringify([areas.map(area => [area.id, getSetting(config, area.attrs.name)]), shutters]);
        this.config = config;
        if (key === this.key) {
            return;
        }
        this.key = key;
        this.flush();
        this.updaters = [];
        this.rows = [];
        const others = shutters.filter(shutter => !shutter.area);
        const sections = [
            this.renderAll(shutters),
            ...areas.map(area => this.renderArea(area, shutters)),
            others.length ? this.section('window-shutter', this.ctx.t('Other shutters'), this.renderTiles(others)) : null,
            this.renderSun(),
        ].filter(Boolean);
        this.sections.style.setProperty('--count', Math.min(sections.length, 4));
        this.sections.replaceChildren(...sections);
        this.sections.hidden = !shutters.length;
        this.empty.hidden = shutters.length > 0;
        this.update();
    }

    section(iconName, title, ...children) {
        return h('section', { class: 'section' }, h('h2', { class: 'section-title' }, icon(iconName), h('span', null, title)), children);
    }

    /* -------------------------------------------------------------- commands */

    async send(message) {
        try {
            await this.ctx.hass.callWS(message);
            return true;
        } catch (e) {
            toast(this.ctx, `${this.ctx.t('Error')}: ${e?.message || e?.code || e}`, true);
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
        const el = h(
            'button',
            {
                type: 'button',
                class: 'control',
                'data-action': id,
                'aria-label': label,
                title: label,
                onclick: () => void this.setState(`control.${id}`, true),
            },
            icon(iconName),
            text ? h('span', null, text) : null,
        );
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

    /* -------------------------------------------------------------- all shutters, sun and areas */

    renderAll(shutters) {
        const { t } = this.ctx;
        return this.section(
            'view-dashboard',
            t('All shutters'),
            h(
                'div',
                { class: 'card tile wide on' },
                h(
                    'div',
                    { class: 'tile-main' },
                    h('span', { class: 'tile-icon' }, icon('window-shutter')),
                    h('span', { class: 'tile-name' }, t('%s shutters configured, %s active', shutters.length, shutters.filter(s => s.enabled).length)),
                ),
                h('div', { class: 'controls grid' }, ALL_ACTIONS.map(action => this.control(action.id, t(action.label), action.icon, t(action.short)))),
            ),
            h(
                'div',
                { class: 'card modes' },
                MODES.map(mode =>
                    h('label', { class: 'list-row' }, icon(mode.icon), h('span', null, t(mode.label)), this.stateSwitch(mode.id, t(mode.label), this.updaters)),
                ),
            ),
        );
    }

    renderSun() {
        const { t } = this.ctx;
        const rows = SUN_STATES.map(info => {
            const value = h('span', { class: 'value', 'data-state': info.id });
            this.updaters.push(() => setText(value, this.formatValue(info.id, info.unit)));
            return h('div', { class: 'list-row' }, icon(info.icon), h('span', null, t(info.label)), value);
        });
        return this.section('weather-sunny', t('Sun'), h('div', { class: 'card sun' }, rows));
    }

    formatValue(id, unit = '') {
        const val = this.live.values[id]?.val;
        if (isEmpty(val)) {
            return '--';
        }
        return `${typeof val === 'number' ? formatNumber(this.ctx.hass, val) : val}${unit}`;
    }

    /**
     * An area with its automatic and the shutters it opens. A shutter that is opened by another area is shown there,
     * here only its name is mentioned.
     */
    renderArea(area, shutters) {
        const { t } = this.ctx;
        const text = kind => areaText(t, this.config, area, kind);
        const own = shutters.filter(shutter => shutter.area === area.id);
        const types = [area.id, `${area.id}-auto`];
        const closing = shutters.filter(shutter => shutter.area !== area.id && types.includes(shutter.typeDown));
        const all = [...own, ...closing];
        const automatic = all.filter(({ typeUp, typeDown }) => [typeUp, typeDown].includes(types[1]));

        const tile = h('div', { class: 'card tile wide' });
        const input = this.stateSwitch(`control.auto${area.token}`, text('auto'), this.updaters, on => tile.classList.toggle('on', on));
        tile.append(
            h(
                'label',
                { class: 'tile-main', title: t('area automatic help') },
                h('span', { class: 'tile-icon' }, icon('refresh-auto')),
                h(
                    'span',
                    { class: 'tile-text' },
                    h('span', { class: 'tile-name' }, t('Automatic')),
                    h('span', { class: 'tile-state' }, t('for %s of %s shutters', automatic.length, all.length)),
                ),
                input,
            ),
            h('div', { class: 'controls' }, AREA_ACTIONS.map(action => this.control(`${action.id}${area.token}`, text(action.id), action.icon))),
        );
        const section = this.section(
            area.icon,
            text('name'),
            tile,
            own.length ? this.renderTiles(own) : null,
            closing.length ? h('p', { class: 'section-note' }, t('Also closes here: %s', closing.map(shutter => shutter.name).join(', '))) : null,
        );
        section.dataset.area = area.id;
        section.firstChild.append(
            this.areaTime(`info.upTime${area.token}`, 'opens %s', 'arrow-up'),
            this.areaTime(`info.downTime${area.token}`, 'closes %s', 'arrow-down'),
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

    /* -------------------------------------------------------------- shutters */

    renderTiles(shutters) {
        const rows = shutters.map(shutter => this.createRow(shutter));
        this.rows.push(...rows);
        return h('div', { class: 'tiles' }, rows.map(row => row.el));
    }

    createRow(shutter) {
        const { ctx } = this;
        const { t } = ctx;
        const device = deviceName(shutter.name);
        const row = { entityId: shutter.entityId, updaters: [], level: null };
        const symbol = h('span', { class: 'tile-icon' });
        const state = h('span', { class: 'tile-state', 'data-state': `shutters.autoState.${device}` });
        const off = h('span', { class: 'off', title: t('An automatic is switched off') }, icon('timer-off-outline'));

        row.showState = () => {
            const { raw, text, alarm } = this.statusOf(device);
            // "no action" is only worth a mention if there is nothing else
            const mode = raw === 'none' && row.levelText ? '' : text;
            setText(state, [row.levelText, mode].filter(Boolean).join(' · ') || '--');
            state.title = [row.levelText, text].filter(Boolean).join(' · ');
            state.classList.toggle('alarm', alarm);
        };
        row.updaters.push(row.showState, () => {
            const known = SWITCHES.map(sw => this.live.values[`shutters.${sw.channel}.${device}`]?.val);
            off.hidden = !shutter.enabled || !known.includes(false);
        });
        const controls = this.createLevel(shutter, row);
        const main = h(
            'button',
            { type: 'button', class: 'tile-main', 'data-action': 'details', title: shutter.name, onclick: () => this.openDetails(shutter, row) },
            symbol,
            h('span', { class: 'tile-text' }, h('span', { class: 'tile-name' }, shutter.name), state),
            off,
        );
        row.el = h('div', { class: 'card tile', 'data-shutter': shutter.name }, main, controls ? h('div', { class: 'controls' }, controls) : null);
        let shown = null;
        row.showIcon = entity => {
            if (entity !== shown || !symbol.firstChild) {
                shown = entity;
                symbol.replaceChildren(stateIcon(ctx.hass, entity));
            }
        };
        return row;
    }

    /** Text of the mode of a shutter */
    statusOf(device) {
        const raw = this.live.values[`shutters.autoState.${device}`]?.val;
        if (isEmpty(raw)) {
            return { raw, text: '', alarm: false };
        }
        const status = STATUS[raw];
        return { raw, text: status ? this.ctx.t(status.label) : String(raw), alarm: !!status?.alarm };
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
            const { text: status } = this.statusOf(device);
            setText(text, row.levelText || status || '--');
            setText(mode, row.levelText ? status : '');
        });
        const known = !!ctx.hass.states[shutter.entityId];
        const { el, close } = openDialog(ctx, {
            title: shutter.name,
            className: 'small info-dialog',
            content: [
                h('div', { class: 'info-state' }, text, mode),
                SWITCHES.map(sw => {
                    const input = this.stateSwitch(`shutters.${sw.channel}.${device}`, `${shutter.name}: ${t(sw.title)}`, updaters);
                    // e.g. "Sunrise" or the name of the area
                    const type = sw.options?.(this.config).find(option => option.value === shutter[sw.type]);
                    const control = type ? h('small', null, labelText(t, type.label, this.config)) : null;
                    return h('label', { class: 'list-row' }, icon(sw.icon), h('span', null, t(sw.title), control), input);
                }),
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
            onCancel: () => (this.details = null),
        });
        updaters.forEach(update => update(null));
        this.details = { el, updaters };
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
            row.updateLevel = () => row.showIcon();
            return null;
        }
        const { t } = this.ctx;
        // the value of the user until the shutter reports something new
        let pending = null;
        let timer = null;
        let moving = false;
        // the command was sent and the shutter did not answer yet
        let writing = false;
        let seen;
        const slider = h('input', {
            type: 'range',
            class: 'slider',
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
            ['arrow-up', 'Open', 'max'],
            ['arrow-down', 'Close', 'min'],
        ].map(([iconName, label, limit]) =>
            h(
                'button',
                { type: 'button', class: 'control', 'aria-label': `${shutter.name}: ${t(label)}`, title: t(label), onclick: () => commit(Number(slider[limit])) },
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
            show();
            clearTimeout(timer);
            timer = setTimeout(() => void write(), LEVEL_WRITE_DELAY);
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
            const open = (level - info.min) / range;
            slider.style.setProperty('--fill', `${(known ? 1 - open : 0) * 100}%`);
            row.levelText = known ? formatLevel(this.ctx.hass, Math.round(level), info.unit) : '';
            slider.setAttribute('aria-valuetext', row.levelText || '--');
            for (const el of buttons) {
                el.disabled = !info.writable;
            }
            // without the position of the shutter there is nothing to set with a slider
            const simple = info.step >= range;
            slider.hidden = simple;
            buttons.forEach(el => (el.hidden = !simple));
            row.el?.classList.toggle('active', known && open > 0);
            row.showIcon(state);
            row.showState();
        };
        row.updateLevel = () => {
            const state = this.ctx.hass?.states?.[shutter.entityId];
            if (state !== seen) {
                seen = state;
                // a change of the shutter wins, except while the user moves the slider or a value waits for sending
                if (timer === null && !moving) {
                    writing = false;
                    pending = null;
                }
            }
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
