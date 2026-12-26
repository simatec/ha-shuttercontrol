/**
 * Styles of the panel. The colors come from the theme of Home Assistant, the layout is that of the adapter tab.
 * The layout depends on the width of the panel (container queries), because the sidebar can be open or closed.
 */
export const STYLES = `
:host {
    --sc-accent: var(--primary-color, #009ac7);
    --sc-on-accent: var(--text-primary-color, #fff);
    --sc-text: var(--primary-text-color, #141414);
    --sc-text2: var(--secondary-text-color, #5e5e5e);
    --sc-page: var(--primary-background-color, #fafafa);
    --sc-card: var(--card-background-color, #fff);
    --sc-line: var(--divider-color, rgba(0, 0, 0, 0.12));
    --sc-error: var(--error-color, #db4437);
    --sc-warn: #a15c00;
    --sc-field: color-mix(in srgb, var(--sc-text) 5%, transparent);
    --sc-field-line: color-mix(in srgb, var(--sc-text) 45%, transparent);
    --sc-tint: color-mix(in srgb, var(--sc-accent) 12%, transparent);
    --sc-tint-line: color-mix(in srgb, var(--sc-accent) 28%, transparent);
    --sc-shadow: 0 1px 3px rgba(15, 23, 42, 0.08);
    --sc-radius: var(--ha-card-border-radius, 14px);
    color-scheme: light;
    display: block;
    height: 100vh;
    height: 100dvh;
    background: var(--sc-page);
    color: var(--sc-text);
    font-family: var(--ha-font-family-body, var(--paper-font-body1_-_font-family, Roboto, Noto, sans-serif));
    font-size: 14px;
    line-height: 1.4;
    -webkit-font-smoothing: antialiased;
}
:host([dark]) {
    --sc-warn: #ffb74d;
    --sc-shadow: 0 1px 2px rgba(0, 0, 0, 0.35);
    color-scheme: dark;
}
* { box-sizing: border-box; }
[hidden] { display: none !important; }
h1, h2, h3, p { margin: 0; }
button, input, select, textarea { font: inherit; color: inherit; }
button { cursor: pointer; }
button:disabled { cursor: default; }
.icon { width: 1em; height: 1em; font-size: 22px; fill: currentColor; flex-shrink: 0; }
.muted { color: var(--sc-text2); }
.center { text-align: center; }
.visually-hidden { position: absolute; width: 1px; height: 1px; opacity: 0; overflow: hidden; pointer-events: none; }
:focus-visible { outline: 2px solid var(--sc-accent); outline-offset: 2px; }

/* ---------------------------------------------------------------- frame */
.app {
    height: 100%;
    display: flex;
    flex-direction: column;
    container: app / inline-size;
    padding-left: var(--safe-area-inset-left, 0px);
    padding-right: var(--safe-area-inset-right, 0px);
}
.header {
    flex-shrink: 0;
    display: flex;
    align-items: center;
    gap: 12px;
    min-height: calc(var(--header-height, 56px) + var(--safe-area-inset-top, 0px));
    padding: var(--safe-area-inset-top, 0px) 24px 0;
    background: var(--app-header-background-color, var(--sc-accent));
    color: var(--app-header-text-color, var(--sc-on-accent));
    border-bottom: var(--app-header-border-bottom, none);
}
.header .icon-btn { color: inherit; }
.header :focus-visible { outline-color: currentColor; }
.logo { width: 34px; height: 34px; fill: currentColor; flex-shrink: 0; }
.title { flex: 1; min-width: 0; }
.title h1 { display: flex; align-items: center; gap: 10px; font-size: 1.3rem; font-weight: 600; line-height: 1.2; }
.subtitle { font-size: 0.82rem; opacity: 0.8; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.led {
    width: 12px; height: 12px; border-radius: 50%; flex-shrink: 0;
    background: #ef4444; box-shadow: 0 0 0 2px rgba(255, 255, 255, 0.65), 0 0 6px 2px rgba(239, 68, 68, 0.6);
}
.led.on { background: #22c55e; box-shadow: 0 0 0 2px rgba(255, 255, 255, 0.65), 0 0 6px 2px rgba(34, 197, 94, 0.6); }
.header-links { display: flex; gap: 8px; }
.more { position: relative; }
.menu {
    position: absolute; right: 0; top: calc(100% + 4px); z-index: 20; min-width: 240px; padding: 6px 0;
    background: var(--sc-card); color: var(--sc-text); border: 1px solid var(--sc-line); border-radius: 12px;
    box-shadow: 0 12px 32px rgba(0, 0, 0, 0.3);
}
.menu-item {
    display: flex; align-items: center; gap: 12px; width: 100%; min-height: 44px; padding: 8px 16px;
    background: none; border: 0; text-align: left; white-space: nowrap;
}
.menu-item .icon { color: var(--sc-text2); }
.menu-item:hover, .menu-item:focus-visible { background: var(--sc-field); }
.menu-item:focus-visible { outline-color: var(--sc-accent); outline-offset: -2px; }
.menu-item.small-only { display: none; }

.tabs {
    flex-shrink: 0; display: flex; overflow-x: auto; scrollbar-width: none;
    border-bottom: 1px solid var(--sc-line);
}
.tabs::-webkit-scrollbar { display: none; }
.main-tabs { padding: 0 20px; background: var(--sc-card); }
.tab {
    display: flex; align-items: center; gap: 8px; min-height: 48px; padding: 0 16px;
    background: none; border: 0; border-bottom: 3px solid transparent; border-top: 3px solid transparent;
    color: var(--sc-text2); font-weight: 600; white-space: nowrap;
}
.tab .icon { font-size: 20px; }
.tab:hover { color: var(--sc-text); }
.tab:focus-visible { outline-offset: -3px; }
.tab.active { color: var(--sc-accent); border-bottom-color: var(--sc-accent); }
.badge {
    min-width: 18px; padding: 0 5px; border-radius: 9px; background: var(--sc-error); color: #fff;
    font-size: 0.75rem; line-height: 18px; text-align: center;
}
.content { flex: 1; min-height: 0; position: relative; }
.scroller { position: absolute; inset: 0; overflow: auto; overscroll-behavior: contain; }
.page { padding: 0 28px 28px; }
.page.settings, .page.shutters { max-width: 1500px; margin: 0 auto; }
.page-head { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px; min-height: 64px; }
.page-head h2 { font-size: 1.3rem; font-weight: 600; }

.loading { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; padding: 16px; }
.spinner {
    width: 40px; height: 40px; border-radius: 50%; border: 4px solid var(--sc-tint-line);
    border-top-color: var(--sc-accent); animation: spin 1s linear infinite;
}
@keyframes spin { to { transform: rotate(1turn); } }
.load-error { display: flex; flex-direction: column; align-items: center; gap: 12px; padding: 24px; text-align: center; max-width: 480px; }
.load-error > .icon { font-size: 36px; color: var(--sc-error); }

.save-bar {
    flex-shrink: 0; display: flex; align-items: center; gap: 12px; flex-wrap: wrap;
    padding: 10px 28px calc(10px + var(--safe-area-inset-bottom, 0px));
    background: var(--sc-card); border-top: 1px solid var(--sc-line); box-shadow: 0 -4px 16px rgba(0, 0, 0, 0.12);
    animation: fade-up 0.2s ease-out backwards;
}
.save-text { flex: 1; min-width: 140px; font-weight: 600; }
.save-text::before {
    content: ''; display: inline-block; width: 8px; height: 8px; margin-right: 10px; border-radius: 50%;
    background: var(--sc-warn); vertical-align: middle;
}
.save-bar.error .save-text { color: var(--sc-error); }
.save-bar.error .save-text::before { background: var(--sc-error); }

/* ---------------------------------------------------------------- general parts */
.card {
    background: var(--sc-card); border: 1px solid var(--sc-line); border-radius: var(--sc-radius);
    box-shadow: var(--sc-shadow); min-width: 0;
}
.icon-btn {
    display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0; width: 40px; height: 40px;
    padding: 0; border: 0; border-radius: 50%; background: none; color: var(--sc-text2);
}
.icon-btn:hover:not(:disabled) { background: color-mix(in srgb, currentColor 12%, transparent); }
.icon-btn:disabled { opacity: 0.3; }
.icon-btn.accent { color: var(--sc-accent); }
.icon-btn.danger { color: var(--sc-error); }
.icon-btn.round { width: 36px; height: 36px; background: color-mix(in srgb, currentColor 10%, transparent); }
.icon-btn.round:hover { background: color-mix(in srgb, currentColor 22%, transparent); }
.btn {
    display: inline-flex; align-items: center; justify-content: center; gap: 8px; min-height: 40px; padding: 6px 16px;
    border: 1px solid var(--sc-line); border-radius: 10px; background: var(--sc-card); font-weight: 600; line-height: 1.25;
}
.btn .icon { font-size: 19px; }
.btn:hover:not(:disabled) { background: color-mix(in srgb, var(--sc-text) 7%, var(--sc-card)); }
.btn:disabled { opacity: 0.45; }
.btn.outlined { border-color: var(--sc-accent); color: var(--sc-accent); text-align: left; }
.btn.text { border-color: transparent; background: none; color: var(--sc-accent); }
.btn.primary { background: var(--sc-accent); border-color: var(--sc-accent); color: var(--sc-on-accent); }
.btn.primary:hover:not(:disabled) { background: color-mix(in srgb, #000 12%, var(--sc-accent)); }
.btn.danger { background: var(--sc-error); border-color: var(--sc-error); color: #fff; }
.btn.danger:hover:not(:disabled) { background: color-mix(in srgb, #000 12%, var(--sc-error)); }

.switch {
    appearance: none; flex-shrink: 0; position: relative; width: 40px; height: 22px; margin: 8px; border-radius: 11px;
    background: color-mix(in srgb, var(--sc-text) 32%, var(--sc-card)); cursor: pointer; transition: background 0.15s;
}
.switch::after {
    content: ''; position: absolute; left: 3px; top: 3px; width: 16px; height: 16px; border-radius: 50%;
    background: #fff; box-shadow: 0 1px 3px rgba(0, 0, 0, 0.35); transition: transform 0.15s;
}
.switch:checked { background: var(--sc-accent); }
.switch:checked::after { transform: translateX(18px); }

/* ---------------------------------------------------------------- overview */
.subtabs { display: flex; gap: 6px; padding: 14px 0 0; }
.subtab {
    display: flex; align-items: center; gap: 8px; min-height: 38px; padding: 4px 16px; border-radius: 19px;
    border: 1px solid var(--sc-line); background: var(--sc-card); color: var(--sc-text2); font-weight: 600; line-height: 1.2;
}
.subtab .icon { font-size: 18px; }
.subtab:hover { color: var(--sc-text); }
.subtab.active { background: var(--sc-tint); border-color: var(--sc-tint-line); color: var(--sc-accent); }
.section-header {
    display: flex; align-items: center; gap: 10px; margin: 18px 0 12px; padding: 0 2px 6px;
    border-bottom: 1px solid var(--sc-line); font-size: 1.05rem; font-weight: 700;
}
.section-header .icon { color: var(--sc-accent); }
.icon-box {
    display: flex; align-items: center; justify-content: center; flex-shrink: 0; width: 40px; height: 40px;
    border-radius: 12px; background: var(--sc-tint); border: 1px solid var(--sc-tint-line); color: var(--sc-accent);
}
.info-grid, .action-grid, .switch-grid { display: grid; gap: 14px 20px; }
.info-grid { grid-template-columns: repeat(6, minmax(0, 1fr)); }
.action-grid { grid-template-columns: repeat(4, minmax(0, 1fr)); }
.switch-grid { grid-template-columns: repeat(5, minmax(0, 1fr)); }
.info-tile, .switch-tile { display: flex; align-items: center; gap: 12px; padding: 12px 16px; }
.info-text { flex: 1; min-width: 0; }
.info-label { color: var(--sc-text2); font-size: 0.8rem; line-height: 1.25; hyphens: auto; -webkit-hyphens: auto; overflow-wrap: break-word; }
.info-value { font-size: 1.1rem; font-weight: 700; white-space: nowrap; }
.info-value.empty { color: var(--sc-text2); }
.info-unit { font-weight: 500; margin-left: 2px; }
.switch-tile { padding: 12px 8px 12px 16px; cursor: pointer; }
.switch-label { flex: 1; min-width: 0; font-size: 0.92rem; font-weight: 600; line-height: 1.3; overflow-wrap: break-word; }
.action-group { display: flex; flex-direction: column; gap: 10px; padding: 14px 16px; }
.action-title { display: flex; align-items: center; gap: 8px; padding: 0 4px; font-size: 0.92rem; font-weight: 700; }
.action-title .icon { font-size: 18px; color: var(--sc-accent); }
.action-tile {
    display: flex; align-items: center; gap: 12px; width: 100%; min-height: 44px; padding: 6px 18px;
    border: 1px solid var(--sc-line); border-radius: 12px; background: color-mix(in srgb, var(--sc-text) 2%, var(--sc-card));
    font-size: 0.88rem; font-weight: 600; line-height: 1.3; text-align: left;
    transition: transform 0.15s, box-shadow 0.15s, border-color 0.15s, background 0.15s;
}
.action-tile .icon { color: var(--sc-accent); }
.action-tile.primary {
    background: linear-gradient(180deg, color-mix(in srgb, #fff 14%, var(--sc-accent)), color-mix(in srgb, #000 10%, var(--sc-accent)));
    border-color: color-mix(in srgb, #fff 35%, var(--sc-accent)); color: var(--sc-on-accent);
    box-shadow: 0 6px 18px color-mix(in srgb, var(--sc-accent) 32%, transparent);
}
.action-tile.primary .icon { color: inherit; }
.action-tile:disabled { opacity: 0.45; box-shadow: none; }
.action-tile:not(:disabled):hover { transform: translateY(-2px); border-color: var(--sc-accent); box-shadow: 0 6px 18px rgba(15, 23, 42, 0.2); }
.action-tile.lift:not(:disabled):hover .icon, .action-tile.lift:focus-visible .icon { animation: lift 0.55s ease-out; }
.action-tile.drop:not(:disabled):hover .icon, .action-tile.drop:focus-visible .icon { animation: drop 0.55s ease-out; }
.action-tile:not(:disabled):active { transform: none; background: var(--sc-tint); }
.action-tile.primary:not(:disabled):active { background: color-mix(in srgb, #000 15%, var(--sc-accent)); }
@keyframes drop { 0%, 100% { transform: translateY(0); } 35% { transform: translateY(5px); } 65% { transform: translateY(-1px); } }
@keyframes lift { 0%, 100% { transform: translateY(0); } 35% { transform: translateY(-5px); } 65% { transform: translateY(1px); } }
@keyframes fade-up { from { opacity: 0; transform: translateY(10px); } }
.reveal { animation: fade-up 0.45s cubic-bezier(0.2, 0.7, 0.3, 1) backwards; }
.reveal:nth-child(2) { animation-delay: 70ms; }
.reveal:nth-child(3) { animation-delay: 140ms; }

.shutter-list, .config-list { display: block; }
.no-shutters { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 12px; padding: 16px; }
.shutter-rows, .config-rows { list-style: none; margin: 0; padding: 0; }
.shutter-row {
    display: grid; grid-template-columns: minmax(0, 2.2fr) minmax(0, 2fr) repeat(3, minmax(0, 1.2fr)) minmax(200px, 2.4fr);
    align-items: center; gap: 0 12px; padding: 4px 16px; background: var(--sc-card);
    border: 1px solid var(--sc-line); border-width: 0 1px 1px;
}
.shutter-rows .shutter-row:hover { background: color-mix(in srgb, var(--sc-text) 3%, var(--sc-card)); }
.shutter-rows .shutter-row:last-child { border-radius: 0 0 var(--sc-radius) var(--sc-radius); }
.shutter-head {
    border-width: 1px; border-radius: var(--sc-radius) var(--sc-radius) 0 0; padding: 12px 16px;
    color: var(--sc-text2); font-weight: 700; font-size: 0.85rem;
}
.shutter-name { font-weight: 600; overflow-wrap: anywhere; }
.cell-switch { display: flex; justify-content: center; }
.card-label { display: none; }
.level { display: flex; align-items: center; gap: 12px; min-width: 0; }
.level-text { min-width: 52px; text-align: right; font-weight: 600; white-space: nowrap; }
.slider {
    appearance: none; flex: 1; min-width: 60px; height: 32px; margin: 0; background: none; cursor: pointer; touch-action: pan-y;
}
.slider::-webkit-slider-runnable-track {
    height: 4px; border-radius: 2px;
    background: linear-gradient(to right, var(--sc-accent) var(--fill, 0%), color-mix(in srgb, var(--sc-accent) 30%, transparent) var(--fill, 0%));
}
.slider::-moz-range-track { height: 4px; border-radius: 2px; background: color-mix(in srgb, var(--sc-accent) 30%, transparent); }
.slider::-moz-range-progress { height: 4px; border-radius: 2px; background: var(--sc-accent); }
.slider::-webkit-slider-thumb { appearance: none; width: 16px; height: 16px; margin-top: -6px; border-radius: 50%; background: var(--sc-accent); }
.slider::-moz-range-thumb { width: 16px; height: 16px; border: 0; border-radius: 50%; background: var(--sc-accent); }
.slider:hover::-webkit-slider-thumb { box-shadow: 0 0 0 8px var(--sc-tint); }
.slider:disabled { opacity: 0.4; cursor: default; }

.pill {
    --c: #64748b; --t: #475569;
    display: inline-flex; align-items: center; gap: 6px; max-width: 100%; padding: 2px 10px; border-radius: 999px;
    border: 1px solid color-mix(in srgb, var(--c) 40%, transparent); background: color-mix(in srgb, var(--c) 12%, transparent);
    color: var(--t); font-size: 0.78rem; font-weight: 600; line-height: 1.3;
}
.pill .icon { font-size: 15px; }
.pill.open { --c: #22c55e; --t: #15803d; }
.pill.closed { --c: #3b82f6; --t: #1d4ed8; }
.pill.sun { --c: #f59e0b; --t: #b45309; }
.pill.manual { --c: #8b5cf6; --t: #6d28d9; }
.pill.trigger { --c: #14b8a6; --t: #0f766e; }
.pill.alarm { --c: #ef4444; --t: #b91c1c; }
:host([dark]) .pill { --t: #a7b4c6; }
:host([dark]) .pill.open { --t: #4ade80; }
:host([dark]) .pill.closed { --t: #7cc0ff; }
:host([dark]) .pill.sun { --t: #fcd34d; }
:host([dark]) .pill.manual { --t: #c4b5fd; }
:host([dark]) .pill.trigger { --t: #5eead4; }
:host([dark]) .pill.alarm { --t: #fca5a5; }

/* ---------------------------------------------------------------- fields */
.section { margin-bottom: 12px; }
.section > summary {
    display: flex; align-items: center; gap: 12px; min-height: 52px; padding: 8px 20px;
    border-radius: var(--sc-radius); color: var(--sc-accent); font-size: 1.02rem; font-weight: 600; cursor: pointer; list-style: none;
}
.section > summary::-webkit-details-marker { display: none; }
.section > summary:hover { background: var(--sc-tint); }
.section[open] > summary { border-radius: var(--sc-radius) var(--sc-radius) 0 0; border-bottom: 1px solid var(--sc-line); }
/* names of areas can be one long word */
.section-title, .action-title span, .info-label, .switch-label, .area-usage li, .field > label, .dialog-title, .config-row .type-col span, .dialog-text { min-width: 0; overflow-wrap: anywhere; }
.section-title { flex: 1; }
.tag {
    flex-shrink: 0; padding: 2px 10px; border-radius: 999px; border: 1px solid var(--sc-line); color: var(--sc-text2);
    font-size: 0.75rem; font-weight: 500;
}
.area-actions { display: flex; flex-wrap: wrap; gap: 10px; padding-top: 14px; border-top: 1px solid var(--sc-line); }
.btn.danger-text { margin-left: auto; color: var(--sc-error); }
.area-footer { display: flex; align-items: center; gap: 8px 20px; padding-top: 8px; }
.area-footer .btn { flex-shrink: 0; }
.area-usage { display: flex; flex-direction: column; gap: 8px; margin-top: 14px; }
.area-usage ul { margin: 0; padding-left: 20px; max-height: 30vh; overflow: auto; }
.chevron { transition: transform 0.2s; }
.section[open] .chevron { transform: rotate(180deg); }
.section > .grid { padding: 18px 20px 20px; }

.grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px 24px; align-items: end; }
.cell { min-width: 0; display: flex; flex-direction: column; }
.cell > .field { flex: 1; }
.cell.full, .new-line { grid-column: 1 / -1; }
.new-line { height: 0; margin-top: -14px; }
.field { position: relative; display: flex; flex-direction: column; min-width: 0; }
.field > label:not(.check), .field-title { padding-bottom: 5px; color: var(--sc-text2); font-size: 0.82rem; line-height: 1.3; }
.help { min-height: calc(1.3em + 4px); padding: 4px 2px 0; color: var(--sc-text2); font-size: 0.78rem; line-height: 1.3; overflow-wrap: anywhere; }
.help.warn { color: var(--sc-warn); }
.help.error { color: var(--sc-error); }
.static-help { min-height: 0; padding-top: 0; }
.input-row { display: flex; align-items: center; gap: 2px; min-width: 0; }
.input {
    flex: 1; width: 100%; min-width: 0; height: 42px; padding: 0 12px; border: 1px solid var(--sc-field-line);
    border-radius: 8px; background: var(--sc-field); outline: none;
}
.input:hover { border-color: var(--sc-text2); }
.input:focus { border-color: var(--sc-accent); box-shadow: 0 0 0 1px var(--sc-accent); outline: none; }
.input[aria-invalid='true'] { border-color: var(--sc-error); }
.input[aria-invalid='true']:focus { box-shadow: 0 0 0 1px var(--sc-error); }
.input::placeholder { color: var(--sc-text2); opacity: 0.7; }
select.input { padding-right: 6px; text-overflow: ellipsis; }
select.input option, select.input optgroup { background: var(--sc-card); color: var(--sc-text); }
.unit { padding-left: 6px; color: var(--sc-text2); white-space: nowrap; }
.has-warning .input:not(:focus) { border-color: var(--sc-warn); }
.input-row select + .input { margin-left: 6px; }
.check { display: inline-flex; align-items: center; gap: 12px; min-height: 42px; line-height: 1.3; cursor: pointer; }
.check input { flex-shrink: 0; width: 20px; height: 20px; margin: 0; accent-color: var(--sc-accent); cursor: pointer; }
/* the line of the inputs next to it, which have a help line below */
.check-field { padding-bottom: calc(4px + 1.3 * 0.78rem); }

.suggestions {
    position: fixed; z-index: 30; overflow: auto; padding: 4px; border: 1px solid var(--sc-line); border-radius: 10px;
    background: var(--sc-card); box-shadow: 0 12px 32px rgba(0, 0, 0, 0.3);
}
.entity-item {
    display: flex; align-items: center; justify-content: space-between; gap: 12px; width: 100%; padding: 7px 12px;
    border: 0; border-radius: 8px; background: none; text-align: left; cursor: pointer;
}
.entity-item:hover, .entity-item[aria-selected='true'] { background: var(--sc-field); }
.entity-item.selected { background: var(--sc-tint); }
.entity-main { display: flex; flex-direction: column; min-width: 0; }
.entity-name { font-weight: 500; overflow-wrap: anywhere; }
.entity-id { color: var(--sc-text2); font-size: 0.78rem; overflow-wrap: anywhere; }
.entity-value { flex-shrink: 0; max-width: 40%; color: var(--sc-text2); font-size: 0.82rem; text-align: right; overflow-wrap: anywhere; }

/* ---------------------------------------------------------------- list of the shutters */
.toolbar { display: flex; align-items: center; flex-wrap: wrap; gap: 8px 16px; margin-bottom: 14px; }
.empty-list { padding: 32px 16px; text-align: center; }
.config-row {
    display: grid; grid-template-columns: 32px 44px minmax(150px, 1fr) minmax(220px, 1.5fr) 130px 130px 210px;
    align-items: start; gap: 0 12px; padding: 10px 12px 6px 8px; background: var(--sc-card);
    border: 1px solid var(--sc-line); border-width: 0 1px 1px;
}
.config-head {
    align-items: center; padding: 12px 12px 12px 8px; border-width: 1px; border-radius: var(--sc-radius) var(--sc-radius) 0 0;
    color: var(--sc-text2); font-size: 0.82rem; font-weight: 700; line-height: 1.25;
}
.config-rows .config-row:last-child { border-radius: 0 0 var(--sc-radius) var(--sc-radius); }
.config-row.disabled .field, .config-row.disabled .type-col, .config-row.disabled .nr { opacity: 0.6; }
.config-row .nr { text-align: center; line-height: 42px; }
.config-row .enabled { justify-content: center; }
.config-rows .type-col { display: flex; align-items: center; min-height: 42px; line-height: 1.25; }
.config-rows .type-col .icon { display: none; }
.config-rows .field > label { display: none; }
.row-actions { display: flex; justify-content: flex-end; gap: 2px; }

/* ---------------------------------------------------------------- dialogs and messages */
.dialog {
    width: min(1100px, calc(100vw - 48px)); max-width: none; max-height: calc(100dvh - 48px); padding: 0; border: 0;
    border-radius: 18px; background: var(--sc-card); color: var(--sc-text); box-shadow: 0 24px 64px rgba(0, 0, 0, 0.45);
    overflow: hidden; container: dialog / inline-size;
}
.dialog[open] { display: flex; flex-direction: column; }
.dialog::backdrop { background: rgba(0, 0, 0, 0.5); }
.dialog.small { width: min(480px, calc(100vw - 32px)); }
.dialog.transfer-dialog { width: min(720px, calc(100vw - 32px)); }
.dialog.entity-dialog { width: min(600px, calc(100vw - 32px)); height: min(720px, calc(100dvh - 48px)); }
.dialog.shutter-dialog { height: calc(100dvh - 48px); }
.dialog-head { display: flex; align-items: flex-start; gap: 12px; padding: 16px 12px 8px 24px; }
.dialog-title { flex: 1; min-width: 0; padding-top: 6px; font-size: 1.2rem; font-weight: 600; line-height: 1.3; overflow-wrap: anywhere; }
.dialog-subtitle { display: block; color: var(--sc-text2); font-size: 0.8rem; font-weight: 400; }
.dialog-body { flex: 1; min-height: 0; overflow: auto; padding: 8px 24px 16px; overscroll-behavior: contain; }
.dialog-text { padding: 4px 0 8px; line-height: 1.5; overflow-wrap: anywhere; }
.dialog-actions {
    display: flex; justify-content: flex-end; flex-wrap: wrap; gap: 10px;
    padding: 12px 24px calc(14px + var(--safe-area-inset-bottom, 0px)); border-top: 1px solid var(--sc-line);
}
.dialog-tabs { padding: 0 12px; }
.dialog-tab { padding-top: 10px; }
.group { margin: 0 0 16px; padding: 8px 18px 18px; border: 1px solid var(--sc-line); border-radius: 12px; min-width: 0; }
.group legend { padding: 0 6px; margin-left: -6px; color: var(--sc-accent); font-size: 1rem; font-weight: 600; }
.entity-search { padding: 0 24px 6px; border-bottom: 1px solid var(--sc-line); }
.search-box { position: relative; }
.search-box .icon { position: absolute; left: 11px; top: 10px; color: var(--sc-text2); }
.search-box .input { padding-left: 42px; }
.entity-list { margin: 0 -12px; }
.entity-list .empty { padding: 16px 12px; text-align: center; }
.transfer { display: flex; flex-direction: column; gap: 12px; }
.transfer .field-title { margin-bottom: -10px; }
.notice {
    display: flex; gap: 10px; padding: 10px 14px; border-radius: 10px;
    background: color-mix(in srgb, #f59e0b 14%, transparent); border: 1px solid color-mix(in srgb, #f59e0b 40%, transparent);
}
.notice .icon { color: var(--sc-warn); }
textarea.input { height: auto; min-height: 220px; padding: 10px 12px; resize: vertical; }
.code { width: 100%; font-family: ui-monospace, Menlo, Consolas, monospace; font-size: 12px; line-height: 1.45; white-space: pre; }
.toast {
    position: fixed; left: 50%; bottom: calc(84px + var(--safe-area-inset-bottom, 0px)); z-index: 50; transform: translateX(-50%);
    display: flex; align-items: center; gap: 12px; width: max-content; max-width: min(640px, calc(100vw - 24px));
    padding: 6px 6px 6px 16px; border-radius: 12px; background: #323232; color: #fff; box-shadow: 0 8px 28px rgba(0, 0, 0, 0.4);
}
.toast span { overflow-wrap: anywhere; }
.toast .icon-btn { color: inherit; }
.toast.error { background: #b3261e; }
.toast.success > .icon { color: #7ddc8a; }

/* ---------------------------------------------------------------- smaller panels */
@container app (max-width: 1240px) {
    .switch-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); }
    .type-col { display: none !important; }
    .config-row { grid-template-columns: 32px 44px minmax(150px, 1fr) minmax(220px, 1.5fr) 210px; }
}
@container app (max-width: 1099px) {
    .info-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); }
    .action-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@container app (max-width: 899px) {
    .switch-grid, .grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    /* one card per shutter, so no column is hidden off-screen */
    .shutter-head { display: none; }
    .shutter-rows { display: flex; flex-direction: column; gap: 10px; }
    .shutter-rows .shutter-row {
        grid-template-columns: minmax(0, 1fr) auto; padding: 10px 14px; border-width: 1px;
        border-radius: var(--sc-radius); box-shadow: var(--sc-shadow);
    }
    .shutter-name { font-weight: 700; }
    .status-cell { padding-bottom: 6px; justify-self: end; }
    .card-label { display: inline; color: var(--sc-text2); font-size: 0.9rem; }
    .cell-switch { grid-column: 1 / -1; align-items: center; justify-content: space-between; border-top: 1px solid var(--sc-line); cursor: pointer; }
    .cell-switch .switch { margin-right: 0; }
    .cell-level { grid-column: 1 / -1; padding-top: 8px; border-top: 1px solid var(--sc-line); }
}
@container app (max-width: 819px) {
    .config-head { display: none; }
    .config-rows { display: flex; flex-direction: column; gap: 12px; }
    .config-rows .config-row {
        grid-template-columns: auto 1fr; padding: 8px 14px 6px; border-width: 1px; border-radius: var(--sc-radius); box-shadow: var(--sc-shadow);
    }
    .config-row .nr { font-weight: 700; }
    .config-row .nr::after { content: '.'; }
    .config-row .enabled { justify-content: flex-start; }
    .config-row .field, .config-row .row-actions { grid-column: 1 / -1; }
    .config-rows .field > label { display: block; }
    .config-rows .type-col { grid-column: 1 / -1; display: flex !important; gap: 6px; min-height: 28px; color: var(--sc-text2); }
    .config-rows .type-col .icon { display: block; font-size: 18px; }
    .config-row .row-actions { margin-top: 6px; padding-top: 4px; border-top: 1px solid var(--sc-line); }
}
@container dialog (max-width: 860px) {
    .grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@container dialog (max-width: 560px) {
    .check-field { padding-bottom: 0; }
    .cell .help:empty { display: none; }
    .grid { grid-template-columns: minmax(0, 1fr); }
    .group { padding: 6px 12px 14px; }
}
@container app (max-width: 599px) {
    .header { gap: 8px; padding-left: 8px; padding-right: 4px; }
    .title h1 { font-size: 1.15rem; }
    .header-links { display: none; }
    .menu-item.small-only { display: flex; }
    .main-tabs { padding: 0 4px; }
    .tab { padding: 0 12px; }
    .page { padding: 0 12px 16px; }
    .page-head { min-height: 56px; }
    .subtabs { gap: 8px; padding-top: 12px; }
    .subtab { flex: 1; min-width: 0; justify-content: center; hyphens: auto; -webkit-hyphens: auto; min-height: 42px; padding: 4px 10px; border-radius: 12px; font-size: 0.86rem; }
    .info-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
    .info-tile { padding: 10px; gap: 10px; }
    .info-tile .icon-box { width: 34px; height: 34px; border-radius: 10px; }
    .info-tile .icon-box .icon { font-size: 19px; }
    .action-grid, .switch-grid { grid-template-columns: minmax(0, 1fr); gap: 10px; }
    .grid { grid-template-columns: minmax(0, 1fr); }
    .section > summary { padding: 8px 14px; }
    .area-footer { flex-direction: column; align-items: stretch; }
    .area-actions .btn { flex: 1 1 40%; }
    .section > .grid { padding: 14px; }
    .check-field { padding-bottom: 0; }
    .cell .help:empty { display: none; }
    .btn.outlined { min-width: 0; hyphens: auto; -webkit-hyphens: auto; }
    .save-bar { padding-left: 12px; padding-right: 12px; }
    .save-text { flex-basis: 100%; }
    .save-bar .btn { flex: 1; }
}
@media (max-width: 700px) {
    .dialog:not(.small) {
        width: 100vw; height: 100dvh; max-height: none; border-radius: 0; margin: 0;
        padding-top: var(--safe-area-inset-top, 0px);
    }
    .dialog-head { padding-left: 16px; }
    .dialog-body { padding-left: 12px; padding-right: 12px; }
    .dialog.small .dialog-body { padding-left: 24px; padding-right: 24px; }
    .entity-search { padding-left: 12px; padding-right: 12px; }
    .entity-list { margin: 0 -6px; }
    .dialog-actions { padding-left: 12px; padding-right: 12px; }
    .dialog-actions .btn { flex: 1 1 auto; }
    .dialog .tab { padding: 0 12px; }
}
@media (prefers-reduced-motion: reduce) {
    *, *::before, *::after { animation: none !important; transition: none !important; }
}
`;
