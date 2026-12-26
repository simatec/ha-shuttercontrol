/**
 * The page "Settings": cards with the general settings.
 */
import { button, expansionCard, h, setText, toStr } from '../lib/dom.js';
import { confirmDialog, toast } from '../lib/dialogs.js';
import { createFields, focusField } from '../lib/fields.js';

export class SettingsView {
    /**
     * @param {object} ctx context of the panel
     * @param {object} model access to the settings, see fields.js
     * @param {object[]} sections see config-defs.js
     */
    constructor(ctx, model, sections) {
        this.ctx = ctx;
        const { t } = ctx;
        const custom = {
            position: () => this.createPositionButtons(),
            brightnessApply: () => this.createBrightnessApply(),
        };
        this.sections = sections.map(section => ({ ...section, fields: createFields(ctx, section.fields, model, { custom }) }));
        this.el = h(
            'div',
            { class: 'column' },
            h(
                'div',
                { class: 'expansions' },
                this.sections.map(section => {
                    section.summary = h('div', { class: 'help one-line' });
                    section.el = expansionCard(ctx, {
                        id: section.id,
                        icon: section.icon,
                        title: h('div', { class: 'expansion-title' }, t(section.title)),
                        subtitle: section.summary,
                        content: section.fields.rows,
                    });
                    return section.el;
                }),
            ),
        );
        this.sync();
    }

    /** Updates visibility, errors and hints after a change of the configuration */
    sync() {
        for (const { fields, summary } of this.sections) {
            fields.sync();
            // the names of the settings help to find them
            const labels = fields.rows.filter(row => !row.hidden).map(row => row.querySelector('label')?.textContent);
            setText(summary, labels.filter(Boolean).join(' · '));
        }
    }

    /** Opens the card of a field and sets the focus */
    reveal({ attr }) {
        this.sections.find(({ fields }) => fields.controls.has(attr)).el.open = true;
        focusField(this.el, attr);
    }

    /** Buttons to take over the position of Home Assistant or of the browser */
    createPositionButtons() {
        const { ctx } = this;
        const { t, store } = ctx;
        const setPosition = (latitude, longitude) => {
            const { controls } = this.sections.find(section => section.fields.controls.has('latitude')).fields;
            store.set('latitude', latitude);
            store.set('longitude', longitude);
            controls.get('latitude').setValue(String(latitude));
            controls.get('longitude').setValue(String(longitude));
        };
        const failed = () => toast(ctx, t('The position could not be determined'), true);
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
                { class: 'row-actions' },
                h('div', { class: 'help' }, t('If latitude and longitude are empty, the position from the system settings is used')),
                button(t('Use position of Home Assistant'), 'crosshairs-gps', fromHomeAssistant, 'tonal', { 'data-action': 'ha-position' }),
                button(t('Use position of the browser'), 'map-marker', fromBrowser, '', { 'data-action': 'browser-position' }),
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
            'content-duplicate',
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
                });
                if (ok) {
                    applied = store.shutters.length;
                    store.setShutters(store.shutters.map(s => ({ ...s, lightValueDown: down, lightValueUp: up })));
                }
            },
            'tonal',
            { 'data-action': 'brightness-apply' },
        );
        return {
            el: h('div', { class: 'row-actions' }, apply, hint),
            sync: () => {
                apply.disabled = !store.shutters.length;
                const unsaved = JSON.stringify(store.saved?.events) !== JSON.stringify(store.draft.events);
                setText(hint, applied !== null && unsaved ? t('%s shutters changed - please save the configuration', applied) : '');
            },
        };
    }
}
