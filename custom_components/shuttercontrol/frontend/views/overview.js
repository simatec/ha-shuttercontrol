/**
 * Overview: the admin tab of the adapter with the pages "Control and information" and "Shutter control".
 */
import { button, h, icon, setText, switchInput } from '../lib/dom.js';
import { toast } from '../lib/dialogs.js';
import { entityValue, formatNumber, levelInfo } from '../lib/ha.js';
import { areaText, BASE_ORDER, getAreas, getSetting } from '../lib/areas.js';
import { deviceName } from '../lib/config-defs.js';

/** Read only states of the "Information and journey times" block, the times of the areas follow */
const INFO_STATES = [
    { id: 'info.Azimut', label: 'current Azimut', unit: '°', icon: 'Explore' },
    { id: 'info.Elevation', label: 'current Elevation', unit: '°', icon: 'Height' },
    { id: 'info.GoldenHour', label: 'Start GoldenHour', icon: 'WbTwilight' },
    { id: 'info.GoldenHourEnd', label: 'End GoldenHour', icon: 'WbTwilight' },
    { id: 'info.Sunrise', label: 'Sunrise Time', icon: 'WbSunny' },
    { id: 'info.Sunset', label: 'Sunset Time', icon: 'WbTwilight' },
];

/** Buttons for all shutters in the "Shutter mode control" block */
const ALL_ACTIONS = [
    { id: 'openAll', short: 'Open', label: 'Open all shutters', icon: 'ShutterOpen', primary: true },
    { id: 'closeAll', short: 'Close', label: 'Close all shutters', icon: 'ShutterClose', primary: true },
    {
        id: 'sunProtect',
        short: 'Sun protection',
        label: 'Move shutters into the sun protection',
        icon: 'ShutterSun',
    },
    { id: 'autoAll', short: 'Automatic mode', label: 'Automatic mode for all shutters', icon: 'ShutterAuto' },
];

/** Switches of the "Control unit settings" block after those of the areas */
const SETTING_STATES = [
    { id: 'control.Holiday', label: 'Holiday', icon: 'BeachAccess' },
    { id: 'control.schoolfree', label: 'Schoolfree', icon: 'School' },
];

const SWITCHES = [
    { channel: 'autoDown', title: 'Automatic closing' },
    { channel: 'autoUp', title: 'Automatic opening' },
    { channel: 'autoSun', title: 'Automatic sun protection' },
];

/** All values the adapter writes to `shutters.autoState.<name>` */
const STATUS = {
    none: ['status_none', 'neutral', 'RemoveCircleOutlined'],
    up: ['status_up', 'open', 'ArrowUpward'],
    down: ['status_down', 'closed', 'ArrowDownward'],
    middle: ['status_middle', 'closed', 'VerticalAlignCenter'],
    Xmas: ['status_Xmas', 'closed', 'Celebration'],
    sunProtect: ['status_sunProtect', 'sun', 'WbSunny'],
    manu_sunProtect: ['status_manu_sunProtect', 'sun', 'WbSunny'],
    OpenInSunProtect: ['status_OpenInSunProtect', 'sun', 'WbSunny'],
    Manu_Mode: ['status_Manu_Mode', 'manual', 'PanTool'],
    triggered: ['status_triggered', 'trigger', 'Window'],
    frost: ['status_frost', 'alarm', 'AcUnit'],
    alarmFrost: ['status_frost', 'alarm', 'AcUnit'],
    rain: ['status_rain', 'alarm', 'Umbrella'],
    alarmRain: ['status_rain', 'alarm', 'Umbrella'],
    fire: ['status_fire', 'alarm', 'LocalFireDepartment'],
    alarmFire: ['status_fire', 'alarm', 'LocalFireDepartment'],
    wind1: ['status_wind1', 'alarm', 'Air'],
    wind2: ['status_wind2', 'alarm', 'Air'],
};

/** Fast level changes within this time (ms) are sent as one value */
const LEVEL_WRITE_DELAY = 400;

const PAGE_KEY = 'Shuttercontrol.tab';

const isEmpty = value => value === undefined || value === null || value === '';

function sectionHeader(iconName, title) {
    return h('h2', { class: 'section-header' }, icon(iconName), h('span', null, title));
}

