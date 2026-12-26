/**
 * The page "Shutters": table of all shutters like the lists in the settings of Home Assistant.
 */
import { button, h, icon, iconButton, isTrue, setText, switchInput, toStr } from '../lib/dom.js';
import { labelText, typeDownOptions, typeUpOptions } from '../lib/config-defs.js';
import { menuButton } from '../lib/dialogs.js';
import { stateIcon } from '../lib/ha.js';
import { addShutter, copyShutter, deleteShutter, moveShutter } from '../lib/shutter-actions.js';

export class ShuttersView {
    /** @param {object} ctx context of the panel */
    constructor(ctx) {
        this.ctx = ctx;
        const { t } = ctx;
        this.fab = button(t('Add shutter'), 'plus', () => addShutter(ctx), 'fab add', { 'data-action': 'add' });
        this.search = h('input', {
            type: 'search',
            autocomplete: 'off',
            oninput: () => this.filter(),
        });
        this.clear = iconButton('close', t('Clear search'), () => {
            this.search.value = '';
            this.filter();
            this.search.focus();
        });
        this.count = h('span', { class: 'visually-hidden', role: 'status' });
        this.noMatch = h('p', { class: 'center muted' }, t('No matching shutters found'));
        this.list = h('ul', { class: 'table', ondragover: e => this.onDragOver(e), ondrop: e => this.onDrop(e) });
        this.table = h(
            'div',
            null,
            h(
                'div',
                { class: 'table-head' },
                h('div', { class: 'table-search' }, h('div', { class: 'search' }, icon('magnify'), this.search, this.clear), this.count),
                h(
                    'div',
                    { class: 'table-row head', 'aria-hidden': 'true' },
                    h('span'),
                    h('span'),
                    h('span', { class: 'cell-type' }, t('Name')),
                    h('span', { class: 'cell-type' }, t('Open')),
                    h('span', { class: 'cell-type' }, t('Close')),
                    h('span', { class: 'cell-switch' }, t('active')),
                    h('span'),
                ),
            ),
            this.list,
            this.noMatch,
        );
        this.empty = h(
            'div',
            { class: 'center empty' },
            icon('window-shutter'),
            h('h2', null, t('No shutters yet')),
            h('p', null, t('Add your first shutter. After that you choose when it opens and closes.')),
            button(t('Add shutter'), 'plus', () => addShutter(ctx), 'filled', { 'data-action': 'add-first' }),
        );
        this.el = h('div', { class: 'shutters' }, this.table, this.empty);
        this.render();
    }

    get shutters() {
        return this.ctx.store.shutters;
    }

    /** Builds the rows. Only called if the number of the shutters changed. */
    render() {
        this.rows = this.shutters.map((_, index) => this.createRow(index));
        this.list.replaceChildren(...this.rows.map(row => row.el));
        this.sync();
    }

    createRow(index) {
        const { ctx } = this;
        const { t, store } = ctx;
        const symbol = h('span', { class: 'cell-icon' });
        const name = h('span', { class: 'name' });
        const entity = h('span', { class: 'second entity' });
        const types = h('span', { class: 'second types' });
        const typeUp = h('span', { class: 'cell-type type-up' });
        const typeDown = h('span', { class: 'cell-type type-down' });
        const enabled = switchInput('', false, () => store.updateShutter(index, { enabled: enabled.checked }));
        const handle = h(
            'span',
            {
                class: 'handle',
                draggable: 'true',
                title: t('Drag to change the order'),
                onclick: e => e.stopPropagation(),
                ondragstart: e => this.onDragStart(e, index),
                ondragend: () => this.onDragEnd(),
            },
            icon('drag-horizontal-variant'),
        );
        const row = h(
            'div',
            { class: 'table-row', onclick: () => ctx.editShutter(index) },
            handle,
            symbol,
            h(
                'div',
                { class: 'cell-name' },
                // for the keyboard, the click is handled by the row
                h('button', { type: 'button', 'data-action': 'edit' }, name, entity, types),
            ),
            typeUp,
            typeDown,
            h('label', { class: 'cell-switch', onclick: e => e.stopPropagation() }, enabled),
            menuButton(ctx, () => this.menuItems(index), { 'data-action': 'row-menu' }),
        );
        const el = h('li', { 'data-index': index }, row);

        let shown;
        const showIcon = () => {
            const id = toStr(this.shutters[index]?.name);
            const state = ctx.hass?.states?.[id];
            if (!shown || shown.id !== id || shown.state !== state) {
                shown = { id, state };
                symbol.replaceChildren(stateIcon(ctx.hass, state));
            }
        };
        ctx.watch(el, { ids: () => [toStr(this.shutters[index]?.name)], update: showIcon });

        const sync = options => {
            const shutter = this.shutters[index];
            const label = toStr(shutter.shutterName);
            const problem = store.checkName(index) || store.checkEntity(index)?.key;
            const [up, down] = [optionLabel(options.up, shutter.typeUp), optionLabel(options.down, shutter.typeDown)];
            setText(name, label || t('Shutter'));
            setText(entity, problem ? t(problem) : toStr(shutter.name));
            entity.classList.toggle('error', !!problem);
            setText(types, up === down ? up : `${up} / ${down}`);
            setText(typeUp, up);
            setText(typeDown, down);
            enabled.checked = isTrue(shutter.enabled);
            enabled.setAttribute('aria-label', `${t('active')}: ${label}`);
            row.classList.toggle('disabled', !enabled.checked);
            showIcon();
        };
        const optionLabel = (options, value) => {
            const found = options.find(opt => opt.value === value);
            return found ? labelText(t, found.label, store.draft) : toStr(value);
        };
        return { el, row, handle, sync };
    }

