/**
 * Modal dialogs based on the native <dialog> element (focus handling and keyboard come from the browser),
 * overflow menus and the notifications of Home Assistant.
 */
import { button, h, icon, iconButton, uid } from './dom.js';

/**
 * Opens a modal dialog. On small screens it is a sheet at the bottom like in Home Assistant.
 *
 * @param {object} ctx context of the panel
 * @param {object} options
 * @param {string} options.title
 * @param {string} options.subtitle small text above the title
 * @param {any} options.content nodes
 * @param {Node[]} options.actions buttons
 * @param {Node[]} options.headerActions icon buttons on the right side of the title
 * @param {string} options.className additional class
 * @param {() => void} options.onCancel called when the dialog is closed with Escape, the close button or the backdrop
 * @returns {{ el: HTMLDialogElement, close: () => void }}
 */
export function openDialog(ctx, { title, subtitle, content, actions, headerActions, className = '', onCancel }) {
    const titleId = uid('dialog');
    const header = title
        ? h(
              'header',
              { class: 'dialog-header' },
              iconButton('close', ctx.t('Close dialog'), () => cancel()),
              h('div', { class: 'dialog-titles' }, subtitle ? h('div', { class: 'dialog-subtitle' }, subtitle) : null, h('h2', { id: titleId }, title)),
              headerActions,
          )
        : null;
    let closed = false;
    const close = () => {
        if (!closed) {
            closed = true;
            el.close();
            el.remove();
        }
    };
    const cancel = () => {
        close();
        onCancel?.();
    };
    const el = h(
        'dialog',
        {
            class: `dialog ${className}`.trim(),
            'aria-labelledby': title ? titleId : null,
            oncancel: e => {
                // also fired by the file input inside the dialog
                if (e.target === el) {
                    e.preventDefault();
                    cancel();
                }
            },
            onpointerdown: e => {
                // the backdrop belongs to the element, but is outside of its box
                const box = el.getBoundingClientRect();
                const inside = e.clientX >= box.left && e.clientX <= box.right && e.clientY >= box.top && e.clientY <= box.bottom;
                if (e.target === el && !inside) {
                    e.preventDefault();
                    cancel();
                }
            },
            // the shortcuts of Home Assistant (e.g. "e" or "c") must not react on inputs of the dialog
            onkeydown: e => e.stopPropagation(),
        },
        header,
        h('div', { class: 'dialog-body' }, content),
        actions?.length ? h('footer', { class: 'dialog-actions' }, actions) : null,
    );
    ctx.layer.append(el);
    el.showModal();
    return { el, close };
}

/**
 * Asks a question. Resolves with the value of the button or `null` if the dialog was canceled.
 *
 * @param {object} ctx context of the panel
 * @param {{ title: string, text: any, buttons: { label: string, value: any, className?: string }[] }} options
 */
export function ask(ctx, { title, text, buttons }) {
    return new Promise(resolve => {
        const dialog = openDialog(ctx, {
            title,
            content: h('div', { class: 'dialog-text' }, text),
            className: 'small',
            onCancel: () => resolve(null),
            actions: buttons.map(b =>
                button(
                    b.label,
                    null,
                    () => {
                        dialog.close();
                        resolve(b.value);
                    },
                    b.className || '',
                ),
            ),
        });
    });
}

/** Question with ok and cancel. Resolves with true or false. */
export async function confirmDialog(ctx, { title, text, ok, cancel = 'Cancel', danger }) {
    return !!(await ask(ctx, {
        title,
        text,
        buttons: [
            { label: ctx.t(cancel), value: false },
            { label: ok, value: true, className: danger ? 'filled danger' : 'filled' },
        ],
    }));
}

/** Shows a short message with the notification of Home Assistant, it replaces the one before */
export function toast(ctx, message, isError = false) {
    ctx.root.host.dispatchEvent(
        new CustomEvent('hass-notification', {
            detail: { id: 'shuttercontrol', message, duration: isError ? 10000 : 4000, dismissable: isError },
            bubbles: true,
            composed: true,
        }),
    );
}

/**
 * Button with three dots that opens a menu.
 *
 * @param {object} ctx context of the panel
 * @param {() => ({ label: string, icon?: string, id?: string, action?: () => void, danger?: boolean,
 *   disabled?: boolean } | null)[]} getItems items, `null` is a divider
 * @param {object} props attributes of the button
 */
export function menuButton(ctx, getItems, props = {}) {
    let menu = null;
    // the press on the button already closes an open menu, the click must not open it again
    let wasOpen = false;
    const open = () => {
        if (menu) {
            return;
        }
        const popup = h(
            'div',
            { class: 'menu', role: 'menu', popover: 'auto', onkeydown: onMenuKey },
            getItems().map(item =>
                item
                    ? h(
                          'button',
                          {
                              type: 'button',
                              role: 'menuitem',
                              class: `menu-item${item.danger ? ' danger' : ''}`,
                              'data-action': item.id,
                              disabled: item.disabled,
                              onclick: () => {
                                  popup.hidePopover();
                                  item.action();
                              },
                          },
                          item.icon ? icon(item.icon) : null,
                          h('span', null, item.label),
                      )
                    : h('hr'),
            ),
        );
        menu = popup;
        popup.addEventListener('beforetoggle', e => {
            if (e.newState === 'closed') {
                menu = null;
                el.setAttribute('aria-expanded', 'false');
                // before the action of an item, so a dialog also returns the focus to the button
                if (popup.contains(ctx.root.activeElement)) {
                    el.focus();
                }
            }
        });
        popup.addEventListener('toggle', e => {
            if (e.newState === 'closed') {
                popup.remove();
            }
        });
        ctx.layer.append(popup);
        popup.showPopover();
        placeBelow(popup, el);
        el.setAttribute('aria-expanded', 'true');
        popup.querySelector('button:not(:disabled)')?.focus();
    };
    const el = iconButton(
        'dots-vertical',
        ctx.t('More'),
        e => {
            // e.g. in the summary of an area
            e.preventDefault();
            e.stopPropagation();
            // detail is 0 for the keyboard
            if (!(e.detail && wasOpen)) {
                open();
            }
        },
        { onpointerdown: () => (wasOpen = !!menu), 'aria-haspopup': 'menu', 'aria-expanded': 'false', ...props },
    );
    return el;
}

/** Below the button and aligned to its right side, above it if there is no space */
function placeBelow(menu, anchor) {
    const rect = anchor.getBoundingClientRect();
    const { offsetWidth: width, offsetHeight: height } = menu;
    const top = rect.bottom + height > window.innerHeight - 8 ? rect.top - height : rect.bottom;
    menu.style.left = `${Math.max(8, Math.min(rect.right - width, window.innerWidth - width - 8))}px`;
    menu.style.top = `${Math.max(8, top)}px`;
}

function onMenuKey(e) {
    const items = [...e.currentTarget.querySelectorAll('button:not(:disabled)')];
    const index = items.indexOf(e.target);
    const target = {
        ArrowDown: items[(index + 1) % items.length],
        ArrowUp: items[(index - 1 + items.length) % items.length],
        Home: items[0],
        End: items.at(-1),
    }[e.key];
    if (target) {
        e.preventDefault();
        target.focus();
    } else if (e.key === 'Tab') {
        e.currentTarget.hidePopover();
    }
    e.stopPropagation();
}
