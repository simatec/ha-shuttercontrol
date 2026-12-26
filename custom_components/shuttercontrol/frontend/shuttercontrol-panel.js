/**
 * Sidebar panel of ShutterControl: overview and complete configuration.
 *
 * Plain ES modules without build step and without external requests. Home Assistant sets the properties
 * `hass`, `narrow`, `route` and `panel`.
 */
import { button, h, icon, iconButton, logo, setText } from './lib/dom.js';
import { ownAreaName } from './lib/areas.js';
import { extraSections, labelText, timeSections } from './lib/config-defs.js';
import { ask, confirmDialog, toast } from './lib/dialogs.js';
import { ConfigStore } from './lib/store.js';
import { loadTranslator, resolveLanguage } from './lib/i18n.js';
import { STYLES } from './lib/styles.js';
import { createAreaTools } from './views/areas.js';
import { OverviewView } from './views/overview.js';
import { SettingsView } from './views/settings.js';
import { ShuttersView } from './views/shutters.js';
import { moveTab } from './views/shutter-dialog.js';
import { openExportDialog, openImportDialog } from './views/transfer.js';

const SPONSOR_URL = 'https://github.com/sponsors/simatec';
const DONATE_URL = 'https://paypal.me/mk1676';
const WIKI_URL = 'https://github.com/simatec/ioBroker.shuttercontrol/wiki';
const README_URL = 'https://github.com/simatec/ha-shuttercontrol#readme';

const PAGES = [
    { id: 'overview', label: 'Overview', icon: 'Tune' },
    { id: 'shutters', label: 'Shutters', icon: 'Blinds' },
    { id: 'time', label: 'Time Settings', icon: 'AccessTime' },
    { id: 'extra', label: 'Extra Settings', icon: 'Settings' },
];
const PAGE_KEY = 'Shuttercontrol.page';

/** Unsaved changes of a closed panel. Home Assistant removes the element when another page is opened. */
let stash = null;

class ShuttercontrolPanel extends HTMLElement {
    constructor() {
        super();
        this.attachShadow({ mode: 'open' });
        this._hass = null;
        this._narrow = false;
        this.live = { values: {}, running: false };
        this.store = new ConfigStore();
        this.store.onChange = () => this.onConfigChange();
        this.views = {};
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
            lang: 'en',
            t: key => key,
            get hass() {
                return panel._hass;
            },
            watch: (el, watcher) => this.watchers.add({ el, seen: new Map(), ...watcher }),
            isFocused: el => this.shadowRoot.activeElement === el,
            goto: page => this.showPage(page),
        };
        this.onBeforeUnload = this.onBeforeUnload.bind(this);
        this.onDocumentClick = this.onDocumentClick.bind(this);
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
        if (old.themes !== hass.themes) {
            this.updateTheme();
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
        if (this._hass) {
            void this.start();
        }
    }

