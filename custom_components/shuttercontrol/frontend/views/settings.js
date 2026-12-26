/**
 * The tabs "Time settings" and "Extra settings" (jsonConfig of the adapter): collapsible sections with fields.
 */
import { getSetting } from '../lib/areas.js';
import { labelText } from '../lib/config-defs.js';
import { button, h, icon, iconButton, setText, toStr } from '../lib/dom.js';
import { confirmDialog, toast } from '../lib/dialogs.js';
import { createFieldGrid } from '../lib/fields.js';

/** The sections are collapsed until the user opens them. The state is kept like in the admin. */
const sectionKey = id => `shuttercontrol.${id}`;

function isExpanded(id) {
    try {
        return localStorage.getItem(sectionKey(id)) === 'true';
    } catch {
        return false;
    }
}

function storeExpanded(id, expanded) {
    try {
        localStorage.setItem(sectionKey(id), expanded ? 'true' : 'false');
    } catch {
        // no access to the storage
    }
}

export class SettingsView {
    /**
     * @param {object} ctx context of the panel
     * @param {string} title translation key
     * @param {(config: object) => object[]} getSections see config-defs.js
     * @param {object} [tools] add, move and delete areas, see areas.js
     */
    constructor(ctx, title, getSections, tools) {
        this.ctx = ctx;
        this.getSections = getSections;
        const { t, store } = ctx;
        this.model = {
            get: () => store.draft,
            value: attr => getSetting(store.draft, attr),
            set: (attr, value) => store.set(attr, value),
            globals: () => store.draft,
        };
        this.custom = {
            position: () => this.createPositionButtons(),
            brightnessApply: () => this.createBrightnessApply(),
            areaActions: field => tools.createActions(field.area, this),
        };
        this.toggle = button('', 'UnfoldMore', () => {
            const open = !this.allOpen;
            this.sections.forEach(section => (section.el.open = open));
        }, 'text');
        this.sections = [];
        this.list = h('div', { class: 'section-list' });
        this.footer = tools?.createFooter(this);
        this.el = h(
            'div',
            { class: 'page settings' },
            h('div', { class: 'page-head' }, h('h2', null, t(title)), this.toggle),
            this.list,
            this.footer?.el,
        );
        this.sync();
    }

    /**
     * Creates the sections. Sections with the same fields as before are kept, so nothing the user entered in them
     * gets lost when an area is added, moved or deleted.
     */
    updateSections() {
        const definitions = this.getSections(this.ctx.store.draft).map(section => ({
            ...section,
            key: [section.id, ...section.fields.map(field => field.attr)].join(' '),
        }));
        const key = definitions.map(section => section.key).join('\n');
        if (key === this.key) {
            return;
        }
        this.key = key;
        const old = new Map(this.sections.map(section => [section.key, section]));
        this.sections = definitions.map(section => old.get(section.key) || this.createSection(section));
        this.list.replaceChildren(...this.sections.map(section => section.el));
        this.updateToggle();
    }

    createSection(section) {
        const { ctx } = this;
        const { t } = ctx;
        const grid = createFieldGrid(ctx, section.fields, this.model, this.custom);
        const title = h('span', { class: 'section-title' });
        const el = h(
            'details',
            {
                class: 'card section',
                'data-section': section.id,
                '.open': isExpanded(section.id),
                ontoggle: () => {
                    storeExpanded(section.id, el.open);
                    this.updateToggle();
                },
            },
            h(
                'summary',
                null,
                title,
                section.area && !section.area.own ? h('span', { class: 'tag' }, t('built in')) : null,
                icon('ExpandMore', 'chevron'),
            ),
            grid.el,
        );
        const sync = () => {
            setText(title, labelText(t, section.title, ctx.store.draft));
            grid.sync();
        };
        return { el, grid, sync, id: section.id, key: section.key };
    }

    get allOpen() {
        return this.sections.every(section => section.el.open);
    }