export class OverviewView {
    /**
     * @param {object} ctx context of the panel
     * @param {{ values: object, running: boolean }} live states of the backend
     */
    constructor(ctx, live) {
        this.ctx = ctx;
        this.live = live;
        this.rows = [];
        this.updaters = [];
        let page = 'control';
        try {
            page = localStorage.getItem(PAGE_KEY) === 'shutters' ? 'shutters' : 'control';
        } catch {
            // no access to the storage
        }

        const { t } = ctx;
        this.tabs = [
            { id: 'control', icon: 'Tune', label: t('Control and information') },
            { id: 'shutters', icon: 'Window', label: t('Shutter control') },
        ].map(tab => ({
            ...tab,
            el: h(
                'button',
                {
                    type: 'button',
                    class: 'subtab',
                    'data-subpage': tab.id,
                    onclick: () => this.showPage(tab.id),
                },
                icon(tab.icon),
                h('span', null, tab.label),
            ),
        }));
        this.pages = {
            control: h('div', { class: 'reveal-group' }),
            shutters: h('div', { class: 'reveal-group' }, this.renderShutters()),
        };
        this.el = h(
            'div',
            { class: 'page overview' },
            h('div', { class: 'subtabs', role: 'group', 'aria-label': t('Overview') }, this.tabs.map(tab => tab.el)),
            this.pages.control,
            this.pages.shutters,
        );
        this.showPage(page);
        this.setConfig(ctx.store.saved);
        ctx.watch(this.el, { ids: () => this.rows.map(row => row.entityId), update: () => this.updateLevels() });
    }

    /** Shows the areas and the shutters of the saved configuration */
    setConfig(config) {
        this.config = config;
        const key = JSON.stringify([
            getAreas(config).map(area => [area.id, getSetting(config, area.attrs.name)]),
            this.ctx.lang,
        ]);
        if (key !== this.areaKey) {
            this.areaKey = key;
            this.updaters = [];
            this.pages.control.replaceChildren(this.renderInfo(), this.renderActions(), this.renderSettings());
            this.updaters.forEach(update => update(null));
        }
        this.setShutters(config.events || []);
    }

    /** Text of an area of the saved configuration */
    areaText(area, kind) {
        return areaText(this.ctx.t, this.config, area, kind);
    }

    showPage(page) {
        try {
            localStorage.setItem(PAGE_KEY, page);
        } catch {
            // no access to the storage
        }
        for (const tab of this.tabs) {
            tab.el.classList.toggle('active', tab.id === page);
            tab.el.setAttribute('aria-pressed', tab.id === page ? 'true' : 'false');
            this.pages[tab.id].hidden = tab.id !== page;
        }
    }

    /* -------------------------------------------------------------- commands */

