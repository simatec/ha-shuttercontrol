/**
 * Selection of an icon out of all icons of Home Assistant: a field that opens a grid with search. Rooms are suggested
 * as long as nothing is searched.
 */
import { h, icon, iconButton, setText } from './dom.js';
import { openDialog } from './dialogs.js';
import { placePicker } from './entity-field.js';

/** The list Home Assistant uses for its own icon picker: `[{ name, keywords }]` */
const LIST_URL = '/static/mdi/iconList.json';
const MAX_LIST = 120;

/** The same rule as in the backend: set and name, e.g. `mdi:sofa` or `custom:icon` */
const ICON = /^[\w-]+:[\w-]+$/;

const SUGGESTIONS = [
    'sofa', 'television', 'silverware-fork-knife', 'table-chair', 'stove', 'fridge', 'bed', 'bed-king', 'bunk-bed',
    'teddy-bear', 'cradle', 'gamepad-variant', 'desk', 'briefcase', 'bookshelf', 'music', 'shower', 'bathtub', 'toilet',
    'washing-machine', 'coat-rack', 'stairs', 'door', 'garage', 'tools', 'dumbbell', 'hot-tub', 'fireplace', 'home',
    'home-roof', 'home-floor-0', 'home-floor-1', 'home-floor-2', 'greenhouse', 'balcony', 'flower', 'tree', 'beach',
    'window-shutter', 'blinds', 'awning-outline', 'office-building',
];

export const isIcon = text => ICON.test(text) && text.length <= 100;

/** Any icon of Home Assistant. The given icon of the panel is shown until its component is available. */
export function haIcon(name, fallback) {
    const create = () => h('ha-icon', { class: 'icon', '.icon': name });
    if (name && customElements.get('ha-icon')) {
        return create();
    }
    const el = icon(fallback);
    if (name) {
        void customElements.whenDefined('ha-icon').then(() => el.replaceWith(create()));
    }
    return el;
}

let iconList;

/** Names and keywords of all icons, empty if the list cannot be loaded */
function loadIcons() {
    iconList ||= fetch(LIST_URL)
        .then(response => (response.ok ? response.json() : Promise.reject(new Error(String(response.status)))))
        .catch(() => {
            iconList = undefined;
            return [];
        });
    return iconList;
}

/** Icons that match all words, the best matches first */
function findIcons(list, query) {
    const words = query.toLowerCase().replace(/^mdi:/, '').split(/[\s-]+/).filter(Boolean);
    const isWord = (text, word) => text.split(/[\s-]/).includes(word);
    const rank = ({ name, keywords = [] }) => {
        if (name === words.join('-')) {
            return 0;
        }
        if (name.startsWith(words[0])) {
            return 1;
        }
        return words.every(word => isWord(name, word) || keywords.some(keyword => isWord(keyword, word))) ? 2 : 3;
    };
    return list
        .filter(({ name, keywords = [] }) => words.every(word => name.includes(word) || keywords.some(keyword => keyword.includes(word))))
        .sort((a, b) => rank(a) - rank(b))
        .map(({ name }) => `mdi:${name}`);
}

