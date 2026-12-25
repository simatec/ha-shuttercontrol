/**
 * Modal dialogs based on the native <dialog> element (focus handling and keyboard come from the browser)
 * and short messages at the bottom of the page.
 */
import { button, h, icon, iconButton, uid } from './dom.js';

/**
 * Opens a modal dialog.
 *
 * @param {object} ctx context of the panel
 * @param {object} options
 * @param {any} options.title text or nodes
 * @param {any} options.content nodes
 * @param {Node[]} options.actions buttons
 * @param {string} options.className additional class
 * @param {() => void} options.onCancel called when the dialog is closed with Escape or the close button
 * @returns {{ el: HTMLDialogElement, close: () => void }}
 */
export function openDialog(ctx, { title, content, actions, className = '', onCancel, header }) {
    const titleId = uid('dialog');
    let closed = false;
    const close = () => {
        if (closed) {
            return;
        }
        closed = true;
        el.close();
        el.remove();
    };
    const cancel = () => {
        close();
        onCancel?.();
    };
    const el = h(
        'dialog',
        {
            class: `dialog ${className}`.trim(),
            'aria-labelledby': titleId,
            oncancel: e => {
                // also fired by the file input inside the dialog
                if (e.target === el) {
                    e.preventDefault();
                    cancel();
                }
            },
            // the shortcuts of Home Assistant (e.g. "e" or "c") must not react on inputs of the dialog
            onkeydown: e => e.stopPropagation(),
        },
        h(
            'div',
            { class: 'dialog-head' },
            h('h2', { id: titleId, class: 'dialog-title' }, title),
            iconButton('Close', ctx.t('Close dialog'), cancel, { class: 'dialog-x' }),
        ),
        header || null,
        h('div', { class: 'dialog-body' }, content),
        actions?.length ? h('div', { class: 'dialog-actions' }, actions) : null,
    );
    ctx.layer.append(el);
    el.showModal();
    return { el, close };
}

/**
 * Asks a question. Resolves with the value of the button or `null` if the dialog was canceled.
 *
 * @param {object} ctx context of the panel
 * @param {{ title: string, text: any, buttons: { label: string, value: any, icon?: string, className?: string }[] }} options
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
                    b.icon,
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
export async function confirmDialog(ctx, { title, text, ok, okIcon, danger }) {
    return !!(await ask(ctx, {
        title,
        text,
        buttons: [
            { label: ctx.t('Cancel'), value: false },
            { label: ok, icon: okIcon, value: true, className: danger ? 'danger' : 'primary' },
        ],
    }));
}

/** Shows a short message. Errors stay until they are closed. */
export function toast(ctx, text, kind = 'info') {
    const old = ctx.layer.querySelector('.toast');
    old?.remove();
    const el = h(
        'div',
        { class: `toast ${kind}`, role: kind === 'error' ? 'alert' : 'status' },
        icon(kind === 'error' ? 'Error' : kind === 'success' ? 'Check' : 'Info'),
        h('span', null, text),
        iconButton('Close', ctx.t('Close dialog'), () => el.remove()),
    );
    // an open modal dialog covers the page, so the message has to be inside of it
    const dialogs = ctx.layer.querySelectorAll('dialog[open]');
    (dialogs[dialogs.length - 1] || ctx.layer).append(el);
    if (kind !== 'error') {
        setTimeout(() => el.remove(), 6000);
    }
}
