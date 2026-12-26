/**
 * All settings of one shutter as a page of its own. The changes are written into the draft immediately.
 */
import { h, iconButton, isTrue, toStr } from '../lib/dom.js';
import { SHUTTER_TABS } from '../lib/config-defs.js';
import { menuButton } from '../lib/dialogs.js';
import { createFields, focusField } from '../lib/fields.js';
import { createPage } from '../lib/page.js';
import { copyShutter, deleteShutter, nameOfEntity } from '../lib/shutter-actions.js';

export class EditorView {
    /**
     * @param {object} ctx context of the panel
     * @param {number} index of the shutter
     * @param {{ undoButton: Node, tab?: string }} options
     */
    constructor(ctx, index, { undoButton, tab }) {
        this.ctx = ctx;
        this.index = index;
        this.tab = tab || SHUTTER_TABS[0].id;
        const { t, store } = ctx;
        const model = {
            get: () => this.shutter,
            value: attr => this.shutter[attr],
            set: (attr, value) => store.updateShutter(index, { [attr]: value }),
            update: changes => store.updateShutter(index, changes),
            globals: () => store.draft,
        };
        this.page = createPage({
            className: 'editor',
            prefix: 'editor',
            title: '',
            start: [iconButton('arrow-left', t('Back'), () => ctx.closeEditor(), { 'data-action': 'back' })],
            end: [undoButton, menuButton(ctx, () => this.menuItems(), { 'data-action': 'editor-menu' })],
            tabs: SHUTTER_TABS.map(entry => ({ ...entry, label: t(entry.label) })),
            onSelect: id => this.showTab(id),
        });
        this.el = this.page.el;
        this.cards = [];
        for (const entry of SHUTTER_TABS) {
            const sections = entry.id === 'main' ? [this.baseSection(), ...entry.sections] : entry.sections;
            const cards = sections.map(section => {
                const fields = createFields(ctx, section.fields, model);
                const el = h(
                    'section',
                    { class: 'card' },
                    h('h2', { class: 'card-title' }, t(section.title)),
                    h('div', { class: 'card-body' }, fields.rows),
                );
                return { el, fields };
            });
            this.cards.push(...cards);
            this.page.setView(entry.id, h('div', { class: 'column' }, cards.map(card => card.el)));
        }
        this.showTab(this.tab);
        this.sync();
    }

    get shutter() {
        return this.ctx.store.shutters[this.index] || {};
    }

    /** Name and entity, their checks need the other shutters */
    baseSection() {
        const { store } = this.ctx;
        const nameCheck = () => {
            const key = store.checkName(this.index);
            return key && { key, blocking: true };
        };
        return {
            title: 'Shutter',
            fields: [
                {
                    attr: 'name',
                    label: 'Object-ID shutter',
                    type: 'entity',
                    kind: 'level',
                    check: () => store.checkEntity(this.index),
                    // the name of the selected entity becomes the name of the shutter
                    onSelect: id => {
                        const shutterName = id ? nameOfEntity(this.ctx, id, this.index) : toStr(this.shutter.shutterName);
                        store.updateShutter(this.index, { name: id, shutterName });
                        this.control('shutterName').setValue(shutterName);
                    },
                },
                { attr: 'shutterName', label: 'Name', type: 'text', check: nameCheck },
                { attr: 'enabled', label: 'active', type: 'checkbox', help: 'enabled help' },
            ],
        };
    }

    control(attr) {
        return this.cards.find(card => card.fields.controls.has(attr)).fields.controls.get(attr);
    }

    showTab(id) {
        this.tab = id;
        this.page.show(id);
    }

    /** Called when the page is visible: shows a field or starts with the selection of the entity */
    start({ attr, isNew }) {
        if (isNew) {
            this.convertTemperatures();
            void this.control('name').open();
            return;
        }
        if (attr) {
            this.showTab(tabOf(attr));
            focusField(this.el, attr);
        } else {
            this.el.querySelector('[data-action="back"]').focus({ focusVisible: false });
        }
    }

    /** The setpoints of a new shutter are °C, sensors report °F if Home Assistant is set to it */
    convertTemperatures() {
        if (this.ctx.hass?.config?.unit_system?.temperature === '°F') {
            for (const attr of ['tempInside', 'tempOutside', 'tempHeatProtection']) {
                this.control(attr).setValue(toFahrenheit(this.shutter[attr]));
                this.ctx.store.updateShutter(this.index, { [attr]: toFahrenheit(this.shutter[attr]) });
            }
        }
    }

    sync() {
        this.page.setTitle(toStr(this.shutter.shutterName) || this.ctx.t('Shutter'));
        this.cards.forEach(card => card.fields.sync());
        this.el.classList.toggle('disabled', !isTrue(this.shutter.enabled));
    }

    setProblems(problems) {
        const own = problems.filter(problem => problem.index === this.index);
        this.page.setBadges(id => own.filter(problem => tabOf(problem.attr) === id).length);
    }

    menuItems() {
        const { ctx } = this;
        const { t } = ctx;
        return [
            { id: 'copy', label: t('Copy shutter'), icon: 'content-duplicate', action: () => copyShutter(ctx, this.index) },
            { id: 'delete', label: t('Delete'), icon: 'delete', danger: true, action: () => void this.delete() },
        ];
    }

    async delete() {
        if (await deleteShutter(this.ctx, this.index)) {
            this.ctx.closeEditor();
        }
    }
}

const toFahrenheit = value => String(Math.round(Number(value) * 1.8 + 32));

/** Tab of a field, the first one for name and entity */
function tabOf(attr) {
    const found = SHUTTER_TABS.find(({ sections }) => sections.some(({ fields }) => fields.some(field => field.attr === attr)));
    return (found || SHUTTER_TABS[0]).id;
}
