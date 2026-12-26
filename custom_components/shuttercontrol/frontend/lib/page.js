/**
 * Page with the toolbar and the tabs of Home Assistant. On small screens the tabs are a bar at the bottom.
 */
import { h, icon, setText } from './dom.js';

/**
 * @param {object} options
 * @param {string} options.className class of the page
 * @param {string} options.prefix prefix of the element IDs
 * @param {Node[]} options.start nodes in front of the title
 * @param {Node[]} options.end nodes at the end of the toolbar
 * @param {{ id: string, label: string, icon: string }[]} options.tabs
 * @param {(id: string) => void} options.onSelect called when the user selects a tab
 */
export function createPage({ className = '', prefix, title, start = [], end = [], tabs, onSelect }) {
    const heading = h('h1', { class: 'title' }, title);
    const content = h('main', { class: 'content', role: 'tabpanel', id: `${prefix}-content` });
    const entries = tabs.map(tab => {
        const badge = h('span', { class: 'badge', hidden: true });
        const el = h(
            'button',
            {
                type: 'button',
                role: 'tab',
                id: `${prefix}-${tab.id}`,
                class: 'tab',
                'data-tab': tab.id,
                'aria-controls': content.id,
                onclick: () => onSelect(tab.id),
            },
            h('span', { class: 'tab-icon' }, icon(tab.icon), badge),
            h('span', { class: 'tab-label' }, tab.label),
        );
        return { id: tab.id, el, badge };
    });
    const views = new Map();
    const scroll = new Map();
    let current = null;
    const el = h(
        'div',
        { class: `screen ${className}`.trim() },
        h(
            'header',
            { class: 'toolbar' },
            h('div', { class: 'toolbar-start' }, start, heading),
            h(
                'div',
                { class: 'tabs', role: 'tablist', onkeydown: e => moveTab(e, entries.map(entry => entry.el)) },
                entries.map(entry => entry.el),
            ),
            h('div', { class: 'toolbar-end' }, end),
        ),
        content,
    );
    return {
        el,
        content,
        setTitle: text => setText(heading, text),
        /** Sets the content of a tab */
        setView(id, node) {
            node.hidden = id !== current;
            views.get(id)?.remove();
            views.set(id, node);
            content.append(node);
        },
        /** Shows a tab, each tab keeps its scroll position */
        show(id) {
            if (current !== null) {
                scroll.set(current, content.scrollTop);
            }
            current = id;
            for (const entry of entries) {
                const active = entry.id === id;
                entry.el.classList.toggle('active', active);
                entry.el.setAttribute('aria-selected', active ? 'true' : 'false');
                entry.el.tabIndex = active ? 0 : -1;
            }
            content.setAttribute('aria-labelledby', `${prefix}-${id}`);
            for (const [view, node] of views) {
                node.hidden = view !== id;
            }
            content.scrollTop = scroll.get(id) || 0;
        },
        /** Shows the number of problems of every tab */
        setBadges(count) {
            for (const entry of entries) {
                const problems = count(entry.id);
                entry.badge.hidden = !problems;
                setText(entry.badge, problems ? String(problems) : '');
            }
        },
    };
}

/** Arrow keys, Home and End in a list of tabs */
function moveTab(event, tabs) {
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
