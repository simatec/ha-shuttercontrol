/**
 * Dialog with all settings of one shutter.
 */
import { button, h, icon, setText, toStr } from '../lib/dom.js';
import { checkField, SHUTTER_TABS } from '../lib/config-defs.js';
import { createFieldGrid } from '../lib/fields.js';
import { openDialog } from '../lib/dialogs.js';
import { entityName } from '../lib/ha.js';

/**
 * Opens the dialog.
 *
 * @param {object} ctx context of the panel
 * @param {object} shutter settings of the shutter (not changed)
 * @param {{ onOk: (shutter: object) => void, attr?: string }} options `attr` is the field to show first
 */
export function openShutterDialog(ctx, shutter, { onOk, attr }) {
    const { t, store } = ctx;
    // shutters of older configurations get the global brightness values of the light sensor
    const data = {
        ...shutter,
        lightValueDown: shutter.lightValueDown ?? toStr(store.draft.lightsensorDown),
        lightValueUp: shutter.lightValueUp ?? toStr(store.draft.lightsensorUp),
    };
    const model = {
        get: () => data,
        value: key => data[key],
        set: (key, value) => {
            data[key] = value;
            sync();
        },
        globals: () => store.draft,
    };

    const grids = [];
    const tabs = SHUTTER_TABS.map(tab => {
        const panel = h(
            'div',
            { class: 'dialog-tab', role: 'tabpanel', id: `shutter-tab-${tab.id}`, 'aria-label': t(tab.label), hidden: true },
            tab.sections.map(section => {
                const grid = createFieldGrid(ctx, section.fields, model);
                grids.push(grid);
                return h('fieldset', { class: 'group' }, h('legend', null, t(section.title)), grid.el);
            }),
        );
        const badge = h('span', { class: 'badge', hidden: true });
        const el = h(
            'button',
            {
                type: 'button',
                role: 'tab',
                class: 'tab',
                'data-tab': tab.id,
                'aria-controls': `shutter-tab-${tab.id}`,
                onclick: () => showTab(tab.id),
            },
            icon(tab.icon),
            h('span', null, t(tab.label)),
            badge,
        );
        return { ...tab, el, panel, badge };
    });
    const tablist = h('div', { class: 'tabs dialog-tabs', role: 'tablist', onkeydown: e => moveTab(e, tabs.map(tab => tab.el)) }, tabs.map(tab => tab.el));
    const body = h('div', null, tabs.map(tab => tab.panel));

    const ok = button(
        t('Ok'),
        'Check',
        () => {
            dialog.close();
            onOk(data);
        },
        'primary',
        { 'data-action': 'ok' },
    );
    const dialog = openDialog(ctx, {
        title: [
            `${t('Edit shutter:')} ${toStr(data.shutterName)}`,
            h('span', { class: 'dialog-subtitle' }, subtitle(ctx, toStr(data.name))),
        ],
        className: 'shutter-dialog',
        header: tablist,
        content: body,
        actions: [button(t('Cancel'), 'Close', () => dialog.close(), '', { 'data-action': 'cancel' }), ok],
    });

    function showTab(id) {
        for (const tab of tabs) {
            const active = tab.id === id;
            tab.el.classList.toggle('active', active);
            tab.el.setAttribute('aria-selected', active ? 'true' : 'false');
            tab.el.tabIndex = active ? 0 : -1;
            tab.panel.hidden = !active;
        }
        dialog.el.querySelector('.dialog-body').scrollTop = 0;
        dialog.el.querySelector(`[data-tab="${id}"]`).scrollIntoView({ block: 'nearest', inline: 'nearest' });
    }

    /** Only invalid numbers of visible fields block the OK button, other problems prevent saving */
    function sync() {
        grids.forEach(grid => grid.sync());
        let blocked = grids.some(grid => grid.hasInvalidInput());
        for (const tab of tabs) {
            const problems = tab.sections
                .flatMap(section => section.fields)
                .filter(field => (!field.visible || field.visible(data)) && checkField(field, data[field.attr], data, store.draft)?.blocking);
            tab.badge.hidden = !problems.length;
            setText(tab.badge, String(problems.length || ''));
            blocked ||= problems.some(field => field.type === 'number');
        }
        ok.disabled = blocked;
    }

    const first = tabs.find(tab => tab.sections.some(section => section.fields.some(field => field.attr === attr)));
    showTab(first?.id || tabs[0].id);
    sync();
    if (first) {
        const cell = first.panel.querySelector(`[data-attr="${attr}"]`);
        cell?.scrollIntoView({ block: 'center' });
        cell?.querySelector('input, select')?.focus();
    }
}

function subtitle(ctx, entityId) {
    const state = ctx.hass?.states?.[entityId];
    return state ? `${entityName(state)} (${entityId})` : entityId;
}

/** Arrow keys, Home and End in a list of tabs */
export function moveTab(event, tabs) {
    const index = tabs.indexOf(event.target);
    const target = {
        ArrowRight: tabs[(index + 1) % tabs.length],
        ArrowLeft: tabs[(index - 1 + tabs.length) % tabs.length],
        Home: tabs[0],
        End: tabs[tabs.length - 1],
    }[event.key];
    if (index >= 0 && target) {
        event.preventDefault();
        target.focus();
        target.click();
    }
}

