/**
 * Styles of the panel. Colors, shapes and fonts come from the theme of Home Assistant, the fallbacks are the values
 * of its default theme (older versions do not have all variables).
 */
export const STYLES = `
:host {
    --bg: var(--primary-background-color, #fafafa);
    --surface: var(--ha-card-background, var(--card-background-color, #fff));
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
.btn:hover:not(:disabled) { background: var(--hover); }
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
.btn.fab:disabled { opacity: 1; color: var(--text-2); background: var(--surface); }
.fabs.dirty .btn.fab.add { color: var(--accent); background: var(--surface); }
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
    .select-field select { display: block; min-width: 0; line-height: 46px; overflow: hidden; white-space: nowrap; }
    .select-field select::picker-icon { display: none; }
    .select-field select::picker(select) {
        max-width: calc(100vw - 16px);
        max-height: min(400px, 60vh);
        margin: 4px 0;
        padding: 4px;
        color: var(--text);
        background: var(--surface);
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

.overview { padding: 16px 16px 0; }
.overview > .alert { max-width: 760px; margin: 0 auto 16px; }
.sections {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 340px), 1fr));
    gap: 24px 32px;
    max-width: calc(var(--count) * 532px - 32px);
    margin: 0 auto;
}
.section { min-width: 0; }
.section-title { display: flex; align-items: center; gap: 8px; min-height: 32px; margin-bottom: 8px; padding: 0 4px; font-size: 16px; font-weight: 500; }
.section-title .icon { width: 18px; height: 18px; color: var(--text-2); }
.section-title > span:first-of-type { flex: 1; }
.times-badge { display: flex; align-items: center; gap: 2px; font-size: 14px; font-weight: 400; color: var(--text-2); }
.times-badge .icon { width: 16px; height: 16px; }
.section-note { padding: 8px 4px 0; font-size: 12px; line-height: 16px; color: var(--text-2); }
.section-title span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tiles { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
.section > .card + * { margin-top: 8px; }
.tile { --color: var(--inactive); display: flex; flex-direction: column; min-width: 0; }
.tile-main { display: flex; align-items: center; gap: 10px; width: 100%; min-height: 56px; padding: 8px 10px; border-radius: inherit; }
button.tile-main:hover { background: var(--hover); }
button.tile-main:focus-visible { outline-offset: -2px; }
.tile-icon { display: flex; align-items: center; justify-content: center; flex: none; width: 36px; height: 36px; border-radius: 50%; color: var(--color); background: color-mix(in srgb, var(--color) 20%, transparent); }
.tile-text { flex: 1; min-width: 0; }
.tile-name, .tile-state { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tile-name { font-weight: 500; }
.tile-state { font-size: 12px; line-height: 16px; letter-spacing: 0.03em; }
.tile-state.alarm { color: var(--error); }
.off { color: var(--text-2); }
.off .icon { display: block; width: 16px; height: 16px; }
.tile.active { --color: var(--shutter); }
.tile.on { --color: var(--accent); }
.controls { display: flex; gap: 8px; padding: 0 10px 10px; }
.controls.grid { display: grid; grid-template-columns: 1fr 1fr; }
.control { flex: 1; min-width: 0; display: flex; align-items: center; justify-content: center; gap: 8px; height: 42px; padding: 0 8px; border-radius: 12px; font-weight: 500; background: color-mix(in srgb, var(--disabled-color, #bdbdbd) 20%, transparent); }
.control .icon { width: 20px; height: 20px; }
.control span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.control:hover:not(:disabled) { background: color-mix(in srgb, var(--disabled-color, #bdbdbd) 34%, transparent); }
.control:disabled { opacity: 0.45; }

/* like in Home Assistant the closed part is filled, so the slider moves to the right to close */
.slider {
    appearance: none;
    direction: rtl;
    width: 100%;
    height: 42px;
    margin: 0;
    border-radius: 12px;
    overflow: hidden;
    cursor: pointer;
    background: linear-gradient(to right, var(--shutter) var(--fill, 0%), color-mix(in srgb, var(--shutter) 20%, transparent) var(--fill, 0%));
    touch-action: pan-y;
}
.slider::-webkit-slider-thumb { appearance: none; width: 12px; height: 42px; background: linear-gradient(#fff, #fff) center / 4px 22px no-repeat; }
.slider::-moz-range-thumb { width: 12px; height: 42px; border: 0; border-radius: 0; background: linear-gradient(#fff, #fff) center / 4px 22px no-repeat; }
.slider:disabled { cursor: default; filter: grayscale(1); opacity: 0.5; }

.list-row { display: flex; align-items: center; gap: 16px; min-height: 56px; padding: 8px 16px; }
.list-row > .icon { color: var(--text-2); }
.list-row > span { flex: 1; min-width: 0; overflow-wrap: break-word; }
.list-row small { display: block; font-size: 12px; line-height: 16px; color: var(--text-2); }
.list-row > .value { flex: none; }
.modes, .sun { padding: 4px 0; }
.modes .list-row { min-height: 48px; }
.sun .list-row { min-height: 40px; }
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
.expansion > summary > .icon { color: var(--text-2); }
.expansion > summary > .chevron { margin: 0 12px; transition: transform 0.15s; }
.expansion > summary > .icon-btn + .chevron { margin-inline-start: 0; }
.expansion[open] > summary > .chevron { transform: rotate(180deg); }
.expansion-head { flex: 1; min-width: 0; }
.expansion-title { font-size: 16px; font-weight: 500; overflow-wrap: anywhere; }
.one-line { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.expansion > .card-body { border-top: 1px solid var(--line); padding-top: 8px; }
.times { display: grid; grid-template-columns: minmax(0, 1fr) repeat(2, minmax(0, 142px)); align-items: center; gap: 8px 16px; padding: 8px 16px; }
.times-head { font-size: 12px; color: var(--text-2); }
.times .help { grid-column: 1 / -1; padding: 0; text-align: end; }
.time-row { display: contents; }
.time-cell { min-width: 0; }
@container app (max-width: 599px) {
    .times { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 4px 12px; }
    .times .corner { display: none; }
    .time-row > .time-label { grid-column: 1 / -1; padding-top: 8px; }
    .times .input { padding-inline: 12px 8px; }
}

/* ---------------------------------------------------------------- dialogs and menus */

.dialog {
    width: min(580px, calc(100vw - 32px));
    max-width: none;
    max-height: min(85vh, 85dvh);
    padding: 0;
    color: var(--text);
    background: var(--surface);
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
.picker-note { padding: 12px 16px; color: var(--text-2); text-align: center; }
.show-all { display: flex; margin: 8px auto; }

.menu { position: fixed; inset: auto; min-width: 200px; max-width: min(320px, calc(100vw - 16px)); max-height: calc(100vh - 16px); margin: 0; padding: 4px; overflow: auto; color: var(--text); background: var(--surface); border: 1px solid var(--line); border-radius: 8px; box-shadow: var(--shadow); }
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
    .tab:hover, .table-row:not(.head):hover, button.tile-main:hover, .expansion > summary:hover, .icon-btn:hover:not(:disabled) { background: none; }
}

@media (prefers-reduced-motion: reduce) {
    *, *::before, *::after { transition: none !important; }
    .spinner { animation-duration: 4s; }
}
`;
