/**
 * Styles of the panel. Colors, shapes and fonts come from the theme of Home Assistant, the fallbacks are the values
 * of its default theme (older versions do not have all variables).
 */
export const STYLES = `
:host {
    --bg: var(--primary-background-color, #fafafa);
    --surface: var(--ha-card-background, var(--card-background-color, #fff));
    /*
     * Themes can have a transparent card and page. What covers other content needs an opaque background: the card on the
     * page on the contrary of the text, so it can be read in any case
     */
    --cover-base: var(--primary-background-color, #fafafa);
    --cover: linear-gradient(var(--card-background-color, #fff) 0 0), linear-gradient(var(--bg) 0 0), var(--cover-base);
    --text: var(--primary-text-color, #212121);
    --text-2: var(--secondary-text-color, #727272);
    --line: var(--divider-color, rgba(0, 0, 0, 0.12));
    --accent: var(--primary-color, #009ac7);
    --on-accent: var(--text-primary-color, #fff);
    --tint: var(--ha-color-fill-primary-normal-resting, color-mix(in srgb, var(--accent) 16%, var(--surface)));
    --hover: color-mix(in srgb, var(--text) 5%, transparent);
    --field: var(--ha-color-form-background, var(--input-fill-color, #f5f5f5));
    --field-line: var(--ha-color-border-neutral-loud, var(--input-idle-line-color, #868686));
    --error: var(--error-color, #db4437);
    --warning: var(--warning-color, #ffa600);
    --shutter: var(--state-cover-active-color, #926bc7);
    --inactive: var(--state-inactive-color, #9e9e9e);
    --shadow: var(--ha-box-shadow-m, 0 4px 12px rgba(0, 0, 0, 0.2));
    --shadow-l: var(--ha-box-shadow-l, 0 8px 24px rgba(0, 0, 0, 0.26));
    --bar: var(--header-height, 56px);
    --bottom-bar: 0px;
    --safe-top: var(--safe-area-inset-top, 0px);
    --safe-bottom: var(--safe-area-inset-bottom, 0px);

    display: block;
    height: 100vh;
    height: 100dvh;
    color: var(--text);
    background: var(--bg);
    font-family: var(--ha-font-family-body, Roboto, Noto, sans-serif);
    font-size: 14px;
    line-height: 20px;
    -webkit-font-smoothing: antialiased;
}
@supports (color: rgb(from red r g b)) {
    :host { --cover-base: rgb(from var(--text) calc(255 - r) calc(255 - g) calc(255 - b) / 1); }
}
*, *::before, *::after { box-sizing: border-box; }
[hidden] { display: none !important; }
h1, h2, h3, p, ul { margin: 0; padding: 0; font: inherit; }
ul { list-style: none; }
button { font: inherit; color: inherit; background: none; border: 0; padding: 0; cursor: pointer; text-align: start; }
button:disabled { cursor: default; }
:focus { outline: none; }
:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.icon { width: 24px; height: 24px; flex: none; fill: currentColor; --mdc-icon-size: 24px; }
.muted { color: var(--text-2); }
.visually-hidden { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }

/* ---------------------------------------------------------------- page, toolbar and tabs */

.app { position: relative; height: 100%; container: app / inline-size; overflow: hidden; overflow: clip; }
.screen, .editor-slot { height: 100%; }
.screen { display: flex; flex-direction: column; }
.toolbar {
    display: grid;
    grid-template-columns: 1fr auto 1fr;
    align-items: center;
    flex: none;
    height: calc(var(--bar) + var(--safe-top));
    padding: var(--safe-top) 12px 0;
    color: var(--sidebar-text-color, var(--text));
    background: var(--sidebar-background-color, #fff);
    border-bottom: 1px solid var(--line);
}
.toolbar .icon-btn { color: var(--sidebar-icon-color, var(--text-2)); }
.toolbar-start, .toolbar-end { display: flex; align-items: center; min-width: 0; }
.toolbar-end { justify-content: flex-end; }
.title { overflow: hidden; font-size: 20px; line-height: 28px; text-overflow: ellipsis; white-space: nowrap; margin-inline-start: 12px; }
.icon-btn + .title { margin-inline-start: 4px; }
.tabs { display: flex; height: 100%; }
.tab {
    position: relative;
    display: flex;
    align-items: center;
    gap: 8px;
    height: 100%;
    padding: 0 24px;
    font-weight: 500;
    white-space: nowrap;
    border-bottom: 2px solid transparent;
    margin-bottom: -1px;
}
.tab:hover { background: var(--hover); }
.tab.active { color: var(--accent); border-color: var(--accent); }
.tab:focus-visible { outline-offset: -3px; }
.tab-icon { position: relative; display: flex; }
.badge {
    position: absolute;
    top: -6px;
    inset-inline-start: 14px;
    min-width: 16px;
    padding: 0 4px;
    border-radius: 8px;
    font-size: 11px;
    line-height: 16px;
    text-align: center;
    color: #fff;
    background: var(--error);
}
.content { position: relative; flex: 1; min-height: 0; overflow: auto; overscroll-behavior: contain; padding-bottom: calc(96px + var(--safe-bottom)); }

@container app (max-width: 1000px) {
    .screen.main .toolbar { grid-template-columns: auto 1fr auto; }
    .screen.main .title { display: none; }
    .screen.editor .toolbar { grid-template-columns: minmax(0, 1fr) auto auto; }
    .tabs { justify-content: center; }
}
@container app (max-width: 759px) {
    .toolbar, .screen.main .toolbar, .screen.editor .toolbar { grid-template-columns: 1fr auto; padding-inline: 4px; }
    .screen.main .title { display: block; }
    .tabs {
        position: absolute;
        z-index: 2;
        inset: auto 0 0;
        height: calc(57px + var(--safe-bottom));
        padding-bottom: var(--safe-bottom);
        justify-content: stretch;
        background: var(--sidebar-background-color, #fff);
        border-top: 1px solid var(--line);
    }
    .tab { flex: 1 1 0; min-width: 0; flex-direction: column; justify-content: center; gap: 2px; padding: 0 4px; margin: 0; font-size: 12px; line-height: 16px; border: 0; }
    .tab-label { max-width: 100%; overflow: hidden; text-overflow: ellipsis; }
    .content { padding-bottom: calc(144px + var(--safe-bottom)); }
}

.center { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 16px; min-height: 60%; padding: 32px 16px; text-align: center; }
.spinner { width: 48px; height: 48px; border: 4px solid var(--tint); border-top-color: var(--accent); border-radius: 50%; animation: spin 1s linear infinite; }
@keyframes spin { to { transform: rotate(1turn); } }
.empty > .icon { width: 56px; height: 56px; color: var(--text-2); --mdc-icon-size: 56px; }
.empty h2 { font-size: 20px; line-height: 28px; font-weight: 500; }
.empty p { max-width: 480px; color: var(--text-2); }

/* ---------------------------------------------------------------- buttons */

.icon-btn { display: inline-flex; align-items: center; justify-content: center; flex: none; width: 48px; height: 48px; border-radius: 50%; }
.icon-btn:hover:not(:disabled), .icon-btn[aria-expanded='true'] { background: var(--hover); }
.icon-btn:focus-visible { outline-offset: -2px; }
.btn {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 8px;
    min-height: 40px;
    padding: 6px 16px;
    border-radius: 20px;
    font-weight: 500;
    text-align: center;
    color: var(--accent);
}
.btn .icon { width: 20px; height: 20px; }
.btn:not(.filled, .tonal):hover:not(:disabled) { background: var(--hover); }
.btn.tonal { background: var(--tint); }
.btn.filled { color: var(--on-accent); background: var(--accent); }
.btn.danger { color: var(--error); }
.btn.filled.danger { color: #fff; background: var(--error); }
.btn.tonal:hover:not(:disabled), .btn.filled:hover:not(:disabled) { filter: brightness(0.94); }
.btn:disabled { opacity: 0.5; }

.fabs {
    position: absolute;
    z-index: 1;
    inset-inline-end: 16px;
    bottom: calc(16px + var(--safe-bottom));
    display: flex;
    align-items: center;
    gap: 12px;
}
.btn.fab { height: 48px; padding: 0 20px 0 16px; border-radius: 24px; font-size: 16px; color: var(--on-accent); background: var(--accent); box-shadow: var(--shadow-l); }
.btn.fab .icon { width: 24px; height: 24px; }
.btn.fab:hover:not(:disabled) { background: var(--accent); filter: brightness(0.94); }
.btn.fab:disabled { opacity: 1; color: var(--text-2); background: var(--cover); }
.fabs.dirty .btn.fab.add { color: var(--accent); background: var(--cover); }
@container app (max-width: 759px) {
    .fabs { bottom: calc(73px + var(--safe-bottom)); flex-direction: column; align-items: flex-end; }
}

/* ---------------------------------------------------------------- inputs */

.switch {
    appearance: none;
    position: relative;
    flex: none;
    width: 48px;
    height: 24px;
    margin: 0;
    border: 1px solid var(--field-line);
    border-radius: 12px;
    background: var(--field);
    cursor: pointer;
    transition: background 0.15s, border-color 0.15s;
}
.switch::before {
    content: '';
    position: absolute;
    top: 4px;
    inset-inline-start: 4px;
    width: 14px;
    height: 14px;
    border-radius: 50%;
    background: var(--text-2);
    transition: inset-inline-start 0.15s, background 0.15s;
}
/* larger area for touch */
.switch::after { content: ''; position: absolute; inset: -12px -4px; }
.switch:checked { background: var(--tint); border-color: var(--accent); }
.switch:checked::before { top: 2px; inset-inline-start: 26px; width: 18px; height: 18px; background: var(--accent); }
.switch:disabled { opacity: 0.5; cursor: default; }

.input {
    width: 100%;
    height: 48px;
    margin: 0;
    padding: 0 16px;
    font: inherit;
    line-height: 20px;
    color: var(--text);
    background: var(--field);
    border: 0;
    border-bottom: 1px solid var(--field-line);
    border-radius: 4px 4px 0 0;
}
.input::placeholder { color: var(--text-2); opacity: 1; }
.input:hover { background: color-mix(in srgb, var(--text) 4%, var(--field)); }
.input:focus, .input:focus-visible { outline: none; border-bottom: 2px solid var(--accent); }
.input[aria-invalid='true'] { border-bottom: 2px solid var(--error); }
input[type='number'].input { appearance: textfield; }
input[type='number'].input::-webkit-inner-spin-button { display: none; }
input[type='time'].input { min-width: 0; }
.select-field, .unit-field, .picker-field { position: relative; }
.select-field .caret { position: absolute; inset-inline-end: 12px; top: 12px; color: var(--text-2); pointer-events: none; }
.select-field select { appearance: none; padding-inline-end: 40px; text-overflow: ellipsis; cursor: pointer; }
.unit-field .input { padding-inline-end: 56px; }
.unit { position: absolute; inset-inline-end: 16px; top: 14px; color: var(--text-2); pointer-events: none; }
.stack { display: flex; flex-direction: column; gap: 8px; }
@supports (appearance: base-select) {
    .select-field select, .select-field select::picker(select) { appearance: base-select; }
    /* a long text wraps before the arrow */
    .select-field select { display: block; min-width: 0; height: auto; min-height: 48px; padding-block: 14px 12px; white-space: normal; overflow-wrap: anywhere; }
    .select-field select::picker-icon { display: none; }
    .select-field select::picker(select) {
        max-width: calc(100vw - 16px);
        max-height: min(400px, 60vh);
        margin: 4px 0;
        padding: 4px;
        color: var(--text);
        background: var(--cover);
        border: 1px solid var(--line);
        border-radius: 8px;
        box-shadow: var(--shadow);
    }
    .select-field option { min-height: 40px; padding: 9px 12px; border-radius: 4px; line-height: 22px; white-space: normal; overflow-wrap: anywhere; }
    .select-field option::checkmark { display: none; }
    .select-field option:hover, .select-field option:focus-visible { background: var(--hover); outline: none; }
    .select-field option:checked { color: var(--accent); background: var(--tint); }
}

.picker { display: flex; align-items: center; gap: 12px; height: 56px; padding-inline: 12px 8px; }
.picker-field:has(.clear:not([hidden])) .picker { padding-inline-end: 80px; }
.picker-field:has(.clear:not([hidden])) .caret { position: absolute; inset-inline-end: 8px; }
.picker-icon { display: flex; color: var(--text-2); }
.picker-icon:empty { display: none; }
.picker .caret { flex: none; color: var(--text-2); }
.picker.no-value .entity-name { color: var(--text-2); }
.picker-field .clear { position: absolute; inset-inline-end: 32px; top: 4px; color: var(--text-2); }
.picker-field .clear .icon { width: 20px; height: 20px; }
.entity-text { flex: 1; display: flex; flex-direction: column; min-width: 0; text-align: start; }
.entity-name, .entity-id { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.entity-id { font-size: 12px; line-height: 16px; color: var(--text-2); }
.entity-id:empty { display: none; }

.search { display: flex; align-items: center; gap: 8px; height: 40px; padding: 0 12px; background: var(--surface); border: 1px solid var(--line); border-radius: 12px; }
.search:focus-within { border-color: var(--accent); outline: 1px solid var(--accent); outline-offset: -2px; }
.search .icon { width: 20px; height: 20px; color: var(--text-2); }
.search input { flex: 1; min-width: 0; height: 100%; padding: 0; font: inherit; color: inherit; background: none; border: 0; outline: none; }
.search input::placeholder { color: var(--text-2); opacity: 1; }

/* ---------------------------------------------------------------- cards and rows */

.card { background: var(--surface); border: var(--ha-card-border-width, 1px) solid var(--ha-card-border-color, var(--line)); border-radius: var(--ha-card-border-radius, 12px); }
.column { display: flex; flex-direction: column; gap: 24px; width: 100%; max-width: 760px; margin: 0 auto; padding: 24px 16px; }
.card-title { padding: 20px 16px 8px; font-size: 24px; line-height: 32px; letter-spacing: -0.012em; }
.card-body { padding-bottom: 8px; }
.note { padding: 0 16px; color: var(--text-2); }

.row { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 300px); align-items: center; gap: 4px 24px; min-height: 64px; padding: 8px 16px; }
.row-text label { display: block; overflow-wrap: break-word; hyphens: auto; }
.row-control { min-width: 0; }
.row:has(.switch) { grid-template-columns: minmax(0, 1fr) auto; }
.help { font-size: 12px; line-height: 16px; padding-top: 2px; color: var(--text-2); overflow-wrap: anywhere; }
.help:empty { display: none; }
.help.error { color: var(--error); }
.help.warn { color: color-mix(in srgb, var(--warning) 75%, var(--text)); }
.row-actions { display: flex; flex-wrap: wrap; gap: 8px; padding: 8px 16px; }
.row-actions .help { width: 100%; }
@container app (max-width: 599px) {
    .column { gap: 16px; padding: 16px 8px; }
    .row { grid-template-columns: minmax(0, 1fr); padding-block: 10px; }
    .row .row-control { padding-top: 4px; }
    .row:has(.switch) .row-control { padding: 0; }
}

.alert { display: flex; align-items: center; gap: 12px; padding: 10px 12px; border-radius: 4px; background: color-mix(in srgb, var(--alert) 12%, transparent); --alert: var(--warning); }
.alert .icon { color: var(--alert); }
.alert.error { --alert: var(--error); }
.alert.info { --alert: var(--info-color, #039be5); }

/* ---------------------------------------------------------------- overview */

.overview { --gap: 24px; --on-tint: color-mix(in srgb, var(--accent) 55%, var(--text)); padding: 24px 24px 0; }
.sections { max-width: calc(var(--columns, 1) * 600px); margin: 0 auto; }
.overview > .alert { max-width: 760px; margin: 0 auto 16px; }
.columns { display: grid; grid-template-columns: repeat(var(--columns, 1), minmax(0, 1fr)); align-items: start; gap: var(--gap); }
.cards { display: flex; flex-direction: column; gap: 16px; min-width: 0; }

.summary { margin-bottom: var(--gap); padding: 24px; }
.summary-head { display: flex; flex-wrap: wrap; align-items: flex-start; gap: 16px 32px; }
.summary-text { flex: 1 1 320px; min-width: 0; }
.headline { font-size: 28px; line-height: 36px; letter-spacing: -0.012em; text-wrap: balance; }
.headline span { display: inline-block; }
.next { display: flex; flex-wrap: wrap; gap: 4px 20px; margin-top: 8px; color: var(--text-2); }
.next-drive { display: flex; gap: 6px; min-width: 0; }
.next-drive .icon { width: 18px; height: 18px; margin-top: 1px; }
.next-drive strong { font-weight: 500; color: var(--text); }
.next-names { min-width: 0; overflow-wrap: anywhere; }
.actions { display: flex; flex-wrap: wrap; max-width: 100%; padding: 2px; border-radius: 22px; background: color-mix(in srgb, var(--text) 5%, transparent); }
.control { color: var(--text-2); }
.control:disabled { opacity: 0.4; }
.actions .control { display: flex; align-items: center; justify-content: center; gap: 8px; min-width: 0; min-height: 40px; padding: 0 14px 0 10px; border-radius: 20px; font-weight: 500; text-align: center; color: var(--text); }
.actions .control:hover:not(:disabled) { background: var(--hover); }
.actions .icon { width: 20px; height: 20px; color: var(--text-2); }

/* line of the day: --at is the position of an entry */
.day { position: relative; display: block; width: 100%; margin: 16px 0; border-radius: 4px; }
.day:focus-visible { outline-offset: 6px; }
.day > span, .day-light, .day-now { display: block; }
.day-drives { position: relative; height: 20px; }
.day-drive { position: absolute; left: var(--at); display: flex; transform: translateX(-50%); color: var(--text-2); }
.day-drive .icon { width: 16px; height: 16px; }
/* larger area for the pointer */
.day-drive::after, .day-light::after, .day-now::after { content: ''; position: absolute; inset: -4px 0; }
.day-drive::after { inset: -4px -6px 0; }
.day-now::after { inset: -6px; }
.day-drive.past { opacity: 0.5; }
.day-drive.upcoming { color: var(--accent); }
.day-line { position: relative; height: 6px; border-radius: 3px; background: color-mix(in srgb, var(--text) 12%, transparent); }
.day-light { position: absolute; top: 0; bottom: 0; left: var(--at); width: var(--length); border-radius: 3px; background: linear-gradient(to right, #ff9e57, #ffca4f 18%, #ffd873 50%, #ffca4f 82%, #ff8a50); }
.day-now { position: absolute; top: -5px; left: clamp(8px, var(--at), calc(100% - 8px)); width: 16px; height: 16px; margin-left: -8px; border: 4px solid #ffa000; border-radius: 50%; background: #fff; box-shadow: 0 0 0 3px var(--surface); }
.day-now.night { border-color: var(--text-2); background: var(--surface); }
.day-tip { position: absolute; bottom: calc(100% + 6px); left: 0; z-index: 1; width: max-content; max-width: min(320px, 100%); padding: 6px 10px; border-radius: 8px; font-size: 12px; line-height: 18px; text-align: start; white-space: pre-line; overflow-wrap: anywhere; pointer-events: none; color: var(--surface); background: color-mix(in srgb, var(--text) 90%, var(--surface)); }
.day > .day-tip[hidden] { display: none; }
.day-times { position: relative; height: 24px; margin-bottom: -4px; }
.day-time { position: absolute; top: 8px; left: clamp(28px, var(--at), calc(100% - 28px)); display: flex; align-items: center; gap: 4px; transform: translateX(-50%); font-size: 12px; line-height: 16px; white-space: nowrap; color: var(--text-2); }
.day-time .icon { width: 16px; height: 16px; }

.chips { display: flex; flex-wrap: wrap; gap: 8px; }
.summary-text .chips { margin-top: 12px; }
.chip { position: relative; display: flex; align-items: center; gap: 6px; flex: none; max-width: 100%; min-height: 32px; padding: 0 12px 0 8px; border: 1px solid var(--line); border-radius: 16px; font-weight: 500; color: var(--text-2); }
.chip .icon { width: 18px; height: 18px; }
.chip.toggle { cursor: pointer; transition: background 0.15s, color 0.15s; }
.chip.toggle:hover { background: var(--hover); }
.chip.toggle:has(:checked) { color: var(--on-tint); background: var(--tint); border-color: transparent; }
.chip:has(:focus-visible) { outline: 2px solid var(--accent); outline-offset: 2px; }
.chip.paused { color: color-mix(in srgb, var(--warning) 45%, var(--text)); background: color-mix(in srgb, var(--warning) 16%, transparent); border-color: transparent; }
.chip.paused > span { min-width: 0; padding-block: 6px; overflow-wrap: anywhere; line-height: 18px; }
.chip.alarm { color: color-mix(in srgb, var(--error) 75%, var(--text)); background: color-mix(in srgb, var(--error) 12%, transparent); border-color: transparent; }
/* lies on top of the chip and is a bit larger for touch */
.chip-input { appearance: none; position: absolute; inset: -5px; margin: 0; border-radius: 20px; cursor: pointer; }
.chip-input:focus-visible { outline: none; }

.cards > .card { container-type: inline-size; overflow: hidden; }
.section-head { display: flex; align-items: center; min-height: 60px; padding-inline-end: 8px; }
.section-main { position: relative; flex: 1; display: flex; align-items: center; gap: 12px; min-width: 0; min-height: 60px; padding: 8px 12px 8px 16px; }
.section-main > .icon { width: 24px; height: 24px; margin: 0 6px; color: var(--text-2); }
.section-text { flex: 1; min-width: 0; }
.section-title { display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; overflow: hidden; font-size: 16px; line-height: 22px; font-weight: 500; overflow-wrap: anywhere; hyphens: auto; }
.section-times { display: flex; flex-wrap: wrap; gap: 0 12px; }
.times-badge { display: flex; align-items: center; gap: 2px; font-size: 12px; line-height: 16px; color: var(--text-2); }
.times-badge .icon { width: 14px; height: 14px; }
.cover { position: absolute; inset: 0; width: 100%; }
.cover:hover, .shutter-main:hover { background: var(--hover); }
.cover:focus-visible, .shutter-main:focus-visible { outline-offset: -2px; }
.section-actions { display: flex; margin-inline-start: 4px; }
.section-actions .control { width: 40px; height: 40px; }
.section-actions .icon { width: 20px; height: 20px; }
.section-note { padding: 0 16px 12px; font-size: 12px; line-height: 16px; color: var(--text-2); overflow-wrap: anywhere; }

.shutter { position: relative; display: flex; align-items: center; min-height: 60px; padding-inline-end: 16px; }
.shutter::before { content: ''; position: absolute; top: 0; inset-inline: 64px 16px; border-top: 1px solid var(--line); }
.shutter:first-child::before { inset-inline: 0; }
.shutter-main { align-self: stretch; flex: 1; display: flex; align-items: center; gap: 12px; min-width: 0; padding: 8px 12px 8px 16px; }
/* a window: the blind comes out of the box at the top and is as far down as the shutter */
.window {
    --box: color-mix(in srgb, var(--text) 58%, var(--surface));
    --glass: color-mix(in srgb, var(--accent) 24%, var(--surface));
    position: relative;
    flex: none;
    width: 36px;
    height: 36px;
    border-radius: 8px;
    overflow: hidden;
    background: linear-gradient(color-mix(in srgb, var(--accent) 45%, var(--surface)) 0 0) center / 2px 100% no-repeat var(--glass);
}
.window::before { content: ''; position: absolute; z-index: 1; inset: 0 0 auto; height: 6px; background: var(--box); }
.window-blind {
    position: absolute;
    inset: 0;
    border-bottom: 2px solid var(--box);
    background: repeating-linear-gradient(to top, color-mix(in srgb, var(--text) 40%, var(--surface)) 0 4px, color-mix(in srgb, var(--text) 24%, var(--surface)) 4px 5px);
    /* the last 6px are the box */
    transform: translateY(calc((var(--closed, 0) - 1) * (100% - 6px)));
    transition: transform 0.6s;
}
.window > .icon { display: none; }
/* a blind: there are gaps between open slats */
.window.slats > .window-blind { background: repeating-linear-gradient(to top, color-mix(in srgb, var(--text) 46%, var(--surface)) 0 calc(5px - 3px * var(--open, 0.5)), transparent calc(5px - 3px * var(--open, 0.5)) 6px); }
.shutter.unavailable .window { display: flex; align-items: center; justify-content: center; color: var(--text-2); background: var(--hover); }
.shutter.unavailable .window::before, .shutter.unavailable .window-blind { display: none; }
.shutter.unavailable .window > .icon { display: block; width: 20px; height: 20px; }
.awning { flex: none; display: flex; align-items: center; justify-content: center; width: 36px; height: 36px; border-radius: 8px; color: var(--text-2); background: var(--hover); }
.awning.extended { color: var(--accent); background: color-mix(in srgb, var(--accent) 24%, var(--surface)); }
.awning > .icon { width: 24px; height: 24px; }
.awning > .icon:last-child, .awning.extended > .icon:first-child, .awning:not(.extended) > .icon:nth-child(2) { display: none; }
.shutter.unavailable .awning > .icon { display: none; }
.shutter.unavailable .awning > .icon:last-child { display: block; width: 20px; height: 20px; }
.shutter.disabled .awning, .shutter.disabled .window, .shutter.disabled .level { opacity: 0.45; }
.shutter.disabled .shutter-name { color: var(--text-2); }
.shutter-text { flex: 1; min-width: 0; }
.shutter-name { display: flex; align-items: center; gap: 4px; font-weight: 500; }
.shutter-name > span:first-child { min-width: 0; display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; overflow: hidden; overflow-wrap: anywhere; hyphens: auto; }
.shutter-state { display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; overflow: hidden; font-size: 12px; line-height: 16px; color: var(--text-2); }
.shutter-state.sun { color: color-mix(in srgb, var(--warning) 45%, var(--text)); }
.shutter-state.alarm { color: color-mix(in srgb, var(--error) 75%, var(--text)); }
.off, .held { color: var(--text-2); }
.off .icon, .held .icon { display: block; width: 14px; height: 14px; }
.stop { width: 40px; height: 40px; margin-inline-end: 4px; color: var(--accent); }
.level { display: flex; justify-content: flex-end; flex: none; width: clamp(112px, 38cqi, 240px); }
.level .icon-btn { width: 40px; height: 40px; color: var(--text-2); }
.level .icon-btn:last-child { margin-inline-end: -8px; }
.level .icon { width: 20px; height: 20px; }

/* like in Home Assistant the closed part is filled, so the slider moves to the right to close */
.slider {
    --track: linear-gradient(to right, color-mix(in srgb, var(--text) 50%, var(--surface)) calc(var(--closed, 0) * (100% - 18px) + 9px), color-mix(in srgb, var(--text) 13%, var(--surface)) 0);
    appearance: none;
    direction: rtl;
    width: 100%;
    height: 40px;
    margin: 0;
    background: none;
    cursor: pointer;
    touch-action: pan-y;
}
.slider::-webkit-slider-runnable-track { height: 4px; border-radius: 2px; background: var(--track); }
.slider::-moz-range-track { height: 4px; border-radius: 2px; background: var(--track); }
.slider::-webkit-slider-thumb { appearance: none; width: 18px; height: 18px; margin-top: -7px; border: 0; border-radius: 50%; background: var(--accent); transition: box-shadow 0.15s; }
.slider::-moz-range-thumb { width: 18px; height: 18px; border: 0; border-radius: 50%; background: var(--accent); transition: box-shadow 0.15s; }
.slider:hover::-webkit-slider-thumb { box-shadow: 0 0 0 6px color-mix(in srgb, var(--accent) 16%, transparent); }
.slider:hover::-moz-range-thumb { box-shadow: 0 0 0 6px color-mix(in srgb, var(--accent) 16%, transparent); }

.slider.plain { direction: ltr; }
.tilt .slider { flex: none; width: clamp(112px, 45%, 240px); }

@container app (max-width: 999px) {
    .summary-head { flex-flow: column nowrap; }
    .summary-text { flex: none; width: 100%; }
    .next { display: grid; grid-template-columns: auto minmax(0, 1fr); }
    .next-drive { grid-column: 2; }
    .next-drive:nth-child(n + 3) { grid-row: 2; }
}
@container app (max-width: 759px) {
    .overview { --gap: 16px; padding: 16px 16px 0; }
    .summary { padding: 16px; }
    .headline { font-size: 24px; line-height: 32px; }
    .next { display: flex; flex-direction: column; }
    .actions { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; width: 100%; padding: 0; background: none; }
    .actions .control { flex-direction: column; gap: 2px; min-height: 60px; padding: 8px 2px; border-radius: 12px; font-size: 12px; line-height: 16px; background: color-mix(in srgb, var(--text) 5%, transparent); }
    .actions .control span { max-width: 100%; overflow-wrap: anywhere; hyphens: auto; }
}
@container app (max-width: 359px) {
    .overview { padding-inline: 8px; }
}
/* narrow cards: only the icon of the automatic */
@container (max-width: 479px) {
    .section-head .chip { width: 40px; height: 40px; padding: 0; justify-content: center; border-radius: 20px; }
    .section-head .chip-input { inset: 0; }
    .section-head .chip > span { display: none; }
    .section-head .chip .icon { width: 20px; height: 20px; }
}
@container (max-width: 354px) {
    .section-main { padding-inline-end: 4px; }
    .section-main > .icon { display: none; }
}
@container (max-width: 339px) {
    .shutter-main { gap: 8px; }
    .shutter::before { inset-inline-start: 60px; }
    .shutter:first-child::before { inset-inline-start: 0; }
}

.list-row { display: flex; align-items: center; gap: 16px; min-height: 56px; padding: 8px 16px; }
.list-row > .icon { color: var(--text-2); }
.list-row > span { flex: 1; min-width: 0; overflow-wrap: break-word; }
.list-row small { display: block; font-size: 12px; line-height: 16px; color: var(--text-2); }
.list-row > .value { flex: none; }
label.list-row { cursor: pointer; }

/* ---------------------------------------------------------------- shutters */

.table-head { position: sticky; top: 0; z-index: 1; background: var(--bg); }
.table-search { padding: 8px 16px; border-bottom: 1px solid var(--line); }
.table-search .search { max-width: 420px; }
.table { background: var(--surface); border-bottom: 1px solid var(--line); }
.table-row {
    display: grid;
    grid-template-columns: 32px 40px minmax(0, 2fr) minmax(0, 1fr) minmax(0, 1fr) 72px 48px;
    align-items: center;
    gap: 0 8px;
    min-height: 64px;
    padding: 0 8px;
    border-top: 1px solid var(--line);
    cursor: pointer;
}
.table-row.head { min-height: 48px; border: 0; font-weight: 500; cursor: default; background: var(--surface); border-bottom: 1px solid var(--line); }
.table > li:first-child .table-row, .table > .table-row:first-child { border-top: 0; }
.table-row:not(.head):hover { background: var(--hover); }
.table-row.dragging { opacity: 0.4; }
.table-row.drop-before { box-shadow: inset 0 2px var(--accent); }
.table-row.drop-after { box-shadow: inset 0 -2px var(--accent); }
.table-row.disabled .cell-name, .table-row.disabled .cell-type { color: var(--text-2); }
.handle { display: flex; justify-content: center; color: var(--text-2); cursor: grab; }
.handle.off { visibility: hidden; }
.cell-icon { display: flex; justify-content: center; color: var(--text-2); }
.cell-name { min-width: 0; padding: 8px 0; }
.cell-name button { display: block; max-width: 100%; }
.cell-name .name, .cell-name .second, .cell-type { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.cell-name .second { font-size: 12px; line-height: 16px; color: var(--text-2); }
.cell-name .second.types { display: none; }
.cell-name .second.error { color: var(--error); }
.cell-switch { display: flex; justify-content: center; }
.table-row .icon-btn { color: var(--text-2); }
@container app (max-width: 759px) {
    .table-row { grid-template-columns: 40px minmax(0, 1fr) 56px 48px; min-height: 72px; padding: 0 4px 0 8px; }
    .table-row.head, .table-row .handle, .table-row .cell-type { display: none; }
    .cell-name .second.types { display: block; }
    .cell-name .second.entity:not(.error) { display: none; }
    .table-search .search { max-width: none; }
}

/* ---------------------------------------------------------------- areas and settings */

.expansions { display: flex; flex-direction: column; gap: 12px; }
.expansion { overflow: hidden; }
.expansion > summary { display: flex; align-items: center; gap: 16px; min-height: 64px; padding: 8px 4px 8px 16px; cursor: pointer; list-style: none; }
.expansion > summary::-webkit-details-marker { display: none; }
.expansion > summary:hover { background: var(--hover); }
.expansion > summary:focus-visible { outline-offset: -2px; }
.expansion-icon { display: flex; }
.expansion > summary > .icon, .expansion-icon { color: var(--text-2); }
.expansion > summary > .chevron { margin: 0 12px; transition: transform 0.15s; }
.expansion > summary > .icon-btn + .chevron { margin-inline-start: 0; }
.expansion[open] > summary > .chevron { transform: rotate(180deg); }
.expansion-head { flex: 1; min-width: 0; }
.expansion-title { font-size: 16px; font-weight: 500; overflow-wrap: anywhere; }
.one-line { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.expansion > .card-body { border-top: 1px solid var(--line); padding-top: 8px; }
.times { display: grid; grid-template-columns: minmax(0, 1fr) repeat(2, minmax(0, 142px)); align-items: start; gap: 8px 16px; padding: 8px 16px; }
.times-head { font-size: 12px; color: var(--text-2); }
.times .help { grid-column: 1 / -1; padding: 0; text-align: end; }
.time-row { display: contents; }
/* next to the inputs, also with a message below one of them */
.time-label { display: flex; align-items: center; min-height: 48px; }
.time-cell { min-width: 0; }
@container app (max-width: 599px) {
    .times { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 4px 12px; }
    .times .corner { display: none; }
    .time-row > .time-label { grid-column: 1 / -1; min-height: 0; padding-top: 8px; }
    .times .input { padding-inline: 12px 8px; }
}

/* ---------------------------------------------------------------- assistant for a new shutter */

.screen.wizard .toolbar, .screen.wizard .toolbar-start { display: flex; }
.wizard .content { padding-bottom: 24px; }
.wizard-more { position: absolute; bottom: 100%; inset-inline: 0; display: flex; justify-content: center; align-items: flex-end; height: 56px; padding-bottom: 6px; color: var(--accent); background: linear-gradient(transparent, var(--bg)); pointer-events: none; }
.wizard-title { font-size: 24px; line-height: 32px; font-weight: 500; overflow-wrap: anywhere; outline: none; }
.wizard-subtitle { padding: 8px 4px 0; font-size: 14px; font-weight: 500; color: var(--text-2); }
.wizard-head { display: flex; flex-direction: column; align-items: center; gap: 8px; text-align: center; }
.wizard-head .muted { max-width: 560px; }
.wizard-symbol { display: flex; align-items: center; justify-content: center; width: 64px; height: 64px; border-radius: 50%; color: var(--accent); background: var(--tint); }
.wizard-symbol .icon { width: 32px; height: 32px; }
.wizard-body { gap: 12px; }
.wizard-body:empty { display: none; }

.wizard-progress { flex: none; padding: 12px 16px 8px; background: var(--surface); border-bottom: 1px solid var(--line); }
.wizard-count { display: none; justify-content: space-between; gap: 12px; padding-bottom: 8px; font-size: 12px; line-height: 16px; }
.wizard-count b { font-weight: 500; }
.wizard-progress ol { display: flex; max-width: 960px; margin: 0 auto; padding: 0; list-style: none; }
.wizard-progress li { position: relative; flex: 1 1 0; min-width: 0; }
.wizard-progress li + li::before { content: ''; position: absolute; top: 17px; inset-inline: calc(-50% + 24px) calc(50% + 24px); height: 2px; background: var(--line); }
.wizard-progress li.done::before, .wizard-progress li.current::before { background: var(--accent); }
.wizard-progress button { display: flex; flex-direction: column; align-items: center; gap: 4px; width: 100%; padding: 0 2px; border-radius: 8px; text-align: center; }
.wizard-dot { display: flex; align-items: center; justify-content: center; width: 36px; height: 36px; border-radius: 50%; color: var(--text-2); background: color-mix(in srgb, var(--text) 8%, var(--surface)); }
.wizard-dot .icon { width: 20px; height: 20px; }
.done .wizard-dot { color: var(--accent); background: var(--tint); }
.current .wizard-dot { color: var(--on-accent); background: var(--accent); }
.wizard-label { max-width: 100%; font-size: 12px; line-height: 16px; color: var(--text-2); overflow-wrap: break-word; hyphens: auto; }
.current .wizard-label { color: var(--text); }

.wizard-footer { position: relative; flex: none; padding: 12px 16px calc(12px + var(--safe-bottom)); background: var(--surface); border-top: 1px solid var(--line); }
.wizard-buttons { display: flex; justify-content: space-between; gap: 12px; max-width: 728px; margin: 0 auto; }
.wizard-buttons .btn { min-height: 44px; border-radius: 22px; }
.wizard-buttons .filled { min-width: 144px; }

.choices { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 320px), 1fr)); gap: 12px; }
.choice { position: relative; display: flex; align-items: center; gap: 12px; min-height: 72px; padding: 12px; background: var(--surface); border: 1px solid var(--line); border-radius: var(--ha-card-border-radius, 12px); cursor: pointer; }
.choice:hover { background: color-mix(in srgb, var(--text) 3%, var(--surface)); }
.choice:has(:checked) { border-color: var(--accent); box-shadow: inset 0 0 0 1px var(--accent); background: color-mix(in srgb, var(--accent) 7%, var(--surface)); }
.choice:has(:focus-visible) { outline: 2px solid var(--accent); outline-offset: 2px; }
.choice-icon { display: flex; align-items: center; justify-content: center; flex: none; width: 40px; height: 40px; border-radius: 50%; color: var(--text-2); background: color-mix(in srgb, var(--text) 6%, transparent); }
.choice-icon:has(.window) { background: none; }
.choice:has(:checked) .choice-icon { color: var(--accent); }
.choice-text { flex: 1; min-width: 0; }
.choice-title { display: block; font-weight: 500; overflow-wrap: anywhere; }
.choice-text .help { display: block; }
.choice-mark { display: flex; align-items: center; justify-content: center; flex: none; width: 22px; height: 22px; border: 2px solid var(--field-line); border-radius: 50%; color: transparent; }
.choice-mark.box { border-radius: 6px; }
.choice-mark .icon { width: 16px; height: 16px; }
.choice:has(:checked) .choice-mark { color: var(--on-accent); background: var(--accent); border-color: var(--accent); }
.tag { display: inline-block; margin-top: 2px; padding: 0 8px; border-radius: 10px; font-size: 12px; line-height: 20px; color: var(--accent); background: var(--tint); }

.start-cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 280px), 1fr)); gap: 16px; }
.start-card { display: flex; flex-direction: column; align-items: center; gap: 12px; padding: 32px 24px; text-align: center; }
.start-card:hover { border-color: var(--accent); }
.start-card.recommended { border-color: var(--accent); box-shadow: inset 0 0 0 1px var(--accent); }
.start-title { font-size: 18px; line-height: 24px; font-weight: 500; }

.level-field { display: flex; align-items: center; gap: 12px; }
.level-field > :last-child { flex: 1; min-width: 0; }
.level-field .window { width: 48px; height: 48px; }

.compass-row { display: flex; flex-wrap: wrap; align-items: center; justify-content: center; gap: 16px 32px; padding: 16px; }
.compass-row p { flex: 1 1 200px; }
.compass { position: relative; flex: none; width: 216px; height: 216px; border-radius: 50%; background: color-mix(in srgb, var(--text) 6%, var(--surface)); }
.compass-sector { position: absolute; inset: 38px; border-radius: 50%; background: conic-gradient(from var(--from), color-mix(in srgb, var(--warning) 65%, var(--surface)) var(--size), var(--surface) 0); }
.compass-value { position: absolute; inset: 78px; display: flex; align-items: center; justify-content: center; border-radius: 50%; font-size: 16px; font-weight: 500; background: var(--surface); }
.compass-point, .compass-sun { position: absolute; top: calc(50% - 18px); left: calc(50% - 18px); display: flex; align-items: center; justify-content: center; width: 36px; height: 36px; border-radius: 50%; }
.compass-point { font-size: 12px; font-weight: 500; transform: rotate(var(--angle)) translateY(-88px) rotate(calc(-1 * var(--angle))); }
.compass-point:hover { background: var(--hover); }
.compass-point[aria-pressed='true'] { color: var(--on-accent); background: var(--accent); }
.compass-sun { width: 24px; height: 24px; top: calc(50% - 12px); left: calc(50% - 12px); color: color-mix(in srgb, var(--warning) 80%, var(--text)); background: var(--surface); pointer-events: none; transform: rotate(var(--angle)) translateY(-60px); }
.compass-sun .icon { width: 20px; height: 20px; }

.wizard-summary { overflow: hidden; }
.wizard-summary li + li { border-top: 1px solid var(--line); }
.summary-row { display: flex; align-items: center; gap: 12px; width: 100%; min-height: 64px; padding: 10px 16px; }
.summary-row:hover { background: var(--hover); }
.summary-row:focus-visible { outline-offset: -2px; }
.summary-row .window { width: 40px; height: 40px; }
.summary-edit { display: flex; color: var(--text-2); }
.summary-edit .icon { width: 20px; height: 20px; }
.wizard-done > .icon { width: 72px; height: 72px; color: var(--success-color, #43a047); }
.wizard-done-actions { display: flex; flex-wrap: wrap; justify-content: center; gap: 12px; padding-top: 8px; }

@container app (max-width: 759px) {
    .wizard-count { display: flex; }
    .wizard-progress li + li::before, .wizard-dot, .wizard-label { display: none; }
    .wizard-progress ol { gap: 4px; }
    .wizard-progress button { justify-content: center; height: 24px; }
    .wizard-progress button::before { content: ''; width: 100%; height: 4px; border-radius: 2px; background: color-mix(in srgb, var(--text) 14%, var(--surface)); }
    .wizard-progress li.done button::before { background: color-mix(in srgb, var(--accent) 45%, var(--surface)); }
    .wizard-progress li.current button::before { background: var(--accent); }
    .wizard-symbol { width: 52px; height: 52px; }
    .start-card { padding: 24px 16px; }
}

/* ---------------------------------------------------------------- dialogs and menus */

.dialog {
    width: min(580px, calc(100vw - 32px));
    max-width: none;
    max-height: min(85vh, 85dvh);
    padding: 0;
    color: var(--text);
    background: var(--cover);
    border: 0;
    border-radius: 24px;
    box-shadow: var(--shadow-l);
    overflow: hidden;
}
.dialog[open] { display: flex; flex-direction: column; }
.dialog.small { width: min(440px, calc(100vw - 32px)); }
.dialog::backdrop { background: rgba(0, 0, 0, 0.32); }
.dialog-header { display: flex; align-items: center; gap: 4px; flex: none; min-height: 68px; padding: 10px 12px; }
.dialog-titles { flex: 1; min-width: 0; }
.dialog-titles h2 { font-size: 20px; line-height: 26px; font-weight: 500; overflow-wrap: anywhere; }
.dialog-subtitle { font-size: 12px; line-height: 16px; color: var(--text-2); }
.dialog-body { flex: 1; min-height: 0; overflow: auto; padding: 4px 24px 24px; }
.dialog-text { overflow-wrap: anywhere; }
.dialog-text > * + *, .area-usage > * + * { margin-top: 12px; }
.dialog-text ul { padding-inline-start: 20px; list-style: disc; }
.dialog-text label { display: block; margin-bottom: 4px; }
.dialog-actions { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 8px 12px; flex: none; padding: 12px 16px 16px; }
.info-dialog .dialog-body { padding: 0 8px 8px; }
.info-dialog .list-row { border-radius: 12px; }
.info-note { padding: 4px 16px 8px; font-size: 12px; line-height: 16px; color: var(--text-2); }
.info-dialog .list-row.selected { background: var(--tint); }
.list-row.now, .list-row.now > .icon { color: var(--accent); }
.info-title { padding: 12px 16px 4px; font-size: 14px; line-height: 20px; font-weight: 500; }
.info-state { padding: 8px 16px 16px; font-size: 24px; line-height: 32px; }
.info-state .help { font-size: 14px; line-height: 20px; }
.transfer { display: flex; flex-direction: column; gap: 16px; }
.code { width: 100%; height: 240px; padding: 12px 16px; resize: vertical; font-family: var(--ha-font-family-code, monospace); font-size: 12px; white-space: pre; }

.picker-dialog { width: var(--picker-width); height: var(--picker-height); max-height: none; margin: 0; left: var(--picker-left); top: var(--picker-top); border: 1px solid var(--line); border-radius: 12px; }
.picker-dialog::backdrop { background: transparent; }
.picker-dialog .dialog-body { display: flex; flex-direction: column; overflow: hidden; padding: 12px 0 0; }
.picker-dialog .search { flex: none; margin: 0 12px 8px; }
.picker-list { flex: 1; min-height: 0; overflow: auto; padding: 0 4px 4px; }
.entity-item { display: flex; align-items: center; gap: 16px; width: 100%; min-height: 56px; padding: 6px 12px; border-radius: 8px; }
.entity-item > .icon { color: var(--text-2); }
.entity-item:hover { background: var(--hover); }
.entity-item.selected { background: var(--tint); }
.entity-item:focus-visible { outline-offset: -2px; }
.icon-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(48px, 1fr)); gap: 4px; padding: 0 8px; }
.icon-item { display: flex; align-items: center; justify-content: center; height: 48px; border-radius: 8px; color: var(--text-2); }
.icon-item:hover { background: var(--hover); }
.icon-item.selected { color: var(--accent); background: var(--tint); }
.icon-item:focus-visible { outline-offset: -2px; }
.picker-note:empty { display: none; }
.picker-note { padding: 12px 16px; color: var(--text-2); text-align: center; }
.show-all { display: flex; margin: 8px auto; }

.menu { position: fixed; inset: auto; min-width: 200px; max-width: min(320px, calc(100vw - 16px)); max-height: calc(100vh - 16px); margin: 0; padding: 4px; overflow: auto; color: var(--text); background: var(--cover); border: 1px solid var(--line); border-radius: 8px; box-shadow: var(--shadow); }
.menu-item { display: flex; align-items: center; gap: 12px; width: 100%; min-height: 40px; padding: 8px 14px; border-radius: 4px; }
.menu-item .icon { width: 20px; height: 20px; color: var(--text-2); }
.menu-item:hover:not(:disabled), .menu-item:focus-visible { background: var(--hover); outline-offset: -2px; }
.menu-item:disabled { opacity: 0.45; }
.menu-item.danger, .menu-item.danger .icon { color: var(--error); }
.menu hr { margin: 4px 0; border: 0; border-top: 1px solid var(--line); }

@media (max-width: 599px) {
    .dialog:not(.small) { width: 100vw; max-height: 92dvh; margin: auto 0 0; border: 0; border-radius: 24px 24px 0 0; padding-bottom: var(--safe-bottom); }
    .picker-dialog.dialog { inset: auto 0 0; height: 85dvh; }
    .picker-dialog::backdrop { background: rgba(0, 0, 0, 0.32); }
    .search input, .input { font-size: 16px; }
}

/* the hover style would stay after a touch */
@media (hover: none) {
    .tab:hover, .table-row:not(.head):hover, .cover:hover, .summary-row:hover, .compass-point:not([aria-pressed='true']):hover, .shutter-main:hover, .chip.toggle:not(:has(:checked)):hover, .actions .control:hover:not(:disabled), .expansion > summary:hover, .icon-btn:hover:not(:disabled) { background: none; }
}

@media (prefers-reduced-motion: reduce) {
    *, *::before, *::after { transition: none !important; }
    .spinner { animation-duration: 4s; }
}
`;
