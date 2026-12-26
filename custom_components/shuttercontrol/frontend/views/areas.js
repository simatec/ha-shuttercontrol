/**
 * Tools of the tab "Time settings" to add, move and delete own areas.
 */
import { areaText, createArea, getAreas, MAX_AREAS, moveShutters, shuttersOfArea } from '../lib/areas.js';
import { ask } from '../lib/dialogs.js';
import { button, h, setText, toStr, uid } from '../lib/dom.js';

export function createAreaTools(ctx) {
    const { t, store } = ctx;
    const areas = () => store.draft.areas || [];
    const indexOf = area => areas().findIndex(entry => entry.id === area.id);
    const sectionOf = (view, id) => view.sections.find(section => section.id === `_${id}`)?.el;

    function add(view) {
        const area = createArea(t, store.draft, store.saved);
        store.set('areas', [...areas(), area]);
        const el = sectionOf(view, area.id);
        el.open = true;
        el.scrollIntoView({ block: 'nearest' });
        const name = el.querySelector('input');
        name.focus();
        name.select();
    }

    function move(view, area, direction) {
        const list = [...areas()];
        const index = indexOf(area);
        const target = index + direction;
        if (target < 0 || target >= list.length) {
            return;
        }
        [list[index], list[target]] = [list[target], list[index]];
        store.set('areas', list);
        const actions = sectionOf(view, area.id).querySelector('.area-actions');
        const same = actions.querySelector(`[data-action="area-${direction < 0 ? 'up' : 'down'}"]`);
        (same.disabled ? actions.querySelector('button:not(:disabled)') : same).focus();
        actions.scrollIntoView({ block: 'nearest' });
    }

    async function remove(view, area) {
        const name = areaText(t, store.draft, area, 'name');
        const used = shuttersOfArea(store.shutters, area.id).map(index => toStr(store.shutters[index].shutterName) || `#${index + 1}`);
        const id = uid('target');
        const target = h(
            'select',
            { id, class: 'input' },
            h('option', { value: 'off' }, t('off')),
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
                          h(
                              'div',
                              { class: 'field' },
                              h('label', { for: id }, t('Type of control of these shutters after that')),
                              h('div', { class: 'input-row' }, target),
                          ),
                      )
                    : null,
            ],
            buttons: [
                { label: t('Cancel'), value: false },
                { label: t('Delete area'), icon: 'Delete', value: true, className: 'danger' },
            ],
        });
        if (ok) {
            // first the shutters, so they never refer to an area that does not exist
            if (used.length) {
                store.setShutters(moveShutters(store.shutters, area.id, target.value));
            }
            store.set('areas', areas().filter(entry => entry.id !== area.id));
            view.footer.focus();
        }
    }

    return {
        /** Buttons at the end of the section of an own area */
        createActions(area, view) {
            const up = button(t('Move up'), 'ArrowUpward', () => move(view, area, -1), '', { 'data-action': 'area-up' });
            const down = button(t('Move down'), 'ArrowDownward', () => move(view, area, 1), '', { 'data-action': 'area-down' });
            const del = button(t('Delete area'), 'Delete', () => void remove(view, area), 'danger-text', {
                'data-action': 'area-delete',
            });
            return {
                el: h('div', { class: 'area-actions' }, up, down, del),
                sync: () => {
                    const index = indexOf(area);
                    up.disabled = index <= 0;
                    down.disabled = index >= areas().length - 1;
                },
            };
        },

        /** Button to add an area and a hint below the sections */
        createFooter(view) {
            const addButton = button(t('Add area'), 'Add', () => add(view), 'primary', { 'data-action': 'area-add' });
            const hint = h('p', { class: 'muted' });
            return {
                el: h('div', { class: 'area-footer' }, addButton, hint),
                sync: () => {
                    const full = areas().length >= MAX_AREAS;
                    addButton.disabled = full;
                    setText(hint, t(full ? 'At most 20 own areas are possible' : 'area hint'));
                },
                focus: () => addButton.focus(),
            };
        },
    };
}
