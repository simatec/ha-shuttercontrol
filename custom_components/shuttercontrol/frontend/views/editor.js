/**
 * All settings of one shutter as a page of its own. The changes are written into the draft immediately.
 */
import { h, iconButton, isTrue, toStr } from '../lib/dom.js';
import { DEVICE_TYPES, deviceTypeChanges, ENTITY_LABEL, SHUTTER_TABS, shownField } from '../lib/config-defs.js';
import { menuButton } from '../lib/dialogs.js';
import { createFields, focusField } from '../lib/fields.js';
import { suggestedType } from '../lib/ha.js';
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
                    h('h2', { class: 'card-title' }, t(shownField(section, this.shutter).title)),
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
            title: 'Device',
            fields: [
                {
                    attr: 'name',
                    ...ENTITY_LABEL,
                    type: 'entity',
                    kind: 'level',
                    check: () => store.checkEntity(this.index),
                    // the name of the selected entity becomes the name of the shutter
                    onSelect: id => {
                        const isNew = !this.shutter.name;
                        const shutterName = id ? nameOfEntity(this.ctx, id, this.index) : toStr(this.shutter.shutterName);
                        store.updateShutter(this.index, { name: id, shutterName });
                        this.control('shutterName').setValue(shutterName);
                        const type = suggestedType(this.ctx.hass?.states?.[id]);
                        if (isNew && this.shutter.deviceType === 'shutter' && type !== 'shutter') {
                            this.setDeviceType(type, 'name');
                        }
                    },
                },
                { attr: 'shutterName', label: 'Name', type: 'text', check: nameCheck },
                {
                    attr: 'deviceType',
                    label: 'Device type',
                    type: 'select',
                    options: DEVICE_TYPES,
                    // configurations of older versions
                    fallback: 'shutter',
                    onSelect: type => this.setDeviceType(type, 'deviceType'),
                },
                { attr: 'enabled', label: 'active', type: 'checkbox', help: 'enabled help', awning: { help: 'awning enabled help' }, blind: { help: 'blind enabled help' } },
            ],
        };
    }

    /** The positions of a shutter are wrong for an awning, so other settings change too and the page is built again */
    setDeviceType(type, attr) {
        const { store } = this.ctx;
        const saved = store.saved.events.find(({ shutterName }) => shutterName === this.shutter.shutterName);
        store.updateShutter(this.index, deviceTypeChanges(type, this.shutter, saved?.tolerance));
        this.ctx.editShutter(this.index, { attr });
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

    sync() {
        this.page.setTitle(toStr(this.shutter.shutterName) || this.ctx.t('Device'));
        for (const { el, fields } of this.cards) {
            fields.sync();
            el.hidden = fields.rows.every(row => row.hidden);
        }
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

/** Tab of a field, the first one for name and entity */
function tabOf(attr) {
    const found = SHUTTER_TABS.find(({ sections }) => sections.some(({ fields }) => fields.some(field => field.attr === attr)));
    return (found || SHUTTER_TABS[0]).id;
}
