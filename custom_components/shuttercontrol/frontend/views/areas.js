/**
 * The page "Areas": times and automatic of the areas; own areas can be added, moved and deleted.
 */
import { areaIcon, areaText, createArea, getAreas, getSetting, isSunProtectOnly, MAX_AREAS, moveShutters, shuttersOfArea } from '../lib/areas.js';
import { ask, menuButton } from '../lib/dialogs.js';
import { button, expansionCard, h, setText, toStr, uid } from '../lib/dom.js';
import { createFields, focusField, selectInput, settingsRow } from '../lib/fields.js';
import { areaFields, isOnlyTime, TIME_COLUMNS } from '../lib/config-defs.js';

export class AreasView {
    /**
     * @param {object} ctx context of the panel
     * @param {object} model access to the settings, see fields.js
     */
    constructor(ctx, model) {
        this.ctx = ctx;
        this.model = model;
        const { t } = ctx;
        this.cards = [];
        this.list = h('div', { class: 'expansions' });
        this.hint = h('p', { class: 'note' });
        this.fab = button(t('Add area'), 'plus', () => this.add(), 'fab add', { 'data-action': 'area-add' });
        this.el = h('div', { class: 'column' }, this.list, this.hint);
        this.sync();
    }

    get ownAreas() {
        return this.ctx.store.draft.areas || [];
    }

    indexOf(area) {
        return this.ownAreas.findIndex(entry => entry.id === area.id);
    }

    cardOf(id) {
        return this.cards.find(card => card.id === id);
    }

    /** Updates everything except the values of the inputs. The cards of the areas are kept when the list changes. */
    sync() {
        const { t, store } = this.ctx;
        const areas = getAreas(store.draft);
        const ids = areas.map(area => area.id).join();
        if (ids !== this.ids) {
            this.ids = ids;
            this.cards = areas.map(area => this.cardOf(area.id) || this.createCard(area));
            this.list.replaceChildren(...this.cards.map(card => card.el));
        }
        this.cards.forEach(card => card.sync());
        const full = this.ownAreas.length >= MAX_AREAS;
        this.fab.disabled = full;
        setText(this.hint, t(full ? 'At most 20 own areas are possible' : 'area hint'));
    }

    createCard(area) {
        const { ctx, model } = this;
        const { t, store } = ctx;
        const name = h('div', { class: 'expansion-title' });
        const times = h('div', { class: 'help' });
        const symbol = h('span', { class: 'expansion-icon' });
        let shownIcon;
        const fields = createFields(ctx, areaFields(area), model, { place: (field, control) => this.placeField(field, control) });
        const timeRows = [...new Set(fields.rows.filter(row => row.dataset.type === 'time').map(row => row.timeRow))];
        const table = h(
            'div',
            { class: 'times' },
            h('span', { class: 'corner' }),
            TIME_COLUMNS.map(column => h('span', { class: 'times-head' }, t(column.title))),
            timeRows.map(row => row.el),
        );
        const others = fields.rows.filter(row => row.dataset.type !== 'time');
        const sunOnlyNote = h('p', { class: 'note sun-only' }, t('area sun protection help'));
        const el = expansionCard(ctx, {
            id: area.id,
            icon: symbol,
            title: name,
            subtitle: times,
            menu: area.own ? menuButton(ctx, () => this.menuItems(area), { 'data-action': 'area-menu' }) : null,
            content: [others.slice(0, 3), sunOnlyNote, table, others.slice(3)],
        });
        const sync = () => {
            const { draft } = store;
            const onlyTime = isOnlyTime(draft, area);
            const sunOnly = isSunProtectOnly(draft, area);
            fields.sync();
            for (const row of timeRows) {
                row.sync(onlyTime, store.dirty, sunOnly);
            }
            sunOnlyNote.hidden = !sunOnly;
            table.hidden = timeRows.every(row => row.el.hidden);
            setText(name, areaText(t, draft, area, 'name'));
            const chosen = getSetting(draft, area.attrs.icon);
            if (chosen !== shownIcon) {
                shownIcon = chosen;
                symbol.replaceChildren(areaIcon(draft, area));
            }
            const time = key => toStr(getSetting(draft, area.attrs[`W_${key}`]));
            const up = onlyTime ? time('shutterUpMax') : `${time('shutterUpMin')} – ${time('shutterUpMax')}`;
            const down = [!onlyTime && time('shutterDownMin'), time('shutterDown')].filter(Boolean).join(' – ');
            const count = shuttersOfArea(store.shutters, area.id).length;
            const schedule = sunOnly ? [t('Only sun protection')] : [t('opens %s', up), t('closes %s', down)];
            setText(times, [...schedule, t('%s shutters', count)].join(' · '));
        };
        return { id: area.id, el, sync };
    }

