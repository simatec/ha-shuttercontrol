/**
 * Sidebar panel of ShutterControl: overview and complete configuration.
 *
 * Plain ES modules without build step and without external requests. Home Assistant sets the properties
 * `hass`, `narrow`, `route` and `panel`.
 */
import { button, h, icon, iconButton, setText } from './lib/dom.js';
import { areaText } from './lib/areas.js';
import { labelText, SETTINGS_SECTIONS } from './lib/config-defs.js';
import { ask, confirmDialog, menuButton, toast } from './lib/dialogs.js';
import { ConfigStore } from './lib/store.js';
import { focusField } from './lib/fields.js';
import { loadTranslator, resolveLanguage } from './lib/i18n.js';
import { createPage } from './lib/page.js';
import { addShutter } from './lib/shutter-actions.js';
import { STYLES } from './lib/styles.js';
import { AreasView } from './views/areas.js';
import { EditorView } from './views/editor.js';
import { OverviewView } from './views/overview.js';
import { SettingsView } from './views/settings.js';
import { ShuttersView } from './views/shutters.js';
import { openExportDialog, openImportDialog } from './views/transfer.js';
import { newWizardState, WizardView } from './views/wizard.js';

const SPONSOR_URL = 'https://github.com/sponsors/simatec';
const DONATE_URL = 'https://paypal.me/mk1676';
const DOCS_URL = 'https://github.com/simatec/ha-shuttercontrol/blob/main/docs';

const PAGES = [
    { id: 'overview', label: 'Overview', icon: 'view-dashboard' },
    { id: 'shutters', label: 'Shutters', icon: 'window-shutter' },
    { id: 'areas', label: 'Areas', icon: 'floor-plan' },
    { id: 'settings', label: 'Settings', icon: 'cog' },
];
const PAGE_KEY = 'Shuttercontrol.page';

/** Entry of the browser history while the settings of a shutter are shown, so "back" closes them */
const EDITOR_STATE = { shuttercontrol: 'editor' };
/**
 * The assistant has an entry for every step, so "back" leads to the step before:
 * `{ shuttercontrol: 'wizard', step, from, depth }`. `from` is the step of the entry before, `depth` the number of entries.
 */
const WIZARD = 'wizard';
const wizardEntry = () => (history.state?.shuttercontrol === WIZARD ? history.state : null);

/** Unsaved changes of a closed panel. Home Assistant removes the element when another page is opened. */
let stash = null;
/** Progress of the assistant in a closed panel */
let wizardStash = null;

class ShuttercontrolPanel extends HTMLElement {
    constructor() {
        super();
        this.attachShadow({ mode: 'open' });
        this._hass = null;
        this._narrow = false;
        /** `received` is true as soon as the backend sent the states */
        this.live = { values: {}, running: false, received: false, paused: false, held: {} };
        this.store = new ConfigStore();
        this.store.onChange = () => this.onConfigChange();
        this.views = {};
        /** The settings of a shutter, shown instead of the pages */
        this.editor = null;
        /** The assistant for a new shutter, shown instead of the pages */
        this.wizard = null;
        this.watchers = new Set();
        this.saving = false;
        this.page = 'overview';
        try {
            // the page survives a reload of the browser, a new visit starts with the overview
            const page = sessionStorage.getItem(PAGE_KEY);
            this.page = PAGES.some(p => p.id === page) ? page : 'overview';
        } catch {
            // no access to the storage
        }

        const panel = this;
        /** Everything the views need from the panel */
        this.ctx = {
            store: this.store,
            root: this.shadowRoot,
            layer: null,
            /** IDs of the open cards, see expansionCard() */
            openCards: new Set(),
            lang: 'en',
            t: key => key,
            get hass() {
                return panel._hass;
            },
            watch: (el, watcher) => this.watchers.add({ el, seen: new Map(), ...watcher }),
            isFocused: el => this.shadowRoot.activeElement === el,
            goto: page => this.showPage(page),
            editShutter: (index, options) => this.openEditor(index, options),
            closeEditor: () => this.closeEditor(),
            addShutter: () => this.openWizard(),
        };
        this.onBeforeUnload = this.onBeforeUnload.bind(this);
        this.onDocumentClick = this.onDocumentClick.bind(this);
        this.onPopState = this.onPopState.bind(this);
    }

