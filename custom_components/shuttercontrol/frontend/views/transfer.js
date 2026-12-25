/**
 * Export and import of the configuration as JSON.
 */
import { button, h, icon, uid } from '../lib/dom.js';
import { openDialog, toast } from '../lib/dialogs.js';
import { countUnknownEntities, exportConfig, importConfig } from '../lib/store.js';

function download(text, name) {
    const url = URL.createObjectURL(new Blob([text], { type: 'application/json' }));
    const link = h('a', { href: url, download: name });
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
}

/** Shows the configuration (including unsaved changes) as text, with download and copy */
export function openExportDialog(ctx) {
    const { t } = ctx;
    const text = exportConfig(ctx.store.draft);
    const area = h('textarea', { class: 'input code', readonly: true, 'aria-label': t('Export configuration'), '.value': text });
    const copy = async () => {
        try {
            await navigator.clipboard.writeText(text);
        } catch {
            // no secure context
            area.focus();
            area.select();
            document.execCommand('copy');
        }
        toast(ctx, t('Copied to the clipboard'), 'success');
    };
    openDialog(ctx, {
        title: t('Export configuration'),
        className: 'transfer-dialog',
        content: area,
        actions: [
            button(t('Copy to clipboard'), 'ContentCopy', () => void copy(), '', { 'data-action': 'copy' }),
            button(
                t('Download'),
                'FileDownload',
                () => download(text, `shuttercontrol-${new Date().toISOString().slice(0, 10)}.json`),
                'primary',
                { 'data-action': 'download' },
            ),
        ],
    });
}

/**
 * Reads a configuration from a file or from pasted text. It replaces the draft and is not saved automatically.
 *
 * @param {object} ctx context of the panel
 * @param {(config: object) => void} onImport called with the complete configuration
 */
export function openImportDialog(ctx, onImport) {
    const { t } = ctx;
    const errorId = uid('import-error');
    const error = h('div', { class: 'help error', id: errorId, role: 'alert' });
    const area = h('textarea', {
        class: 'input code',
        placeholder: '{ "native": { … } }',
        'aria-label': t('Or paste the JSON here'),
        'aria-describedby': errorId,
        spellcheck: 'false',
        oninput: () => update(),
    });
    const file = h('input', {
        type: 'file',
        accept: '.json,application/json,text/plain',
        class: 'visually-hidden',
        tabindex: -1,
        'aria-hidden': 'true',
        onchange: async () => {
            if (file.files[0]) {
                area.value = await file.files[0].text();
                file.value = '';
                update();
            }
        },
    });
    const run = button(
        t('Import'),
        'FileUpload',
        () => {
            let result;
            try {
                result = importConfig(area.value, ctx.store.defaults);
            } catch (e) {
                error.textContent = t(e.message);
                return;
            }
            dialog.close();
            onImport(result.config);
            showResult(ctx, result);
        },
        'primary',
        { 'data-action': 'import', disabled: true },
    );
    const update = () => {
        error.textContent = '';
        run.disabled = !area.value.trim();
    };
    const dialog = openDialog(ctx, {
        title: t('Import configuration'),
        className: 'transfer-dialog',
        content: h(
            'div',
            { class: 'transfer' },
            h('p', null, t('import description')),
            h('p', { class: 'notice' }, icon('Warning'), h('span', null, t('import object ids'))),
            h('div', null, button(t('Select file'), 'FileUpload', () => file.click(), 'outlined'), file),
            h('label', { class: 'field-title' }, t('Or paste the JSON here')),
            area,
            error,
        ),
        actions: [button(t('Cancel'), 'Close', () => dialog.close()), run],
    });
}

function showResult(ctx, { config, ignored }) {
    const { t } = ctx;
    const unknown = countUnknownEntities(config, ctx.hass?.states);
    const dialog = openDialog(ctx, {
        title: t('Import configuration'),
        className: 'small',
        content: h(
            'div',
            { class: 'transfer' },
            h('p', null, t('%s shutters were imported. Please check the configuration and save it.', config.events.length)),
            unknown
                ? h(
                      'p',
                      { class: 'notice' },
                      icon('Warning'),
                      h('span', null, `${t('%s fields contain an entity that does not exist in Home Assistant.', unknown)} ${t('import object ids')}`),
                  )
                : null,
            ignored.length ? h('p', { class: 'muted' }, `${t('Unknown settings were ignored')}: ${ignored.join(', ')}`) : null,
        ),
        actions: [button(t('Ok'), 'Check', () => dialog.close(), 'primary')],
    });
}