    async send(message) {
        try {
            await this.ctx.hass.callWS(message);
            return true;
        } catch (e) {
            toast(this.ctx, `${this.ctx.t('Error')}: ${e?.message || e?.code || e}`, 'error');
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

    /* -------------------------------------------------------------- control and information */

    renderInfo() {
        const { t } = this.ctx;
        const time = kind => area => ({
            id: `info.${kind}${area.token}`,
            text: this.areaText(area, kind),
            icon: 'AccessTime',
        });
        const base = BASE_ORDER.times;
        const own = getAreas(this.config, []);
        const states = [
            ...INFO_STATES,
            ...base.map(time('downTime')),
            ...base.map(time('upTime')),
            ...own.flatMap(area => [time('downTime')(area), time('upTime')(area)]),
        ];
        const tiles = states.map(info => {
            const value = h('span', { class: 'info-number' });
            const unit = h('span', { class: 'info-unit' }, info.unit || '');
            const row = h('div', { class: 'info-value', 'data-state': info.id }, value, unit);
            this.updaters.push(() => {
                const text = this.formatValue(this.live.values[info.id]?.val);
                setText(value, text ?? '--');
                unit.hidden = text === null || !info.unit;
                row.classList.toggle('empty', text === null);
            });
            return h(
                'div',
                { class: 'card info-tile' },
                h('div', { class: 'icon-box' }, icon(info.icon)),
                h('div', { class: 'info-text' }, h('div', { class: 'info-label' }, info.text ?? t(info.label)), row),
            );
        });
        return h(
            'section',
            { class: 'reveal' },
            sectionHeader('Info', t('Information and journey times')),
            h('div', { class: 'info-grid' }, tiles),
        );
    }

    formatValue(val) {
        if (isEmpty(val)) {
            return null;
        }
        return typeof val === 'number' ? formatNumber(this.ctx.hass, val) : String(val);
    }

    renderActions() {
        const { t } = this.ctx;
        const areaGroup = area => ({
            title: this.areaText(area, 'name'),
            icon: area.icon,
            actions: [
                ['open', 'Open', 'ShutterOpen'],
                ['close', 'Close', 'ShutterClose'],
                ['sunProtect', 'Sun protection', 'ShutterSun'],
            ].map(([id, short, iconName]) => ({
                id: `${id}${area.token}`,
                short,
                text: this.areaText(area, id),
                icon: iconName,
            })),
        });
        // the three areas and "All shutters" are the first row like in the adapter
        const list = [
            ...BASE_ORDER.default.map(areaGroup),
            { title: t('All shutters'), icon: 'Window', actions: ALL_ACTIONS },
            ...getAreas(this.config, []).map(areaGroup),
        ];
        const groups = list.map(group =>
            h(
                'div',
                { class: 'card action-group' },
                h('h3', { class: 'action-title' }, icon(group.icon), h('span', null, group.title)),
                group.actions.map(action => {
                    const label = action.text ?? t(action.label);
                    const el = h(
                        'button',
                        {
                            type: 'button',
                            class: `action-tile ${action.primary ? 'primary' : ''} ${action.id.startsWith('close') ? 'drop' : 'lift'}`,
                            'data-action': action.id,
                            'aria-label': label,
                            onclick: () => void this.setState(`control.${action.id}`, true),
                        },
                        icon(action.icon),
                        h('span', null, t(action.short)),
                    );
                    this.updaters.push(() => {
                        el.disabled = !this.live.running;
                        el.title = this.live.running ? label : t('Instance is not running');
                    });
                    return el;
                }),
            ),
        );
        return h(
            'section',
            { class: 'reveal' },
            sectionHeader('TouchApp', t('Shutter mode control')),
            h('div', { class: 'action-grid' }, groups),
        );
    }

    renderSettings() {
        const { t } = this.ctx;
        const areas = getAreas(this.config, BASE_ORDER.times).map(area => ({
            id: `control.auto${area.token}`,
            text: this.areaText(area, 'auto'),
            icon: area.icon,
        }));
        const tiles = [...areas, ...SETTING_STATES].map(setting => {
            const label = setting.text ?? t(setting.label);
            const input = switchInput(label, false, () => void this.setState(setting.id, input.checked, input), {
                'data-state': setting.id,
            });
            this.updaters.push(changed => {
                if (!changed || changed.has(setting.id)) {
                    input.checked = !!this.live.values[setting.id]?.val;
                }
            });
            return h(
                'label',
                { class: 'card switch-tile' },
                h('div', { class: 'icon-box' }, icon(setting.icon)),
                h('span', { class: 'switch-label' }, label),
                input,
            );
        });
        return h(
            'section',
            { class: 'reveal' },
            sectionHeader('SettingsOutlined', t('Control unit settings')),
            h('div', { class: 'switch-grid' }, tiles),
        );
    }

    /* -------------------------------------------------------------- shutters */

    renderShutters() {
        const { t } = this.ctx;
        this.list = h('div', { class: 'shutter-list' });
        return h('section', { class: 'reveal' }, sectionHeader('Window', t('Shutter control')), this.list);
    }

    /**
     * Shows the shutters of the saved configuration.
     *
     * @param {object[]} events
     */
    setShutters(events) {
        const { t } = this.ctx;
        const shutters = events
            .filter(event => event && typeof event.shutterName === 'string')
            .map(event => ({ name: event.shutterName, entityId: event.name || '' }));
        const key = JSON.stringify([shutters, this.ctx.lang]);
        if (key === this.shutterKey) {
            return;
        }
        this.shutterKey = key;
        this.flush();
        this.rows = shutters.map(shutter => this.createRow(shutter));
        if (!shutters.length) {
            this.list.className = 'card shutter-list no-shutters';
            this.list.replaceChildren(
                h('p', { class: 'muted' }, t('No shutters configured')),
                button(t('Open adapter configuration'), 'Settings', () => this.ctx.goto('shutters'), 'primary'),
            );
        } else {
            this.list.className = 'shutter-list';
            this.list.replaceChildren(
                h(
                    'div',
                    { class: 'shutter-row shutter-head', 'aria-hidden': 'true' },
                    h('span', null, t('Name')),
                    h('span', null, t('Shutter Mode')),
                    SWITCHES.map(sw => h('span', { class: 'center' }, t(sw.title))),
                    h('span', null, t('Shutter level')),
                ),
                h('ul', { class: 'shutter-rows' }, this.rows.map(row => row.el)),
            );
        }
        this.update();
    }

    createRow(shutter) {
        const { t } = this.ctx;
        const device = deviceName(shutter.name);
        const row = { entityId: shutter.entityId, updaters: [] };

        const status = h('span', { class: 'status-cell', 'data-state': `shutters.autoState.${device}` });
        let shownStatus;
        row.updaters.push(() => {
            const raw = this.live.values[`shutters.autoState.${device}`]?.val;
            if (raw !== shownStatus || !status.firstChild) {
                shownStatus = raw;
                status.replaceChildren(this.renderStatus(raw));
            }
        });

        const switches = SWITCHES.map(sw => {
            const id = `shutters.${sw.channel}.${device}`;
            const input = switchInput(
                `${shutter.name}: ${t(sw.title)}`,
                false,
                () => void this.setState(id, input.checked, input),
                { 'data-state': id },
            );
            row.updaters.push(changed => {
                if (!changed || changed.has(id)) {
                    input.checked = !!this.live.values[id]?.val;
                }
            });
            return h('label', { class: 'cell-switch' }, h('span', { class: 'card-label' }, t(sw.title)), input);
        });

        row.el = h(
            'li',
            { class: 'shutter-row', 'data-shutter': shutter.name },
            h('span', { class: 'shutter-name', title: shutter.entityId }, shutter.name),
            status,
            switches,
            h(
                'div',
                { class: 'cell-level' },
                h('span', { class: 'card-label' }, t('Shutter level')),
                this.createLevel(shutter, row),
            ),
        );
        return row;
    }

    renderStatus(raw) {
        if (isEmpty(raw)) {
            return h('span', { class: 'muted' }, '--');
        }
        const [label, kind, iconName] = STATUS[raw] || [null, 'neutral', 'HelpOutlined'];
        return h(
            'span',
            { class: `pill ${kind}`, title: String(raw) },
            icon(iconName),
            h('span', null, label ? this.ctx.t(label) : String(raw)),
        );
    }

    /** Slider with the real level of the shutter */
    createLevel(shutter, row) {
        if (!shutter.entityId) {
            row.updateLevel = () => {};
            return h('span', { class: 'muted' }, '--');
        }
        const { t } = this.ctx;
        // the value of the user until the shutter reports something new
        let pending = null;
        let timer = null;
        let moving = false;
        // the command was sent and the shutter did not answer yet
        let writing = false;
        let seen;
        const text = h('span', { class: 'level-text' });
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
        const commit = () => {
            moving = false;
            pending = Number(slider.value);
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
            slider.style.setProperty('--fill', `${((level - info.min) / range) * 100}%`);
            const levelText = known ? `${Math.round(level)}${info.unit === '%' ? '' : ' '}${info.unit}` : '--';
            setText(text, levelText);
            slider.setAttribute('aria-valuetext', levelText);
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
        return h('div', { class: 'level' }, slider, text);
    }

    /* -------------------------------------------------------------- updates */

    /** Sends the pending levels, so no change gets lost when the page is closed */
    flush() {
        for (const row of this.rows) {
            row.flush?.();
        }
    }

    updateLevels() {
        for (const row of this.rows) {
            row.updateLevel();
        }
    }

    /**
     * Shows the current states.
     *
     * @param {Set<string> | null} changed changed state IDs, null for all
     */
    update(changed = null) {
        for (const update of [...this.updaters, ...this.rows.flatMap(row => row.updaters)]) {
            update(changed);
        }
        this.updateLevels();
    }
}
