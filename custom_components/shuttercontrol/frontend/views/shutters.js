/**
 * The tab "Shutters": list of all shutters with add, edit, copy, move and delete.
 */
import { button, h, icon, iconButton, isTrue, setText, toStr, uid } from '../lib/dom.js';
import { confirmDialog } from '../lib/dialogs.js';
import { createEntityField } from '../lib/entity-field.js';
import { getNewShutter, labelText, typeDownOptions, typeUpOptions } from '../lib/config-defs.js';
import { clone } from '../lib/store.js';
import { entityName } from '../lib/ha.js';
import { openShutterDialog } from './shutter-dialog.js';

export class ShuttersView {
    /** @param {object} ctx context of the panel */
    constructor(ctx) {
        this.ctx = ctx;
        const { t } = ctx;
        this.count = h('span', { class: 'muted', role: 'status' });
        this.list = h('div', { class: 'config-list' });
        this.el = h(
            'div',
            { class: 'page shutters' },
            h('div', { class: 'page-head' }, h('h2', null, t('Shutter config'))),
            h(
                'div',
                { class: 'toolbar' },
                button(t('Add shutter'), 'Add', () => void this.onAdd(), 'primary', { 'data-action': 'add' }),
                this.count,
            ),
            this.list,
        );
        this.render();
    }

    get shutters() {
        return this.ctx.store.shutters;
    }

    optionLabel(options, value) {
        const found = options.find(opt => opt.value === value);
        return found ? labelText(this.ctx.t, found.label, this.ctx.store.draft) : toStr(value);
    }

    /** Builds the list. Only called if the number or the order of the shutters changed. */
    render() {
        const { t } = this.ctx;
        this.rows = this.shutters.map((_, index) => this.createRow(index));
        this.list.replaceChildren(
            ...(this.rows.length
                ? [
                      h(
                          'div',
                          { class: 'config-row config-head', 'aria-hidden': 'true' },
                          h('span', { class: 'center' }, t('Nr')),
                          h('span', { class: 'center' }, t('active')),
                          h('span', null, t('Name')),
                          h('span', null, t('Object-ID shutter')),
                          h('span', { class: 'type-col' }, t('type up')),
                          h('span', { class: 'type-col' }, t('type down')),
                          h('span'),
                      ),
                      h('ul', { class: 'config-rows' }, this.rows.map(row => row.el)),
                  ]
                : [h('p', { class: 'card empty-list muted' }, t('No shutters configured yet. Click on "Add shutter".'))]),
        );
        this.sync();
    }

    createRow(index) {
        const { ctx } = this;
        const { t, store } = ctx;
        const shutter = this.shutters[index];
        const count = this.shutters.length;
        const nameId = uid('name');

        const enabled = h('input', {
            type: 'checkbox',
            'aria-label': `${t('active')}: ${toStr(shutter.shutterName)}`,
            '.checked': isTrue(shutter.enabled),
            onchange: () => store.updateShutter(index, { enabled: enabled.checked }),
        });
        const nameError = h('div', { class: 'help error', id: `${nameId}-error` });
        const name = h('input', {
            id: nameId,
            type: 'text',
            class: 'input',
            '.value': toStr(shutter.shutterName),
            autocomplete: 'off',
            'aria-describedby': `${nameId}-error`,
            oninput: () => store.updateShutter(index, { shutterName: name.value }),
        });
        const entity = createEntityField(ctx, {
            label: t('Object-ID shutter'),
            value: toStr(shutter.name),
            kind: 'level',
            check: () => store.checkEntity(index),
            onInput: id => store.updateShutter(index, { name: id }),
            // like in the adapter: the name of the selected object becomes the name of the shutter
            onSelect: id => {
                const shutterName = this.nameOfEntity(id, index);
                name.value = shutterName;
                store.updateShutter(index, { name: id, shutterName });
            },
        });
        const typeUp = h('span');
        const typeDown = h('span');
        const action = (iconName, key, onclick, extra) =>
            iconButton(iconName, t(key), onclick, { 'data-action': extra.action, disabled: extra.disabled, class: extra.class });

        const el = h(
            'li',
            { class: 'config-row', 'data-index': index },
            h('span', { class: 'nr' }, String(index + 1)),
            h('label', { class: 'check enabled' }, enabled, h('span', { class: 'card-label' }, t('active'))),
            h(
                'div',
                { class: 'field name-field' },
                h('label', { for: nameId }, t('Name')),
                h('div', { class: 'input-row' }, name),
                nameError,
            ),
            entity.el,
            h('span', { class: 'type-col', title: t('type up') }, icon('ArrowUpward'), typeUp),
            h('span', { class: 'type-col', title: t('type down') }, icon('ArrowDownward'), typeDown),
            h(
                'div',
                { class: 'row-actions' },
                action('Edit', 'Edit shutter settings', () => this.onEdit(index), { action: 'edit', class: 'accent' }),
                action('ContentCopy', 'Copy shutter', () => this.onCopy(index), { action: 'copy' }),
                action('ArrowUpward', 'Move up', () => this.onMove(index, -1), { action: 'up', disabled: index === 0 }),
                action('ArrowDownward', 'Move down', () => this.onMove(index, 1), {
                    action: 'down',
                    disabled: index === count - 1,
                }),
                action('Delete', 'Delete', () => void this.onDelete(index), { action: 'delete', class: 'danger' }),
            ),
        );
        const sync = types => {
            const current = this.shutters[index];
            const problem = store.checkName(index);
            setText(nameError, problem ? t(problem) : '');
            name.setAttribute('aria-invalid', problem ? 'true' : 'false');
            entity.update();
            el.classList.toggle('disabled', !isTrue(current.enabled));
            setText(typeUp, this.optionLabel(types.up, current.typeUp));
            setText(typeDown, this.optionLabel(types.down, current.typeDown));
        };
        return { el, sync, entity, name };
    }