    /* -------------------------------------------------------------- properties of Home Assistant */

    set hass(hass) {
        const old = this._hass;
        this._hass = hass;
        if (!this.isConnected) {
            return;
        }
        if (!old || !this.started) {
            void this.start();
            return;
        }
        if (resolveLanguage(hass.language) !== this.ctx.lang && this.rendered) {
            void this.changeLanguage();
        }
        if (old.dockedSidebar !== hass.dockedSidebar || old.kioskMode !== hass.kioskMode) {
            this.updateMenuButton();
        }
        if (old.states !== hass.states || old.locale !== hass.locale) {
            this.scheduleUpdate();
        }
    }

    get hass() {
        return this._hass;
    }

    set narrow(narrow) {
        this._narrow = !!narrow;
        this.updateMenuButton();
    }

    get narrow() {
        return this._narrow;
    }

    set route(route) {
        this._route = route;
    }

    get route() {
        return this._route;
    }

    set panel(panel) {
        this._panel = panel;
    }

    get panel() {
        return this._panel;
    }

    /* -------------------------------------------------------------- life cycle */

    connectedCallback() {
        window.addEventListener('beforeunload', this.onBeforeUnload);
        window.addEventListener('click', this.onDocumentClick, true);
        window.addEventListener('popstate', this.onPopState);
        if (this._hass) {
            void this.start();
        }
    }

    disconnectedCallback() {
        window.removeEventListener('beforeunload', this.onBeforeUnload);
        window.removeEventListener('click', this.onDocumentClick, true);
        window.removeEventListener('popstate', this.onPopState);
        this.views.overview?.flush();
        this.unsubscribe();
        this.started = false;
        // while Home Assistant starts, the panel can be replaced before it has read the configuration and the stash
        if (this.store.loaded) {
            stash = this.store.dirty ? this.store.draft : null;
            wizardStash = this.wizard?.touched ? this.wizard.state : null;
        }
    }

    async start() {
        if (this.started) {
            return;
        }
        this.started = true;
        if (!this.rendered) {
            await this.loadLanguage();
            if (!this.isConnected) {
                return;
            }
            this.render();
        }
        void this.subscribe();
        await this.loadConfig();
    }

    async loadLanguage() {
        const lang = resolveLanguage(this._hass.language);
        const t = await loadTranslator(lang);
        this.ctx.lang = lang;
        this.ctx.t = t;
        // needed for the hyphenation of long labels
        this.lang = lang === 'zh-cn' ? 'zh-CN' : lang;
    }

    async changeLanguage() {
        await this.loadLanguage();
        this.render();
        if (this.store.loaded) {
            this.createViews();
        }
    }

    /* -------------------------------------------------------------- backend */

    subscribe() {
        const token = {};
        this.subscription = token;
        const connect = async () => {
            try {
                const unsubscribe = await this._hass.connection.subscribeMessage(
                    message => this.subscription === token && this.onStates(message),
                    { type: 'shuttercontrol/states/subscribe' },
                );
                if (this.subscription === token) {
                    token.unsubscribe = unsubscribe;
                } else {
                    void unsubscribe();
                }
            } catch (e) {
                console.warn('Cannot subscribe the states of ShutterControl', e);
                if (this.subscription === token) {
                    // e.g. the integration is not loaded yet
                    token.timer = setTimeout(connect, 5000);
                }
            }
        };
        return connect();
    }

    unsubscribe() {
        const token = this.subscription;
        this.subscription = null;
        if (token) {
            clearTimeout(token.timer);
            token.unsubscribe?.()?.catch?.(() => {});
        }
    }

    /** A message with `running` is a complete set (first one and after a reload), the others are changes */
    onStates(message) {
        const wasRunning = this.live.running;
        let changed = null;
        if (message.states) {
            const complete = 'running' in message;
            changed = complete ? null : new Set(Object.keys(message.states));
            this.live.values = complete ? { ...message.states } : { ...this.live.values, ...message.states };
        }
        if (message.removed) {
            for (const id of message.removed) {
                delete this.live.values[id];
                changed?.add(id);
            }
        }
        if ('running' in message) {
            this.live.running = !!message.running;
            this.live.received = true;
        }
        // what holds the automatic is always complete and only sent if it is new
        if ('paused' in message) {
            this.live.paused = !!message.paused;
        }
        if (message.held) {
            this.live.held = message.held;
        }
        this.views.overview?.update(changed);
        // the entry was reloaded: the configuration may have been changed somewhere else
        if (this.live.running && !wasRunning && this.store.loaded && !this.saving) {
            void this.loadConfig(true);
        }
    }