    /** Updates the rows after a change of the configuration */
    sync() {
        if (this.rows.length !== this.shutters.length) {
            this.render();
            return;
        }
        const { t, store } = this.ctx;
        const options = { up: typeUpOptions(store.draft), down: typeDownOptions(store.draft) };
        this.rows.forEach(row => row.sync(options));
        this.table.hidden = !this.rows.length;
        this.empty.hidden = this.rows.length > 0;
        this.fab.hidden = !this.rows.length;
        const placeholder = t('Search %s shutters', this.rows.length);
        this.search.placeholder = placeholder;
        this.search.setAttribute('aria-label', placeholder);
        this.filter();
    }

    /** Shows the rows that contain all words of the search text */
    filter() {
        const words = this.search.value.toLowerCase().split(/\s+/).filter(Boolean);
        let count = 0;
        for (const { el, handle } of this.rows) {
            const text = el.textContent.toLowerCase();
            el.hidden = !words.every(word => text.includes(word));
            count += el.hidden ? 0 : 1;
            handle.classList.toggle('off', words.length > 0);
        }
        this.clear.hidden = !words.length;
        this.noMatch.hidden = count > 0 || !words.length;
        setText(this.count, words.length ? this.ctx.t('%s shutters', count) : '');
    }

    menuItems(index) {
        const { ctx } = this;
        const { t } = ctx;
        return [
            { id: 'edit-menu', label: t('Edit'), icon: 'pencil', action: () => ctx.editShutter(index) },
            { id: 'copy', label: t('Copy shutter'), icon: 'content-duplicate', action: () => copyShutter(ctx, index) },
            { id: 'up', label: t('Move up'), icon: 'arrow-up', disabled: index === 0, action: () => this.move(index, index - 1) },
            {
                id: 'down',
                label: t('Move down'),
                icon: 'arrow-down',
                disabled: index === this.shutters.length - 1,
                action: () => this.move(index, index + 1),
            },
            null,
            { id: 'delete', label: t('Delete'), icon: 'delete', danger: true, action: () => void this.delete(index) },
        ];
    }

    move(from, to) {
        moveShutter(this.ctx, from, to);
        this.focusRow(to, '[data-action="row-menu"]');
    }

    async delete(index) {
        if (await deleteShutter(this.ctx, index)) {
            this.focusRow(Math.min(index, this.shutters.length - 1));
        }
    }

    focusRow(index, selector = '[data-action="edit"]') {
        const row = this.rows[index]?.el;
        row?.scrollIntoView({ block: 'nearest' });
        row?.querySelector(selector).focus();
    }

    /* -------------------------------------------------------------- change the order with the mouse */

    onDragStart(e, index) {
        const { row } = this.rows[index];
        this.dragged = index;
        e.dataTransfer.effectAllowed = 'move';
        e.dataTransfer.setData('text/plain', toStr(this.shutters[index].shutterName));
        e.dataTransfer.setDragImage(row, 16, row.offsetHeight / 2);
        row.classList.add('dragging');
    }

    onDragOver(e) {
        const el = e.target.closest?.('li');
        if (this.dragged === undefined || !el) {
            return;
        }
        e.preventDefault();
        const box = el.getBoundingClientRect();
        const after = e.clientY > box.top + box.height / 2;
        const index = Number(el.dataset.index);
        this.clearDrop();
        this.rows[index].row.classList.add(after ? 'drop-after' : 'drop-before');
        this.dropAt = index + (after ? 1 : 0);
    }

    onDrop(e) {
        e.preventDefault();
        const { dragged, dropAt } = this;
        if (dragged !== undefined && dropAt !== undefined) {
            // the positions behind the shutter move up when it is taken out
            const target = dropAt > dragged ? dropAt - 1 : dropAt;
            if (target !== dragged) {
                this.move(dragged, target);
            }
        }
        this.onDragEnd();
    }

    onDragEnd() {
        this.clearDrop();
        this.rows.forEach(({ row }) => row.classList.remove('dragging'));
        this.dragged = undefined;
        this.dropAt = undefined;
    }

    clearDrop() {
        this.rows.forEach(({ row }) => row.classList.remove('drop-before', 'drop-after'));
    }
}