    updateToggle() {
        if (this.toggle) {
            setText(this.toggle.lastChild, this.ctx.t(this.allOpen ? 'Collapse all' : 'Expand all'));
        }
    }

    /** Updates visibility, errors and hints after a change of the configuration */
    sync() {
        this.updateSections();
        this.sections.forEach(section => section.sync());
        this.footer?.sync();
    }

    /** Opens the section of a field and sets the focus */
    reveal({ attr }) {
        for (const section of this.sections) {
            if (section.grid.controls.has(attr)) {
                section.el.open = true;
                const cell = section.el.querySelector(`[data-attr="${attr}"]`);
                cell?.scrollIntoView({ block: 'center' });
                cell?.querySelector('input, select')?.focus();
                return;
            }
        }
    }

    /** Buttons to take over the position of Home Assistant or of the browser */
    createPositionButtons() {
        const { ctx } = this;
        const { t, store } = ctx;
        const setPosition = (latitude, longitude) => {
            store.set('latitude', latitude);
            store.set('longitude', longitude);
            const { controls } = this.sections.find(section => section.grid.controls.has('latitude')).grid;
            controls.get('latitude').setValue(String(latitude));
            controls.get('longitude').setValue(String(longitude));
        };
        const failed = () => toast(ctx, t('The position could not be determined'), 'error');
        const fromHomeAssistant = () => {
            const { latitude, longitude } = ctx.hass.config || {};
            if (typeof latitude === 'number' && typeof longitude === 'number') {
                setPosition(latitude, longitude);
            } else {
                failed();
            }
        };
        const fromBrowser = () => {
            if (!navigator.geolocation) {
                failed();
                return;
            }
            navigator.geolocation.getCurrentPosition(
                position => setPosition(position.coords.latitude, position.coords.longitude),
                failed,
            );
        };
        return {
            el: h(
                'div',
                { class: 'field position-field' },
                h(
                    'div',
                    { class: 'input-row' },
                    button(t('Use position of Home Assistant'), 'GpsFixed', fromHomeAssistant, 'outlined', {
                        'data-action': 'ha-position',
                    }),
                    iconButton('LocationOn', t('Use position of the browser'), fromBrowser, {
                        'data-action': 'browser-position',
                    }),
                ),
                h(
                    'div',
                    { class: 'help' },
                    t('If latitude and longitude are empty, the position from the system settings is used'),
                ),
            ),
        };
    }

    /** Takes over the global brightness values for closing and opening into all shutters */
    createBrightnessApply() {
        const { ctx } = this;
        const { t, store } = ctx;
        let applied = null;
        const hint = h('div', { class: 'help warn', role: 'status' });
        const apply = button(
            t('Apply global values to all shutters'),
            'SyncAlt',
            async () => {
                const down = toStr(store.draft.lightsensorDown);
                const up = toStr(store.draft.lightsensorUp);
                const ok = await confirmDialog(ctx, {
                    title: t('Apply global values to all shutters'),
                    text: t(
                        'The brightness values of all %s shutters are set to %s lux (down) and %s lux (up). Own values of the shutters are overwritten.',
                        store.shutters.length,
                        down,
                        up,
                    ),
                    ok: t('Apply'),
                    okIcon: 'SyncAlt',
                });
                if (ok) {
                    applied = store.shutters.length;
                    store.setShutters(store.shutters.map(s => ({ ...s, lightValueDown: down, lightValueUp: up })));
                }
            },
            'outlined',
            { 'data-action': 'brightness-apply' },
        );
        return {
            el: h('div', { class: 'field' }, apply, hint),
            sync: () => {
                apply.disabled = !store.shutters.length;
                const unsaved = JSON.stringify(store.saved?.events) !== JSON.stringify(store.draft.events);
                setText(
                    hint,
                    applied !== null && unsaved
                        ? t('%s shutters changed - please save the configuration', applied)
                        : '',
                );
            },
        };
    }
}