    /**
     * Reads the configuration.
     *
     * @param {boolean} silent keep the page as it is if this fails
     */
    async loadConfig(silent = false) {
        try {
            const result = await this._hass.callWS({ type: 'shuttercontrol/config/get' });
            this.store.defaults = result.defaults || {};
            this.version = result.version;
            const first = !this.store.loaded;
            const replaced = this.store.setSaved({ ...this.store.defaults, ...result.config }, this.store.dirty);
            if (first && stash) {
                this.store.replaceDraft(stash);
            }
            const wizardState = first ? wizardStash : null;
            if (first && ((stash && this.store.dirty) || wizardState)) {
                toast(this.ctx, this.ctx.t('Unsaved changes were restored'));
            }
            stash = null;
            wizardStash = null;
            if (first || replaced || !this.views.overview) {
                this.createViews();
            } else {
                this.views.overview.setConfig(this.store.saved);
            }
            if (wizardState) {
                this.openWizard(wizardState);
            }
            this.updateSaveBar();
        } catch (e) {
            console.error('Cannot load the configuration of ShutterControl', e);
            if (!silent && !this.store.loaded) {
                this.showLoadError(e);
            }
        }
    }

    async save() {
        const { t } = this.ctx;
        if (this.saving) {
            return false;
        }
        const problems = this.store.validate();
        if (problems.length) {
            this.showProblem(problems[0]);
            return false;
        }
        this.saving = true;
        this.updateSaveBar();
        const config = this.store.getPayload();
        const sent = JSON.stringify(this.store.draft);
        try {
            await this._hass.callWS({ type: 'shuttercontrol/config/save', config });
            // the values the backend really stored
            const result = await this._hass
                .callWS({ type: 'shuttercontrol/config/get' })
                .catch(() => ({ config }));
            const unchanged = JSON.stringify(this.store.draft) === sent;
            const before = JSON.stringify(this.store.draft);
            this.store.setSaved({ ...this.store.defaults, ...result.config }, !unchanged);
            if (unchanged && !sameValues(JSON.parse(before), this.store.draft)) {
                this.createViews();
            } else {
                this.views.overview?.setConfig(this.store.saved);
                this.syncViews();
            }
            toast(this.ctx, t('Configuration saved'));
            return true;
        } catch (e) {
            toast(this.ctx, `${t('Saving failed')}: ${e?.message || e?.code || e}`, true);
            return false;
        } finally {
            this.saving = false;
            this.updateSaveBar();
        }
    }

    async discard() {
        const { t } = this.ctx;
        const ok = await confirmDialog(this.ctx, {
            title: t('Discard changes'),
            text: t('Do you really want to discard all unsaved changes?'),
            ok: t('Discard'),
            danger: true,
        });
        if (ok) {
            this.store.discard();
            this.createViews();
        }
    }

    /* -------------------------------------------------------------- leaving with unsaved changes */

    onBeforeUnload(e) {
        if (this.store.dirty || this.wizard?.touched) {
            e.preventDefault();
            e.returnValue = '';
        }
    }

    /** Links to other pages of Home Assistant (e.g. in the sidebar) ask first, if there are unsaved changes */
    onDocumentClick(e) {
        if (e.defaultPrevented || e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || !this.store.dirty) {
            return;
        }
        const link = e.composedPath().find(node => node instanceof Element && node.tagName === 'A' && node.href);
        if (!link || link.target === '_blank' || link.hasAttribute('download')) {
            return;
        }
        const url = new URL(link.href, location.href);
        if (url.origin !== location.origin || url.pathname === location.pathname) {
            return;
        }
        e.preventDefault();
        e.stopImmediatePropagation();
        void this.askBeforeLeaving(url);
    }

