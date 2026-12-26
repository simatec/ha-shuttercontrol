/**
 * Input for an entity ID: free text with suggestions, a selection dialog with search and the current value of
 * the entity as help. It does not need any component of Home Assistant.
 */
import { button, h, icon, iconButton, setText, uid } from './dom.js';
import { openDialog } from './dialogs.js';
import { describeValue, domainOf, entityName, findEntities, isUnavailable } from './ha.js';

const MAX_SUGGESTIONS = 30;
const MAX_LIST = 200;

function entityRow(ctx, entry) {
    return [
        h('span', { class: 'entity-main' }, h('span', { class: 'entity-name' }, entry.name), h('span', { class: 'entity-id' }, entry.id)),
        h('span', { class: 'entity-value' }, describeValue(ctx.hass, entry.state)),
    ];
}

/**
 * Dialog to select an entity (replaces the object ID dialog of the admin).
 *
 * @param {object} ctx context of the panel
 * @param {{ kind: string, selected: string, title?: string }} options
 * @returns {Promise<string | null>} entity ID or null if canceled
 */
export function selectEntity(ctx, { kind, selected, title }) {
    return new Promise(resolve => {
        const { t } = ctx;
        // an entity of an unusual kind is selected: show all, otherwise it would be missing in the list
        const matches = id => !id || findEntities(ctx.hass, kind, id, false).some(entry => entry.id === id);
        let all = !matches(selected) && !!ctx.hass.states[selected];
        const list = h('div', { class: 'entity-list', role: 'group', 'aria-label': t('Entities') });
        const search = h('input', {
            type: 'search',
            class: 'input',
            placeholder: t('Search by name or entity ID'),
            'aria-label': t('Search by name or entity ID'),
            autocomplete: 'off',
            spellcheck: 'false',
            autofocus: true,
            oninput: () => render(),
            onkeydown: e => {
                if (e.key === 'ArrowDown') {
                    e.preventDefault();
                    list.querySelector('button')?.focus();
                } else if (e.key === 'Enter') {
                    // the key must not press the button, which gets the focus when the dialog is closed
                    e.preventDefault();
                    const items = list.querySelectorAll('button');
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
        const render = () => {
            const entries = findEntities(ctx.hass, kind, search.value, all);
            const nodes = entries.slice(0, MAX_LIST).map(entry =>
                h(
                    'button',
                    {
                        type: 'button',
                        class: `entity-item${entry.id === selected ? ' selected' : ''}`,
                        'data-entity': entry.id,
                        'aria-pressed': entry.id === selected ? 'true' : 'false',
                        onclick: () => done(entry.id),
                    },
                    entityRow(ctx, entry),
                ),
            );
            if (!entries.length) {
                nodes.push(h('p', { class: 'muted empty' }, t('No matching entities found')));
            } else if (entries.length > MAX_LIST) {
                nodes.push(h('p', { class: 'muted empty' }, t('%s more entities - please refine the search', entries.length - MAX_LIST)));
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
            title: title || t('Select object ID'),
            className: 'entity-dialog',
            header: h(
                'div',
                { class: 'entity-search' },
                h('div', { class: 'search-box' }, icon('Search'), search),
                h(
                    'label',
                    { class: 'check' },
                    h('input', {
                        type: 'checkbox',
                        '.checked': all,
                        onchange: e => {
                            all = e.target.checked;
                            render();
                        },
                    }),
                    h('span', null, t('Show all entities')),
                ),
            ),
            content: list,
            onCancel: () => resolve(null),
            actions: [button(t('Cancel'), 'Close', () => done(null))],
        });
        list.querySelector('.selected')?.scrollIntoView({ block: 'center' });
        search.focus();
    });
}

/**
 * Input field for an entity ID.
 *
 * @param {object} ctx context of the panel
 * @param {object} options
 * @param {string} options.label translated label
 * @param {string} options.value entity ID
 * @param {string} options.kind see ENTITY_KINDS
 * @param {(id: string) => ({ key: string, blocking: boolean } | null)} options.check checks the ID
 * @param {string} options.help translated help text
 * @param {(id: string) => void} options.onInput called with every change of the text
 * @param {(id: string) => void} options.onSelect called when an entity was selected from a list (default: onInput)
 * @returns {{ el: HTMLElement, input: HTMLInputElement, setValue: (id: string) => void,
 *   setLabel: (label: string) => void, openSelect: () => Promise<void> }}
 */
export function createEntityField(ctx, { label, value, kind, check, help, onInput, onSelect }) {
    const { t } = ctx;
    const id = uid('entity');
    const listId = `${id}-list`;
    let active = -1;

    const info = h('div', { class: 'help', id: `${id}-info` });
    const suggestions = h('div', { class: 'suggestions', id: listId, role: 'listbox', 'aria-label': label, hidden: true });
    const input = h('input', {
        id,
        type: 'text',
        class: 'input',
        role: 'combobox',
        'aria-expanded': 'false',
        'aria-controls': listId,
        'aria-autocomplete': 'list',
        'aria-describedby': `${id}-info`,
        autocomplete: 'off',
        autocapitalize: 'off',
        spellcheck: 'false',
        '.value': value,
        oninput: () => {
            onInput(input.value.trim());
            update();
            showSuggestions();
        },
        onblur: () => hideSuggestions(),
        onkeydown: e => onKey(e),
    });
    const clear = iconButton('Close', t('Clear object ID'), () => {
        setValue('');
        onInput('');
        input.focus();
    });
    const pick = iconButton('ListAlt', t('Select object ID'), () => void openSelect(), { class: 'pick' });
    const el = h(
        'div',
        { class: 'field entity-field' },
        h('label', { for: id }, label),
        h('div', { class: 'input-row' }, input, clear, pick),
        info,
        help ? h('div', { class: 'help static-help' }, help) : null,
        suggestions,
    );

    function select(entityId) {
        setValue(entityId);
        (onSelect || onInput)(entityId);
        hideSuggestions();
    }

    function setValue(entityId) {
        input.value = entityId;
        update();
    }

    async function openSelect() {
        const entityId = await selectEntity(ctx, { kind, selected: input.value.trim(), title: label });
        if (entityId) {
            select(entityId);
        }
        pick.focus();
    }

    /** Shows name and value of the entity */
    function update() {
        const entityId = input.value.trim();
        const state = ctx.hass?.states?.[entityId];
        let text = '';
        let warning = false;
        const problem = check?.(entityId);
        if (problem) {
            text = t(problem.key);
            warning = !problem.blocking;
        } else if (!entityId) {
            text = '';
        } else if (!state) {
            text = t('Entity not found');
            warning = true;
        } else {
            text = `${entityName(state)}: ${describeValue(ctx.hass, state)}`;
            warning = isUnavailable(state);
        }
        setText(info, text);
        info.classList.toggle('error', !!problem?.blocking);
        info.classList.toggle('warn', warning);
        input.setAttribute('aria-invalid', problem?.blocking ? 'true' : 'false');
        el.classList.toggle('has-warning', warning);
        clear.hidden = !entityId;
    }

    function showSuggestions() {
        const query = input.value.trim();
        // an ID with a domain is typed on purpose, so the other domains are offered, too
        const all = query.includes('.') && !!domainOf(query);
        const entries = query ? findEntities(ctx.hass, kind, query, all).slice(0, MAX_SUGGESTIONS) : [];
        if (!entries.length || (entries.length === 1 && entries[0].id === query)) {
            hideSuggestions();
            return;
        }
        active = -1;
        suggestions.replaceChildren(
            ...entries.map((entry, i) =>
                h(
                    'div',
                    {
                        class: 'entity-item',
                        id: `${listId}-${i}`,
                        role: 'option',
                        'aria-selected': 'false',
                        'data-entity': entry.id,
                        // keeps the focus in the input
                        onmousedown: e => e.preventDefault(),
                        onclick: () => select(entry.id),
                    },
                    entityRow(ctx, entry),
                ),
            ),
        );
        suggestions.hidden = false;
        input.setAttribute('aria-expanded', 'true');
        placeSuggestions();
    }

    /** The list is fixed, so it is not cut off by the scrolling content of a dialog */
    function placeSuggestions() {
        Object.assign(suggestions.style, { left: '0px', top: '0px', width: 'auto', maxHeight: '' });
        const origin = suggestions.getBoundingClientRect();
        const rect = input.parentElement.getBoundingClientRect();
        const below = window.innerHeight - rect.bottom - 12;
        const above = rect.top - 12;
        const maxHeight = Math.min(320, Math.max(below, above));
        suggestions.style.width = `${rect.width}px`;
        suggestions.style.maxHeight = `${maxHeight}px`;
        const height = suggestions.offsetHeight;
        const top = below >= height || below >= above ? rect.bottom + 4 : rect.top - height - 4;
        suggestions.style.left = `${rect.left - origin.left}px`;
        suggestions.style.top = `${top - origin.top}px`;
    }

    function hideSuggestions() {
        suggestions.hidden = true;
        input.setAttribute('aria-expanded', 'false');
        input.removeAttribute('aria-activedescendant');
    }

    function onKey(e) {
        if (e.key === 'ArrowDown' && suggestions.hidden) {
            showSuggestions();
            return;
        }
        if (suggestions.hidden) {
            return;
        }
        const items = [...suggestions.children];
        if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
            e.preventDefault();
            active = (active + (e.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length;
            items.forEach((item, i) => item.setAttribute('aria-selected', i === active ? 'true' : 'false'));
            items[active].scrollIntoView({ block: 'nearest' });
            input.setAttribute('aria-activedescendant', items[active].id);
        } else if (e.key === 'Enter' && active >= 0) {
            e.preventDefault();
            select(items[active].dataset.entity);
        } else if (e.key === 'Escape') {
            // closes only the list, not the dialog around it
            e.preventDefault();
            e.stopPropagation();
            hideSuggestions();
        }
    }

    /** For labels with the name of an area */
    function setLabel(text) {
        label = text;
        setText(el.querySelector('label'), text);
        suggestions.setAttribute('aria-label', text);
    }

    update();
    ctx.watch(el, { ids: () => [input.value.trim()], update });
    return { el, input, setValue, setLabel, update, openSelect };
}