    /** Updates everything except the inputs */
    sync() {
        if (this.rows.length !== this.shutters.length) {
            this.render();
            return;
        }
        const { draft } = this.ctx.store;
        const types = { up: typeUpOptions(draft), down: typeDownOptions(draft) };
        this.rows.forEach(row => row.sync(types));
        setText(
            this.count,
            this.ctx.t(
                '%s shutters configured, %s active',
                this.shutters.length,
                this.shutters.filter(s => isTrue(s.enabled)).length,
            ),
        );
    }

    nameOfEntity(id, index) {
        const state = this.ctx.hass?.states?.[id];
        const name = state ? entityName(state) : '';
        return name && name !== id ? name : `${this.ctx.t('Shutter')}${index + 1}`;
    }

    focusRow(index, selector) {
        const row = this.rows[index]?.el;
        row?.scrollIntoView({ block: 'nearest' });
        const target = row?.querySelector(selector);
        (target?.disabled ? row.querySelector('[data-action="edit"]') : target)?.focus();
    }

    /** Adds a shutter and opens the selection of its entity, like the adapter does */
    async onAdd() {
        const { store, t } = this.ctx;
        const index = this.shutters.length;
        store.setShutters([...this.shutters, getNewShutter(`${t('Shutter')}${index + 1}`, store.draft)]);
        this.render();
        this.focusRow(index, '.pick');
        await this.rows[index].entity.openSelect();
    }

    onCopy(index) {
        const copy = clone(this.shutters[index]);
        copy.shutterName = `${copy.shutterName} (${this.ctx.t('copy')})`;
        const shutters = [...this.shutters];
        shutters.splice(index + 1, 0, copy);
        this.ctx.store.setShutters(shutters);
        this.render();
        this.focusRow(index + 1, 'input[type="text"]');
    }

    onMove(index, direction) {
        const target = index + direction;
        const shutters = [...this.shutters];
        if (target < 0 || target >= shutters.length) {
            return;
        }
        [shutters[index], shutters[target]] = [shutters[target], shutters[index]];
        this.ctx.store.setShutters(shutters);
        this.render();
        this.focusRow(target, `[data-action="${direction < 0 ? 'up' : 'down'}"]`);
    }

    async onDelete(index) {
        const { t, store } = this.ctx;
        const ok = await confirmDialog(this.ctx, {
            title: t('Delete shutter'),
            text: t('Do you really want to delete the shutter "%s"?', toStr(this.shutters[index].shutterName)),
            ok: t('Delete'),
            okIcon: 'Delete',
            danger: true,
        });
        if (ok) {
            store.setShutters(this.shutters.filter((_, i) => i !== index));
            this.render();
            this.focusRow(Math.min(index, this.shutters.length - 1), '[data-action="edit"]');
        }
    }

    onEdit(index, attr) {
        openShutterDialog(this.ctx, this.shutters[index], {
            attr,
            onOk: shutter => this.ctx.store.updateShutter(index, shutter),
        });
    }

    /** Shows a problem to the user: the name in the list, everything else in the dialog */
    reveal({ index, attr }) {
        if (attr === 'shutterName') {
            this.rows[index]?.el.scrollIntoView({ block: 'center' });
            this.rows[index]?.name.focus();
        } else if (attr === 'name') {
            this.rows[index]?.el.scrollIntoView({ block: 'center' });
            this.rows[index]?.entity.input.focus();
        } else {
            this.onEdit(index, attr);
        }
    }
}