    async askBeforeLeaving(url) {
        const { t } = this.ctx;
        const answer = await ask(this.ctx, {
            title: t('Unsaved changes'),
            text: t('The configuration has unsaved changes. What do you want to do?'),
            buttons: [
                { label: t('Stay'), value: null },
                { label: t('Discard and leave'), value: 'discard', className: 'danger' },
                { label: t('Save and leave'), value: 'save', className: 'filled' },
            ],
        });
        if (answer === 'discard') {
            this.store.discard();
        } else if (answer !== 'save' || !(await this.save())) {
            return;
        }
        history.pushState(null, '', url.pathname + url.search + url.hash);
        window.dispatchEvent(new CustomEvent('location-changed', { detail: { replace: false } }));
    }

    /* -------------------------------------------------------------- page */

    render() {
        const { t } = this.ctx;
        this.rendered = true;
        this.watchers.clear();
        this.menuButton = iconButton('menu', t('Open the sidebar'), () =>
            this.dispatchEvent(new Event('hass-toggle-menu', { bubbles: true, composed: true })),
        );
        this.undoButtons = [];
        this.pageView = createPage({
            className: 'main',
            prefix: 'page',
            title: t('Shutter control'),
            start: [this.menuButton],
            end: [this.createUndoButton(), menuButton(this.ctx, () => this.menuItems(), { 'data-action': 'more' })],
            tabs: PAGES.map(page => ({ ...page, label: t(page.label) })),
            onSelect: id => this.showPage(id),
        });
        this.loading = h('div', { class: 'center' });
        this.showLoading();
        this.pageView.content.append(this.loading);

        this.status = h('span', { class: 'visually-hidden', role: 'status' });
        this.fabSlot = h('div', { class: 'fab-slot' });
        this.saveButton = button(t('Save'), 'content-save', () => void this.save(), 'fab', { 'data-action': 'save' });
        this.fabs = h('div', { class: 'fabs' }, this.fabSlot, this.saveButton);
        this.editorSlot = h('div', { class: 'editor-slot', hidden: true });
        this.ctx.layer = h('div', { class: 'layer' });
        this.shadowRoot.replaceChildren(
            h('style', null, STYLES),
            h('div', { class: 'app' }, this.pageView.el, this.editorSlot, this.fabs, this.status),
            this.ctx.layer,
        );
        this.updateMenuButton();
        this.showPage(this.page);
        this.updateSaveBar();
    }

    /** Discards the changes, only visible if there are any */
    createUndoButton() {
        const el = iconButton('undo', this.ctx.t('Discard changes'), () => void this.discard(), { 'data-action': 'discard' });
        this.undoButtons = this.undoButtons.filter(other => other.isConnected);
        this.undoButtons.push(el);
        return el;
    }

    menuItems() {
        const { t, lang } = this.ctx;
        const link = (label, iconName, url) => ({ label, icon: iconName, action: () => window.open(url, '_blank', 'noopener') });
        return [
            {
                id: 'export',
                label: t('Export configuration'),
                icon: 'export',
                disabled: !this.store.loaded,
                action: () => openExportDialog(this.ctx),
            },
            {
                id: 'import',
                label: t('Import configuration'),
                icon: 'import',
                disabled: !this.store.loaded,
                action: () => this.openImport(),
            },
            null,
            link(t('Documentation'), 'help-circle', `${DOCS_URL}/${lang === 'de' ? 'de' : 'en'}/README.md`),
            link('GitHub Sponsors', 'heart', SPONSOR_URL),
            link('PayPal', 'hand-heart', DONATE_URL),
        ];
    }

    /** Builds all pages new, e.g. after the draft was replaced */
    createViews() {
        const { ctx } = this;
        const { model } = this.store;
        this.views.overview?.flush();
        this.watchers.clear();
        this.views = {
            overview: new OverviewView(ctx, this.live),
            shutters: new ShuttersView(ctx),
            areas: new AreasView(ctx, model),
            settings: new SettingsView(ctx, model, SETTINGS_SECTIONS),
        };
        for (const [id, view] of Object.entries(this.views)) {
            this.pageView.setView(id, view.el);
        }
        this.loading.hidden = true;
        this.showPage(this.page);
        if (this.editor) {
            // the shutters were replaced: show the same one again
            const { index, tab } = this.editor;
            if (index < this.store.shutters.length) {
                this.showEditor(index, { tab });
            } else {
                this.closeEditor();
            }
        }
        if (this.wizard) {
            const attr = this.shadowRoot.activeElement?.closest('[data-attr]')?.dataset.attr;
            this.showWizard(this.wizard.state);
            if (attr) {
                focusField(this.wizard.el, attr);
            }
        }
        this.updateSaveBar();
    }

