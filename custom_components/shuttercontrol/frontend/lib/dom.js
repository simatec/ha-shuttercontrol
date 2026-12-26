/**
 * Small DOM helpers. All texts are written with text nodes, so user strings are never parsed as HTML.
 */
import { ICONS } from './icons.js';

const SVG_NS = 'http://www.w3.org/2000/svg';

let idCounter = 0;

/** Unique element id (labels, aria attributes) */
export function uid(prefix = 'sc') {
    return `${prefix}-${++idCounter}`;
}

/**
 * Creates an element.
 *
 * @param {string} tag tag name
 * @param {object | null} props attributes; `class`, `style` (object), `on<event>` (function) and
 *   DOM properties with a leading dot (e.g. `.value`) are supported. `false`, `null` and `undefined` are skipped.
 * @param {...any} children nodes, strings, numbers or arrays of them
 */
export function h(tag, props, ...children) {
    const el = document.createElement(tag);
    for (const [key, value] of Object.entries(props || {})) {
        if (value === undefined || value === null || value === false) {
            continue;
        }
        if (key.startsWith('on')) {
            el.addEventListener(key.slice(2), value);
        } else if (key.startsWith('.')) {
            el[key.slice(1)] = value;
        } else if (key === 'style' && typeof value === 'object') {
            Object.assign(el.style, value);
        } else {
            el.setAttribute(key, value === true ? '' : String(value));
        }
    }
    append(el, children);
    return el;
}

function append(el, children) {
    for (const child of children) {
        if (Array.isArray(child)) {
            append(el, child);
        } else if (child !== undefined && child !== null && child !== false) {
            el.append(child instanceof Node ? child : String(child));
        }
    }
}

/** Material Design Icon as inline SVG, drawn in the current text color */
export function icon(name, className = '') {
    const svg = document.createElementNS(SVG_NS, 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('class', `icon ${className}`.trim());
    svg.setAttribute('aria-hidden', 'true');
    const path = document.createElementNS(SVG_NS, 'path');
    path.setAttribute('d', ICONS[name]);
    svg.append(path);
    return svg;
}

/** Round button with an icon only. The label is the tooltip and the accessible name. */
export function iconButton(iconName, label, onclick, props = {}) {
    const { class: className, ...rest } = props;
    return h(
        'button',
        { type: 'button', title: label, 'aria-label': label, onclick, ...rest, class: `icon-btn ${className || ''}`.trim() },
        icon(iconName),
    );
}

/** Button with a text and an optional icon. Classes: `filled`, `tonal`, `danger` (default: text only), `fab`. */
export function button(label, iconName, onclick, className = '', props = {}) {
    return h(
        'button',
        { type: 'button', class: `btn ${className}`.trim(), onclick, ...props },
        iconName ? icon(iconName) : null,
        h('span', null, label),
    );
}

/** Switch (checkbox with role switch) */
export function switchInput(label, checked, onchange, props = {}) {
    return h('input', {
        type: 'checkbox',
        role: 'switch',
        class: 'switch',
        'aria-label': label,
        '.checked': !!checked,
        onchange,
        ...props,
    });
}

/** Sets the text of an element only if it is different (no needless DOM changes) */
export function setText(el, text) {
    if (el.textContent !== text) {
        el.textContent = text;
    }
}

/** Switches of old configurations can be stored as text */
export function isTrue(value) {
    return value === true || value === 'true';
}

/** Converts a stored value into the string shown in an input field */
export function toStr(value) {
    if (typeof value === 'string') {
        return value;
    }
    if (typeof value === 'number' || typeof value === 'boolean') {
        return String(value);
    }
    return '';
}

/**
 * Card that can be expanded. The open cards are remembered in `ctx.openCards`, so they stay open when the pages are
 * built again.
 *
 * @param {object} ctx context of the panel
 * @param {{ id: string, icon: string | Node, title: Node, subtitle: Node, menu?: Node, content: any }} options
 */
export function expansionCard(ctx, { id, icon: iconName, title, subtitle, menu, content }) {
    const el = h(
        'details',
        {
            class: 'card expansion',
            'data-section': id,
            '.open': ctx.openCards.has(id),
            ontoggle: () => (el.open ? ctx.openCards.add(id) : ctx.openCards.delete(id)),
        },
        h('summary', null, iconName instanceof Node ? iconName : icon(iconName), h('div', { class: 'expansion-head' }, title, subtitle), menu, icon('chevron-down', 'chevron')),
        h('div', { class: 'card-body' }, content),
    );
    return el;
}