    disconnectedCallback() {
        window.removeEventListener('beforeunload', this.onBeforeUnload);
        window.removeEventListener('click', this.onDocumentClick, true);
        this.views.overview?.flush();
        this.unsubscribe();
        this.started = false;
        stash = this.store.dirty ? this.store.draft : null;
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
        this.updateTheme();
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
        }
        this.updateLed(!!message.states);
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
                if (this.store.dirty) {
                    toast(this.ctx, this.ctx.t('Unsaved changes were restored'));
                }
            }
            stash = null;
            if (first || replaced || !this.views.overview) {
                this.createViews();
            } else {
                this.views.overview.setConfig(this.store.saved);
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
            toast(this.ctx, t('Configuration saved'), 'success');
            return true;
        } catch (e) {
            toast(this.ctx, `${t('Saving failed')}: ${e?.message || e?.code || e}`, 'error');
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
            okIcon: 'Undo',
            danger: true,
        });
        if (ok) {
            this.store.discard();
            this.createViews();
        }
    }

    /* -------------------------------------------------------------- leaving with unsaved changes */

    onBeforeUnload(e) {
        if (this.store.dirty) {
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
                { label: t('Discard and leave'), value: 'discard', className: 'danger', icon: 'Undo' },
                { label: t('Save and leave'), value: 'save', className: 'primary', icon: 'Save' },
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
        this.menuButton = iconButton('Menu', t('Open the sidebar'), () =>
            this.dispatchEvent(new Event('hass-toggle-menu', { bubbles: true, composed: true })),
        );
        this.led = h('span', { class: 'led', role: 'img' });
        const open = url => () => window.open(url, '_blank', 'noopener');
        const links = [
            { icon: 'Favorite', label: 'PayPal.Me', action: open(DONATE_URL) },
            { icon: 'School', label: 'Wiki', action: open(WIKI_URL) },
            { icon: 'Help', label: t('Show adapter documentation'), action: open(README_URL) },
        ];
        this.menu = h(
            'div',
            { class: 'menu', role: 'menu', hidden: true, onkeydown: e => this.onMenuKey(e) },
            this.menuItem('SettingsOutlined', t('Open adapter configuration'), () => this.showPage('shutters')),
            this.menuItem('FileDownload', t('Export configuration'), () => openExportDialog(this.ctx), 'export'),
            this.menuItem('FileUpload', t('Import configuration'), () => this.openImport(), 'import'),
            this.menuItem('Favorite', 'GitHub Sponsors', open(SPONSOR_URL)),
            links.map(link => {
                const item = this.menuItem(link.icon, link.label, link.action);
                item.classList.add('small-only');
                return item;
            }),
        );
        this.moreButton = iconButton('MoreVert', t('More'), () => this.toggleMenu(), {
            'aria-haspopup': 'menu',
            'aria-expanded': 'false',
            'data-action': 'more',
        });

        this.tabs = PAGES.map(page => {
            const badge = h('span', { class: 'badge', hidden: true });
            const el = h(
                'button',
                {
                    type: 'button',
                    role: 'tab',
                    id: `tab-${page.id}`,
                    class: 'tab',
                    'data-page': page.id,
                    'aria-controls': `page-${page.id}`,
                    onclick: () => this.showPage(page.id),
                },
                icon(page.icon),
                h('span', null, t(page.label)),
                badge,
            );
            return { id: page.id, el, badge };
        });
        this.containers = Object.fromEntries(
            PAGES.map(page => [
                page.id,
                h('div', {
                    class: 'scroller',
                    role: 'tabpanel',
                    id: `page-${page.id}`,
                    'aria-labelledby': `tab-${page.id}`,
                    hidden: true,
                }),
            ]),
        );
        this.loading = h('div', { class: 'loading' }, h('div', { class: 'spinner', role: 'progressbar', 'aria-label': t('Loading') }));

        this.saveText = h('span', { class: 'save-text', role: 'status' });
        this.saveButton = button(t('Save'), 'Save', () => void this.save(), 'primary', { 'data-action': 'save' });
        this.discardButton = button(t('Discard'), 'Undo', () => void this.discard(), '', { 'data-action': 'discard' });
        this.saveBar = h('div', { class: 'save-bar', hidden: true }, this.saveText, this.discardButton, this.saveButton);

        this.ctx.layer = h('div', { class: 'layer' });
        this.shadowRoot.replaceChildren(
            h('style', null, STYLES),
            h(
                'div',
                { class: 'app' },
                h(
                    'header',
                    { class: 'header' },
                    this.menuButton,
                    logo(),
                    h(
                        'div',
                        { class: 'title' },
                        h('h1', null, 'Shuttercontrol', this.led),
                        h('div', { class: 'subtitle' }, t('Control and monitoring of Shuttercontrol')),
                    ),
                    h('div', { class: 'header-links' }, links.map(link => iconButton(link.icon, link.label, link.action, { class: 'round' }))),
                    h('div', { class: 'more' }, this.moreButton, this.menu),
                ),
                h(
                    'div',
                    { class: 'tabs main-tabs', role: 'tablist', onkeydown: e => moveTab(e, this.tabs.map(tab => tab.el)) },
                    this.tabs.map(tab => tab.el),
                ),
                h('main', { class: 'content' }, this.loading, Object.values(this.containers)),
                this.saveBar,
            ),
            this.ctx.layer,
        );
        this.shadowRoot.addEventListener('pointerdown', e => {
            if (!this.menu.hidden && !e.composedPath().includes(this.menu.parentElement)) {
                this.toggleMenu(false);
            }
        });
        this.updateTheme();
        this.updateMenuButton();
        this.updateLed();
        this.showPage(this.page);
    }

    menuItem(iconName, label, action, id) {
        return h(
            'button',
            {
                type: 'button',
                role: 'menuitem',
                class: 'menu-item',
                'data-action': id,
                onclick: () => {
                    this.toggleMenu(false);
                    action();
                },
            },
            icon(iconName),
            h('span', null, label),
        );
    }

    toggleMenu(open = this.menu.hidden) {
        this.menu.hidden = !open;
        this.moreButton.setAttribute('aria-expanded', open ? 'true' : 'false');
        if (open) {
            this.menu.querySelector('button').focus();
        }
    }

    onMenuKey(e) {
        const items = [...this.menu.querySelectorAll('button')].filter(item => item.offsetParent);
        const index = items.indexOf(this.shadowRoot.activeElement);
        if (e.key === 'Escape' || e.key === 'Tab') {
            this.toggleMenu(false);
            this.moreButton.focus();
        } else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
            e.preventDefault();
            items[(index + (e.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length].focus();
        }
    }

    /** Builds all pages new, e.g. after the draft was replaced */
    createViews() {
        const { ctx } = this;
        this.views.overview?.flush();
        this.watchers.clear();
        this.views = {
            overview: new OverviewView(ctx, this.live),
            shutters: new ShuttersView(ctx),
            time: new SettingsView(ctx, 'Time Settings', timeSections, createAreaTools(ctx)),
            extra: new SettingsView(ctx, 'Extra Settings', extraSections),
        };
        for (const [id, view] of Object.entries(this.views)) {
            const container = this.containers[id];
            const scroll = container.scrollTop;
            container.replaceChildren(view.el);
            container.scrollTop = scroll;
        }
        this.loading.hidden = true;
        this.showPage(this.page);
        this.updateSaveBar();
    }

    showPage(page) {
        this.page = page;
        try {
            sessionStorage.setItem(PAGE_KEY, page);
        } catch {
            // no access to the storage
        }
        for (const tab of this.tabs) {
            const active = tab.id === page;
            tab.el.classList.toggle('active', active);
            tab.el.setAttribute('aria-selected', active ? 'true' : 'false');
            tab.el.tabIndex = active ? 0 : -1;
            this.containers[tab.id].hidden = !active || !this.store.loaded;
            if (active) {
                tab.el.scrollIntoView({ block: 'nearest', inline: 'nearest' });
            }
        }
    }

    showLoadError(e) {
        const { t } = this.ctx;
        this.loading.replaceChildren(
            h(
                'div',
                { class: 'card load-error', role: 'alert' },
                icon('Error'),
                h('p', null, t('The configuration could not be loaded')),
                h('p', { class: 'muted' }, String(e?.message || e?.code || e)),
                button(
                    t('Retry'),
                    'Refresh',
                    () => {
                        this.loading.replaceChildren(h('div', { class: 'spinner', role: 'progressbar', 'aria-label': t('Loading') }));
                        void this.loadConfig();
                    },
                    'primary',
                ),
            ),
        );
    }

    openImport() {
        if (!this.store.loaded) {
            return;
        }
        openImportDialog(this.ctx, config => {
            this.store.replaceDraft(config);
            this.createViews();
            this.showPage('shutters');
        });
    }

    /** Leads the user to the first problem that prevents saving */
    showProblem(problem) {
        const { t } = this.ctx;
        this.showPage(problem.page);
        const { draft } = this.store;
        const name = problem.name || (problem.area && ownAreaName(t, draft, problem.area));
        const label = labelText(t, problem.label, draft);
        toast(this.ctx, `${name ? `${name} – ` : ''}${label}: ${t(problem.key)}`, 'error');
        this.views[problem.page].reveal(problem);
    }

    /* -------------------------------------------------------------- updates */

    onConfigChange() {
        this.syncViews();
        this.updateSaveBar();
    }

    syncViews() {
        for (const id of ['shutters', 'time', 'extra']) {
            this.views[id]?.sync();
        }
    }

    updateSaveBar() {
        if (!this.rendered) {
            return;
        }
        const { t } = this.ctx;
        const dirty = this.store.dirty;
        const problems = dirty ? this.store.validate() : [];
        this.saveBar.hidden = !dirty && !this.saving;
        this.saveBar.classList.toggle('error', problems.length > 0);
        setText(
            this.saveText,
            this.saving
                ? t('Saving …')
                : problems.length
                  ? `${t('Unsaved changes')} – ${t('Errors')}: ${problems.length}`
                  : t('Unsaved changes'),
        );
        this.saveButton.disabled = this.saving;
        this.discardButton.disabled = this.saving;
        for (const tab of this.tabs) {
            const count = problems.filter(problem => problem.page === tab.id).length;
            tab.badge.hidden = !count;
            setText(tab.badge, count ? String(count) : '');
        }
    }

    updateLed(beat = false) {
        if (!this.led) {
            return;
        }
        const text = this.ctx.t(this.live.running ? 'Instance is running' : 'Instance is not running');
        this.led.classList.toggle('on', this.live.running);
        this.led.title = text;
        this.led.setAttribute('aria-label', text);
        if (beat && this.live.running && !this.led.getAnimations?.().length) {
            this.led.animate?.([{ opacity: 1 }, { opacity: 0.35 }, { opacity: 1 }], 600);
        }
    }

    updateTheme() {
        this.toggleAttribute('dark', !!this._hass?.themes?.darkMode);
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
    const keys = new Set([...Object.keys(a), ...Object.keys(b)]);
    return [...keys].every(key => sameValues(a[key], b[key]));
}

if (!customElements.get('shuttercontrol-panel')) {
    customElements.define('shuttercontrol-panel', ShuttercontrolPanel);
}