    /** The times are a table, everything else has its own row */
    placeField(field, control) {
        if (!field.row) {
            return settingsRow(control);
        }
        const { t } = this.ctx;
        // the label contains row and column, both are already visible as headers
        control.label.className = 'visually-hidden';
        const cell = h('div', { class: 'time-cell' }, control.label, control.el, control.help);
        if (field.attr.includes('WE_')) {
            cell.timeRow = this.lastTimeRow;
            cell.timeRow.cells.push(cell);
            cell.timeRow.el.append(cell);
        } else {
            const label = h('span', { class: 'time-label', 'aria-hidden': 'true' });
            cell.timeRow = {
                el: h('div', { class: 'time-row' }, label, cell),
                cells: [cell],
                /** A row that is only shown for a wrong value stays until the changes are saved, not only until it is right */
                sync(onlyTime, dirty, sunOnly) {
                    const isUsed = !sunOnly && (!field.row.visible || field.row.visible(onlyTime));
                    this.wasWrong = !isUsed && (this.cells.some(el => !el.hidden) || (this.wasWrong && dirty));
                    this.el.hidden = !isUsed && !this.wasWrong;
                    this.cells.forEach(el => (el.hidden = this.el.hidden));
                    setText(label, t(field.row.title(onlyTime)));
                },
            };
            this.lastTimeRow = cell.timeRow;
        }
        return cell;
    }

    menuItems(area) {
        const { t } = this.ctx;
        const index = this.indexOf(area);
        return [
            { id: 'area-up', label: t('Move up'), icon: 'arrow-up', disabled: index <= 0, action: () => this.move(area, -1) },
            {
                id: 'area-down',
                label: t('Move down'),
                icon: 'arrow-down',
                disabled: index >= this.ownAreas.length - 1,
                action: () => this.move(area, 1),
            },
            null,
            { id: 'area-delete', label: t('Delete'), icon: 'delete', danger: true, action: () => void this.remove(area) },
        ];
    }

    add() {
        const { t, store } = this.ctx;
        const area = createArea(t, store.draft, store.saved);
        store.set('areas', [...this.ownAreas, area]);
        const { el } = this.cardOf(area.id);
        el.open = true;
        el.scrollIntoView({ block: 'center' });
        const name = el.querySelector('input');
        name.focus();
        name.select();
    }

    move(area, direction) {
        const list = [...this.ownAreas];
        const index = this.indexOf(area);
        const target = index + direction;
        [list[index], list[target]] = [list[target], list[index]];
        this.ctx.store.set('areas', list);
        const { el } = this.cardOf(area.id);
        el.scrollIntoView({ block: 'nearest' });
        el.querySelector('[data-action="area-menu"]').focus();
    }

    async remove(area) {
        const { ctx } = this;
        const { t, store } = ctx;
        const name = areaText(t, store.draft, area, 'name');
        const used = shuttersOfArea(store.shutters, area.id).map(index => toStr(store.shutters[index].shutterName) || `#${index + 1}`);
        const isType = store.shutters.some(({ typeUp, typeDown }) => [typeUp, typeDown].some(type => [area.id, `${area.id}-auto`].includes(type)));
        const id = uid('target');
        const target = selectInput(
            { id },
            // a device that is only assigned to the area keeps its type of control
            h('option', { value: 'off' }, t(isType ? 'off' : 'Without an area')),
            getAreas(store.draft)
                .filter(other => other.id !== area.id)
                .map(other => h('option', { value: other.id }, areaText(t, store.draft, other, 'name'))),
        );
        const ok = await ask(ctx, {
            title: t('Delete area'),
            text: [
                h('p', null, t('Do you really want to delete the area "%s"?', name)),
                used.length
                    ? h(
                          'div',
                          { class: 'area-usage' },
                          h('p', null, t('These shutters use the area:')),
                          h('ul', null, used.map(shutter => h('li', null, shutter))),
                          h('div', null, h('label', { for: id }, t(isType ? 'Type of control of these shutters after that' : 'Area')), target.el),
                      )
                    : null,
            ],
            buttons: [
                { label: t('Cancel'), value: false },
                { label: t('Delete'), value: true, className: 'filled danger' },
            ],
        });
        if (ok) {
            // first the shutters, so they never refer to an area that does not exist
            if (used.length) {
                store.setShutters(moveShutters(store.shutters, area.id, target.select.value));
            }
            store.set('areas', this.ownAreas.filter(entry => entry.id !== area.id));
            this.fab.focus();
        }
    }

    /** Opens the area of a field and sets the focus */
    reveal({ attr }) {
        const card = this.cards.find(({ el }) => el.querySelector(`[data-attr="${attr}"]`));
        if (card) {
            card.el.open = true;
            focusField(card.el, attr);
        }
    }
}