    showPage(page) {
        this.page = page;
        try {
            sessionStorage.setItem(PAGE_KEY, page);
        } catch {
            // no access to the storage
        }
        this.pageView.show(page);
        this.updateFabs();
    }

    /* -------------------------------------------------------------- settings of a shutter */

    /**
     * Shows the settings of a shutter.
     *
     * @param {number} index
     * @param {{ attr?: string, tab?: string, isNew?: boolean }} options `attr` is the field that gets the focus
     */
    openEditor(index, options = {}) {
        // the entry can still be there, e.g. after a reload of the browser: "back" must not lead from editor to editor
        if (!this.editor && history.state?.shuttercontrol !== EDITOR_STATE.shuttercontrol) {
            history.pushState(EDITOR_STATE, '');
        }
        this.showEditor(index, options);
    }

    showEditor(index, options) {
        this.editor = new EditorView(this.ctx, index, { ...options, undoButton: this.createUndoButton() });
        this.editorSlot.replaceChildren(this.editor.el);
        this.editorSlot.hidden = false;
        this.pageView.el.hidden = true;
        this.updateFabs();
        this.updateSaveBar();
        this.editor.start(options);
    }

    /** Back to the page the settings were opened from */
    closeEditor() {
        if (history.state?.shuttercontrol === EDITOR_STATE.shuttercontrol) {
            history.back();
        } else {
            this.hideEditor();
        }
    }

    onPopState(e) {
        if (this.wizard) {
            this.onWizardPopState(e.state);
            return;
        }
        if (this.editor && e.state?.shuttercontrol !== EDITOR_STATE.shuttercontrol) {
            this.hideEditor();
        }
    }

    hideEditor() {
        if (!this.editor) {
            return;
        }
        const { index } = this.editor;
        this.editor = null;
        // e.g. an open list of entities
        this.ctx.layer.replaceChildren();
        this.editorSlot.replaceChildren();
        this.editorSlot.hidden = true;
        this.pageView.el.hidden = false;
        this.showPage(this.page);
        if (this.page === 'shutters') {
            this.views.shutters.focusRow(index);
        }
    }

    /* -------------------------------------------------------------- assistant for a new shutter */

    openWizard(state = newWizardState(this.ctx)) {
        // an entry of a closed assistant can still be there, e.g. after a reload of the browser
        const entry = wizardEntry();
        const next = { shuttercontrol: WIZARD, step: state.step, depth: entry?.depth || 1 };
        if (entry) {
            history.replaceState(next, '');
        } else {
            history.pushState(next, '');
        }
        this.showWizard(state);
    }

    showWizard(state) {
        this.wizard = new WizardView(this.ctx, state, {
            go: step => {
                history.pushState({ shuttercontrol: WIZARD, step, from: this.wizard.state.step, depth: (wizardEntry()?.depth || 0) + 1 }, '');
                this.showStep(step);
            },
            back: step => {
                if (wizardEntry()?.from === step) {
                    history.back();
                } else {
                    history.replaceState({ shuttercontrol: WIZARD, step, depth: wizardEntry()?.depth || 1 }, '');
                    this.showStep(step);
                }
            },
            cancel: () => void this.cancelWizard(),
            manual: () => {
                const shutter = this.wizard.touched ? this.wizard.state.shutter : undefined;
                this.hideWizard();
                // the settings take the place of the assistant
                if (wizardEntry()) {
                    history.replaceState(EDITOR_STATE, '');
                }
                addShutter(this.ctx, shutter);
            },
            finish: shutter => this.finishWizard(shutter),
            another: async () => {
                await this.leaveWizard();
                this.openWizard();
            },
            close: async () => {
                await this.leaveWizard();
                this.showPage('overview');
            },
        });
        // an open list would still belong to the old one
        this.ctx.layer.replaceChildren();
        this.editorSlot.replaceChildren(this.wizard.el);
        this.editorSlot.hidden = false;
        this.pageView.el.hidden = true;
        this.updateFabs();
        this.wizard.focus();
    }

