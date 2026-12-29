/**
 * Selection of an entity like the entity picker of Home Assistant: a field with icon, name and entity ID that opens
 * a list with search. It does not need any component of Home Assistant.
 */
import { h, icon, iconButton, setText, uid } from './dom.js';
import { openDialog } from './dialogs.js';
import { entityName, findEntities, isEntityId, stateIcon } from './ha.js';

const MAX_LIST = 200;

/**
 * Opens the list of entities below a field, on small screens at the bottom of the page.
 *
 * @param {object} ctx context of the panel
 * @param {{ kind: string, selected: string, anchor: HTMLElement }} options
 * @returns {Promise<string | null>} entity ID or null if canceled
 */
export function selectEntity(ctx, { kind, selected, anchor }) {
    return new Promise(resolve => {
        const { t } = ctx;
        // an entity of an unusual kind is selected: show all, otherwise it would be missing in the list
        const matches = id => findEntities(ctx.hass, kind, id, false).some(entry => entry.id === id);
        let all = !!ctx.hass.states[selected] && !matches(selected);
        const list = h('div', { class: 'picker-list', role: 'group', 'aria-label': t('Entities') });
        const search = h('input', {
            type: 'search',
            placeholder: t('Search by name or entity ID'),
            'aria-label': t('Search by name or entity ID'),
            autocomplete: 'off',
            autocapitalize: 'off',
            spellcheck: 'false',
            oninput: () => render(),
            onkeydown: e => {
                if (e.key === 'ArrowDown') {
                    e.preventDefault();
                    list.querySelector('button')?.focus();
                } else if (e.key === 'Enter') {
                    // the key must not press the button, which gets the focus when the dialog is closed
                    e.preventDefault();
                    const items = list.querySelectorAll('.entity-item');
                    if (items.length === 1) {
                        items[0].click();
                    }
                }
            },
        });
        const done = id => {
            dialog.close();
            resolve(id);
        };
        const item = (id, name, state) =>
            h(
                'button',
                {
                    type: 'button',
                    class: `entity-item${id === selected ? ' selected' : ''}`,
                    'data-entity': id,
                    'aria-pressed': id === selected ? 'true' : 'false',
                    onclick: () => done(id),
                },
                stateIcon(ctx.hass, state),
                h('span', { class: 'entity-text' }, h('span', { class: 'entity-name' }, name), h('span', { class: 'entity-id' }, id)),
            );
        const render = () => {
            const query = search.value.trim();
            const entries = findEntities(ctx.hass, kind, query, all);
            const nodes = entries.slice(0, MAX_LIST).map(entry => item(entry.id, entry.name, entry.state));
            if (isEntityId(query) && !ctx.hass.states[query]) {
                // e.g. an entity that is added later
                nodes.push(item(query, t('Entity not found')));
            }
            if (!nodes.length) {
                nodes.push(h('p', { class: 'picker-note' }, t('No matching entities found')));
            } else if (entries.length > MAX_LIST) {
                nodes.push(h('p', { class: 'picker-note' }, t('%s more entities - please refine the search', entries.length - MAX_LIST)));
            }
            if (!all) {
                nodes.push(
                    h(
                        'button',
                        {
                            type: 'button',
                            class: 'btn show-all',
                            onclick: () => {
                                all = true;
                                search.focus();
                                render();
                            },
                        },
                        t('Show all entities'),
                    ),
                );
            }
            list.replaceChildren(...nodes);
        };
        list.addEventListener('keydown', e => {
            if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
                e.preventDefault();
                const items = [...list.querySelectorAll('button')];
                const index = items.indexOf(e.target) + (e.key === 'ArrowDown' ? 1 : -1);
                (index < 0 ? search : items[Math.min(index, items.length - 1)]).focus();
            }
        });
        render();
        const dialog = openDialog(ctx, {
            className: 'picker-dialog',
            content: [h('div', { class: 'search' }, icon('magnify'), search), list],
            onCancel: () => resolve(null),
        });
        placePicker(dialog.el, anchor);
        list.querySelector('.selected')?.scrollIntoView({ block: 'center' });
        search.focus();
    });
}

/** Position for large screens, the styles of small screens ignore it */
export function placePicker(el, anchor) {
    const rect = anchor.getBoundingClientRect();
    const width = Math.min(Math.max(rect.width, 340), window.innerWidth - 16);
    const below = window.innerHeight - rect.bottom - 16;
    const above = rect.top - 16;
    const height = Math.min(500, Math.max(below, above));
    el.style.setProperty('--picker-width', `${width}px`);
    el.style.setProperty('--picker-height', `${height}px`);
    el.style.setProperty('--picker-left', `${Math.max(8, Math.min(rect.left, window.innerWidth - width - 8))}px`);
    el.style.setProperty('--picker-top', `${below >= height ? rect.bottom + 4 : rect.top - height - 4}px`);
}

/**
 * Field that shows the selected entity.
 *
 * @param {object} ctx context of the panel
 * @param {object} options
 * @param {string} options.id id of the button, for the label
 * @param {string} options.labelId id of the label
 * @param {string} options.helpId id of the help text
 * @param {string} options.kind see ENTITY_KINDS
 * @param {() => string} options.value current entity ID
 * @param {(id: string) => void} options.onSelect called with the selected ID, empty if it was removed
 * @returns {{ el: HTMLElement, sync: () => void, open: () => Promise<void> }}
 */
export function createEntityField(ctx, { id, labelId, helpId, kind, value, onSelect }) {
    const { t } = ctx;
    const symbol = h('span', { class: 'picker-icon' });
    const name = h('span', { class: 'entity-name' });
    const entityId = h('span', { class: 'entity-id' });
    const field = h(
        'button',
        {
            type: 'button',
            id,
            class: 'input picker',
            'aria-haspopup': 'dialog',
            'aria-labelledby': `${labelId} ${id}-value`,
            'aria-describedby': helpId,
            onclick: () => void open(),
        },
        symbol,
        h('span', { class: 'entity-text', id: `${id}-value` }, name, entityId),
        icon('menu-down', 'caret'),
    );
    const clear = iconButton('close', t('Clear object ID'), () => {
        onSelect('');
        field.focus();
    }, { class: 'clear' });
    const el = h('div', { class: 'picker-field' }, field, clear);
    let shown;

    async function open() {
        const selected = await selectEntity(ctx, { kind, selected: value(), anchor: field });
        field.focus();
        if (selected) {
            onSelect(selected);
        }
    }

    function sync() {
        const current = value();
        const state = ctx.hass?.states?.[current];
        clear.hidden = !current;
        if (shown?.id === current && shown.state === state) {
            return;
        }
        shown = { id: current, state };
        symbol.replaceChildren(...(current ? [stateIcon(ctx.hass, state)] : []));
        setText(name, state ? entityName(state, ctx.hass) : current || t('Select object ID'));
        setText(entityId, state ? current : '');
        field.classList.toggle('no-value', !current);
    }

    return { el, sync, open };
}