/** Opens the grid with the icons. Resolves with the selected icon or null if canceled. */
function selectIcon(ctx, { selected, anchor }) {
    return new Promise(resolve => {
        const { t } = ctx;
        const grid = h('div', { class: 'icon-grid', role: 'group', 'aria-label': t('Icon') });
        const note = h('p', { class: 'picker-note', role: 'status' });
        let list = SUGGESTIONS.map(name => ({ name }));
        const done = name => {
            dialog.close();
            resolve(name);
        };
        const render = () => {
            const query = search.value.trim();
            const found = query ? findIcons(list, query) : SUGGESTIONS.map(name => `mdi:${name}`);
            if (isIcon(query) && !query.startsWith('mdi:')) {
                // an icon of an installed icon set
                found.unshift(query);
            } else if (!query && selected && !found.includes(selected)) {
                found.unshift(selected);
            }
            grid.replaceChildren(
                ...found.slice(0, MAX_LIST).map(name =>
                    h(
                        'button',
                        {
                            type: 'button',
                            class: `icon-item${name === selected ? ' selected' : ''}`,
                            title: name,
                            'aria-label': name.replace(/^mdi:/, ''),
                            'aria-pressed': name === selected ? 'true' : 'false',
                            'data-icon': name,
                            onclick: () => done(name),
                        },
                        haIcon(name, 'eye'),
                    ),
                ),
            );
            setText(note, !found.length ? t('No matching icons found') : found.length > MAX_LIST ? t('Refine the search to see more icons') : '');
        };
        const search = h('input', {
            type: 'search',
            placeholder: t('Search icons'),
            'aria-label': t('Search icons'),
            autocomplete: 'off',
            autocapitalize: 'off',
            spellcheck: 'false',
            oninput: render,
            onkeydown: e => {
                if (e.key === 'ArrowDown') {
                    e.preventDefault();
                    grid.querySelector('button')?.focus();
                } else if (e.key === 'Enter') {
                    // the key must not press the button, which gets the focus when the dialog is closed
                    e.preventDefault();
                    if (search.value.trim()) {
                        grid.querySelector('button')?.click();
                    }
                }
            },
        });
        grid.addEventListener('keydown', e => {
            const step = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: 0, ArrowDown: 0 }[e.key];
            if (step === undefined) {
                return;
            }
            e.preventDefault();
            const items = [...grid.children];
            const columns = items.filter(item => item.offsetTop === items[0].offsetTop).length;
            const index = items.indexOf(e.target) + (step || (e.key === 'ArrowDown' ? columns : -columns));
            (index < 0 ? search : items[Math.min(index, items.length - 1)]).focus();
        });
        render();
        const dialog = openDialog(ctx, {
            className: 'picker-dialog',
            content: [h('div', { class: 'search' }, icon('magnify'), search), h('div', { class: 'picker-list' }, grid, note)],
            onCancel: () => resolve(null),
        });
        placePicker(dialog.el, anchor);
        search.focus();
        void loadIcons().then(icons => {
            if (icons.length) {
                list = icons;
                if (search.value.trim()) {
                    render();
                }
            }
        });
    });
}

/**
 * Field that shows the selected icon.
 *
 * @param {object} ctx context of the panel
 * @param {{ id: string, labelId: string, helpId: string, fallback: string, value: () => string,
 *   onSelect: (icon: string) => void }} options `fallback` is the icon of the panel that is used without own icon
 * @returns {{ el: HTMLElement, sync: () => void }}
 */
export function createIconField(ctx, { id, labelId, helpId, fallback, value, onSelect }) {
    const { t } = ctx;
    const symbol = h('span', { class: 'picker-icon' });
    const name = h('span', { class: 'entity-name' });
    const field = h(
        'button',
        {
            type: 'button',
            id,
            class: 'input picker',
            'aria-haspopup': 'dialog',
            'aria-labelledby': `${labelId} ${id}-value`,
            'aria-describedby': helpId,
            onclick: async () => {
                const selected = await selectIcon(ctx, { selected: value(), anchor: field });
                field.focus();
                if (selected) {
                    onSelect(selected);
                }
            },
        },
        symbol,
        h('span', { class: 'entity-text', id: `${id}-value` }, name),
        icon('menu-down', 'caret'),
    );
    const clear = iconButton('close', t('Use the default icon'), () => {
        onSelect('');
        field.focus();
    }, { class: 'clear' });
    let shown;
    const sync = () => {
        const current = value();
        clear.hidden = !current;
        if (current !== shown) {
            shown = current;
            symbol.replaceChildren(haIcon(current, fallback));
            setText(name, current || t('Default icon'));
            field.classList.toggle('no-value', !current);
        }
    };
    return { el: h('div', { class: 'picker-field' }, field, clear), sync };
}