    showStep(step) {
        // e.g. an open list of entities
        this.ctx.layer.replaceChildren();
        this.wizard.show(step);
        this.wizard.focus();
    }

    onWizardPopState(entry) {
        const { step } = this.wizard.state;
        if (this.leaving) {
            this.leaving();
        } else if (this.wizard.saving) {
            history.pushState({ shuttercontrol: WIZARD, step, depth: entry?.shuttercontrol === WIZARD ? entry.depth + 1 : 1 }, '');
        } else if (step === 'done') {
            void this.leaveWizard();
        } else if (entry?.shuttercontrol === WIZARD) {
            this.showStep(entry.step);
        } else if (step !== 'start') {
            // the assistant was restored, so there is no entry of the step before
            const { previous } = this.wizard;
            history.pushState({ shuttercontrol: WIZARD, step: previous, depth: 1 }, '');
            this.showStep(previous);
        } else if (this.wizard.touched) {
            history.pushState({ shuttercontrol: WIZARD, step, depth: 1 }, '');
            void this.cancelWizard();
        } else {
            this.hideWizard();
        }
    }

    /** Removes the entries of the assistant from the history and closes it */
    async leaveWizard() {
        if (this.leaving) {
            return;
        }
        const depth = wizardEntry()?.depth;
        if (depth) {
            await new Promise(resolve => {
                this.leaving = resolve;
                // in case that the browser does not go back
                setTimeout(resolve, 1000);
                history.go(-depth);
            });
            this.leaving = null;
        }
        this.hideWizard();
    }

    hideWizard() {
        if (!this.wizard) {
            return;
        }
        this.wizard = null;
        this.ctx.layer.replaceChildren();
        this.editorSlot.replaceChildren();
        this.editorSlot.hidden = true;
        this.pageView.el.hidden = false;
        this.showPage(this.page);
        if (this.page === 'shutters') {
            this.views.shutters.el.querySelector('[data-action="add-first"]')?.focus({ focusVisible: false });
            this.views.shutters.fab?.focus({ focusVisible: false });
        } else {
            this.menuButton.focus({ focusVisible: false });
        }
    }

    async cancelWizard() {
        const { t } = this.ctx;
        const ok =
            !this.wizard.touched ||
            (await confirmDialog(this.ctx, {
                title: t('Cancel setup'),
                text: t('Do you really want to cancel the setup? Your entries are lost.'),
                ok: t('Discard'),
                cancel: 'Continue setup',
                danger: true,
            }));
        if (ok) {
            await this.leaveWizard();
        }
    }

    /** Adds the shutter and saves the configuration. If this is not possible, the shutter stays as unsaved change. */
    async finishWizard(shutter) {
        const { t } = this.ctx;
        this.store.setShutters([...this.store.shutters, shutter]);
        const problem = this.store.validate()[0];
        if (!problem && (await this.save())) {
            // the assistant can have been built again
            if (this.wizard) {
                history.replaceState({ ...wizardEntry(), shuttercontrol: WIZARD, step: 'done' }, '');
                this.showStep('done');
            }
            return;
        }
        await this.leaveWizard();
        this.showPage('shutters');
        if (problem) {
            // the problem is in another shutter or in the settings
            this.showProblem(problem, t('"%s" was added but is not saved yet.', shutter.shutterName));
        }
    }

    updateFabs() {
        this.fabs.hidden = !!this.wizard;
        const fab = this.editor ? null : this.views[this.page]?.fab;
        this.fabSlot.replaceChildren(...(fab ? [fab] : []));
        this.fabSlot.hidden = !fab;
    }

    /* -------------------------------------------------------------- loading and errors */

    showLoading() {
        this.loading.replaceChildren(h('div', { class: 'spinner', role: 'progressbar', 'aria-label': this.ctx.t('Loading') }));
    }

    showLoadError(e) {
        const { t } = this.ctx;
        this.loading.replaceChildren(
            h(
                'div',
                { class: 'center empty load-error', role: 'alert' },
                icon('alert-circle-outline'),
                h('h2', null, t('The configuration could not be loaded')),
                h('p', null, String(e?.message || e?.code || e)),
                button(
                    t('Retry'),
                    null,
                    () => {
                        this.showLoading();
                        void this.loadConfig();
                    },
                    'tonal',
                ),
            ),
        );
    }

    openImport() {
        openImportDialog(this.ctx, config => {
            this.store.replaceDraft(config);
            this.createViews();
            this.showPage('shutters');
        });
    }

    /** Leads the user to the first problem that prevents saving */
    showProblem(problem, note = '') {
        const { t } = this.ctx;
        const { draft } = this.store;
        const name = problem.name || (problem.area && areaText(t, draft, problem.area, 'name'));
        const text = t(problem.key) + (problem.value === undefined ? '' : ` ${problem.value}`);
        toast(this.ctx, `${note && `${note} `}${name ? `${name} – ` : ''}${labelText(t, problem.label, draft)}: ${text}`, true);
        if (problem.page === 'shutters') {
            this.openEditor(problem.index, { attr: problem.attr });
            return;
        }
        if (this.editor) {
            this.closeEditor();
            // the browser goes back asynchronously
            this.hideEditor();
        }
        this.showPage(problem.page);
        this.views[problem.page].reveal(problem);
    }

    /* -------------------------------------------------------------- updates */

    onConfigChange() {
        this.syncViews();
        this.updateSaveBar();
    }

    syncViews() {
        for (const id of ['shutters', 'areas', 'settings']) {
            this.views[id]?.sync();
        }
        this.editor?.sync();
    }

    /** Buttons to save and discard, number of problems per page */
    updateSaveBar() {
        if (!this.rendered) {
            return;
        }
        const { t } = this.ctx;
        const { dirty } = this.store;
        const problems = dirty ? this.store.validate() : [];
        this.saveButton.hidden = !dirty && !this.saving;
        this.saveButton.disabled = this.saving;
        this.fabs.classList.toggle('dirty', !this.saveButton.hidden);
        for (const el of this.undoButtons) {
            el.hidden = !dirty;
            el.disabled = this.saving;
        }
        setText(this.saveButton.lastChild, t(this.saving ? 'Saving …' : 'Save'));
        setText(
            this.status,
            [dirty && t('Unsaved changes'), problems.length && `${t('Errors')}: ${problems.length}`].filter(Boolean).join(' – '),
        );
        this.pageView.setBadges(id => problems.filter(problem => problem.page === id).length);
        this.editor?.setProblems(problems);
    }

    updateMenuButton() {
        if (this.menuButton) {
            const visible = this._narrow || this._hass?.dockedSidebar === 'always_hidden';
            this.menuButton.hidden = !visible || !!this._hass?.kioskMode;
        }
    }

    /** `hass` is set very often, so only the parts with a changed entity are updated, once per frame */
    scheduleUpdate() {
        if (this.updateScheduled) {
            return;
        }
        this.updateScheduled = true;
        requestAnimationFrame(() => {
            this.updateScheduled = false;
            const states = this._hass.states;
            for (const watcher of this.watchers) {
                if (!watcher.el.isConnected) {
                    this.watchers.delete(watcher);
                    continue;
                }
                let changed = false;
                for (const id of watcher.ids()) {
                    if (watcher.seen.get(id) !== states[id]) {
                        watcher.seen.set(id, states[id]);
                        changed = true;
                    }
                }
                if (changed) {
                    watcher.update();
                }
            }
        });
    }
}

/** Compares two configurations regardless of the order of the keys */
function sameValues(a, b) {
    if (a === b) {
        return true;
    }
    if (!a || !b || typeof a !== 'object' || typeof b !== 'object') {
        return false;
    }
    // the ids of new devices are given by the backend, nothing shows them
    const keys = new Set([...Object.keys(a), ...Object.keys(b)].filter(key => !['id', 'lastDevice'].includes(key)));
    return [...keys].every(key => sameValues(a[key], b[key]));
}

if (!customElements.get('shuttercontrol-panel')) {
    customElements.define('shuttercontrol-panel', ShuttercontrolPanel);
}
