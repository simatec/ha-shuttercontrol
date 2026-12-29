/**
 * Browser tests of the sidebar panel against a fake `hass`. Needs Node.js and Playwright:
 *
 *   node tests/frontend/test_panel.cjs            all tests
 *   node tests/frontend/test_panel.cjs editor     only tests with "editor" in the name
 *   SCREENSHOTS=/tmp/shots node tests/frontend/test_panel.cjs screenshots
 *
 * fixtures/original.json is extracted from ioBroker.shuttercontrol 3.0.3 (jsonConfig, shutter dialog, native).
 */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');
const { start } = require('./server.cjs');

const original = require('./fixtures/original.json');
const LANGUAGES = ['en', 'de', 'es', 'fr', 'it', 'nl', 'pl', 'pt', 'ru', 'uk', 'zh-cn'];
const FRONTEND = path.resolve(__dirname, '../../custom_components/shuttercontrol/frontend');
const texts = Object.fromEntries(LANGUAGES.map(l => [l, JSON.parse(fs.readFileSync(`${FRONTEND}/i18n/${l}.json`, 'utf8'))]));

const defaults = {
    ...original.native,
    events: [],
    triggerAutoLiving: '',
    triggerAutoSleep: '',
    triggerAutoChildren: '',
    publicHolInstanceTomorrow: '',
    schoolfreeInstanceTomorrow: '',
    publicHolInvert: false,
    nameLiving: '',
    nameSleep: '',
    nameChildren: '',
    iconLiving: '',
    iconSleep: '',
    iconChildren: '',
    areas: [],
    lastArea: 0,
    lastDevice: 0,
    W_shutterDownLivingMin: '',
    WE_shutterDownLivingMin: '',
    W_shutterDownSleepMin: '',
    WE_shutterDownSleepMin: '',
    W_shutterDownChildrenMin: '',
    WE_shutterDownChildrenMin: '',
    lightsensorUpMax: '',
    pauseEntity: '',
    pauseCatchUp: false,
    catchUp: false,
    logbook: false,
};
const ownArea = (id, name, changes = {}) => ({
    id: `area${id}`,
    name,
    icon: '',
    automatic: 'SunriseSunset',
    W_shutterUpMin: '06:00',
    W_shutterUpMax: '06:30',
    W_shutterDownMin: '',
    W_shutterDown: '20:00',
    WE_shutterUpMin: '06:00',
    WE_shutterUpMax: '06:30',
    WE_shutterDownMin: '',
    WE_shutterDown: '21:00',
    driveDelayUp: 10,
    triggerAuto: '',
    schoolfree: false,
    ...changes,
});
/** Settings of a shutter that the original does not have */
const awningSettings = {
    deviceType: 'shutter',
    awningRetracted: '',
    awningTiltEntity: '',
    awningTiltMiddle: '50',
    awningTiltUp: '',
    awningTiltDown: '',
    awningTiltSun: '',
    awningTiltWait: '30',
    awningTravelTime: '120',
    awningAlarmHold: '15',
};
const blindSettings = {
    blindTiltEntity: '',
    blindTiltDown: '0',
    blindTiltUp: '',
    blindTiltSun: '50',
    blindTiltVent: '',
    blindTiltWait: '60',
};
/** Settings of a shutter that came later */
const newSettings = {
    id: '',
    area: '',
    triggerIDTilted: '',
    triggerTiltedState: 'on',
    sunProtectStartDely: '0',
    sunConditionEntity: '',
    sunElevationMin: '',
    sunElevationMax: '',
    neverRaiseOnClose: false,
    tolerance: '2',
    manualHoldsUp: false,
    manualHoldsDown: false,
    manualEnd: '0',
    pauseEntity: '',
    sleepEntity: '',
    closeLockEntity: '',
};
const newShutter = { ...original.newShutter, ...newSettings, ...awningSettings, ...blindSettings };
const shutter = (shutterName, name, changes = {}) => ({ ...newShutter, shutterName, name, ...changes });
const makeConfig = (changes = {}) => ({
    ...structuredClone(defaults),
    events: [
        shutter('Küche', 'cover.kitchen', { triggerID: 'binary_sensor.kitchen_window', triggerState: 'false', typeUp: 'living' }),
        shutter('Wohnzimmer links', 'cover.living_room_left', { typeUp: 'lightsensor', typeDown: 'lightsensor' }),
        shutter('Schlafzimmer', 'cover.bedroom', { typeDown: 'elevation', triggerID: 'sensor.handle' }),
        shutter('Jalousie', 'number.blind', { enabled: false }),
        shutter('Dach.fenster', 'input_number.dachfenster'),
        shutter('Einfaches Rollo', 'cover.simple'),
        shutter('Defekt', 'cover.offline'),
    ],
    ...changes,
});

/** A shutter in the sleep and in the children area too, so the overview shows all built-in areas */
const allAreasUsed = (config = makeConfig()) => {
    config.events[3] = { ...config.events[3], typeUp: 'sleep' };
    config.events[4] = { ...config.events[4], typeUp: 'children' };
    return config;
};

/** Sets an input like a user: with input and change event */
const fill = async (locator, value) => {
    await locator.fill(value);
    await locator.dispatchEvent('change');
};
const calls = (page, type) => page.evaluate(t => window.calls.filter(c => c.type === t), type);
const lastCall = async (page, type) => (await calls(page, type)).at(-1);
const action = (page, name) => page.locator(`[data-action="${name}"]:visible`);
const cell = (page, attr) => page.locator(`[data-attr="${attr}"]`);
const goto = (page, name) => page.locator(`.main [data-tab="${name}"]`).click();
const draft = page => page.evaluate(() => structuredClone(window.mock.panel.store.draft));
/** The page of the panel that is shown */
const selectedTab = page => page.locator('.main [aria-selected="true"]').getAttribute('data-tab');
const settled = page => page.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))));
const isDirty = page => page.locator('[data-action="save"]').isVisible();
const focused = (page, attribute) => page.evaluate(name => window.mock.panel.shadowRoot.activeElement.closest(`[data-${name}]`)?.dataset[name], attribute);
/** Text of the last notification of Home Assistant */
const lastToast = page => page.evaluate(() => window.toasts.at(-1)?.message);
const tile = (page, name) => page.locator(`.shutter[data-shutter="${name}"]`);
const row = (page, index) => page.locator('.table li').nth(index);
const optionTexts = locator => locator.locator('option').evaluateAll(els => els.map(o => [o.value, o.textContent]));

async function save(page) {
    const before = (await calls(page, 'shuttercontrol/config/save')).length;
    await action(page, 'save').click();
    await page.waitForFunction(n => window.calls.filter(c => c.type === 'shuttercontrol/config/save').length > n, before);
    await page.locator('[data-action="save"]').waitFor({ state: 'hidden' });
    return (await lastCall(page, 'shuttercontrol/config/save')).config;
}

/** Page with open cards, so all fields of the settings are visible */
async function openSettings(page, name) {
    await goto(page, name);
    await page.locator('details:visible').evaluateAll(els => els.forEach(el => (el.open = true)));
    await settled(page);
}

/** Opens the settings of a shutter in the list */
async function openEditor(page, index = 0) {
    await goto(page, 'shutters');
    await row(page, index).locator('[data-action="edit"]').click();
    await page.locator('.editor').waitFor();
}

async function closeEditor(page) {
    await action(page, 'back').click();
    await page.locator('.editor').waitFor({ state: 'detached' });
}

/** Adds a shutter with the settings instead of the assistant */
async function addManually(page, name = 'add') {
    await action(page, name).click();
    await action(page, 'wizard-manual').click();
}

/** Step of the assistant that is shown */
const wizardStep = page => page.locator('.wizard [data-step]').getAttribute('data-step');
const next = page => action(page, 'wizard-next').click();
const choose = (page, value) => page.locator(`.choice[data-value="${value}"]`).click();
const wizardShutter = page => page.evaluate(() => structuredClone(window.mock.panel.wizard.state.shutter));

const editorTab = (page, tab) => page.locator(`.editor [data-tab="${tab}"]`).click();

/** Item of the menu of a shutter in the list or of an area */
async function rowAction(page, container, name) {
    await container.locator('[data-action$="-menu"]').click();
    const item = page.locator(`.menu [data-action="${name}"]`);
    const enabled = await item.isEnabled();
    await (enabled ? item.click() : page.keyboard.press('Escape'));
    return enabled;
}

/** Selects an entity with the list, also one that does not match the kind of the field or does not exist */
async function pick(page, field, id) {
    await field.locator('.picker').click();
    await page.locator('dialog input[type="search"]').fill(id);
    const item = page.locator(`dialog [data-entity="${id}"]`);
    if (!(await item.count())) {
        await page.locator('dialog .show-all').click();
    }
    await item.click();
}
const entityOf = field => field.locator('.picker .entity-id').textContent();

/** The same rules as in jsonConfig: `hidden` is an expression with `data` */
const isHidden = (item, data) => !!item.hidden && new Function('data', `return ${item.hidden}`)(data);

/** Settings with other places or texts than in the adapter: all settings of an area are on one card */
const AREAS = ['Living', 'Sleep', 'Children'];
const AREA_LABELS = {
    Automatic: 'Type of automatic control',
    W_shutterUpMin: 'Open at the earliest (Working week)',
    W_shutterUpMax: 'Open at the latest (Working week)',
    W_shutterDown: 'Close at the latest (Working week)',
    WE_shutterUpMin: 'Open at the earliest (Weekend)',
    WE_shutterUpMax: 'Open at the latest (Weekend)',
    WE_shutterDown: 'Close at the latest (Weekend)',
    driveDelayUp: texts.en['Time delay for driving the shutters (seconds)'],
    schoolfree: 'Use school holidays',
    triggerAuto: texts.en['Entity that turns the automatic on and off'],
};
/** `W_shutterUpLivingMin` -> ['Living', 'W_shutterUpMin'] */
function areaSetting(attr) {
    const token = AREAS.find(name => attr.toLowerCase().includes(name.toLowerCase()) && !/^name/.test(attr));
    const key = token && attr.replace(new RegExp(token, 'i'), '').replace(/^schoolfreeArea$/, 'schoolfree');
    return token && key in AREA_LABELS ? [token, key] : null;
}
/** Settings of the adapter that are on a page of the panel: `areas` or `settings` */
const itemsOf = page =>
    [...original.time, ...original.extra]
        .flatMap(section => section.items)
        .flatMap(item => (item.type === 'coordinates' ? ['latitude', 'longitude'].map(attr => ({ attr, type: 'coordinate', label: attr })) : [item]))
        .filter(item => !item.attr.startsWith('_') && (page === 'areas') === !!areaSetting(item.attr));
/** Units are shown in the field instead of the label */
const UNITS = {
    driveDelayUpLiving: 's', driveDelayUpSleep: 's', driveDelayUpChildren: 's', driveDelayUpAstro: 's', currentShutterStateTime: 's',
    astroDelayUp: 'min', astroDelayDown: 'min', noGoTime: 'min', sunProtectEndDely: 'min', trigDelyUp: 's', trigDelyDown: 's',
};

const tests = {};

tests['overview: shows all states of the adapter tab'] = async open => {
    const page = await open({ language: 'de', config: allAreasUsed() });
    const value = (id, scope = '.overview') => page.locator(`${scope} [data-state="${id}"]`).innerText();
    // the line of the day opens a list with all values of the sun
    assert.equal(await action(page, 'sun').getAttribute('aria-label'), 'Tagesablauf: Sonnenaufgang 06:28, Sonnenuntergang 20:25');
    await action(page, 'sun').click();
    for (const [id, text] of Object.entries({
        'info.Azimut': '182,46°',
        'info.Elevation': '-3,22°',
        'info.Sunrise': '06:28',
        'info.Sunset': '20:25',
        'info.GoldenHour': '19:41',
        'info.GoldenHourEnd': '07:12',
    })) {
        assert.equal(await value(id, 'dialog'), text, id);
    }
    await page.evaluate(() => window.mock.setValue('info.Elevation', 12));
    assert.equal(await value('info.Elevation', 'dialog'), '12°');
    const sunTexts = await page.locator('dialog').innerText();
    await page.keyboard.press('Escape');
    for (const [id, text] of Object.entries({
        'info.Sunrise': '06:28',
        'info.Sunset': '20:25',
        'info.upTimeLiving': '06:00',
        'info.downTimeLiving': '20:55',
        'info.upTimeSleep': '--',
        'info.downTimeSleep': '20:00',
        'info.upTimeChildren': '06:30',
        'info.downTimeChildren': '20:00',
    })) {
        assert.equal(await value(id), text, id);
    }
    await page.evaluate(() => window.mock.setValue('info.upTimeSleep', '07:15'));
    assert.equal(await value('info.upTimeSleep'), '07:15');
    assert.equal(await page.locator('.times-badge', { has: page.locator('[data-state="info.upTimeSleep"]') }).getAttribute('title'), 'öffnet 07:15');
    // the order: areas, other shutters
    assert.deepEqual(await page.locator('.section-title').allInnerTexts(), ['Wohnbereich', 'Schlafbereich', 'Kinderbereich', 'Weitere Geräte']);
    // every text of the adapter tab is still there, except for the headings of the old layout
    const replaced = {
        'Control and information': 'Overview',
        'Control and monitoring of Shuttercontrol': 'Shutter control',
        'Control unit settings': 'Automatic',
        'Information and journey times': 'Sun',
        'Instance is running': null,
        'No shutters configured': 'No shutters yet',
        'Open adapter configuration': 'Shutters',
        'Show adapter documentation': 'Documentation',
        'Shutter Mode': 'Automatic',
        'Shutter mode control': 'Shutter control',
    };
    await tile(page, 'Küche').locator('[data-action="details"]').click();
    await page.evaluate(() => window.mock.panel.shadowRoot.querySelector('.toolbar [data-action="more"]').click());
    const html = sunTexts + (await page.evaluate(() => window.mock.panel.shadowRoot.innerHTML.replaceAll('&amp;', '&')));
    for (const key of original.tabTexts.filter(k => !/^status_|^Error$|^(Up|down) Time /.test(k))) {
        const text = key in replaced ? replaced[key] : key;
        assert.ok(text === null || html.includes(texts.de[text]), `missing text: ${key}`);
    }
};

tests['overview: buttons and switches send the commands'] = async open => {
    const page = await open({ config: allAreasUsed() });
    const expected = ['openAll', 'closeAll', 'sunProtect', 'autoAll'];
    expected.push(...['Living', 'Sleep', 'Children'].flatMap(a => [`open${a}`, `sunProtect${a}`, `close${a}`]));
    const ids = await page.locator('.control[data-action]').evaluateAll(els => els.map(e => e.dataset.action));
    assert.deepEqual(ids, expected);
    for (const id of expected) {
        await page.locator(`.control[data-action="${id}"]`).click();
        assert.deepEqual(await lastCall(page, 'shuttercontrol/state/set'), {
            type: 'shuttercontrol/state/set',
            state_id: `control.${id}`,
            val: true,
        });
    }
    for (const [id, old] of [
        ['control.autoChildren', true],
        ['control.autoLiving', true],
        ['control.autoSleep', false],
        ['control.Holiday', false],
        ['control.schoolfree', false],
        ['control.Xmas', false],
    ]) {
        const input = page.locator(`input[data-state="${id}"]`);
        assert.equal(await input.isChecked(), old);
        await input.click();
        const call = await lastCall(page, 'shuttercontrol/state/set');
        assert.deepEqual([call.state_id, call.val], [id, !old]);
        await page.waitForTimeout(30);
        await page.evaluate(([i, v]) => window.mock.setValue(i, v), [id, old]);
        assert.equal(await input.isChecked(), old);
    }
    // a failed command: message and the switch goes back
    await page.evaluate(() => (window.mock.fail['shuttercontrol/state/set'] = 'not running'));
    await page.locator('input[data-state="control.Holiday"]').click();
    await page.waitForFunction(() => window.toasts.length);
    assert.equal(await lastToast(page), 'Error: not running');
    assert.equal(await page.locator('input[data-state="control.Holiday"]').isChecked(), false);
};

tests['overview: running state and reload of the entry'] = async open => {
    const page = await open({ running: false, config: allAreasUsed() });
    const alert = page.locator('.overview .alert');
    assert.equal(await page.locator('.control[data-action]:disabled').count(), 13);
    assert.equal(await alert.innerText(), 'ShutterControl is not running');
    await page.evaluate(() => window.mock.emit({ states: { 'info.Sunrise': { val: '05:00' } }, running: true }));
    assert.equal(await page.locator('.control[data-action]:disabled').count(), 0);
    assert.equal(await alert.isVisible(), false);
    // the complete set replaces the old states
    assert.equal(await page.locator('[data-state="info.Sunset"]').innerText(), '--');
    await page.evaluate(() => window.mock.emit({ states: {}, removed: ['info.Sunrise'] }));
    assert.equal(await page.locator('[data-state="info.Sunrise"]').innerText(), '--');
};

tests['overview: tiles with level, mode and automatic of the shutters'] = async open => {
    const page = await open({ language: 'de' });
    // the space before the percent sign does not break
    const state = async name => (await tile(page, name).locator('.shutter-state').innerText()).replaceAll('\u00a0', ' ');
    const details = async name => {
        await tile(page, name).locator('[data-action="details"]').click();
        return page.locator('dialog');
    };
    assert.equal(await page.locator('.shutter').count(), 7);
    assert.equal(await state('Küche'), 'Geöffnet');
    assert.equal(await state('Wohnzimmer links'), 'Sonnenschutz · 40 %');
    assert.equal(await state('Schlafzimmer'), 'Geschlossen · Manueller Modus');
    assert.equal(await state('Jalousie'), 'Deaktiviert · 20 cm');
    // no level: nothing to set
    assert.equal(await state('Defekt'), 'Nicht verfügbar');
    assert.equal(await tile(page, 'Defekt').locator('.level :visible').count(), 0);
    assert.match(await (await details('Defekt')).innerText(), /Keine Aktion/);
    await page.keyboard.press('Escape');
    // state IDs use the device name
    assert.equal(await tile(page, 'Schlafzimmer').locator('.off').isVisible(), false);
    assert.equal(await tile(page, 'Wohnzimmer links').locator('.off').isVisible(), true);
    const dialog = await details('Dach.fenster');
    for (const channel of ['autoUp', 'autoDown', 'autoSun']) {
        const input = dialog.locator(`input[data-state="shutters.${channel}.Dach_fenster"]`);
        const old = await input.isChecked();
        await input.click();
        const call = await lastCall(page, 'shuttercontrol/state/set');
        assert.deepEqual([call.state_id, call.val], [`shutters.${channel}.Dach_fenster`, !old]);
        // changes from outside are shown while the dialog is open
        await page.waitForTimeout(30);
        await page.evaluate(([id, val]) => window.mock.setValue(id, val), [`shutters.${channel}.Dach_fenster`, old]);
        assert.equal(await input.isChecked(), old);
    }
    assert.deepEqual(await dialog.locator('small').allInnerTexts(), ['Sonnenaufgang', 'Sonnenuntergang', 'Hält die Automatik dieses Geräts an, Alarme nicht']);
    await dialog.locator('[data-action="more-info"]').click();
    assert.equal(await page.evaluate(() => window.moreInfo), 'input_number.dachfenster');
    await (await details('Dach.fenster')).locator('[data-action="edit-shutter"]').click();
    assert.equal(await page.locator('.editor .title').innerText(), 'Dach.fenster');
    await closeEditor(page);
    await goto(page, 'overview');
    // fast changes are sent as one value; the slider moves to the right to close
    const slider = tile(page, 'Küche').locator('.slider');
    await slider.focus();
    for (let i = 0; i < 5; i++) {
        await page.keyboard.press('ArrowRight');
    }
    assert.equal((await calls(page, 'shuttercontrol/drive')).length, 0);
    await page.waitForTimeout(500);
    assert.deepEqual(await calls(page, 'shuttercontrol/drive'), [{ type: 'shuttercontrol/drive', name: 'cover.kitchen', level: 95 }]);
    assert.equal(await state('Küche'), '95 %');
    // the real position wins as soon as the shutter reports it
    await page.evaluate(() => window.mock.setEntity('cover.kitchen', 'open', { current_position: 97 }));
    await settled(page);
    assert.equal(await state('Küche'), '97 %');
    // a cover without position only knows open and closed
    const simple = tile(page, 'Einfaches Rollo');
    assert.equal(await simple.locator('.slider').isVisible(), false);
    for (const [name, level] of [['Schließen', 0], ['Öffnen', 100]]) {
        await simple.locator(`[title="${name}"]`).click();
        await page.waitForTimeout(500);
        assert.deepEqual(await lastCall(page, 'shuttercontrol/drive'), { type: 'shuttercontrol/drive', name: 'cover.simple', level });
    }
    // number entity with own range
    await tile(page, 'Jalousie').locator('.slider').focus();
    await page.keyboard.press('ArrowLeft');
    await page.waitForTimeout(500);
    assert.equal((await lastCall(page, 'shuttercontrol/drive')).level, 25);
    // all known modes are translated
    const modes = ['up', 'down', 'middle', 'Xmas', 'sunProtect', 'manu_sunProtect', 'OpenInSunProtect', 'Manu_Mode', 'triggered'];
    modes.push('frost', 'alarmFrost', 'rain', 'alarmRain', 'fire', 'alarmFire', 'wind1', 'wind2');
    for (const mode of modes) {
        await page.evaluate(m => window.mock.setValue('shutters.autoState.Küche', m), mode);
        const text = texts.de[`status_${mode.replace(/^alarm(.)/, (_, c) => c.toLowerCase())}`];
        // open and closed are already clear from the position, the details also show them
        assert.equal(await state('Küche'), ['up', 'down'].includes(mode) ? '97 %' : `${text} · 97 %`);
    }
    assert.ok(await tile(page, 'Küche').locator('.shutter-state.alarm').isVisible());
    await page.evaluate(() => window.mock.setValue('shutters.autoState.Küche', 'something'));
    assert.equal(await state('Küche'), 'something · 97 %');
    // "no action" is only shown in the details
    await page.evaluate(() => window.mock.setValue('shutters.autoState.Küche', 'none'));
    assert.equal(await state('Küche'), '97 %');
    assert.match(await (await details('Küche')).innerText(), /97\s%\nKeine Aktion/);
};

tests['overview: shutters are shown in the area that opens them'] = async open => {
    const config = makeConfig();
    const types = [['living', 'living-auto'], ['living-auto', 'sunset'], ['sleep', 'living'], ['sunrise', 'children-auto'], ['off', 'off'], ['sunrise', 'sunset'], ['off', 'off']];
    config.events = config.events.map((event, i) => ({ ...event, typeUp: types[i][0], typeDown: types[i][1] }));
    const page = await open({ language: 'de', config });
    const area = id => page.locator(`.section[data-area="${id}"]`);
    const shown = async locator => locator.locator('[data-shutter]').evaluateAll(els => els.map(el => el.dataset.shutter));
    assert.deepEqual(await shown(area('living')), ['Küche', 'Wohnzimmer links']);
    assert.deepEqual(await shown(area('sleep')), ['Schlafzimmer']);
    // only closed by the area
    assert.deepEqual(await shown(area('children')), ['Jalousie']);
    assert.deepEqual(await shown(page.locator('.section', { has: page.locator('h2', { hasText: 'Weitere Geräte' }) })), ['Dach.fenster', 'Einfaches Rollo', 'Defekt']);
    // opened by another area and closed by this one: mentioned, but not shown twice
    assert.equal(await area('living').locator('.section-note').innerText(), 'Schließt hier auch: Schlafzimmer');
    // the switch of the area only has an effect for the types with "automatic"
    for (const [id, text] of [['living', 'Geräte: 2 von 3'], ['sleep', 'Geräte: 0 von 1']]) {
        await area(id).locator('[data-action="area-details"]').click();
        const dialog = page.locator('dialog');
        assert.equal(await dialog.locator('small').innerText(), text);
        assert.match(await dialog.innerText(), /Schaltet nur die Geräte/);
        assert.equal((await dialog.innerText()).includes('Schließt hier auch: Schlafzimmer'), id === 'living');
        await page.keyboard.press('Escape');
    }
    // times, automatic and the way to the settings
    await area('living').locator('[data-action="area-details"]').click();
    assert.deepEqual(await page.locator('dialog .value').allInnerTexts(), ['06:00', '20:55']);
    await page.locator('dialog input[data-state="control.autoLiving"]').click();
    assert.deepEqual(await lastCall(page, 'shuttercontrol/state/set'), { type: 'shuttercontrol/state/set', state_id: 'control.autoLiving', val: false });
    await page.locator('dialog [data-action="area-settings"]').click();
    assert.equal(await selectedTab(page), 'areas');
};

/** Page whose clock shows a time in Berlin (winter), the configuration has a drive for every kind of type */
async function openAt(open, time, options = {}) {
    const page = await open({ language: 'de', time: new Date(`2026-01-14T${time}:00+01:00`), ...options });
    await settled(page);
    return page;
}
const nextDrives = async page => (await page.locator('.next').innerText()).replaceAll('\n', ' ');

tests['overview: summary with the next drives'] = async open => {
    const config = makeConfig({ astroDelayUp: 30, astroDelayDown: 30 });
    const types = [['living', 'living'], ['living-auto', 'sunset'], ['sleep-auto', 'sleep-auto'], ['children', 'children'], ['sunrise', 'goldenhour'], ['off', 'elevation'], ['off', 'off']];
    config.events = config.events.map((event, i) => ({ ...event, typeUp: types[i][0], typeDown: types[i][1] }));
    const page = await openAt(open, '05:59', { config });
    // sun protection, manual mode, offline and disabled shutters; the browser is in another time zone
    assert.equal(await page.locator('.headline').innerText(), '3 offen, 1 im Sonnenschutz, 1 geschlossen, 1 nicht verfügbar, 1 deaktiviert');
    assert.match(await nextDrives(page), /^Als Nächstes öffnet 06:00: 06:00 Wohnbereich öffnet 06:58: 06:58 Dach.fenster$/);
    // the time of a drive is over: the clock runs without a message of the backend
    await page.clock.runFor(61000);
    assert.match(await nextDrives(page), /^Als Nächstes öffnet 06:58: 06:58 Dach.fenster schließt 20:11: 20:11 Dach.fenster$/);
    // 06:00, 06:58, 20:11, 20:55; the area with a switched off automatic and the disabled shutter do not drive
    assert.equal(await page.locator('.day-drive').count(), 4);
    assert.equal(await page.locator('.day-drive.past').count(), 1);
    await page.evaluate(() => window.mock.setValue('control.autoSleep', true));
    await page.evaluate(() => window.mock.setValue('info.upTimeSleep', '06:58'));
    assert.match(await nextDrives(page), /06:58 Schlafbereich, Dach.fenster/);
    await page.evaluate(() => window.mock.setValue('shutters.autoUp.Dach_fenster', false));
    assert.match(await nextDrives(page), /06:58 Schlafbereich schließt/);
    // stopped: there are no drives
    await page.evaluate(() => window.mock.emit({ states: {}, running: false }));
    assert.equal(await page.locator('.next').isVisible(), false);

    const late = await openAt(open, '23:10', { config });
    assert.equal(await nextDrives(late), 'Für heute sind alle geplanten Fahrten erledigt');
};

tests['overview: descriptions in the line of the day'] = async open => {
    const config = makeConfig({ astroDelayUp: 0, astroDelayDown: 0 });
    // opens 06:00 and, too close for an own arrow, 06:28; closes 20:25 and 20:55
    const types = [['living', 'living'], ['off', 'off'], ['sunrise', 'sunset']];
    config.events = config.events.map((event, i) => ({ ...event, enabled: true, typeUp: types[i]?.[0] ?? 'off', typeDown: types[i]?.[1] ?? 'off' }));
    const page = await openAt(open, '12:00', { config });
    const tip = page.locator('.day-tip');
    const hover = async selector => {
        const box = await page.locator(selector).first().boundingBox();
        await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
        return (await tip.isVisible()) ? tip.innerText() : null;
    };
    assert.equal(await tip.isVisible(), false);
    assert.equal(await hover('.day-drive'), 'öffnet 06:00: Wohnbereich\nöffnet 06:28: Schlafzimmer');
    assert.equal(await hover('.day-now'), 'Jetzt: 12:00');
    assert.equal(await hover('.day-time >> nth=0'), 'Sonnenaufgang: 06:28');
    assert.equal(await hover('.day-time >> nth=1'), 'Sonnenuntergang: 20:25');
    const line = await page.locator('.day-line').boundingBox();
    const at = async minutes => {
        await page.mouse.move(line.x + (line.width * minutes) / 1440, line.y + 3);
        return tip.innerText();
    };
    assert.equal(await at(600), 'Tageslicht: 06:28 – 20:25');
    assert.equal(await at(60), 'Nacht');
    // the description follows the clock and disappears with the pointer
    await hover('.day-now');
    await page.clock.runFor(61000);
    assert.equal(await tip.innerText(), 'Jetzt: 12:01');
    const [card, box] = [await page.locator('.summary').boundingBox(), await tip.boundingBox()];
    assert.ok(box.x >= card.x && box.x + box.width <= card.x + card.width);
    await hover('.headline');
    assert.equal(await tip.isVisible(), false);
    // the list in the order of the day, the clicked arrow is marked with all its drives
    const rows = page.locator('dialog [data-entry]');
    const entries = () => rows.evaluateAll(els => els.map(el => [el.dataset.entry, el.classList.contains('selected')]));
    const click = async selector => {
        const target = await page.locator(selector).first().boundingBox();
        await page.mouse.click(target.x + target.width / 2, target.y + target.height / 2);
        return entries();
    };
    const order = ['360-up', '388-up', 'sunrise', 'now', '1225-down', 'sunset', '1255-down'];
    const list = await click('.day-drive');
    assert.equal(await tip.isVisible(), false);
    assert.deepEqual(list.map(([key]) => key).sort(), [...order].sort());
    assert.deepEqual(list.filter(([, selected]) => selected).map(([key]) => key), ['360-up', '388-up']);
    const texts = (await rows.allInnerTexts()).map(text => text.replace(/\s+/g, ' '));
    assert.equal(texts[0], 'Wohnbereich Öffnen 06:00');
    assert.ok(texts.includes('Schlafzimmer Schließen 20:25') && texts.includes('Jetzt 12:01'));
    const times = await rows.locator('.value').allInnerTexts();
    assert.deepEqual(times, [...times].sort());
    // the open list is kept up to date
    await page.clock.runFor(61000);
    await page.evaluate(() => window.mock.setValue('info.downTimeLiving', '21:10'));
    const updated = (await rows.allInnerTexts()).join(' ');
    assert.ok(updated.includes('12:02') && updated.includes('21:10') && !updated.includes('20:55'));
    await page.keyboard.press('Escape');
    // with the keyboard nothing is marked
    await action(page, 'sun').focus();
    await page.keyboard.press('Enter');
    assert.equal((await entries()).filter(([, selected]) => selected).length, 0);
    await page.keyboard.press('Escape');
    // stopped: no drives, the times of the sun are not known and at the end
    await page.evaluate(() => window.mock.emit({ states: {}, running: false }));
    assert.deepEqual((await click('.day-now')).map(([key]) => key), ['now', 'sunrise', 'sunset']);
};

tests['overview: summary in all languages'] = async open => {
    const config = makeConfig();
    config.events = config.events.map(event => ({ ...event, enabled: true }));
    const page = await open({ language: 'de', config });
    const headline = page.locator('.headline');
    const setAll = position =>
        page.evaluate(value => {
            for (const name of ['kitchen', 'living_room_left', 'bedroom', 'offline']) {
                window.mock.setEntity(`cover.${name}`, value ? 'open' : 'closed', { current_position: value });
            }
            window.mock.setEntity('cover.simple', value ? 'open' : 'closed', {});
            window.mock.setEntity('number.blind', String(value / 2), {});
            window.mock.setEntity('input_number.dachfenster', String(value), {});
            window.mock.setValue('shutters.autoState.Wohnzimmer_links', 'none');
        }, position);
    await setAll(100);
    await settled(page);
    assert.equal(await headline.innerText(), 'Alle offen');
    await setAll(0);
    await settled(page);
    assert.equal(await headline.innerText(), 'Alle geschlossen');
    // the forms of the languages: 1, 2 and 5
    const expected = {
        en: ['1 open', '2 open', '5 open'], es: ['1 abierta', '2 abiertas', '5 abiertas'], fr: ['1 ouvert', '2 ouverts', '5 ouverts'],
        pl: ['1 otwarta', '2 otwarte', '5 otwartych'], ru: ['1 открыта', '2 открыты', '5 открыто'], uk: ['1 відкрита', '2 відкриті', '5 відкрито'],
        'zh-cn': ['1 个已打开', '2 个已打开', '5 个已打开'],
    };
    for (const [language, forms] of Object.entries(expected)) {
        const other = await open({ language, config });
        const ids = ['cover.kitchen', 'cover.living_room_left', 'cover.bedroom', 'cover.simple', 'cover.offline'];
        await other.evaluate(() => {
            window.mock.setEntity('number.blind', '0', {});
            window.mock.setEntity('input_number.dachfenster', '0', {});
            window.mock.setValue('shutters.autoState.Wohnzimmer_links', 'none');
        });
        for (const [i, count] of [1, 2, 5].entries()) {
            await other.evaluate(([list, n]) => list.forEach((id, k) => window.mock.setEntity(id, k < n ? 'open' : 'closed', { current_position: k < n ? 100 : 0 })), [ids, count]);
            await settled(other);
            assert.equal((await other.locator('.headline span').first().innerText()).replace(',', ''), forms[i], language);
        }
    }
};

tests['overview: alarms are only shown while they are active'] = async open => {
    const page = await open({ language: 'de', config: makeConfig({ alarmRain: 'input_boolean.presence', alarmFrost: 'calendar.feiertage' }) });
    const alarms = page.locator('.chip.alarm');
    // the entity for rain is on, the last shutter but one reports wind
    await page.evaluate(() => window.mock.setValue('shutters.autoState.Dach_fenster', 'wind1'));
    assert.deepEqual(await alarms.allInnerTexts(), ['Windalarm 1', 'Regenalarm']);
    await page.evaluate(() => window.mock.setEntity('input_boolean.presence', 'off', {}));
    await page.evaluate(() => window.mock.setValue('shutters.autoState.Dach_fenster', 'up'));
    await settled(page);
    assert.equal(await alarms.count(), 0);
};

tests['overview: moving shutters can be stopped'] = async open => {
    const page = await open({ language: 'de' });
    const kitchen = tile(page, 'Küche');
    const stop = kitchen.locator('.stop');
    assert.equal(await stop.isVisible(), false);
    await page.evaluate(() => window.mock.setEntity('cover.kitchen', 'closing', { current_position: 60 }));
    await settled(page);
    assert.equal((await kitchen.locator('.shutter-state').innerText()).replaceAll('\u00a0', ' '), 'Schließt … · 60 %');
    await stop.focus();
    await page.keyboard.press('Enter');
    assert.deepEqual(await lastCall(page, 'call_service'), {
        type: 'call_service', domain: 'cover', service: 'stop_cover', target: { entity_id: 'cover.kitchen' },
    });
    await page.evaluate(() => window.mock.setEntity('cover.kitchen', 'open', { current_position: 60 }));
    await settled(page);
    assert.equal(await stop.isVisible(), false);
    // the focus does not get lost with the button
    assert.equal(await focused(page, 'action'), 'details');
    // a cover that cannot stop
    await page.evaluate(() => window.mock.setEntity('cover.simple', 'opening', {}));
    await settled(page);
    assert.equal(await tile(page, 'Einfaches Rollo').locator('.stop').isVisible(), false);
};

tests['overview: cards in balanced columns'] = async open => {
    const areas = Array.from({ length: 20 }, (_, i) => ownArea(i + 1, `Bereich ${i + 1}`));
    const ids = ['living', 'sleep', 'children', ...areas.map(area => area.id)];
    const events = Array.from({ length: 40 }, (_, i) => shutter(`Rollladen ${i + 1}`, 'cover.kitchen', { typeUp: ids[i % 23], typeDown: ids[i % 23] }));
    for (const [width, count] of [[390, 1], [1100, 2], [1700, 3]]) {
        const page = await open({ width, narrow: width < 870, config: makeConfig({ areas, events }) });
        await settled(page);
        const heights = await page.locator('.cards').evaluateAll(els => els.map(el => el.offsetHeight));
        assert.equal(heights.length, count);
        assert.ok(Math.max(...heights) - Math.min(...heights) < 260, heights.join());
        assert.equal(await page.locator('.shutter').count(), 40);
        // the order of the areas stays the same in the document
        assert.deepEqual(await page.locator('.section[data-area]').evaluateAll(els => els.map(el => el.dataset.area)), ids);
    }
    // more columns without a new page
    const page = await open({ width: 1700, config: makeConfig({ areas, events }) });
    await page.setViewportSize({ width: 500, height: 900 });
    await settled(page);
    assert.equal(await page.locator('.cards').count(), 1);
    const single = await open({ width: 1700, config: makeConfig({ events: events.slice(0, 1) }) });
    assert.equal(await single.locator('.headline').innerText(), '1 open');
};

tests['overview: a pending level is sent when the panel is closed'] = async open => {
    const page = await open();
    await tile(page, 'Küche').locator('.slider').focus();
    await page.keyboard.press('ArrowRight');
    await page.evaluate(() => window.mock.panel.remove());
    assert.equal((await calls(page, 'shuttercontrol/drive')).length, 1);
    assert.equal(await page.evaluate(() => window.mock.listeners.size), 0);
};

tests['overview: no shutters'] = async open => {
    const page = await open({ config: makeConfig({ events: [] }) });
    assert.match(await page.locator('.overview .empty').innerText(), /No devices yet/);
    assert.equal(await page.locator('.sections').isVisible(), false);
    await action(page, 'goto-shutters').click();
    await action(page, 'add-first').waitFor();
};

for (const name of ['areas', 'settings']) {
    tests[`settings: ${name} has every field of the adapter`] = async open => {
        const page = await open({ config: makeConfig({ publicHolidays: true, schoolfree: true, LateAllDown: true, currentShutterState: true }) });
        await openSettings(page, name);
        const sections = await page.locator('details:visible').evaluateAll(els =>
            els.map(el => ({ id: el.dataset.section, title: el.querySelector('.expansion-title').textContent, attrs: [...el.querySelectorAll('[data-attr]')].map(c => c.dataset.attr) })),
        );
        const attrs = sections.flatMap(s => s.attrs);
        assert.equal(new Set(attrs).size, attrs.length);
        const added = name === 'areas'
            ? ['nameLiving', 'nameSleep', 'nameChildren', 'iconLiving', 'iconSleep', 'iconChildren', ...AREAS.flatMap(token => [`W_shutterDown${token}Min`, `WE_shutterDown${token}Min`])]
            : ['lightsensorUpMax', 'pauseEntity', 'pauseCatchUp', 'catchUp', 'logbook', 'publicHolInstanceTomorrow', 'publicHolInvert', 'schoolfreeInstanceTomorrow', '_position', '_lightsensorApply'];
        assert.deepEqual([...attrs].sort(), [...itemsOf(name).map(i => i.attr), ...added].sort());
        if (name === 'areas') {
            assert.deepEqual(sections.map(s => [s.id, s.title]), [['living', 'Living area'], ['sleep', 'Sleeping area'], ['children', "Children's area"]]);
            // every setting is on the card of its area
            for (const { id, attrs: own } of sections) {
                assert.ok(own.every(attr => attr.toLowerCase().includes(id)), id);
            }
        } else {
            // the cards of the adapter, only the position has a card of its own
            for (const section of original.extra) {
                const { title, attrs: own } = sections.find(s => s.id === section.id);
                assert.equal(title, texts.en[section.label]);
                for (const item of section.items.filter(i => !/^_coord/.test(i.attr) && !areaSetting(i.attr))) {
                    assert.ok(own.includes(item.attr), item.attr);
                }
            }
            assert.deepEqual(sections.at(-1).attrs, ['latitude', 'longitude', '_position']);
        }
        for (const item of itemsOf(name)) {
            const field = cell(page, item.attr);
            const area = areaSetting(item.attr);
            assert.equal(await field.locator('label').first().textContent(), area ? AREA_LABELS[area[1]] : texts.en[item.label], item.attr);
            const input = field.locator('input, select, .picker');
            const type = await input.evaluate(el => el.type);
            const expected = { select: 'select-one', timePicker: 'time', number: 'number', checkbox: 'checkbox', text: 'text', coordinate: 'text', objectId: 'button', instance: 'button' };
            assert.equal(type, expected[item.type], item.attr);
            assert.equal((await field.locator('.unit').allInnerTexts()).join(), item.unit || UNITS[item.attr] || '', item.attr);
            if (item.options) {
                const labels = area ? ['Fixed times', 'Sunrise and sunset', 'Golden hour'] : item.options.map(o => texts.en[o.label]);
                // the adapter has no area without drive times
                const added = area ? [[item.attr.replace('Automatic', 'SunProtect'), 'Only sun protection (no drive times)']] : [];
                assert.deepEqual(await optionTexts(input), [...item.options.map((o, i) => [String(o.value), labels[i]]), ...added]);
            }
        }
    };

    tests[`settings: ${name} round trip with the right types`] = async open => {
        const before = makeConfig({ schoolfree: true, LateAllDown: true, currentShutterState: true });
        const page = await open({ config: before });
        await openSettings(page, name);
        const expected = {};
        const extra = name === 'settings' ? [{ attr: 'publicHolInstanceTomorrow', type: 'objectId' }, { attr: 'schoolfreeInstanceTomorrow', type: 'objectId' }, { attr: 'publicHolInvert', type: 'checkbox' }] : [];
        for (const item of [...itemsOf(name), ...extra].filter(i => i.attr !== 'schoolfreeDP')) {
            const input = cell(page, item.attr).locator('input, select');
            const old = defaults[item.attr];
            if (item.type === 'checkbox') {
                // the switches that show other fields are tested separately
                if (['publicHolidays', 'schoolfree', 'LateAllDown', 'currentShutterState'].includes(item.attr)) {
                    continue;
                }
                await input.click();
                expected[item.attr] = !old;
            } else if (item.type === 'number') {
                await fill(input, item.step ? '12.5' : '42');
                expected[item.attr] = item.step ? 12.5 : 42;
            } else if (item.type === 'timePicker') {
                await fill(input, '07:05');
                expected[item.attr] = '07:05';
            } else if (item.type === 'text') {
                await fill(input, '15.04.');
                expected[item.attr] = '15.04.';
            } else if (item.type === 'coordinate') {
                await fill(input, '48,1');
                expected[item.attr] = '48,1';
            } else if (item.type === 'select') {
                const value = item.options.map(o => o.value).find(v => v !== old && !/Time$/.test(v));
                await input.selectOption(String(value));
                expected[item.attr] = value;
            } else {
                await pick(page, cell(page, item.attr), 'input_boolean.presence');
                expected[item.attr] = 'input_boolean.presence';
            }
        }
        const saved = await save(page);
        for (const [attr, value] of Object.entries(expected)) {
            assert.strictEqual(saved[attr], value, attr);
        }
        // everything else is unchanged
        for (const attr of Object.keys(saved).filter(a => !(a in expected))) {
            assert.deepEqual(saved[attr], before[attr], attr);
        }
    };
}

tests['settings: visibility rules of the adapter'] = async open => {
    const page = await open();
    for (const name of ['areas', 'settings']) {
        await openSettings(page, name);
        const check = async () => {
            const data = await draft(page);
            for (const item of itemsOf(name)) {
                assert.equal(await cell(page, item.attr).isVisible(), !isHidden(item, data), `${item.attr}: ${item.hidden}`);
            }
        };
        await check();
        if (name === 'areas') {
            for (const area of ['living', 'sleep', 'children']) {
                for (const mode of ['Time', 'GoldenHour', 'SunriseSunset', 'Time']) {
                    await cell(page, `${area}Automatic`).locator('select').selectOption(`${area}${mode}`);
                    await check();
                }
            }
            // with fixed times there is one time to open and one to close
            assert.deepEqual(await page.locator('[data-section="living"] .time-label:visible').allInnerTexts(), ['Open', 'Close']);
        } else {
            for (const attr of ['publicHolidays', 'schoolfree', 'LateAllDown', 'currentShutterState']) {
                await cell(page, attr).locator('input').click();
                await check();
            }
            assert.equal(await cell(page, 'publicHolInvert').isVisible(), false);
            assert.equal(await cell(page, 'schoolfreeInstanceTomorrow').isVisible(), true);
        }
    }
};

tests['settings: checks prevent saving'] = async open => {
    const page = await open({ language: 'de' });
    const attempt = async (attr, value, message) => {
        await openSettings(page, 'settings');
        const input = cell(page, attr).locator('input');
        const old = await input.inputValue();
        await fill(input, value);
        assert.equal(await cell(page, attr).locator('.help').first().innerText(), message);
        assert.equal(await input.getAttribute('aria-invalid'), 'true');
        const count = (await calls(page, 'shuttercontrol/config/save')).length;
        // the card is closed and another page is shown
        await page.locator('details:visible').evaluateAll(els => els.forEach(el => (el.open = false)));
        await goto(page, 'overview');
        await page.evaluate(() => (window.toasts = []));
        await action(page, 'save').click();
        // leads to the field
        assert.equal(await focused(page, 'attr'), attr);
        assert.ok(await input.isVisible());
        // the panel itself must not scroll, the toolbar would not be visible
        assert.equal(await page.evaluate(() => window.mock.panel.shadowRoot.querySelector('.app').scrollTop), 0);
        assert.ok((await lastToast(page)).endsWith(`: ${message.replace(/imum: /, 'imum ')}`));
        assert.equal((await calls(page, 'shuttercontrol/config/save')).length, count);
        assert.equal(await page.locator('.main [data-tab="settings"] .badge').innerText(), '1');
        await fill(input, old);
        assert.equal(await isDirty(page), false);
    };
    await attempt('SummerStart', '1.3.', 'Format: TT.MM.');
    await attempt('XMasEnd', '45.01.', 'Format: TT.MM.');
    await attempt('lightsensorDownTime', '', 'Format: HH:MM');
    await attempt('astroDelayUp', '', 'Ungültige Zahl');
    await attempt('alarmRainLevel', '-1', 'Erlaubtes Minimum: 0');
    await attempt('noGoTime', '-1', 'Erlaubtes Minimum: 0');
    await attempt('latitude', '95', 'Ungültiger Wert');
    // an invalid value of a hidden field must not block the user
    await openSettings(page, 'settings');
    await cell(page, 'LateAllDown').locator('input').click();
    await fill(cell(page, 'LateAllDownTime').locator('input'), '');
    await cell(page, 'LateAllDown').locator('input').click();
    assert.equal((await save(page)).LateAllDownTime, '22:15');
};

tests['settings: invalid entity of an older configuration'] = async open => {
    const page = await open({ language: 'de', config: makeConfig({ alarmRain: 'hm-rpc.0.X.STATE' }) });
    await openSettings(page, 'settings');
    await cell(page, 'satIsWeek').locator('input').click();
    await action(page, 'save').click();
    assert.equal(await focused(page, 'attr'), 'alarmRain');
    assert.equal(await cell(page, 'alarmRain').locator('.help').innerText(), 'Das ist keine gültige Entitäts-ID');
    assert.equal((await calls(page, 'shuttercontrol/config/save')).length, 0);
    await cell(page, 'alarmRain').locator('.clear').click();
    assert.equal((await save(page)).alarmRain, '');
};

tests['settings: position and brightness for all shutters'] = async open => {
    const page = await open();
    await openSettings(page, 'settings');
    assert.equal(await cell(page, 'latitude').locator('input').getAttribute('placeholder'), '52.52');
    await action(page, 'ha-position').click();
    assert.equal(await cell(page, 'longitude').locator('input').inputValue(), '13.4');
    await fill(cell(page, 'lightsensorDown').locator('input'), '321');
    await action(page, 'brightness-apply').click();
    assert.match(await page.locator('dialog .dialog-text').innerText(), /all devices \(7\) are set to 321 lux \(down\) and 500 lux/);
    await page.locator('dialog .btn.filled').click();
    assert.match(await cell(page, '_lightsensorApply').innerText(), /Devices changed: 7/);
    const saved = await save(page);
    assert.deepEqual([saved.latitude, saved.longitude], [52.52, 13.4]);
    assert.ok(saved.events.every(e => e.lightValueDown === '321' && e.lightValueUp === '500'));
    assert.equal((await cell(page, '_lightsensorApply').innerText()).includes('changed'), false);
};

tests['shutters: add, copy, move, delete, enable, names'] = async open => {
    const page = await open({ config: makeConfig({ events: [], lightsensorDown: 333 }) });
    await goto(page, 'shutters');
    assert.match(await page.locator('.shutters .empty').innerText(), /No devices yet/);
    // add opens the settings with the selection, the name of the entity becomes the name of the shutter
    await addManually(page, 'add-first');
    const ids = await page.locator('dialog .entity-item').evaluateAll(els => els.map(e => e.dataset.entity));
    assert.ok(ids.every(id => /^(cover|number|input_number)\./.test(id)) && ids.length === 7, ids.join());
    await page.locator('dialog input[type="search"]').fill('küche');
    await page.keyboard.press('Enter');
    let events = (await draft(page)).events;
    assert.deepEqual(events[0], { ...newShutter, shutterName: 'Küche', name: 'cover.kitchen', lightValueDown: '333' });
    assert.equal(await page.locator('.editor .title').innerText(), 'Küche');
    assert.equal(await cell(page, 'shutterName').locator('input').inputValue(), 'Küche');
    await closeEditor(page);
    // cancel: the shutter stays without entity, like in the adapter
    await addManually(page);
    await page.keyboard.press('Escape');
    events = (await draft(page)).events;
    assert.deepEqual([events[1].shutterName, events[1].name], ['Device2', '']);
    assert.equal(await cell(page, 'name').locator('.help').innerText(), 'Please select an entity');
    // the browser goes back to the list
    await page.goBack();
    await page.locator('.editor').waitFor({ state: 'detached' });
    assert.equal(await focused(page, 'index'), '1');
    assert.match(await row(page, 1).innerText(), /Please select an entity/);
    // the copy is opened to change the name
    await rowAction(page, row(page, 0), 'copy');
    assert.equal(await focused(page, 'attr'), 'shutterName');
    await closeEditor(page);
    events = (await draft(page)).events;
    assert.deepEqual(events.map(e => e.shutterName), ['Küche', 'Küche (copy)', 'Device2']);
    assert.equal(events[1].name, 'cover.kitchen');
    assert.equal(await rowAction(page, row(page, 0), 'up'), false);
    assert.equal(await rowAction(page, row(page, 2), 'down'), false);
    assert.equal(await rowAction(page, row(page, 2), 'up'), true);
    assert.equal(await focused(page, 'index'), '1');
    await rowAction(page, row(page, 1), 'up');
    await rowAction(page, row(page, 0), 'down');
    assert.deepEqual((await draft(page)).events.map(e => e.shutterName), ['Küche', 'Device2', 'Küche (copy)']);
    await row(page, 1).locator('.switch').click();
    assert.equal((await draft(page)).events[1].enabled, false);
    // names: empty, duplicate, same device name
    const nameField = cell(page, 'shutterName');
    await openEditor(page, 2);
    for (const [text, message] of [['', 'name must not be empty'], ['Küche', 'used more than once'], ['Device2', 'used more than once']]) {
        await nameField.locator('input').fill(text);
        assert.match(await nameField.locator('.help').innerText(), new RegExp(message));
    }
    await nameField.locator('input').fill('a b');
    await closeEditor(page);
    await openEditor(page, 1);
    await nameField.locator('input').fill('a.b');
    assert.match(await nameField.locator('.help').innerText(), /too similar/);
    await closeEditor(page);
    assert.match(await row(page, 2).innerText(), /too similar/);
    await action(page, 'save').click();
    assert.equal(await focused(page, 'attr'), 'shutterName');
    assert.equal((await calls(page, 'shuttercontrol/config/save')).length, 0);
    await closeEditor(page);
    await rowAction(page, row(page, 1), 'delete');
    assert.match(await page.locator('dialog .dialog-text').innerText(), /delete the shutter "a.b"/);
    await page.locator('dialog .btn:not(.danger)').click();
    assert.equal((await draft(page)).events.length, 3);
    // the same in the settings of the shutter
    await openEditor(page, 1);
    await rowAction(page, page.locator('.editor'), 'delete');
    await page.locator('dialog .btn.danger').click();
    await page.locator('.editor').waitFor({ state: 'detached' });
    const saved = await save(page);
    assert.deepEqual(saved.events.map(e => e.shutterName), ['Küche', 'a b']);
    // the overview shows the saved shutters
    await goto(page, 'overview');
    assert.equal(await page.locator('.shutter').count(), 2);
    assert.doesNotMatch(await page.locator('.headline').innerText(), /disabled/);
};

tests['wizard: all steps with the default values'] = async open => {
    const page = await open({ config: makeConfig({ events: [] }) });
    await goto(page, 'shutters');
    await action(page, 'add-first').click();
    assert.equal(await wizardStep(page), 'start');
    assert.equal(await page.locator('.fabs').isVisible(), false);
    await action(page, 'wizard-start').click();
    assert.equal(await wizardStep(page), 'device');
    // nothing is reported before the user wants to continue
    assert.equal(await page.locator('.wizard .help.error').count(), 0);
    await next(page);
    assert.equal(await wizardStep(page), 'device');
    assert.equal(await cell(page, 'name').locator('.help').innerText(), 'Please select an entity');
    assert.equal(await focused(page, 'attr'), 'name');
    await choose(page, 'cover.kitchen');
    assert.equal(await cell(page, 'shutterName').locator('input').inputValue(), 'Küche');
    for (const step of ['open', 'close', 'window', 'sun', 'extras', 'alarms', 'summary']) {
        await next(page);
        assert.equal(await wizardStep(page), step);
    }
    // nothing is changed before the end
    assert.deepEqual((await draft(page)).events, []);
    assert.equal(await page.locator('.summary-row').count(), 7);
    await action(page, 'wizard-finish').click();
    await action(page, 'wizard-close').waitFor();
    const { config } = await lastCall(page, 'shuttercontrol/config/save');
    // without sun protection as long as the user does not choose one
    const { lightsensorDown, lightsensorUp } = defaults;
    assert.deepEqual(config.events, [
        { ...newShutter, shutterName: 'Küche', name: 'cover.kitchen', type: 'off', lightValueDown: String(lightsensorDown), lightValueUp: String(lightsensorUp) },
    ]);
    await action(page, 'wizard-close').click();
    await page.locator('.wizard').waitFor({ state: 'detached' });
    assert.equal(await selectedTab(page), 'overview');
    assert.equal(await isDirty(page), false);
    assert.equal(await page.evaluate(() => history.state?.shuttercontrol), undefined);
};

tests['wizard: every setting of a shutter can be reached'] = async open => {
    const page = await open();
    await goto(page, 'shutters');
    await action(page, 'add').click();
    await action(page, 'wizard-start').click();
    const seen = new Set(['typeUp', 'typeDown', 'type', 'deviceType']);
    const collect = async () => {
        for (const attr of await page.locator('.wizard [data-attr]').evaluateAll(els => els.filter(el => !el.hidden).map(el => el.dataset.attr))) {
            seen.add(attr);
        }
    };
    await pick(page, cell(page, 'name'), 'cover.simple');
    await fill(cell(page, 'shutterName').locator('input'), 'New');
    await collect();
    await next(page);
    await choose(page, 'lightsensor');
    await collect();
    await next(page);
    await choose(page, 'lightsensor');
    await collect();
    await choose(page, 'elevation');
    await collect();
    await next(page);
    await choose(page, 'window');
    await pick(page, cell(page, 'triggerID'), 'sensor.handle');
    await cell(page, 'triggerStateTilted').locator('select').selectOption('tilted');
    await collect();
    // a contact with the state "tilted" needs no second one
    assert.equal(await cell(page, 'triggerIDTilted').isVisible(), false);
    await cell(page, 'triggerStateTilted').locator('select').selectOption('none');
    await pick(page, cell(page, 'triggerIDTilted'), 'binary_sensor.kitchen_window');
    await collect();
    await next(page);
    await choose(page, 'in- & outside temperature and direction');
    await pick(page, cell(page, 'outsideTempSensor'), 'sensor.outside');
    await pick(page, cell(page, 'tempSensor'), 'sensor.inside');
    await pick(page, cell(page, 'lightSensor'), 'sensor.lux');
    await page.locator('.wizard details').evaluateAll(els => els.forEach(el => (el.open = true)));
    await cell(page, 'heatProtection').locator('input').check();
    await cell(page, 'KeepSunProtect').locator('input').uncheck();
    await collect();
    await next(page);
    await cell(page, 'betweenPosition').locator('input').check();
    await collect();
    await next(page);
    for (const value of await page.locator('.choice').evaluateAll(els => els.map(el => el.dataset.value))) {
        seen.add(value);
    }
    // the settings of an awning and of a blind have a test of their own
    assert.deepEqual(Object.keys(await wizardShutter(page)).filter(attr => !seen.has(attr) && attr !== 'id' && !/^(awning|blind)/.test(attr)), []);
};

tests['wizard: areas, positions and behavior of a door'] = async open => {
    const page = await open({ config: makeConfig({ areas: [ownArea(1, 'Office')] }) });
    await goto(page, 'shutters');
    await action(page, 'add').click();
    await action(page, 'wizard-start').click();
    await pick(page, cell(page, 'name'), 'number.blind');
    // the range of the number, all other positions follow
    let s = await wizardShutter(page);
    assert.deepEqual([s.heightUp, s.heightDown, s.heightDownSun, s.triggerDrive, s.betweenPositionLevel, s.XmasLevel], ['50', '0', '15', '50', '25', '0']);
    await fill(cell(page, 'shutterName').locator('input'), 'Küche');
    await next(page);
    assert.match(await cell(page, 'shutterName').locator('.help').innerText(), /more than once/);
    await fill(cell(page, 'shutterName').locator('input'), 'New');
    await page.keyboard.press('Enter');
    assert.equal(await wizardStep(page), 'open');
    await choose(page, 'area1');
    await cell(page, '_auto').locator('input').check();
    assert.equal((await wizardShutter(page)).typeUp, 'area1-auto');
    await choose(page, 'living');
    assert.equal((await wizardShutter(page)).typeUp, 'living-auto');
    await choose(page, 'sunrise');
    assert.equal(await cell(page, '_auto').isVisible(), false);
    await choose(page, 'area1');
    assert.equal((await wizardShutter(page)).typeUp, 'area1');
    // an inverted device, the input is empty in between
    await cell(page, 'heightUp').locator('input').fill('');
    await fill(cell(page, 'heightUp').locator('input'), '0');
    await next(page);
    await fill(cell(page, 'heightDown').locator('input'), '100');
    s = await wizardShutter(page);
    assert.deepEqual([s.heightDownSun, s.triggerDrive, s.triggerDriveTildet, s.XmasLevel], ['70', '0', '50', '100']);
    await next(page);
    await choose(page, 'door');
    await next(page);
    assert.equal(await focused(page, 'attr'), 'triggerID');
    await pick(page, cell(page, 'triggerID'), 'binary_sensor.kitchen_window');
    s = await wizardShutter(page);
    assert.deepEqual([s.triggerState, s.triggerChange, s.autoDrive, s.trigDelyDown], ['off', 'upDown', 'onlyUp', '30']);
    assert.equal(await cell(page, 'triggerChange').locator('select').inputValue(), 'upDown');
    await choose(page, 'window');
    s = await wizardShutter(page);
    assert.deepEqual([s.triggerID, s.triggerChange, s.autoDrive, s.trigDelyDown], ['binary_sensor.kitchen_window', 'off', 'off', '0']);
    await choose(page, 'none');
    s = await wizardShutter(page);
    assert.deepEqual([s.triggerID, s.triggerState], ['', 'none']);
    assert.equal(await cell(page, 'triggerID').count(), 0);
};

tests['wizard: sun protection'] = async open => {
    const page = await open();
    await goto(page, 'shutters');
    await action(page, 'add').click();
    await action(page, 'wizard-start').click();
    await pick(page, cell(page, 'name'), 'cover.simple');
    await fill(cell(page, 'shutterName').locator('input'), 'New');
    for (let i = 0; i < 4; i++) {
        await next(page);
    }
    assert.equal(await wizardStep(page), 'sun');
    const visible = () => page.locator('.wizard [data-attr]:visible').evaluateAll(els => els.map(el => el.dataset.attr));
    assert.deepEqual(await visible(), []);
    await choose(page, 'only direction');
    assert.deepEqual(await visible(), ['direction', 'directionRange', 'heightDownSun', 'KeepSunProtect']);
    await page.locator('[data-angle="225"]').click();
    assert.equal(await cell(page, 'direction').locator('input').inputValue(), '225');
    assert.equal(await page.locator('[data-angle="225"]').getAttribute('aria-pressed'), 'true');
    await fill(cell(page, 'direction').locator('input'), '200');
    assert.equal(await page.locator('.compass-value').innerText(), '200°');
    assert.equal(await page.locator('[aria-pressed="true"]').count(), 0);
    await choose(page, 'outside temperature and direction');
    await next(page);
    assert.equal(await focused(page, 'attr'), 'outsideTempSensor');
    await pick(page, cell(page, 'outsideTempSensor'), 'sensor.outside');
    await pick(page, cell(page, 'lightSensor'), 'sensor.lux');
    assert.equal(await cell(page, 'valueLight').locator('input').inputValue(), '20000');
    // a value that is hidden again does not prevent saving
    await fill(cell(page, 'heightDownSun').locator('input'), '-5');
    await choose(page, 'off');
    for (let i = 0; i < 3; i++) {
        await next(page);
    }
    await action(page, 'wizard-finish').click();
    await action(page, 'wizard-another').waitFor();
    const event = (await lastCall(page, 'shuttercontrol/config/save')).config.events.at(-1);
    assert.deepEqual([event.type, event.heightDownSun, event.direction], ['off', '30', '200']);
    await action(page, 'wizard-another').click();
    await action(page, 'wizard-start').waitFor();
    assert.equal(await page.evaluate(() => history.state.depth), 1);
};

tests['wizard: back, summary, cancel'] = async open => {
    const page = await open();
    const length = await page.evaluate(() => history.length);
    await goto(page, 'shutters');
    await action(page, 'add').click();
    await action(page, 'wizard-start').click();
    await pick(page, cell(page, 'name'), 'cover.simple');
    await fill(cell(page, 'shutterName').locator('input'), 'New');
    await next(page);
    await next(page);
    await page.goBack();
    assert.equal(await wizardStep(page), 'open');
    await action(page, 'wizard-back').click();
    await page.locator('[data-step="device"]').waitFor();
    assert.equal(await cell(page, 'shutterName').locator('input').inputValue(), 'New');
    // steps that were already shown can be selected
    assert.equal(await page.locator('[data-goto="window"]').isDisabled(), true);
    await page.locator('[data-goto="close"]').click();
    assert.equal(await wizardStep(page), 'close');
    for (let i = 0; i < 5; i++) {
        await next(page);
    }
    assert.equal(await wizardStep(page), 'summary');
    await page.locator('[data-edit="alarms"]').click();
    assert.match(await page.locator('.choice').first().innerText(), /No entity is selected/);
    await choose(page, 'enableAlarmWind1');
    assert.match(await action(page, 'wizard-next').innerText(), /summary/i);
    await next(page);
    assert.match(await page.locator('[data-edit="alarms"]').innerText(), /wind/i);
    // cancel asks, because something was entered
    await action(page, 'wizard-cancel').click();
    await page.locator('dialog .btn').first().click();
    assert.equal(await wizardStep(page), 'summary');
    await action(page, 'wizard-cancel').click();
    await page.locator('dialog .filled').click();
    await page.locator('.wizard').waitFor({ state: 'detached' });
    assert.equal(await isDirty(page), false);
    assert.equal((await draft(page)).events.length, 7);
    assert.equal(await page.evaluate(() => history.state?.shuttercontrol), undefined);
    assert.ok((await page.evaluate(() => history.length)) > length);
    // nothing entered: no question; the settings replace the assistant in the history
    await action(page, 'add').click();
    await action(page, 'wizard-cancel').click();
    await page.locator('.wizard').waitFor({ state: 'detached' });
    await addManually(page);
    await page.keyboard.press('Escape');
    await page.goBack();
    await page.locator('.editor').waitFor({ state: 'detached' });
    assert.equal(await page.locator('.wizard').count(), 0);
};

tests['wizard: survives a change of the page and problems when saving'] = async open => {
    const page = await open();
    await goto(page, 'shutters');
    await action(page, 'add').click();
    await action(page, 'wizard-start').click();
    await pick(page, cell(page, 'name'), 'cover.simple');
    await fill(cell(page, 'shutterName').locator('input'), 'New');
    await next(page);
    await page.evaluate(() => {
        history.pushState(null, '');
        const old = window.mock.panel;
        const panel = document.createElement('shuttercontrol-panel');
        old.replaceWith(panel);
        window.mock.panel = panel;
        panel.hass = old.hass;
    });
    await page.locator('[data-step="open"]').waitFor();
    assert.match(await lastToast(page), /restored/);
    // there is no entry of the step before, "back" must not close the assistant
    await page.goBack();
    await page.locator('[data-step="device"]').waitFor();
    assert.equal(await cell(page, 'shutterName').locator('input').inputValue(), 'New');
    for (let i = 0; i < 7; i++) {
        await next(page);
    }
    await page.evaluate(() => (window.mock.fail['shuttercontrol/config/save'] = 'broken'));
    await action(page, 'wizard-finish').click();
    await page.locator('.wizard').waitFor({ state: 'detached' });
    assert.match(await lastToast(page), /broken/);
    assert.equal(await selectedTab(page), 'shutters');
    assert.equal(await isDirty(page), true);
    assert.equal((await draft(page)).events.at(-1).shutterName, 'New');
};

tests['wizard: another shutter prevents saving'] = async open => {
    const page = await open();
    await openEditor(page, 0);
    await fill(cell(page, 'shutterName').locator('input'), '');
    await closeEditor(page);
    await action(page, 'add').click();
    await action(page, 'wizard-start').click();
    await pick(page, cell(page, 'name'), 'cover.simple');
    await fill(cell(page, 'shutterName').locator('input'), 'New');
    for (let i = 0; i < 7; i++) {
        await next(page);
    }
    await action(page, 'wizard-finish').click();
    await page.locator('.editor').waitFor();
    assert.equal(await focused(page, 'attr'), 'shutterName');
    assert.equal((await draft(page)).events.length, 8);
    await closeEditor(page);
    assert.equal(await selectedTab(page), 'shutters');
    // the user knows that the new shutter is not lost
    assert.match(await page.evaluate(() => window.toasts.at(-1).message), /^"New" was added but is not saved yet\. #1 – Name: /);
};

tests['wizard: settings that appear with a choice are shown'] = async open => {
    const page = await open({ width: 390, height: 700, narrow: true });
    await openWizard(page);
    for (let i = 0; i < 4; i++) {
        await next(page);
    }
    const more = page.locator('.wizard-more');
    await more.waitFor();
    await choose(page, 'outside temperature and direction');
    const visible = selector =>
        page.evaluate(sel => {
            const root = window.mock.panel.shadowRoot;
            const area = root.querySelector('.wizard .content').getBoundingClientRect();
            const { top, bottom } = root.querySelector(sel).getBoundingClientRect();
            return top >= area.top && top < area.bottom - 40 && bottom > area.top;
        }, selector);
    await page.waitForTimeout(700);
    assert.equal(await visible('.wizard .compass'), true);
    assert.equal(await visible('.choice[data-value="outside temperature and direction"]'), true);
    await page.locator('.wizard .content').evaluate(el => (el.scrollTop = el.scrollHeight));
    await more.waitFor({ state: 'hidden' });
};

/** Opens the assistant with a selected entity */
async function openWizard(page, entity = 'cover.simple', name = 'New') {
    await goto(page, 'shutters');
    await action(page, 'add').click();
    await action(page, 'wizard-start').click();
    await pick(page, cell(page, 'name'), entity);
    await fill(cell(page, 'shutterName').locator('input'), name);
}

tests['wizard: the chosen values are saved, also other changes'] = async open => {
    const page = await open({ config: makeConfig({ areas: [ownArea(1, 'Office')], alarmWind1: 'input_boolean.presence' }) });
    await openEditor(page, 1);
    await cell(page, 'enabled').locator('input').uncheck();
    await closeEditor(page);
    await openWizard(page);
    await next(page);
    await choose(page, 'area1');
    await next(page);
    await choose(page, 'living');
    await cell(page, '_auto').locator('input').check();
    await next(page);
    await choose(page, 'door');
    await pick(page, cell(page, 'triggerID'), 'binary_sensor.kitchen_window');
    await next(page);
    await choose(page, 'only direction');
    await page.locator('[data-angle="180"]').click();
    await next(page);
    await cell(page, 'inSummerNotDown').locator('input').check();
    await next(page);
    assert.match(await page.locator('.choice[data-value="enableAlarmWind1"]').innerText(), /%/);
    await choose(page, 'enableAlarmWind1');
    await next(page);
    await action(page, 'wizard-finish').dblclick();
    await action(page, 'wizard-close').waitFor();
    assert.equal((await calls(page, 'shuttercontrol/config/save')).length, 1);
    const { events } = (await lastCall(page, 'shuttercontrol/config/save')).config;
    assert.equal(events.length, 8);
    assert.equal(events[1].enabled, false);
    const { lightsensorDown, lightsensorUp } = defaults;
    assert.deepEqual(events[7], {
        ...newShutter,
        shutterName: 'New',
        name: 'cover.simple',
        typeUp: 'area1',
        typeDown: 'living-auto',
        triggerID: 'binary_sensor.kitchen_window',
        triggerState: 'off',
        triggerChange: 'upDown',
        autoDrive: 'onlyUp',
        trigDelyDown: '30',
        type: 'only direction',
        direction: '180',
        inSummerNotDown: true,
        enableAlarmWind1: true,
        lightValueDown: String(lightsensorDown),
        lightValueUp: String(lightsensorUp),
    });
    // "back" on the last page closes the assistant
    await page.goBack();
    await page.locator('.wizard').waitFor({ state: 'detached' });
    assert.equal(await page.evaluate(() => history.state?.shuttercontrol), undefined);
};

tests['wizard: a problem that appears at the end leads to its step'] = async open => {
    const page = await open({ config: makeConfig({ areas: [ownArea(1, 'Office')] }) });
    await openWizard(page);
    await next(page);
    await choose(page, 'area1');
    for (let i = 0; i < 6; i++) {
        await next(page);
    }
    await page.evaluate(() => window.mock.panel.store.set('areas', []));
    await action(page, 'wizard-finish').click();
    assert.equal(await wizardStep(page), 'open');
    // the area does not exist any more, so something else has to be selected
    await next(page);
    assert.equal(await wizardStep(page), 'open');
    await choose(page, 'sunrise');
    await next(page);
    await page.evaluate(() => window.mock.panel.store.updateShutter(0, { shutterName: 'New' }));
    await action(page, 'wizard-finish').click();
    assert.equal(await wizardStep(page), 'device');
    assert.equal(await focused(page, 'attr'), 'shutterName');
};

tests['wizard: suggestions, units and own values'] = async open => {
    const page = await open();
    await page.evaluate(() => {
        const { panel } = window.mock;
        const add = (id, device_class) => window.mock.setEntity(id, 'open', { friendly_name: id, device_class, supported_features: 15 });
        add('cover.garage', 'garage');
        for (let i = 10; i < 25; i++) {
            add(`cover.new_${i}`, 'shutter');
        }
        window.mock.setEntity('sensor.klx', '7', { friendly_name: 'Sun', device_class: 'illuminance', unit_of_measurement: 'klx' });
        panel.hass = { ...panel.hass, config: { ...panel.hass.config, unit_system: { temperature: '°F' } } };
    });
    await goto(page, 'shutters');
    await action(page, 'add').click();
    await action(page, 'wizard-start').click();
    const ids = await page.locator('.choices').first().locator('.choice').evaluateAll(els => els.map(el => el.dataset.value));
    assert.deepEqual(ids, Array.from({ length: 12 }, (_, i) => `cover.new_${i + 10}`));
    await choose(page, 'cover.new_10');
    for (let i = 0; i < 4; i++) {
        await next(page);
    }
    await choose(page, 'outside temperature and direction');
    assert.equal(await cell(page, 'tempOutside').locator('input').inputValue(), '73');
    await pick(page, cell(page, 'lightSensor'), 'sensor.klx');
    assert.equal(await cell(page, 'valueLight').locator('input').inputValue(), '15');
    await fill(cell(page, 'valueLight').locator('input'), '9000');
    await pick(page, cell(page, 'lightSensor'), 'sensor.lux');
    assert.equal(await cell(page, 'valueLight').locator('input').inputValue(), '9000');
};

tests['wizard: quick clicks, missing entities and changes while saving'] = async open => {
    const page = await open();
    await openWizard(page, 'number.blind');
    // the range follows the entity, also if it is removed in between
    await cell(page, 'name').locator('.clear').click();
    await pick(page, cell(page, 'name'), 'cover.simple');
    const s = await wizardShutter(page);
    assert.deepEqual([s.heightUp, s.heightDownSun], ['100', '30']);
    await fill(cell(page, 'shutterName').locator('input'), 'New');
    await action(page, 'wizard-next').dblclick();
    assert.equal(await wizardStep(page), 'open');
    for (let i = 0; i < 5; i++) {
        await next(page);
    }
    await action(page, 'wizard-next').dblclick();
    assert.equal(await wizardStep(page), 'summary');
    // "back" does not check the step, but the summary does
    await page.locator('[data-edit="sun"]').click();
    await choose(page, 'outside temperature and direction');
    await action(page, 'wizard-back').click();
    await page.locator('[data-step="summary"]').waitFor();
    assert.match(await page.locator('[data-edit="sun"]').innerText(), /Please select an entity/);
    await action(page, 'wizard-finish').click();
    assert.equal(await wizardStep(page), 'sun');
    assert.equal(await focused(page, 'attr'), 'outsideTempSensor');
    await pick(page, cell(page, 'outsideTempSensor'), 'sensor.outside');
    await next(page);
    // nothing can be changed or canceled while the configuration is saved
    await page.evaluate(() => {
        const { panel } = window.mock;
        const { callWS } = panel.hass;
        panel.hass = { ...panel.hass, callWS: async message => (await new Promise(r => setTimeout(r, 600)), callWS(message)) };
    });
    await action(page, 'wizard-finish').click();
    assert.equal(await page.locator('.wizard').evaluate(el => el.inert), true);
    await page.goBack();
    assert.equal(await wizardStep(page), 'summary');
    await action(page, 'wizard-close').waitFor();
    assert.equal((await draft(page)).events.length, 8);
    await action(page, 'wizard-close').dblclick();
    await page.locator('.wizard').waitFor({ state: 'detached' });
    assert.equal(await selectedTab(page), 'overview');
    assert.equal(await page.evaluate(() => window.mock.panel.isConnected), true);
};

tests['wizard: entries are not lost without a question'] = async open => {
    const page = await open();
    await openWizard(page);
    await page.goBack();
    await page.locator('[data-step="start"]').waitFor();
    await page.goBack();
    await page.locator('dialog .btn').first().click();
    assert.equal(await wizardStep(page), 'start');
    // an update of the configuration keeps the focus
    await action(page, 'wizard-start').click();
    await cell(page, 'shutterName').locator('input').focus();
    await page.evaluate(() => window.mock.panel.createViews());
    assert.equal(await focused(page, 'attr'), 'shutterName');
    await action(page, 'wizard-back').click();
    // the settings take over the entries
    await action(page, 'wizard-manual').click();
    await page.locator('.editor').waitFor();
    assert.equal(await cell(page, 'shutterName').locator('input').inputValue(), 'New');
    assert.equal(await page.locator('dialog').count(), 0);
    assert.equal((await draft(page)).events.at(-1).name, 'cover.simple');
};

tests['wizard: keyboard, other languages and small screens'] = async open => {
    for (const [width, language] of [[320, 'de'], [320, 'ru'], [600, 'fr'], [768, 'de'], [1440, 'pl'], ...LANGUAGES.map(l => [360, l])]) {
        const page = await open({ language, width, narrow: width < 870, config: makeConfig({ areas: [ownArea(1, 'Wohnküchenesszimmerbereichmitwintergartenundterras')] }) });
        await goto(page, 'shutters');
        await action(page, 'add').click();
        const check = async where => {
            const wide = await page.evaluate(() =>
                [...window.mock.panel.shadowRoot.querySelectorAll('.wizard, .wizard .content, .toolbar, .wizard-progress, .wizard-footer, .choice, .card, .row, .start-card, .summary-row, .compass-row')]
                    .filter(e => e.scrollWidth > e.clientWidth + 1)
                    .map(e => `${e.className} ${e.scrollWidth}>${e.clientWidth}`),
            );
            assert.deepEqual(wide, [], `${width} ${language} ${where}`);
        };
        await check('start');
        await action(page, 'wizard-start').click();
        await check('device');
        await pick(page, cell(page, 'name'), 'cover.simple');
        await fill(cell(page, 'shutterName').locator('input'), 'New');
        await next(page);
        await page.locator('.choice input').first().focus();
        await page.keyboard.press('ArrowDown');
        assert.equal((await wizardShutter(page)).typeUp, 'sleep');
        await check('open');
        await page.keyboard.press('Enter');
        await choose(page, 'elevation');
        await check('close');
        await next(page);
        await choose(page, 'door');
        await pick(page, cell(page, 'triggerID'), 'sensor.handle');
        await check('window');
        await next(page);
        await choose(page, 'in- & outside temperature and direction');
        await pick(page, cell(page, 'outsideTempSensor'), 'sensor.outside');
        await pick(page, cell(page, 'tempSensor'), 'sensor.inside');
        await page.locator('.wizard details').evaluateAll(els => els.forEach(el => (el.open = true)));
        await check('sun');
        await next(page);
        await check('extras');
        await next(page);
        await check('alarms');
        await next(page);
        await check('summary');
        await page.close();
    }
};

tests['shutters: search and change of the order with the mouse'] = async open => {
    const page = await open({ language: 'de' });
    await goto(page, 'shutters');
    const visible = () => page.locator('.table li:visible .name').allInnerTexts();
    const search = page.locator('.table-search input');
    assert.equal(await search.getAttribute('placeholder'), 'Geräte durchsuchen (7)');
    await search.fill('wohnz');
    assert.deepEqual(await visible(), ['Wohnzimmer links']);
    assert.equal(await page.locator('.handle:visible').count(), 0);
    // also in the entity and the type
    await search.fill('cover. helligkeit');
    assert.deepEqual(await visible(), ['Wohnzimmer links']);
    await search.fill('xyz');
    assert.match(await page.locator('.shutters').innerText(), /Keine passenden Geräte gefunden/);
    await page.locator('.table-search .icon-btn').click();
    assert.equal((await visible()).length, 7);
    await row(page, 0).locator('.handle').dragTo(row(page, 2), { targetPosition: { x: 200, y: 60 } });
    assert.deepEqual((await visible()).slice(0, 4), ['Wohnzimmer links', 'Schlafzimmer', 'Küche', 'Jalousie']);
    await row(page, 2).locator('.handle').dragTo(row(page, 0), { targetPosition: { x: 200, y: 4 } });
    assert.equal(await isDirty(page), false);
};

const TYPES = { objectId: 'button', number: 'number', select: 'select-one', checkbox: 'checkbox' };
const HANDLE = { triggerID: 'sensor.handle', triggerState: 'closed', triggerStateTilted: 'tilted' };
const allFields = () => makeConfig({ events: [shutter('A', 'cover.kitchen', { typeUp: 'lightsensor', typeDown: 'lightsensor', heatProtection: true, betweenPosition: true, ...HANDLE })] });

tests['editor: has every field of the adapter'] = async open => {
    const page = await open({ config: allFields() });
    await openEditor(page);
    for (const [tab, sections] of Object.entries(original.dialog)) {
        await editorTab(page, tab);
        const shown = await page.locator('.editor .card:visible').evaluateAll(els =>
            els.map(el => ({ title: el.querySelector('h2').textContent, attrs: [...el.querySelectorAll('[data-attr]')].map(c => c.dataset.attr) })),
        );
        // the later settings have tests of their own
        for (const card of shown) {
            card.attrs = card.attrs.filter(attr => !(attr in newSettings));
        }
        const added = tab === 'main' ? [{ title: 'Device', attrs: ['name', 'shutterName', 'deviceType', 'enabled'] }] : [];
        assert.deepEqual(shown.filter(card => card.attrs.length), [...added, ...sections.map(s => ({ title: texts.en[s.title], attrs: s.fields.map(f => f.attr) }))]);
        for (const field of sections.flatMap(s => s.fields)) {
            const box = cell(page, field.attr);
            const input = box.locator('input:visible, select:visible, .picker');
            assert.equal(await box.locator('label').innerText(), texts.en[field.label], field.attr);
            assert.equal(await input.evaluate(el => el.type), TYPES[field.type], field.attr);
            if (field.type === 'number') {
                const attributes = await input.evaluate(el => [el.min, el.max, el.step]);
                assert.deepEqual(attributes, [String(field.min), String(field.max), String(field.step || 1)], field.attr);
                assert.equal((await box.locator('.unit').allInnerTexts()).join(), field.unit || UNITS[field.attr] || '', field.attr);
            }
            if (field.options) {
                // the types of the areas have the names of the areas; the states of the contact have a test of their own
                const expected = field.attr.startsWith('triggerState')
                    ? [['none', field.attr === 'triggerState' ? 'Please select a value' : 'Not used'], ['closed', 'closed'], ['tilted', 'tilted (current)'], ['open', 'open']]
                    : field.options.map(o => [o.value, texts.en[o.label] ?? o.label]);
                assert.deepEqual(await optionTexts(input), expected, field.attr);
            }
        }
    }
};

tests['editor: round trip of all fields as strings and booleans'] = async open => {
    const page = await open({ config: allFields() });
    await openEditor(page);
    const expected = {};
    const visibleIf = ['useXmasLevel', 'heatProtection', 'betweenPosition'];
    for (const [tab, sections] of Object.entries(original.dialog)) {
        await editorTab(page, tab);
        for (const field of sections.flatMap(s => s.fields).filter(f => !visibleIf.includes(f.attr) && !['typeUp', 'typeDown'].includes(f.attr))) {
            const input = cell(page, field.attr).locator('input:visible, select:visible');
            if (field.type === 'checkbox') {
                expected[field.attr] = !(await input.isChecked());
                await input.click();
            } else if (field.type === 'select') {
                expected[field.attr] = field.attr.startsWith('triggerState') ? 'open' : field.options.at(-1).value;
                await input.selectOption(expected[field.attr]);
            } else if (field.type === 'number') {
                expected[field.attr] = field.attr === 'heightDown' ? '0' : '7';
                await fill(input, expected[field.attr]);
            } else if (field.attr !== 'triggerID') {
                expected[field.attr] = 'sensor.outside';
                await pick(page, cell(page, field.attr), 'sensor.outside');
            }
        }
    }
    const [event] = (await save(page)).events;
    assert.deepEqual(event, { ...allFields().events[0], ...expected });
};

tests['editor: visibility, hints, limits, discard'] = async open => {
    const page = await open({ language: 'de' });
    await openEditor(page);
    const editor = page.locator('.editor');
    assert.equal(await editor.locator('.title').innerText(), 'Küche');
    assert.equal(await cell(page, 'lightValueUp').isVisible(), false);
    await cell(page, 'typeUp').locator('select').selectOption('lightsensor');
    assert.equal(await cell(page, 'lightValueUp').isVisible(), true);
    assert.equal(await cell(page, 'lightValueDown').isVisible(), false);
    await cell(page, 'typeDown').locator('select').selectOption('lightsensor');
    assert.equal(await cell(page, 'lightValueDown').isVisible(), true);
    const up = cell(page, 'lightValueUp');
    await fill(up.locator('input'), '');
    assert.equal(await up.locator('.help').innerText(), 'Leer: globaler Wert (500 lux)');
    assert.equal(await up.locator('input').getAttribute('placeholder'), '500');
    const badge = editor.locator('[data-tab="main"] .badge');
    await fill(cell(page, 'elevation').locator('input'), '-60');
    assert.equal(await cell(page, 'elevation').locator('.help').innerText(), 'Empfohlenes Minimum: -50');
    assert.equal(await badge.isVisible(), false);
    // a cover only has the positions 0..100
    await fill(cell(page, 'heightUp').locator('input'), '130');
    assert.equal(await badge.innerText(), '1');
    await editorTab(page, 'extra');
    await action(page, 'save').click();
    assert.equal(await focused(page, 'attr'), 'heightUp');
    assert.match(await lastToast(page), /^Küche – Position geöffnet: Erlaubtes Maximum 100$/);
    await fill(cell(page, 'heightUp').locator('input'), '100');
    assert.equal(await badge.isVisible(), false);
    // a text that is no number is not saved as empty value
    await cell(page, 'heightUp').locator('input').fill('');
    await cell(page, 'heightUp').locator('input').pressSequentially('1e');
    assert.equal(await cell(page, 'heightUp').locator('.help').innerText(), 'Ungültige Zahl');
    await action(page, 'save').click();
    assert.equal((await calls(page, 'shuttercontrol/config/save')).length, 0);
    await editorTab(page, 'extra');
    for (const [toggle, field] of [['useXmasLevel', 'XmasLevel'], ['heatProtection', 'tempHeatProtection'], ['betweenPosition', 'betweenPositionLevel']]) {
        for (let i = 0; i < 2; i++) {
            const box = cell(page, toggle).locator('input');
            assert.equal(await cell(page, field).isVisible(), await box.isChecked());
            await box.click();
        }
    }
    // the same page is shown after the changes were discarded
    await editor.locator('[data-action="discard"]').click();
    await page.locator('dialog .btn.danger').click();
    assert.equal(await isDirty(page), false);
    assert.equal(await editor.locator('.tab.active').getAttribute('data-tab'), 'extra');
    await editorTab(page, 'main');
    assert.equal(await cell(page, 'typeUp').locator('select').inputValue(), 'living');
    assert.equal(await cell(page, 'heightUp').locator('input').inputValue(), '100');
};

tests['editor: opening does not change an older configuration'] = async open => {
    const config = makeConfig();
    delete config.events[1].lightValueUp;
    const page = await open({ config });
    await openEditor(page, 1);
    assert.match(await cell(page, 'lightValueUp').innerText(), /global value \(500 lux\)/);
    assert.equal(await isDirty(page), false);
    await fill(cell(page, 'lightValueUp').locator('input'), '700');
    assert.equal((await save(page)).events[1].lightValueUp, '700');
};

/** Sun protection at 100 %, 0 % is retracted. Entities for it: see addAwnings() */
const awning = (changes = {}) => shutter('Markise', 'cover.awning', {
    deviceType: 'awning', typeUp: 'living', heightUp: '0', heightDown: '0', heightDownSun: '100', autoDrive: 'upDown', ...changes,
});
const addAwnings = page => page.evaluate(() => {
    const attributes = { device_class: 'awning', friendly_name: 'Markise', current_position: 0, supported_features: 255 };
    window.mock.setEntity('cover.awning', 'closed', { ...attributes, current_tilt_position: 50 });
    window.mock.setEntity('number.tilt', '-30', { friendly_name: 'Neigung', min: -45, max: 45, step: 1, unit_of_measurement: '°' });
});

tests['awning: choosing the type changes the settings'] = async open => {
    const page = await open();
    await addAwnings(page);
    await openEditor(page);
    const before = (await draft(page)).events[0];
    assert.equal(await cell(page, 'awningTiltMiddle').isVisible(), false);
    assert.equal(await page.locator('.editor .card-title', { hasText: 'Awning and tilt' }).isVisible(), false);
    const type = cell(page, 'deviceType').locator('select');
    assert.deepEqual(await optionTexts(type), [['shutter', 'Shutter'], ['blind', 'Venetian blind'], ['awning', 'Awning']]);
    await type.selectOption('awning');
    assert.equal(await focused(page, 'attr'), 'deviceType');
    const event = (await draft(page)).events[0];
    assert.deepEqual([event.heightUp, event.heightDown, event.heightDownSun, event.triggerDrive, event.autoDrive], ['0', '0', '100', '0', 'upDown']);
    assert.deepEqual([event.KeepSunProtect, event.useXmasLevel, event.enableAlarmWind1, event.enableAlarmRain], [false, false, true, true]);
    assert.equal(await cell(page, 'heightUp').locator('label').innerText(), 'Position when retracted (open)');
    assert.equal(await cell(page, 'heightUp').locator('input').inputValue(), '0');
    assert.match(await cell(page, 'heightUp').locator('.help').innerText(), /other way round/);
    for (const attr of ['awningRetracted', 'awningTiltEntity', 'awningTiltMiddle', 'awningTiltUp', 'awningTiltDown', 'awningTiltSun', 'awningTiltWait', 'awningTravelTime']) {
        assert.equal(await cell(page, attr).isVisible(), true, attr);
    }
    await editorTab(page, 'extra');
    for (const attr of ['useXmasLevel', 'heatProtection', 'betweenPosition', 'inSummerNotDown']) {
        assert.equal(await cell(page, attr).isVisible(), false, attr);
    }
    assert.equal(await page.locator('.editor .card-title', { hasText: 'Christmas' }).isVisible(), false);
    assert.equal(await cell(page, 'enableAlarmWind1').locator('input').isChecked(), true);
    // and back
    await editorTab(page, 'main');
    await type.selectOption('shutter');
    assert.deepEqual({ ...(await draft(page)).events[0], enableAlarmFire: before.enableAlarmFire }, before);
    assert.equal(await cell(page, 'heightUp').locator('label').innerText(), 'Position when open');
};

tests['wizard: an awning'] = async open => {
    const page = await open({ config: makeConfig({ events: [], alarmWind1: 'input_boolean.presence' }) });
    await addAwnings(page);
    await goto(page, 'shutters');
    await action(page, 'add-first').click();
    await action(page, 'wizard-start').click();
    assert.equal(await page.locator('.wizard .title').innerText(), 'Set up device');
    // the type follows the entity until the user chooses one
    await choose(page, 'cover.awning');
    assert.equal(await page.locator('.choice[data-value="awning"] input').isChecked(), true);
    assert.equal(await page.locator('.wizard .title').innerText(), 'Set up awning');
    await choose(page, 'cover.kitchen');
    assert.equal(await page.locator('.choice[data-value="shutter"] input').isChecked(), true);
    assert.equal(await page.locator('.wizard-title').innerText(), 'Which device do you want to set up?');
    await next(page);
    assert.equal(await page.locator('.wizard .title').innerText(), 'Set up shutter');
    await page.locator('.wizard [data-step-link="device"], .wizard [data-action="wizard-back"]').first().click();
    await choose(page, 'cover.awning');
    assert.equal(await page.locator('.wizard-title').innerText(), 'Which awning do you want to set up?');
    await next(page);
    assert.equal(await cell(page, 'heightUp').locator('input').inputValue(), '0');
    // a device that works the other way round: all positions follow
    await fill(cell(page, 'heightUp').locator('input'), '100');
    await next(page);
    assert.equal(await cell(page, 'heightDown').locator('input').inputValue(), '100');
    await next(page);
    assert.deepEqual(await page.locator('.choice').evaluateAll(els => els.map(el => el.dataset.value)), ['none', 'window']);
    await choose(page, 'window');
    await pick(page, cell(page, 'triggerID'), 'binary_sensor.window');
    assert.equal(await cell(page, 'autoDrive').locator('select').inputValue(), 'upDown');
    assert.equal(await cell(page, 'triggerDrive').locator('input').inputValue(), '100');
    assert.equal(await cell(page, 'useOpenWindowLevel').count() && (await cell(page, 'useOpenWindowLevel').isVisible()), false);
    await next(page);
    await choose(page, 'only direction');
    assert.equal(await cell(page, 'heightDownSun').locator('input').inputValue(), '0');
    await next(page);
    for (const attr of ['inSummerNotDown', 'betweenPosition', 'useXmasLevel']) {
        assert.equal(await cell(page, attr).isVisible(), false, attr);
    }
    await page.locator('.wizard details').evaluate(el => (el.open = true));
    for (const attr of Object.keys(awningSettings).filter(key => !['deviceType', 'awningRetracted', 'awningAlarmHold'].includes(key))) {
        assert.equal(await cell(page, attr).isVisible(), true, attr);
    }
    await fill(cell(page, 'awningTiltSun').locator('input'), '80');
    await next(page);
    assert.equal(await page.locator('.choice[data-value="enableAlarmWind1"] input').isChecked(), true);
    assert.equal(await cell(page, 'awningRetracted').isVisible(), true);
    assert.equal(await cell(page, 'awningAlarmHold').isVisible(), true);
    await next(page);
    const summary = await page.locator('.wizard-summary').innerText();
    for (const text of ['Awning', 'Tilt in sun protection: 80 %', 'Close awning late', 'Position during an alarm: 100 %', 'Position when retracted (open): 100 %']) {
        assert.ok(summary.includes(text), text + '\n' + summary);
    }
    await action(page, 'wizard-finish').click();
    await action(page, 'wizard-close').waitFor();
    assert.match(await page.locator('.wizard-done').innerText(), /The sun protection starts after the next opening/);
    const [event] = (await lastCall(page, 'shuttercontrol/config/save')).config.events;
    assert.deepEqual(
        [event.deviceType, event.heightUp, event.heightDown, event.heightDownSun, event.triggerDrive, event.triggerDriveTildet, event.awningTiltSun, event.KeepSunProtect, event.enableAlarmRain],
        ['awning', '100', '100', '0', '100', '100', '80', false, true],
    );
};

tests['awning: own texts'] = async open => {
    const page = await open({ config: makeConfig({ events: [awning(), shutter('Küche', 'cover.kitchen')] }) });
    await addAwnings(page);
    const details = page.locator('.overview [data-action="details"]');
    const switches = async index => {
        await details.nth(index).click();
        const text = await page.locator('dialog[open]').innerText();
        await page.keyboard.press('Escape');
        return text;
    };
    const texts = [await switches(0), await switches(1)];
    assert.equal(texts.filter(text => text.includes('Automatic opening (retracting)')).length, 1);
    assert.equal(texts.filter(text => text.includes('Automatic closing in the evening')).length, 1);
    await goto(page, 'shutters');
    for (const [index, title] of [[0, 'Delete awning'], [1, 'Delete shutter']]) {
        await page.locator('.table li [data-action="row-menu"]').nth(index).click();
        await page.locator('.menu [data-action="delete"]').click();
        assert.match(await page.locator('dialog[open]').innerText(), new RegExp(title));
        await page.keyboard.press('Escape');
    }
};

tests['awning: fields and limits'] = async open => {
    const page = await open({ config: makeConfig({ events: [awning()] }) });
    await addAwnings(page);
    await openEditor(page);
    await fill(cell(page, 'awningTiltSun').locator('input'), '80');
    await fill(cell(page, 'awningTiltMiddle').locator('input'), '120');
    assert.equal(await cell(page, 'awningTiltMiddle').locator('.help').innerText(), 'Allowed maximum: 100');
    await fill(cell(page, 'awningTiltMiddle').locator('input'), '-5');
    assert.equal(await cell(page, 'awningTiltMiddle').locator('.help').innerText(), 'Allowed minimum: 0');
    // a number has its own range and unit
    await pick(page, cell(page, 'awningTiltEntity'), 'number.tilt');
    assert.equal(await cell(page, 'awningTiltMiddle').locator('.help').innerText(), 'The awning only moves with this tilt.');
    assert.equal(await cell(page, 'awningTiltMiddle').locator('.unit').innerText(), '°');
    await fill(cell(page, 'heightDown').locator('input'), '100');
    assert.equal(await cell(page, 'heightDown').locator('.help').innerText(), 'The awning stays extended at night');
    await fill(cell(page, 'heightDown').locator('input'), '0');
    // an alarm must not leave it extended
    await fill(cell(page, 'awningRetracted').locator('input'), '100');
    await action(page, 'save').click();
    assert.equal(await focused(page, 'attr'), 'heightDownSun');
    assert.match(await lastToast(page), /^Markise – Position when extended for sun protection: Must be different/);
    await editorTab(page, 'main');
    await fill(cell(page, 'awningRetracted').locator('input'), '');
    const [event] = (await save(page)).events;
    assert.deepEqual(event, awning({ awningTiltSun: '80', awningTiltMiddle: '-5', awningTiltEntity: 'number.tilt' }));
};

tests['awning: recognized by its entity'] = async open => {
    const page = await open({ config: makeConfig({ events: [] }) });
    await addAwnings(page);
    await goto(page, 'shutters');
    await action(page, 'add-first').click();
    await action(page, 'wizard-manual').click();
    await page.locator('dialog input[type="search"]').fill('cover.awning');
    await page.keyboard.press('Enter');
    const [event] = (await draft(page)).events;
    assert.deepEqual([event.name, event.shutterName, event.deviceType, event.heightUp], ['cover.awning', 'Markise', 'awning', '0']);
    assert.equal(await cell(page, 'deviceType').locator('select').inputValue(), 'awning');
};

tests['awning: a configuration of an older version'] = async open => {
    const config = makeConfig();
    config.events = config.events.map(event => Object.fromEntries(Object.entries(event).filter(([key]) => !(key in awningSettings || key in newSettings || key in blindSettings))));
    const page = await open({ config });
    await openEditor(page);
    assert.equal(await cell(page, 'deviceType').locator('select').inputValue(), 'shutter');
    assert.equal(await isDirty(page), false);
    await fill(cell(page, 'heightDown').locator('input'), '5');
    assert.deepEqual((await save(page)).events[0], { ...config.events[0], heightDown: '5' });
};

tests['awning: overview'] = async open => {
    const page = await open({ config: makeConfig({ events: [awning(), awning({ shutterName: 'Umgekehrt', heightUp: '100', heightDownSun: '0' })] }) });
    await addAwnings(page);
    const box = tile(page, 'Markise');
    const state = box.locator('.shutter-state');
    const setCover = async (position, name = 'open') => {
        await page.evaluate(args => window.mock.setEntity('cover.awning', args[1], { current_position: args[0] }), [position, name]);
        await settled(page);
    };
    const headline = page.locator('.headline');
    await page.evaluate(() => window.mock.setValue('shutters.autoState.Markise', 'up'));
    assert.equal(await state.innerText(), 'Retracted');
    assert.equal(await headline.innerText(), '1 in sun protection, 1 retracted');
    await setCover(100);
    assert.equal(await state.innerText(), 'Extended');
    await page.evaluate(() => window.mock.setValue('shutters.autoState.Umgekehrt', 'up'));
    assert.equal(await tile(page, 'Umgekehrt').locator('.shutter-state').innerText(), 'Retracted');
    assert.equal(await headline.innerText(), '1 extended, 1 retracted');
    await page.evaluate(() => window.mock.setValue('shutters.autoState.Markise', 'wind1'));
    await setCover(60, 'closing');
    assert.match(await state.innerText(), /^Retracting … · 60%$/);
    assert.match(await tile(page, 'Umgekehrt').locator('.shutter-state').innerText(), /^Extending/);
    // slider and stop use the backend, it takes care of the tilt
    await box.locator('.stop').click();
    assert.deepEqual(await lastCall(page, 'shuttercontrol/stop'), { type: 'shuttercontrol/stop', name: 'cover.awning' });
    await setCover(60);
    await fill(box.locator('.slider'), '30');
    assert.match(await state.innerText(), /^Retracting … · 30%$/);
    await page.waitForFunction(() => window.calls.some(c => c.type === 'shuttercontrol/drive'));
    assert.deepEqual(await lastCall(page, 'shuttercontrol/drive'), { type: 'shuttercontrol/drive', name: 'cover.awning', level: 30 });
    // it tilts first: the text tells the direction, not the requested position
    assert.match(await state.innerText(), /^Retracting … · 30%$/);
    assert.equal(await box.locator('.stop').isVisible(), true);
    // the report of the tilt is not the answer
    await page.evaluate(() => window.mock.setEntity('cover.awning', 'open', { current_tilt_position: 50 }));
    await settled(page);
    assert.match(await state.innerText(), /^Retracting … · 30%$/);
    await setCover(0);
    assert.equal((await calls(page, 'call_service')).length, 0);
    // the tilt is in the dialog
    await box.locator('.shutter-main').click();
    const tilt = page.locator('dialog .tilt');
    assert.equal(await tilt.innerText(), 'Tilt\n50%');
    // the tilt waits until the awning has arrived
    await setCover(20, 'opening');
    await fill(tilt.locator('.slider'), '60');
    await tilt.locator('.slider').blur();
    await setCover(40, 'opening');
    assert.equal(await tilt.innerText(), 'Tilt\n60%');
    await setCover(100);
    assert.equal(await tilt.innerText(), 'Tilt\n60%');
    await page.evaluate(() => window.mock.setValue('shutters.autoState.Markise', 'up'));
    assert.match(await page.locator('dialog .info-state').innerText(), /^100%\s+Extended$/);
    await fill(tilt.locator('.slider'), '70');
    await page.waitForFunction(() => window.calls.some(c => c.type === 'shuttercontrol/tilt'));
    assert.deepEqual(await lastCall(page, 'shuttercontrol/tilt'), { type: 'shuttercontrol/tilt', name: 'cover.awning', tilt: 70 });
    await page.evaluate(() => window.mock.setEntity('cover.awning', 'open', { current_tilt_position: 65 }));
    await tilt.locator('.slider').blur();
    await page.evaluate(() => window.mock.setEntity('cover.awning', 'open', { current_tilt_position: 70 }));
    await settled(page);
    assert.equal(await tilt.innerText(), 'Tilt\n70%');
};

tests['awning: tilt with an entity of its own, without a tilt and a refused command'] = async open => {
    const page = await open({ config: makeConfig({ events: [awning({ awningTiltEntity: 'number.tilt' }), awning({ shutterName: 'Starr', name: 'cover.kitchen' }), shutter('Küche', 'cover.simple')] }) });
    await addAwnings(page);
    const tilt = page.locator('dialog .tilt');
    await tile(page, 'Markise').locator('.shutter-main').click();
    assert.match(await tilt.innerText(), /-30.°/);
    assert.deepEqual(await tilt.locator('.slider').evaluate(el => [el.min, el.max, el.value]), ['-45', '45', '-30']);
    await page.evaluate(() => (window.mock.fail['shuttercontrol/tilt'] = 'alarm'));
    await fill(tilt.locator('.slider'), '10');
    await page.waitForFunction(() => window.toasts.length > 0);
    assert.match(await lastToast(page), /^The awning stays retracted while an alarm is active/);
    assert.equal(await tilt.locator('.slider').inputValue(), '-30');
    await page.keyboard.press('Escape');
    for (const name of ['Starr', 'Küche']) {
        await tile(page, name).locator('.shutter-main').click();
        assert.equal(await tilt.isVisible(), false, name);
        await page.keyboard.press('Escape');
        await page.locator('dialog').waitFor({ state: 'detached' });
    }
};

const blind = (changes = {}) => shutter('Jalousie Süd', 'cover.blind', { deviceType: 'blind', typeUp: 'living', heightDownSun: '0', tolerance: '3', ...changes });
const addBlinds = page => page.evaluate(() => {
    const attributes = { friendly_name: 'Jalousie Süd', current_position: 0, supported_features: 255 };
    window.mock.setEntity('cover.blind', 'closed', { ...attributes, device_class: 'blind', current_tilt_position: 50 });
    window.mock.setEntity('cover.tilting', 'open', { ...attributes, friendly_name: 'Raffstore', current_position: 100, current_tilt_position: 100 });
    window.mock.setEntity('cover.roller', 'open', { ...attributes, friendly_name: 'Rollo', device_class: 'blind', supported_features: 15 });
    window.mock.setEntity('number.slats', '-30', { friendly_name: 'Lamellen', min: -90, max: 90, step: 5, unit_of_measurement: '°' });
});

tests['blind: changing the type back and forth keeps the settings'] = async open => {
    const page = await open({ language: 'de' });
    await addBlinds(page);
    await openEditor(page);
    const event = async () => (await draft(page)).events[0];
    const before = await event();
    const card = page.locator('.editor .card:visible', { has: page.locator('h2:text-is("Lamellen")') });
    const type = cell(page, 'deviceType').locator('select');
    assert.equal(await card.count(), 0);
    await fill(cell(page, 'heightDown').locator('input'), '7');
    await type.selectOption('blind');
    assert.equal(await focused(page, 'attr'), 'deviceType');
    assert.deepEqual(await event(), { ...before, heightDown: '7', deviceType: 'blind', tolerance: '3' });
    assert.deepEqual(await card.locator('[data-attr] label').allInnerTexts(), [
        'Entität für die Lamellen', 'Lamellen nach dem Öffnen', 'Lamellen nach dem Schließen', 'Lamellen im Sonnenschutz', 'Lamellen bei offenem oder gekipptem Fenster', 'Längste Wartezeit auf das Ende der Fahrt',
    ]);
    // the cover of this one has no slats
    const help = cell(page, 'blindTiltEntity').locator('.help');
    assert.match(await help.innerText(), /kann keine Lamellen verstellen/);
    assert.ok(await help.evaluate(el => el.classList.contains('warn')));
    await pick(page, cell(page, 'blindTiltEntity'), 'number.slats');
    assert.doesNotMatch(await help.innerText(), /kann keine Lamellen verstellen/);
    assert.equal(await cell(page, 'blindTiltSun').locator('.unit').innerText(), '°');
    await fill(cell(page, 'blindTiltSun').locator('input'), '-20');
    assert.equal(await cell(page, 'blindTiltSun').locator('input').getAttribute('aria-invalid'), 'false');
    // the settings of a shutter stay available, with the words for a blind
    assert.equal(await cell(page, 'name').locator('label').innerText(), 'Entität der Jalousie');
    await editorTab(page, 'extra');
    for (const attr of ['neverRaiseOnClose', 'tolerance', 'sleepEntity', 'betweenPosition', 'heatProtection', 'inSummerNotDown']) {
        assert.equal(await cell(page, attr).isVisible(), true, attr);
    }
    for (const tab of ['main', 'sun', 'extra']) {
        await editorTab(page, tab);
        assert.doesNotMatch(await page.locator('.editor .column:visible .row:visible label, .editor .column:visible .row:visible .help').allInnerTexts().then(texts => texts.filter(text => !/kann keine Lamellen/.test(text)).join('\n')), /Rollla|Markise/, tab);
    }
    await editorTab(page, 'main');
    await type.selectOption('shutter');
    assert.deepEqual(await event(), { ...before, heightDown: '7', blindTiltEntity: 'number.slats', blindTiltSun: '-20' });
    assert.equal(await card.count(), 0);
    await type.selectOption('blind');
    // a tolerance of the user is kept
    await editorTab(page, 'extra');
    await fill(cell(page, 'tolerance').locator('input'), '5');
    await editorTab(page, 'main');
    await type.selectOption('shutter');
    assert.equal((await event()).tolerance, '5');
    // an awning needs other positions, the slats are still there afterwards
    await type.selectOption('blind');
    await type.selectOption('awning');
    assert.equal(await card.count(), 0);
    await type.selectOption('blind');
    const { heightUp, heightDown, blindTiltSun, blindTiltEntity } = await event();
    assert.deepEqual([heightUp, heightDown, blindTiltSun, blindTiltEntity], ['100', '0', '-20', 'number.slats']);
};

tests['blind: limits of the slats'] = async open => {
    const page = await open({ language: 'de', config: makeConfig({ events: [blind()] }) });
    await addBlinds(page);
    await openEditor(page);
    assert.doesNotMatch(await helpOf(page, 'blindTiltEntity'), /kann keine Lamellen/);
    await fill(cell(page, 'blindTiltDown').locator('input'), '120');
    assert.equal(await helpOf(page, 'blindTiltDown'), 'Erlaubtes Maximum: 100');
    await action(page, 'save').click();
    assert.equal(await focused(page, 'attr'), 'blindTiltDown');
    await fill(cell(page, 'blindTiltDown').locator('input'), '');
    await fill(cell(page, 'blindTiltWait').locator('input'), '0');
    assert.equal(await helpOf(page, 'blindTiltWait'), 'Erlaubtes Minimum: 1');
    await fill(cell(page, 'blindTiltWait').locator('input'), '90');
    // another entity without slats
    await page.evaluate(() => window.mock.setEntity('cover.blind', 'closed', { supported_features: 15 }));
    await settled(page);
    assert.match(await helpOf(page, 'blindTiltEntity'), /kann keine Lamellen/);
    assert.deepEqual((await save(page)).events[0], blind({ blindTiltDown: '', blindTiltWait: '90' }));
};

tests['blind: an older configuration without the settings of the slats'] = async open => {
    const event = Object.fromEntries(Object.entries(blind()).filter(([key]) => !(key in blindSettings)));
    const page = await open({ config: makeConfig({ events: [event] }) });
    await addBlinds(page);
    await openEditor(page);
    assert.equal(await isDirty(page), false);
    await fill(cell(page, 'blindTiltUp').locator('input'), '100');
    assert.deepEqual((await save(page)).events, [{ ...event, blindTiltUp: '100' }]);
};

tests['blind: recognized by its entity'] = async open => {
    for (const [id, type] of [['cover.blind', 'blind'], ['cover.tilting', 'blind'], ['cover.roller', 'shutter'], ['cover.kitchen', 'shutter']]) {
        const page = await open({ config: makeConfig({ events: [] }) });
        await addBlinds(page);
        await goto(page, 'shutters');
        await action(page, 'add-first').click();
        await action(page, 'wizard-manual').click();
        await page.locator('dialog input[type="search"]').fill(id);
        await page.keyboard.press('Enter');
        const [event] = (await draft(page)).events;
        assert.deepEqual([event.name, event.deviceType, event.tolerance], [id, type, type === 'blind' ? '3' : '2']);
    }
};

tests['wizard: a blind'] = async open => {
    const page = await open({ language: 'de', config: makeConfig({ events: [] }) });
    await addBlinds(page);
    await goto(page, 'shutters');
    await action(page, 'add-first').click();
    await action(page, 'wizard-start').click();
    const isChecked = type => page.locator(`.choice[data-value="${type}"] input`).isChecked();
    // the type follows the entity until the user chooses one
    await choose(page, 'cover.blind');
    assert.equal(await isChecked('blind'), true);
    assert.equal(await page.locator('.wizard .title').innerText(), 'Jalousie einrichten');
    assert.equal(await cell(page, 'blindTiltEntity').isVisible(), true);
    await choose(page, 'cover.kitchen');
    assert.equal(await isChecked('shutter'), true);
    assert.equal(await cell(page, 'blindTiltEntity').isVisible(), false);
    await choose(page, 'blind');
    assert.match(await helpOf(page, 'blindTiltEntity'), /kann keine Lamellen/);
    await choose(page, 'cover.tilting');
    assert.doesNotMatch(await helpOf(page, 'blindTiltEntity'), /kann keine Lamellen/);
    assert.equal(await page.locator('.wizard-title').innerText(), 'Welche Jalousie möchtest du einrichten?');
    const texts = [];
    const read = async () => texts.push(await page.locator('.wizard').innerText());
    await next(page);
    await read();
    await fill(cell(page, 'blindTiltUp').locator('input'), '100');
    await next(page);
    await read();
    assert.equal(await cell(page, 'blindTiltDown').locator('input').inputValue(), '0');
    await next(page);
    assert.equal(await page.locator('.choice').count(), 3);
    await choose(page, 'door');
    await pick(page, cell(page, 'triggerID'), 'binary_sensor.kitchen_window');
    await read();
    await fill(cell(page, 'blindTiltVent').locator('input'), '80');
    await next(page);
    assert.equal(await cell(page, 'blindTiltSun').isVisible(), false);
    await choose(page, 'only direction');
    await read();
    // closed with half open slats
    assert.deepEqual([await cell(page, 'heightDownSun').locator('input').inputValue(), await cell(page, 'blindTiltSun').locator('input').inputValue()], ['0', '50']);
    await next(page);
    await page.locator('.wizard details summary').click();
    await read();
    assert.equal(await cell(page, 'blindTiltWait').isVisible(), true);
    assert.equal(await cell(page, 'awningTiltMiddle').isVisible(), false);
    await next(page);
    await read();
    await next(page);
    await read();
    for (const text of texts) {
        assert.doesNotMatch(text, /Rollla|Markise/);
    }
    for (const text of ['Lamellen nach dem Öffnen: 100 %', 'Lamellen nach dem Schließen: 0 %', 'Lamellen im Sonnenschutz: 50 %', 'Lamellen bei offenem oder gekipptem Fenster: 80 %']) {
        assert.ok(texts.at(-1).includes(text), `${text}\n${texts.at(-1)}`);
    }
    assert.ok(!texts.at(-1).includes('Tolerance') && !texts.at(-1).includes('Abweichung'));
    await action(page, 'wizard-finish').click();
    await action(page, 'wizard-close').waitFor();
    const [event] = (await lastCall(page, 'shuttercontrol/config/save')).config.events;
    assert.deepEqual(
        ['name', 'deviceType', 'heightUp', 'heightDown', 'heightDownSun', 'blindTiltUp', 'blindTiltDown', 'blindTiltSun', 'blindTiltVent', 'blindTiltWait', 'tolerance', 'autoDrive'].map(attr => event[attr]),
        ['cover.tilting', 'blind', '100', '0', '0', '100', '0', '50', '80', '60', '3', 'onlyUp'],
    );
};

tests['wizard: the position in the sun protection depends on the slats'] = async open => {
    const page = await open({ language: 'de', config: makeConfig({ events: [] }) });
    await addBlinds(page);
    await goto(page, 'shutters');
    await action(page, 'add-first').click();
    await action(page, 'wizard-start').click();
    const sunLevel = async () => (await wizardShutter(page)).heightDownSun;
    // the device class alone does not tell that there are slats
    await choose(page, 'cover.roller');
    assert.equal(await page.locator('.choice[data-value="shutter"] input').isChecked(), true);
    assert.equal(await sunLevel(), '30');
    await choose(page, 'blind');
    assert.equal(await sunLevel(), '30');
    // with an entity for the slats
    await pick(page, cell(page, 'blindTiltEntity'), 'number.slats');
    assert.equal(await sunLevel(), '0');
    await cell(page, 'blindTiltEntity').locator('.clear').click();
    assert.equal(await sunLevel(), '30');
    // with another cover
    await choose(page, 'cover.tilting');
    assert.equal(await sunLevel(), '0');
    await choose(page, 'shutter');
    assert.equal(await sunLevel(), '30');
    await choose(page, 'awning');
    await choose(page, 'blind');
    assert.equal(await sunLevel(), '0');
    // a position of the user is kept
    await next(page);
    await next(page);
    await next(page);
    await next(page);
    await choose(page, 'only direction');
    await fill(cell(page, 'heightDownSun').locator('input'), '15');
    await page.locator('[data-goto="device"]').click();
    await choose(page, 'cover.roller');
    assert.equal(await sunLevel(), '15');
};

tests['blind: overview'] = async open => {
    const events = [blind(), blind({ shutterName: 'Eigene', name: 'cover.kitchen', blindTiltEntity: 'number.slats' }), blind({ shutterName: 'Ohne', name: 'cover.bedroom' }), shutter('Raffstore', 'cover.tilting')];
    const page = await open({ language: 'de', config: makeConfig({ events }) });
    await addBlinds(page);
    const box = tile(page, 'Jalousie Süd');
    const openPart = name => tile(page, name).locator('.window').evaluate(el => Number(el.style.getPropertyValue('--open')));
    await settled(page);
    assert.equal(await box.locator('.window.slats').count(), 1);
    assert.equal(await tile(page, 'Raffstore').locator('.window.slats').count(), 0);
    assert.deepEqual([await openPart('Jalousie Süd'), Math.round(await openPart('Eigene') * 100), await openPart('Ohne')], [0.5, 33, 0.5]);
    // the same position with other slats
    await page.evaluate(() => window.mock.setValue('shutters.autoState.Jalousie_Süd', 'sunProtect'));
    assert.equal(await box.locator('.shutter-state').innerText(), 'Geschlossen · Sonnenschutz');
    await page.evaluate(() => window.mock.setEntity('cover.blind', 'closed', { current_tilt_position: 0 }));
    await page.evaluate(() => window.mock.setEntity('number.slats', '90'));
    await settled(page);
    assert.deepEqual([await openPart('Jalousie Süd'), await openPart('Eigene')], [0, 1]);
    // the slats are in the dialog
    const tilt = page.locator('dialog .tilt');
    await box.locator('.shutter-main').click();
    assert.match(await tilt.innerText(), /^Lamellen\n0\s%$/);
    assert.equal(await tilt.locator('.slider').getAttribute('aria-label'), 'Jalousie Süd: Lamellen');
    await fill(tilt.locator('.slider'), '70');
    await page.waitForFunction(() => window.calls.some(c => c.type === 'shuttercontrol/tilt'));
    assert.deepEqual(await lastCall(page, 'shuttercontrol/tilt'), { type: 'shuttercontrol/tilt', name: 'cover.blind', tilt: 70 });
    await page.keyboard.press('Escape');
    await page.locator('dialog').waitFor({ state: 'detached' });
    for (const [name, visible] of [['Eigene', true], ['Ohne', false], ['Raffstore', false]]) {
        await tile(page, name).locator('.shutter-main').click();
        assert.equal((await tilt.count()) > 0 && (await tilt.isVisible()), visible, name);
        await page.keyboard.press('Escape');
        await page.locator('dialog').waitFor({ state: 'detached' });
    }
    // a stop also ends the sequence of the backend, the slider is the one of a shutter
    await page.evaluate(() => window.mock.setEntity('cover.blind', 'opening', { current_position: 40 }));
    await settled(page);
    await box.locator('.stop').click();
    assert.deepEqual(await lastCall(page, 'shuttercontrol/stop'), { type: 'shuttercontrol/stop', name: 'cover.blind' });
    assert.equal(await box.locator('.level .slider').evaluate(el => el.classList.contains('plain')), false);
    await goto(page, 'shutters');
    await page.locator('.table li [data-action="row-menu"]').first().click();
    await page.locator('.menu [data-action="delete"]').click();
    assert.match(await page.locator('dialog[open]').innerText(), /Jalousie löschen\s+Möchtest du die Jalousie „Jalousie Süd“ wirklich löschen/);
};

tests['levels: above 100 only a warning, except for covers'] = async open => {
    const LEVELS = {
        main: ['heightUp', 'heightDown', 'triggerDrive', 'triggerDriveTildet'],
        sun: ['heightDownSun'],
        extra: ['XmasLevel', 'betweenPositionLevel'],
    };
    const changes = { useXmasLevel: true, betweenPosition: true, ...HANDLE };
    const events = [
        shutter('Cover', 'cover.kitchen', changes),
        shutter('Number', 'number.blind', changes),
        shutter('Input', 'input_number.dachfenster', changes),
    ];
    const page = await open({ language: 'de', config: makeConfig({ events }) });
    for (const [index, isCover] of [true, false, false].entries()) {
        await openEditor(page, index);
        for (const [tab, attrs] of Object.entries(LEVELS)) {
            await editorTab(page, tab);
            const blocked = () => page.locator(`.editor [data-tab="${tab}"] .badge`).isVisible();
            for (const attr of attrs) {
                const input = cell(page, attr).locator('input');
                const help = cell(page, attr).locator('.help');
                await fill(input, '-1');
                assert.equal(await help.innerText(), 'Erlaubtes Minimum: 0', attr);
                assert.ok(await blocked(), attr);
                await fill(input, '255');
                assert.equal(await help.innerText(), `${isCover ? 'Erlaubtes' : 'Empfohlenes'} Maximum: 100`, attr);
                assert.equal(await blocked(), isCover, attr);
                if (isCover) {
                    await fill(input, '100');
                    assert.equal(await blocked(), false, attr);
                }
            }
        }
        await closeEditor(page);
    }
    await openSettings(page, 'settings');
    const alarms = ['Wind1', 'Wind2', 'Rain', 'Frost', 'Fire'].map(name => `alarm${name}Level`);
    for (const attr of alarms) {
        await fill(cell(page, attr).locator('input'), '255');
        assert.equal(await cell(page, attr).locator('.help').innerText(), 'Empfohlenes Maximum: 100');
    }
    const saved = await save(page);
    assert.ok(alarms.every(attr => saved[attr] === 255));
    for (const [index, value] of ['100', '255', '255'].entries()) {
        for (const attr of Object.values(LEVELS).flat()) {
            assert.strictEqual(saved.events[index][attr], value, `${index} ${attr}`);
        }
    }

    // the same values are not allowed any more when a cover is selected
    await openEditor(page, 1);
    await pick(page, cell(page, 'name'), 'cover.bedroom');
    const count = (await calls(page, 'shuttercontrol/config/save')).length;
    await action(page, 'save').click();
    assert.equal(await focused(page, 'attr'), 'heightUp');
    assert.equal((await calls(page, 'shuttercontrol/config/save')).length, count);
};

/** Texts and selected value of the states of the window contact */
const contactState = async (page, attr) => {
    const select = cell(page, attr).locator('select');
    return { visible: await select.isVisible(), value: await select.inputValue(), options: await optionTexts(select), help: await cell(page, attr).locator('.help').textContent() };
};
const contactValues = async (page, index) => {
    const event = (await draft(page)).events[index];
    return [event.triggerID, event.triggerState, event.triggerStateTilted];
};
const MISSING = /^Bitte den Zustand bei geschlossenem Fenster auswählen/;

tests['editor: a long value of a list does not reach the arrow'] = async open => {
    const page = await open({ language: 'de', width: 400, narrow: true });
    await openEditor(page);
    await editorTab(page, 'sun');
    const select = cell(page, 'type').locator('select');
    const height = () => select.evaluate(el => el.offsetHeight);
    await select.selectOption('off');
    assert.equal(await height(), 48);
    await select.selectOption('in- & outside temperature and direction');
    // two lines, browsers without support cut the text off
    if (await page.evaluate(() => CSS.supports('appearance', 'base-select'))) {
        assert.ok((await height()) > 60);
    }
};

tests['window contact: states of a binary sensor, true and false of older versions'] = async open => {
    const page = await open({ language: 'de' });
    await openEditor(page);
    // stored is "false"
    const options = [['none', 'Bitte einen Wert auswählen'], ['off', 'Geschlossen (aktuell)'], ['on', 'Offen']];
    let closed = await contactState(page, 'triggerState');
    assert.deepEqual(closed, { visible: true, value: 'off', options, help: '' });
    assert.equal((await contactState(page, 'triggerStateTilted')).visible, false);
    assert.equal(await cell(page, 'triggerDriveTildet').isVisible(), false);
    assert.equal(await isDirty(page), false);
    assert.equal(await cell(page, 'triggerID').locator('.help').innerText(), 'Aktueller Wert: Geschlossen');
    await page.evaluate(() => window.mock.setEntity('binary_sensor.kitchen_window', 'on'));
    await settled(page);
    closed = await contactState(page, 'triggerState');
    assert.deepEqual(closed.options.slice(1), [['off', 'Geschlossen'], ['on', 'Offen (aktuell)']]);
    // nothing of the values true, false, 0, 1, 2 is shown
    const text = await page.locator('.editor .card', { hasText: 'Fensterkontakt' }).last().evaluate(el => el.textContent);
    assert.doesNotMatch(text, /true|false|\b[012]\b/);

    // a value the contact never has and a stored state "tilted" are visible
    for (const [attr, value] of [['triggerState', '0'], ['triggerStateTilted', '2']]) {
        await page.evaluate(([a, v]) => window.mock.panel.store.updateShutter(0, { [a]: v }), [attr, value]);
        const state = await contactState(page, attr);
        assert.deepEqual([state.visible, state.value, state.help], [true, value, 'Die ausgewählte Entität kennt diesen Zustand nicht'], attr);
    }
    await cell(page, 'triggerState').locator('select').selectOption('off');
    await cell(page, 'triggerStateTilted').locator('select').selectOption('none');
    assert.equal((await contactState(page, 'triggerStateTilted')).visible, false);
    assert.deepEqual((await save(page)).events[0], { ...makeConfig().events[0], triggerState: 'off' });
};

tests['window contact: a new contact'] = async open => {
    const page = await open({ language: 'de' });
    await page.evaluate(() => {
        window.mock.setEntity('input_select.window', 'gekippt', { friendly_name: 'Auswahl', options: ['zu', 'gekippt', 'auf'] });
        window.mock.setEntity('sensor.number', '0.0', { friendly_name: 'Zahl' });
        window.mock.setEntity('cover.roof', 'open', { friendly_name: 'Dachluke', device_class: 'door', current_position: 30 });
        window.mock.setEntity('binary_sensor.other', 'off', { friendly_name: 'Anderes', device_class: 'window' });
        window.mock.setEntity('sensor.gone', 'unavailable', { friendly_name: 'Weg' });
    });
    await openEditor(page, 1);
    const choose = id => pick(page, cell(page, 'triggerID'), id);
    assert.equal((await contactState(page, 'triggerState')).visible, false);
    await choose('binary_sensor.kitchen_window');
    assert.deepEqual(await contactValues(page, 1), ['binary_sensor.kitchen_window', 'off', 'none']);
    // another one of the same kind keeps the choice
    await cell(page, 'triggerState').locator('select').selectOption('on');
    await choose('binary_sensor.other');
    assert.deepEqual(await contactValues(page, 1), ['binary_sensor.other', 'on', 'none']);

    await choose('sensor.handle');
    assert.deepEqual(await contactValues(page, 1), ['sensor.handle', 'closed', 'none']);
    assert.equal(await cell(page, 'triggerDriveTildet').isVisible(), false);
    await cell(page, 'triggerStateTilted').locator('select').selectOption('tilted');
    assert.equal(await cell(page, 'triggerDriveTildet').isVisible(), true);

    // the state "closed" is not obvious: it has to be chosen
    await choose('input_select.window');
    assert.deepEqual(await contactValues(page, 1), ['input_select.window', 'none', 'none']);
    let state = await contactState(page, 'triggerState');
    assert.deepEqual(state.options.slice(1), [['zu', 'zu'], ['gekippt', 'gekippt (aktuell)'], ['auf', 'auf']]);
    assert.match(state.help, MISSING);
    await action(page, 'save').click();
    assert.equal(await focused(page, 'attr'), 'triggerState');
    assert.equal((await calls(page, 'shuttercontrol/config/save')).length, 0);
    await cell(page, 'triggerState').locator('select').selectOption('zu');
    assert.equal((await contactState(page, 'triggerState')).help, '');

    // a sensor without a list of states: the current one or any text, exactly as Home Assistant stores it
    await choose('sensor.number');
    state = await contactState(page, 'triggerState');
    assert.deepEqual(state.options.slice(1), [['0.0', '0.0 (aktuell)'], ['__other__', 'Anderer Zustand …']]);
    assert.match(state.help, MISSING);
    await cell(page, 'triggerState').locator('select').selectOption('0.0');
    await cell(page, 'triggerStateTilted').locator('select').selectOption('__other__');
    await page.keyboard.type('1.0');
    await page.evaluate(() => window.mock.setEntity('sensor.number', '2.0'));
    await settled(page);
    await page.keyboard.type('0');
    await page.keyboard.press('Tab');
    assert.deepEqual(await contactValues(page, 1), ['sensor.number', '0.0', '1.00']);
    assert.deepEqual((await contactState(page, 'triggerState')).options.slice(1, -1), [['2.0', '2.0 (aktuell)'], ['0.0', '0.0']]);
    assert.equal((await contactState(page, 'triggerStateTilted')).value, '1.00');

    await choose('cover.roof');
    assert.deepEqual(await contactValues(page, 1), ['cover.roof', 'closed', 'none']);
    assert.deepEqual((await contactState(page, 'triggerState')).options.slice(1), [['closed', 'closed'], ['open', 'open (aktuell)']]);
    await choose('sensor.gone');
    assert.deepEqual((await contactState(page, 'triggerState')).options.map(([value]) => value), ['none', '__other__']);
    await cell(page, 'triggerID').locator('.clear').click();
    assert.deepEqual(await contactValues(page, 1), ['', 'none', 'none']);
    assert.equal(await isDirty(page), false);
};

tests['window contact: a saved contact without the state "closed" is shown but does not block'] = async open => {
    const page = await open({ language: 'de' });
    await openEditor(page, 2);
    assert.match((await contactState(page, 'triggerState')).help, MISSING);
    await cell(page, 'LateDown').evaluate(el => el.querySelector('input').click());
    await save(page);
};

tests['entity field: hints for entities without on / off or without a number'] = async open => {
    const page = await open({ language: 'de' });
    await page.evaluate(() => window.mock.setEntity('person.me', 'home', { friendly_name: 'Ich' }));
    await openSettings(page, 'settings');
    const alarm = cell(page, 'alarmWind1');
    await pick(page, alarm, 'person.me');
    assert.match(await alarm.locator('.help').innerText(), /^Aktueller Wert: home · Diese Entität meldet nicht an oder aus/);
    await pick(page, alarm, 'input_boolean.presence');
    assert.equal(await alarm.locator('.help').innerText(), 'Aktueller Wert: on');
    const light = cell(page, 'lightsensorUpDown');
    await pick(page, light, 'person.me');
    assert.match(await light.locator('.help').innerText(), /liefert keine Zahl$/);
};

tests['units: setpoints have the unit of their sensor'] = async open => {
    const page = await open({ language: 'en' });
    await page.evaluate(() => {
        window.mock.setEntity('sensor.fahrenheit', '70', { friendly_name: 'Porch', device_class: 'temperature', unit_of_measurement: '°F' });
        window.mock.setEntity('sensor.klx', '7', { friendly_name: 'Sun', device_class: 'illuminance', unit_of_measurement: 'klx' });
    });
    await openEditor(page);
    await editorTab(page, 'sun');
    const unit = attr => cell(page, attr).locator('.unit').innerText();
    assert.deepEqual([await unit('tempOutside'), await unit('valueLight')], ['°C', 'lux']);
    await pick(page, cell(page, 'outsideTempSensor'), 'sensor.fahrenheit');
    await pick(page, cell(page, 'lightSensor'), 'sensor.klx');
    assert.deepEqual([await unit('tempOutside'), await unit('tempInside'), await unit('valueLight')], ['°F', '°C', 'klx']);
    const outside = cell(page, 'tempOutside');
    await fill(outside.locator('input'), '80');
    assert.equal(await outside.locator('.help').innerText(), '');
    await fill(outside.locator('input'), '10');
    assert.equal(await outside.locator('.help').innerText(), 'Recommended minimum: 32');
    await closeEditor(page);
    // Home Assistant with °F: the defaults of a new shutter are converted
    await page.evaluate(() => {
        const { panel } = window.mock;
        panel.hass = { ...panel.hass, config: { ...panel.hass.config, unit_system: { temperature: '°F' } } };
    });
    await addManually(page);
    await page.locator('dialog [data-entity="cover.bedroom"]').click();
    const event = (await draft(page)).events.at(-1);
    assert.deepEqual([event.tempInside, event.tempOutside, event.tempHeatProtection], ['73', '73', '86']);
    await editorTab(page, 'sun');
    assert.equal(await cell(page, 'tempInside').locator('input').inputValue(), '73');
    assert.equal(await unit('tempInside'), '°F');
};

tests['entity field: selection with keyboard, unknown and deleted entities'] = async open => {
    const page = await open();
    await openSettings(page, 'settings');
    const field = cell(page, 'lightsensorUpDown');
    const search = page.locator('dialog input[type="search"]');
    const items = page.locator('dialog .entity-item');
    await field.locator('.picker').focus();
    await page.keyboard.press('Enter');
    await page.keyboard.type('hell');
    assert.equal(await items.count(), 1);
    await page.keyboard.press('ArrowDown');
    await page.keyboard.press('Enter');
    assert.equal(await entityOf(field), 'sensor.lux');
    assert.equal(await field.locator('.entity-name').innerText(), 'Helligkeit');
    assert.equal(await focused(page, 'attr'), 'lightsensorUpDown');
    assert.match(await field.locator('.help').innerText(), /12000 lx/);
    await page.evaluate(() => window.mock.setEntity('sensor.lux', '5'));
    await settled(page);
    assert.match(await field.locator('.help').innerText(), /5 lx/);
    // an entity that does not exist (yet)
    await field.locator('.picker').click();
    assert.equal(await page.locator('dialog .selected').getAttribute('data-entity'), 'sensor.lux');
    await search.fill('sensor.gone');
    assert.equal(await items.count(), 1);
    await page.keyboard.press('Enter');
    assert.match(await field.innerText(), /not found/);
    assert.equal((await draft(page)).lightsensorUpDown, 'sensor.gone');
    // no entity ID
    await field.locator('.picker').click();
    await search.fill('hm-rpc.0.X');
    assert.equal(await items.count(), 0);
    assert.match(await page.locator('dialog').innerText(), /No matching entities found/);
    // the first key only clears the search
    await page.keyboard.press('Escape');
    await page.keyboard.press('Escape');
    assert.equal((await draft(page)).lightsensorUpDown, 'sensor.gone');
    await field.locator('.clear').click();
    assert.equal((await draft(page)).lightsensorUpDown, '');
    // filter, show all, limited list
    await field.locator('.picker').click();
    assert.ok((await items.count()) < 10);
    await page.locator('dialog .show-all').click();
    assert.equal(await items.count(), 200);
    assert.match(await page.locator('dialog .picker-note').innerText(), /More entities: \d+/);
    await search.fill('lamp');
    assert.match(await items.innerText(), /<img src=x/);
    assert.equal(await page.evaluate(() => window.xss), undefined);
    await items.click();
    assert.equal((await draft(page)).lightsensorUpDown, 'light.lamp');
};

tests['updates of hass keep focus, text, cursor and scroll position'] = async open => {
    const page = await open();
    await openSettings(page, 'settings');
    const input = cell(page, 'XMasEnd').locator('input');
    await input.scrollIntoViewIfNeeded();
    await input.fill('06.0');
    await page.keyboard.press('ArrowLeft');
    const read = () =>
        page.evaluate(() => {
            const el = window.mock.panel.shadowRoot.activeElement;
            return [el.value, el.selectionStart, el.closest('.content').scrollTop];
        });
    const before = await read();
    assert.ok(before[2] > 0);
    const update = async () => {
        for (let i = 0; i < 20; i++) {
            await page.evaluate(n => window.mock.setEntity('cover.kitchen', 'open', { current_position: n }), i);
            await page.evaluate(n => window.mock.setValue('info.Azimut', n), i);
        }
        await settled(page);
    };
    await update();
    assert.deepEqual(await read(), before);
    // the same for the list of entities
    await cell(page, 'alarmFire').locator('.picker').click();
    const search = page.locator('dialog input');
    await search.fill('presence');
    await update();
    assert.equal(await search.inputValue(), 'presence');
    assert.ok(await search.evaluate(el => el.getRootNode().activeElement === el));
};

tests['save: payload, errors of the backend, discard'] = async open => {
    const config = makeConfig();
    config.W_shutterDownLiving = '5:00';
    config.events[0] = { ...config.events[0], heightDown: 0, direction: 0, currentAction: 'up', triggerHeight: 5 };
    const page = await open({ config });
    assert.equal(await isDirty(page), false);
    await openSettings(page, 'areas');
    assert.equal(await cell(page, 'W_shutterDownLiving').locator('input').inputValue(), '05:00');
    await fill(cell(page, 'driveDelayUpLiving').locator('input'), '5');
    await page.evaluate(() => (window.mock.fail['shuttercontrol/config/save'] = 'events[0]: broken <b>'));
    await action(page, 'save').click();
    await page.waitForFunction(() => window.toasts.length);
    assert.equal(await lastToast(page), 'Saving failed: events[0]: broken <b>');
    assert.ok(await isDirty(page));
    await page.evaluate(() => (window.mock.fail = {}));
    const saved = await save(page);
    // strings for the shutters, times with leading zero, no runtime fields, unknown native keys are kept
    assert.strictEqual(saved.events[0].heightDown, '0');
    assert.strictEqual(saved.events[0].direction, '0');
    assert.ok(!('currentAction' in saved.events[0]) && !('triggerHeight' in saved.events[0]));
    assert.equal(saved.W_shutterDownLiving, '05:00');
    assert.equal(saved.driveDelayUpLiving, 5);
    assert.equal(saved.sunProtecEnum, '');
    assert.deepEqual(Object.keys(saved).sort(), Object.keys(defaults).sort());
    // discard
    await fill(cell(page, 'driveDelayUpLiving').locator('input'), '9');
    await action(page, 'discard').click();
    await page.locator('dialog .btn.danger').click();
    assert.equal(await cell(page, 'driveDelayUpLiving').locator('input').inputValue(), '5');
    assert.equal(await isDirty(page), false);
};

tests['unsaved changes: leaving and coming back'] = async open => {
    const page = await open();
    await openSettings(page, 'areas');
    const input = cell(page, 'driveDelayUpLiving').locator('input');
    const prevented = () => page.evaluate(() => !window.dispatchEvent(new Event('beforeunload', { cancelable: true })));
    assert.equal(await prevented(), false);
    await fill(input, '77');
    assert.equal(await prevented(), true);
    await page.locator('#other').dispatchEvent('click', { button: 0 });
    await page.locator('dialog .btn', { hasText: 'Stay' }).click();
    assert.equal(await page.evaluate(() => window.navigated), undefined);
    // e.g. the back button: the draft comes back with the panel
    await page.evaluate(() => {
        window.mock.panel.remove();
        window.mock.attach();
    });
    await action(page, 'save').waitFor();
    assert.equal(await lastToast(page), 'Your unsaved changes were restored');
    assert.equal((await draft(page)).driveDelayUpLiving, 77);
    await page.locator('#other').dispatchEvent('click', { button: 0 });
    await page.locator('dialog .btn.filled').click();
    await page.waitForFunction(() => window.navigated === '/lovelace/0');
    assert.equal((await lastCall(page, 'shuttercontrol/config/save')).config.driveDelayUpLiving, 77);
    assert.equal(await prevented(), false);
};

tests['unsaved changes: survive a panel that is replaced before it is loaded'] = async open => {
    const page = await open();
    await openEditor(page);
    await fill(cell(page, 'elevation').locator('input'), '33');
    // Home Assistant does this while it starts
    await page.evaluate(() => {
        for (let i = 0; i < 3; i++) {
            window.mock.panel.remove();
            window.mock.attach();
        }
    });
    await action(page, 'save').waitFor();
    assert.equal((await draft(page)).events[0].elevation, '33');
};

tests['editor: the back button leads to the page before'] = async open => {
    const page = await open();
    const editor = page.locator('.editor');
    const selected = () => page.locator('.main .tab.active').getAttribute('data-tab');
    await tile(page, 'Küche').locator('[data-action="details"]').click();
    await action(page, 'edit-shutter').click();
    await closeEditor(page);
    assert.equal(await selected(), 'overview');
    await openEditor(page);
    await page.goBack();
    await editor.waitFor({ state: 'detached' });
    assert.equal(await selected(), 'shutters');
    // the entry of the history is active again, but the settings are closed: forward button or reload of the browser
    await page.goForward();
    await openEditor(page);
    await page.goBack();
    await editor.waitFor({ state: 'detached' });
    await openEditor(page);
    await page.evaluate(() => {
        window.mock.panel.remove();
        window.mock.attach();
    });
    await openEditor(page);
    await closeEditor(page);
};

tests['export and import'] = async open => {
    const page = await open({ language: 'de' });
    await action(page, 'more').click();
    await action(page, 'export').click();
    const exported = JSON.parse(await page.locator('dialog textarea').inputValue());
    assert.deepEqual(exported.native, makeConfig());
    const download = page.waitForEvent('download');
    await action(page, 'download').click();
    assert.match((await download).suggestedFilename(), /^shuttercontrol-.*\.json$/);
    await page.keyboard.press('Escape');

    const load = async text => {
        await action(page, 'more').click();
        await action(page, 'import').click();
        await page.locator('dialog input[type="file"]').setInputFiles({ name: 'x.json', mimeType: 'application/json', buffer: Buffer.from(text) });
        await page.waitForFunction(() => window.mock.panel.shadowRoot.querySelector('dialog textarea').value);
        await page.locator('dialog .btn.filled').click();
    };
    await load('{');
    assert.match(await page.locator('dialog .help.error').innerText(), /kein gültiges JSON/);
    await page.keyboard.press('Escape');
    await load('{"a": 1}');
    assert.match(await page.locator('dialog .help.error').innerText(), /keine Sicherung von ShutterControl/);
    await page.keyboard.press('Escape');

    // other files
    for (const other of [
        { 'system.adapter.shuttercontrol.0': { _id: 'x', native: { events: [] } } },
        { native: { events: 1 } },
        { native: null },
        { views: [] },
        [],
        null,
    ]) {
        await load(JSON.stringify(other));
        assert.match(await page.locator('dialog .help.error').innerText(), /keine Sicherung von ShutterControl/, JSON.stringify(other));
        await page.keyboard.press('Escape');
    }

    // backup of version 0.2.0: no areas, "true" and "false" for the contact, a deleted entity
    const old = makeConfig({ astroDelayUp: 15, somethingOld: 1, HolidayDP: 'input_boolean.gone' });
    for (const key of ['areas', 'lastArea', 'nameLiving', 'nameSleep', 'nameChildren', 'betweenPositionTime']) {
        delete old[key];
    }
    old.events = [
        { ...old.events[0], triggerStateTilted: 'none', currentAction: 'up', foo: 1 },
        { enabled: true, shutterName: 'Bad', name: 'cover.gone', heightDown: 0, triggerID: 'binary_sensor.kitchen_window', triggerState: false },
    ];
    await load(JSON.stringify({ native: old }));
    const result = await page.locator('dialog').innerText();
    assert.match(result, /Importierte Geräte: 2\./);
    assert.match(result, /somethingOld, events.foo/);
    assert.match(result, /Entität, die es in Home Assistant nicht gibt: 2/);
    await page.locator('dialog .btn.filled').click();
    const data = await draft(page);
    assert.deepEqual([data.astroDelayUp, data.areas, data.betweenPositionTime], [15, [], '22:00']);
    assert.equal('somethingOld' in data, false);
    const [first, event] = data.events;
    assert.deepEqual(first, makeConfig().events[0]);
    assert.deepEqual([event.enabled, event.heightDown, event.triggerState, event.heightUp, event.LateDown], [true, '0', 'false', '100', false]);
    assert.deepEqual(Object.keys(event).sort(), Object.keys(newShutter).filter(k => !/current|oldH|firstC|triggerHeight|triggerAction|timerid|alarmTr|lastAuto/.test(k)).sort());
    await openEditor(page, 1);
    assert.equal(await cell(page, 'name').locator('.help').innerText(), 'Entität in Home Assistant nicht gefunden');
    assert.equal((await contactState(page, 'triggerState')).value, 'off');
    assert.deepEqual((await save(page)).events, data.events);
};

const areaCell = (page, id, key) => cell(page, `${id}.${key}`);
const areaCard = (page, id) => page.locator(`details[data-section="${id}"]`);
const areaTitle = (page, id) => areaCard(page, id).locator('.expansion-title').innerText();
const overviewAreas = page => page.locator('.section[data-area] .section-title').allInnerTexts();

tests['overview: only areas that a shutter uses are shown'] = async open => {
    const areas = [ownArea(1, 'Büro'), ownArea(2, 'Leer')];
    const config = makeConfig({ areas });
    // the kitchen shutter stays in the living area
    const types = [
        ['lightsensor', 'lightsensor'],
        // the sleep area only closes it, the children area is used with the automatic
        ['living', 'sleep'],
        ['children-auto', 'sunset'],
        // disabled shutter
        ['area1', 'sunset'],
    ];
    types.forEach(([typeUp, typeDown], i) => (config.events[i + 1] = { ...config.events[i + 1], typeUp, typeDown }));
    config.events[3] = { ...config.events[3], enabled: true };
    config.events[4] = { ...config.events[4], enabled: false };
    const page = await open({ language: 'de', config });
    const ids = () => page.locator('.section[data-area]').evaluateAll(els => els.map(el => el.dataset.area));
    assert.deepEqual(await ids(), ['living', 'sleep', 'children', 'area1']);
    assert.equal(await page.locator('[data-area="sleep"] .section-note').innerText(), 'Schließt hier auch: Schlafzimmer');
    assert.equal(await page.locator('[data-area="area1"] [data-shutter]').count(), 1);
    // all areas are still on their page
    await goto(page, 'areas');
    assert.deepEqual(
        await page.locator('details[data-section]:visible').evaluateAll(els => els.map(el => el.dataset.section)),
        ['living', 'sleep', 'children', 'area1', 'area2'],
    );
    // the empty area appears with its first shutter and disappears with its last one, after saving
    for (const [type, expected] of [['area2', ['living', 'sleep', 'children', 'area1', 'area2']], ['sunrise', ['living', 'sleep', 'children', 'area1']]]) {
        const before = await ids();
        await openEditor(page, 6);
        await cell(page, 'typeUp').locator('select').selectOption(type);
        await closeEditor(page);
        await goto(page, 'overview');
        assert.deepEqual(await ids(), before);
        await save(page);
        await goto(page, 'overview');
        assert.deepEqual(await ids(), expected);
    }
};

tests['areas: only sun protection hides the drive times'] = async open => {
    const config = makeConfig({ areas: [ownArea(1, 'Terrasse')] });
    const page = await open({ language: 'de', config });
    await openSettings(page, 'areas');
    const own = key => areaCell(page, 'area1', key);
    await own('automatic').locator('select').selectOption('SunProtect');
    await cell(page, 'livingAutomatic').locator('select').selectOption('livingSunProtect');
    for (const key of ['W_shutterUpMin', 'W_shutterUpMax', 'WE_shutterDownMin', 'WE_shutterDown', 'driveDelayUp', 'schoolfree', 'triggerAuto']) {
        assert.equal(await own(key).isVisible(), false, key);
    }
    assert.equal(await cell(page, 'W_shutterDownLiving').isVisible(), false);
    // the buttons of all areas and the late closing use it
    assert.equal(await cell(page, 'driveDelayUpLiving').isVisible(), true);
    assert.equal(await areaCard(page, 'area1').locator('.times').isVisible(), false);
    assert.match(await areaCard(page, 'area1').locator('.sun-only').innerText(), /nicht nach Zeit/);
    assert.equal(await areaCard(page, 'area1').locator('.expansion-head .help').innerText(), 'Nur Sonnenschutz · Geräte: 0');
    const saved = await save(page);
    assert.deepEqual([saved.livingAutomatic, saved.areas[0].automatic, saved.areas[0].W_shutterDown], ['livingSunProtect', 'SunProtect', '20:00']);
};

tests['overview: area with only sun protection has no drives'] = async open => {
    const config = makeConfig({ areas: [ownArea(1, 'Terrasse', { automatic: 'SunProtect' })] });
    config.events = config.events.map(event => ({ ...event, enabled: true, typeUp: 'off', typeDown: 'off' }));
    config.events[0] = { ...config.events[0], deviceType: 'awning', typeUp: 'area1', typeDown: 'area1' };
    const page = await open({ language: 'de', config });
    const section = page.locator('.section[data-area="area1"]');
    assert.equal(await section.locator('[data-shutter="Küche"]').count(), 1);
    assert.equal(await section.locator('.section-times').innerText(), 'Nur Sonnenschutz');
    assert.equal(await section.locator('input[data-state="control.autoArea1"]').count(), 0);
    assert.equal(await page.locator('.day-drive').count(), 0);
    await section.locator('[data-action="area-details"]').click();
    assert.match(await page.locator('dialog[open]').innerText(), /nicht nach Zeit/);
    assert.equal(await page.locator('dialog[open] input').count(), 0);
};

tests['areas: a device without area times is assigned'] = async open => {
    const config = makeConfig({ areas: [ownArea(1, 'Terrasse')] });
    config.events = config.events.map(event => ({ ...event, enabled: true, typeUp: 'off', typeDown: 'off' }));
    config.events[0] = { ...config.events[0], typeUp: 'living', typeDown: 'living' };
    config.events[1] = { ...config.events[1], typeUp: 'lightsensor', typeDown: 'elevation' };
    const page = await open({ language: 'de', config });
    await openEditor(page, 0);
    assert.equal(await cell(page, 'area').isVisible(), false);
    await cell(page, 'typeDown').locator('select').selectOption('lightsensor');
    assert.equal(await cell(page, 'area').isVisible(), true);
    await cell(page, 'area').locator('select').selectOption('sleep');
    await closeEditor(page);
    await openEditor(page, 1);
    assert.deepEqual((await optionTexts(cell(page, 'area'))).map(([value]) => value), ['', 'living', 'sleep', 'children', 'area1']);
    await cell(page, 'area').locator('select').selectOption('area1');
    await closeEditor(page);
    const saved = await save(page);
    assert.deepEqual(saved.events.slice(0, 3).map(e => e.area), ['sleep', 'area1', '']);
    await goto(page, 'overview');
    const section = id => page.locator(`.section[data-area="${id}"]`);
    assert.equal(await section('area1').locator('[data-shutter="Wohnzimmer links"]').count(), 1);
    // nobody uses the times of the area
    assert.equal(await section('area1').locator('.section-times').innerText(), '');
    assert.equal(await section('area1').locator('input[data-state="control.autoArea1"]').count(), 0);
    assert.equal(await section('living').locator('[data-shutter="Küche"]').count(), 1);
    assert.match(await section('sleep').innerText(), /Küche/);
    // the deleted area leaves the type of control as it is
    await openSettings(page, 'areas');
    await rowAction(page, areaCard(page, 'area1'), 'area-delete');
    const dialog = page.locator('dialog');
    assert.deepEqual(await dialog.locator('li').allInnerTexts(), ['Wohnzimmer links']);
    assert.deepEqual((await optionTexts(dialog))[0], ['off', 'Ohne Bereich']);
    await dialog.locator('.btn.danger').click();
    const event = (await draft(page)).events[1];
    assert.deepEqual([event.typeUp, event.typeDown, event.area], ['lightsensor', 'elevation', '']);
};

tests['areas: add, edit, reorder and save'] = async open => {
    const page = await open({ language: 'de' });
    await goto(page, 'areas');
    // the built-in areas have no menu
    assert.equal(await page.locator('details:visible').count(), 3);
    assert.equal(await action(page, 'area-menu').count(), 0);
    assert.match(await page.locator('.note:visible').innerText(), /fest eingebaut/);
    // with the keyboard: the name is selected and can be replaced
    await action(page, 'area-add').focus();
    await page.keyboard.press('Enter');
    assert.equal(await areaCell(page, 'area1', 'name').locator('input').inputValue(), 'Bereich 1');
    await page.keyboard.type('  Büro ');
    assert.equal(await areaTitle(page, 'area1'), 'Büro');
    assert.deepEqual(await optionTexts(areaCell(page, 'area1', 'automatic')), [
        ['Time', 'Feste Uhrzeiten'],
        ['SunriseSunset', 'Sonnenauf- und -untergang'],
        ['GoldenHour', 'Goldene Stunde'],
        ['SunProtect', 'Nur Sonnenschutz (keine Fahrzeiten)'],
    ]);
    const expected = ownArea(1, 'Büro');
    for (const [key, value] of Object.entries(expected)) {
        if (/shutter/.test(key)) {
            assert.equal(await areaCell(page, 'area1', key).locator('input').inputValue(), value, key);
        }
    }
    for (const [i, key] of Object.keys(expected).filter(k => /shutter/.test(k)).entries()) {
        expected[key] = `0${i + 1}:15`;
        await fill(areaCell(page, 'area1', key).locator('input'), expected[key]);
    }
    await fill(areaCell(page, 'area1', 'driveDelayUp').locator('input'), '25');
    expected.driveDelayUp = 25;
    await areaCell(page, 'area1', 'automatic').locator('select').selectOption('GoldenHour');
    expected.automatic = 'GoldenHour';
    for (const mode of ['Time', 'GoldenHour']) {
        await areaCell(page, 'area1', 'automatic').locator('select').selectOption(mode);
        for (const key of ['W_shutterUpMin', 'WE_shutterUpMin']) {
            assert.equal(await areaCell(page, 'area1', key).isVisible(), mode !== 'Time');
        }
    }
    assert.equal(await areaCard(page, 'area1').locator('.expansion-head .help').innerText(), 'öffnet 01:15 – 02:15 · schließt 03:15 – 04:15 · Geräte: 0');
    await areaCell(page, 'area1', 'schoolfree').locator('input').click();
    expected.schoolfree = true;
    await pick(page, areaCell(page, 'area1', 'triggerAuto'), 'input_boolean.presence');
    expected.triggerAuto = 'input_boolean.presence';

    // two more, the order is changed with the keyboard
    for (const name of ['Bad', 'Keller']) {
        await action(page, 'area-add').click();
        await page.keyboard.type(name);
    }
    const order = async () => (await draft(page)).areas.map(a => a.id).join();
    assert.equal(await rowAction(page, areaCard(page, 'area1'), 'area-up'), false);
    assert.equal(await rowAction(page, areaCard(page, 'area3'), 'area-down'), false);
    await areaCard(page, 'area3').locator('[data-action="area-menu"]').focus();
    await page.keyboard.press('Enter');
    await page.keyboard.press('Enter');
    assert.equal(await order(), 'area1,area3,area2');
    // the focus is still on the menu of the area
    assert.equal(await focused(page, 'section'), 'area3');
    await page.keyboard.press('Enter');
    await page.keyboard.press('Enter');
    assert.equal(await order(), 'area3,area1,area2');
    assert.deepEqual(
        await page.locator('details:visible').evaluateAll(els => els.map(el => el.dataset.section)),
        ['living', 'sleep', 'children', 'area3', 'area1', 'area2'],
    );
    const saved = await save(page);
    assert.deepEqual(saved, { ...makeConfig(), areas: [ownArea(3, 'Keller'), expected, ownArea(2, 'Bad')] });
    assert.equal(await areaCell(page, 'area1', 'name').locator('input').inputValue(), 'Büro');
    // ids of saved areas are not used again
    await rowAction(page, areaCard(page, 'area3'), 'area-delete');
    await page.locator('dialog .btn.danger').click();
    await action(page, 'area-add').click();
    assert.equal(await order(), 'area1,area2,area4');
};

tests['areas: the id of a deleted area is not used again'] = async open => {
    const page = await open({ language: 'de', config: { ...makeConfig(), lastArea: 4 } });
    await goto(page, 'areas');
    await action(page, 'area-add').click();
    assert.equal((await draft(page)).areas[0].id, 'area5');
};

tests['documentation in the language of the user'] = async open => {
    for (const [language, folder] of [['de', 'de'], ['en', 'en'], ['fr', 'en']]) {
        const page = await open({ language });
        await page.evaluate(() => (window.open = url => (window.opened = url)));
        await action(page, 'more').click();
        await page.locator('[role=menuitem]').nth(2).click();
        assert.equal(
            await page.evaluate(() => window.opened),
            `https://github.com/simatec/ha-shuttercontrol/blob/main/docs/${folder}/README.md`,
        );
    }
};

tests['areas: rename a built-in area'] = async open => {
    const config = makeConfig();
    config.events[1] = { ...config.events[1], typeUp: 'living-auto', typeDown: 'sleep' };
    const page = await open({ language: 'de', config });
    await openSettings(page, 'areas');
    const input = cell(page, 'nameLiving').locator('input');
    assert.equal(await input.getAttribute('placeholder'), 'Wohnbereich');
    const name = 'Erdgeschoss $& {area} %s';
    await input.pressSequentially(name);
    assert.equal(await areaTitle(page, 'living'), name);
    assert.equal(await areaTitle(page, 'sleep'), 'Schlafbereich');
    await goto(page, 'shutters');
    assert.deepEqual(await row(page, 1).locator('.cell-type').allInnerTexts(), [`${name} (Automatik)`, 'Schlafbereich']);
    // the overview shows the saved configuration
    await goto(page, 'overview');
    assert.equal((await overviewAreas(page))[0], 'Wohnbereich');
    const saved = await save(page);
    assert.deepEqual(saved, { ...config, nameLiving: name });
    assert.equal((await overviewAreas(page))[0], name);
    assert.equal(await page.locator('[data-action="closeLiving"]').getAttribute('aria-label'), `${name} schließen`);
    assert.equal(await page.locator('input[data-state="control.autoLiving"]').getAttribute('aria-label'), `Automatik ${name}`);
    // empty: the default name is back
    await openSettings(page, 'areas');
    await input.fill('');
    assert.equal(await areaTitle(page, 'living'), 'Wohnbereich');
    assert.deepEqual(await save(page), config);
    await goto(page, 'overview');
    assert.equal((await overviewAreas(page))[0], 'Wohnbereich');
};

tests['areas: own icons'] = async open => {
    const config = makeConfig({ areas: [ownArea(1, 'Büro')], iconSleep: 'my:moon' });
    config.events[1] = { ...config.events[1], typeUp: 'sleep' };
    config.events[2] = { ...config.events[2], typeUp: 'area1' };
    const page = await open({ language: 'de', config });
    const overviewIcon = id => page.locator(`[data-area="${id}"] .section-main > ha-icon`).evaluateAll(els => els.map(el => el.icon));
    const cardIcon = id => page.locator(`[data-section="${id}"] .expansion-icon`);
    const cardName = id => cardIcon(id).locator('ha-icon').evaluateAll(els => els.map(el => el.icon));
    // the default icon is shown until the component of Home Assistant is available
    assert.equal(await page.locator('[data-area="sleep"] .section-main > svg').count(), 1);
    await page.evaluate(() => customElements.define('ha-icon', class extends HTMLElement {}));
    assert.deepEqual(await overviewIcon('sleep'), ['my:moon']);
    await openSettings(page, 'areas');
    const field = attr => cell(page, attr).locator('.picker');
    const grid = page.locator('dialog .icon-item');
    const names = () => grid.evaluateAll(els => els.map(el => el.dataset.icon));
    const search = page.locator('dialog input');
    assert.equal(await field('iconLiving').innerText(), 'Standardsymbol');
    assert.equal(await cell(page, 'iconLiving').locator('.clear').isVisible(), false);
    // built-in area, by search with a keyword
    await field('iconLiving').click();
    assert.ok((await names()).includes('mdi:sofa'));
    await search.fill('couch');
    await page.waitForFunction(() => window.mock.panel.shadowRoot.querySelectorAll('.icon-item').length === 1);
    assert.deepEqual(await names(), ['mdi:sofa-outline']);
    await search.press('Enter');
    assert.equal(await page.locator('dialog').count(), 0);
    assert.equal(await field('iconLiving').innerText(), 'mdi:sofa-outline');
    assert.deepEqual(await cardName('living'), ['mdi:sofa-outline']);
    // own area, by keyboard; an exact name comes first
    await field('area1.icon').click();
    await search.fill('mdi:desk');
    assert.deepEqual(await names(), ['mdi:desk', 'mdi:desk-lamp']);
    await search.press('ArrowDown');
    await page.keyboard.press('ArrowRight');
    await page.keyboard.press('Enter');
    assert.deepEqual(await cardName('area1'), ['mdi:desk-lamp']);
    // no result, icon of another set, cancel
    await field('iconChildren').click();
    await search.fill('xyz');
    assert.equal(await page.locator('dialog .picker-note').innerText(), 'Keine passenden Symbole gefunden');
    await search.press('Enter');
    await search.fill('<b>:x');
    assert.deepEqual(await names(), []);
    await search.fill('my:star');
    assert.deepEqual(await names(), ['my:star']);
    await page.keyboard.press('Escape');
    if (await page.locator('dialog').count()) {
        await page.keyboard.press('Escape');
    }
    assert.equal((await draft(page)).iconChildren, '');
    // back to the default
    await cell(page, 'iconSleep').locator('.clear').click();
    assert.equal(await cardIcon('sleep').locator('svg').count(), 1);
    const saved = await save(page);
    assert.deepEqual(saved, { ...config, iconSleep: '', iconLiving: 'mdi:sofa-outline', areas: [ownArea(1, 'Büro', { icon: 'mdi:desk-lamp' })] });
    await goto(page, 'overview');
    assert.deepEqual([await overviewIcon('living'), await overviewIcon('sleep'), await overviewIcon('area1')], [['mdi:sofa-outline'], [], ['mdi:desk-lamp']]);
};

tests['areas: overview and editor with an own area'] = async open => {
    const evil = '<img src=x onerror="window.xss=1">';
    const areas = [ownArea(7, evil), ownArea(1, 'Büro')];
    const config = allAreasUsed(makeConfig({ areas }));
    config.events[5] = { ...config.events[5], typeUp: 'area7' };
    config.events[6] = { ...config.events[6], typeUp: 'area1' };
    const page = await open({ language: 'de', config });
    assert.deepEqual(await overviewAreas(page), ['Wohnbereich', 'Schlafbereich', 'Kinderbereich', evil, 'Büro']);
    for (const [id, text] of [['openArea1', 'Büro öffnen'], ['closeArea1', 'Büro schließen'], ['sunProtectArea1', 'Sonnenschutz Büro'], ['openArea7', `${evil} öffnen`]]) {
        const button = page.locator(`.control[data-action="${id}"]`);
        assert.equal(await button.getAttribute('aria-label'), text);
        await button.click();
        assert.deepEqual(await lastCall(page, 'shuttercontrol/state/set'), { type: 'shuttercontrol/state/set', state_id: `control.${id}`, val: true });
    }
    await page.locator('input[data-state="control.autoArea1"]').click();
    assert.deepEqual(await lastCall(page, 'shuttercontrol/state/set'), { type: 'shuttercontrol/state/set', state_id: 'control.autoArea1', val: false });
    assert.equal(await page.locator('[data-state="info.upTimeArea1"]').innerText(), '06:30');
    assert.equal(await page.locator('[data-state="info.downTimeArea1"]').innerText(), '20:00');
    // the settings of a shutter
    await openEditor(page);
    for (const attr of ['typeUp', 'typeDown']) {
        const options = await optionTexts(cell(page, attr));
        assert.deepEqual(options.slice(5, 12), [
            ['children', 'Kinderbereich'],
            ['children-auto', 'Kinderbereich (Automatik)'],
            ['area7', evil],
            ['area7-auto', `${evil} (Automatik)`],
            ['area1', 'Büro'],
            ['area1-auto', 'Büro (Automatik)'],
            attr === 'typeUp' ? ['sunrise', 'Sonnenaufgang'] : ['sunset', 'Sonnenuntergang'],
        ]);
        await cell(page, attr).locator('select').selectOption(attr === 'typeUp' ? 'area1' : 'area1-auto');
    }
    await closeEditor(page);
    assert.deepEqual(await row(page, 0).locator('.cell-type').allInnerTexts(), ['Büro', 'Büro (Automatik)']);
    await openSettings(page, 'areas');
    await openSettings(page, 'settings');
    const saved = await save(page);
    assert.deepEqual([saved.events[0].typeUp, saved.events[0].typeDown], ['area1', 'area1-auto']);
    assert.deepEqual(saved.areas, areas);
    assert.equal(await page.evaluate(() => window.xss), undefined);
};

tests['areas: delete with and without shutters'] = async open => {
    const config = makeConfig({ areas: [ownArea(1, 'Büro'), ownArea(2, 'Bad'), ownArea(3, 'Leer')] });
    config.events[0] = { ...config.events[0], typeUp: 'area1', typeDown: 'area1-auto' };
    config.events[1] = { ...config.events[1], typeUp: 'area2-auto', typeDown: 'area1' };
    config.events[2] = { ...config.events[2], typeUp: 'area2-auto', typeDown: 'area2' };
    // not touched by the deleting, so the overview shows the built-in areas
    config.events[4] = { ...config.events[4], typeUp: 'sleep' };
    config.events[5] = { ...config.events[5], typeUp: 'children' };
    const page = await open({ language: 'de', config });
    await openSettings(page, 'areas');
    const remove = id => rowAction(page, areaCard(page, id), 'area-delete');
    const dialog = page.locator('dialog');
    await remove('area3');
    assert.match(await dialog.innerText(), /Möchtest du den Bereich „Leer“ wirklich löschen/);
    assert.equal(await dialog.locator('select').count(), 0);
    await page.keyboard.press('Escape');
    assert.equal((await draft(page)).areas.length, 3);
    await remove('area3');
    await dialog.locator('.btn.danger').click();
    assert.equal(await focused(page, 'action'), 'area-add');
    // move into another area
    await remove('area1');
    assert.deepEqual(await dialog.locator('li').allInnerTexts(), ['Küche', 'Wohnzimmer links']);
    const target = dialog.locator('select');
    assert.equal(await target.inputValue(), 'off');
    assert.deepEqual(await optionTexts(dialog), [['off', 'Aus'], ['living', 'Wohnbereich'], ['sleep', 'Schlafbereich'], ['children', 'Kinderbereich'], ['area2', 'Bad']]);
    await target.selectOption('living');
    await dialog.locator('.btn.danger').click();
    const types = async () => (await draft(page)).events.slice(0, 3).map(e => [e.typeUp, e.typeDown]);
    assert.deepEqual(await types(), [['living', 'living-auto'], ['area2-auto', 'living'], ['area2-auto', 'area2']]);
    // default: off
    await remove('area2');
    await dialog.locator('.btn.danger').click();
    assert.deepEqual(await types(), [['living', 'living-auto'], ['off', 'living'], ['off', 'off']]);
    const saved = await save(page);
    assert.deepEqual(saved.areas, []);
    await goto(page, 'overview');
    assert.equal((await overviewAreas(page)).length, 3);
};

tests['areas: checks lead to the field'] = async open => {
    const config = makeConfig({ areas: [ownArea(1, 'Büro'), ownArea(2, 'Bad')], nameSleep: 'Oben' });
    const page = await open({ language: 'de', config });
    const attempt = async (attr, value, message, toast) => {
        await openSettings(page, 'areas');
        const input = cell(page, attr).locator('input');
        const old = await input.inputValue();
        await fill(input, value);
        assert.equal(await cell(page, attr).locator('.help').first().innerText(), message);
        // the card is closed and another page is shown
        await page.locator('details:visible').evaluateAll(els => els.forEach(el => (el.open = false)));
        await goto(page, 'overview');
        await action(page, 'save').click();
        assert.equal(await focused(page, 'attr'), attr);
        assert.ok(await input.isVisible());
        assert.equal((await calls(page, 'shuttercontrol/config/save')).length, 0);
        assert.match(await lastToast(page), toast);
        await fill(input, old);
        assert.equal(await isDirty(page), false);
    };
    const twice = 'Der Name wird mehrfach verwendet';
    await attempt('area2.name', ' ', 'Der Name darf nicht leer sein', /^Bereich 2 – Name: Der Name darf nicht leer sein/);
    await attempt('area2.name', 'oben', twice, /^oben – /);
    await attempt('nameChildren', 'BAD', twice, /^BAD|^Bad/);
    await attempt('area2.WE_shutterDown', '', 'Format: HH:MM', /^Bad – /);
    await attempt('area1.driveDelayUp', '-1', 'Erlaubtes Minimum: 0', /^Büro – /);
    // the input does not accept more than 50 characters
    await openSettings(page, 'areas');
    assert.equal(await cell(page, 'nameLiving').locator('input').getAttribute('maxlength'), '50');
    // an invalid value of a hidden field does not block the user
    await fill(areaCell(page, 'area1', 'W_shutterUpMin').locator('input'), '');
    await areaCell(page, 'area1', 'automatic').locator('select').selectOption('Time');
    assert.equal((await save(page)).areas[0].W_shutterUpMin, '06:00');
};

tests['areas: unknown area of a shutter and the limit'] = async open => {
    const config = makeConfig({ areas: Array.from({ length: 19 }, (_, i) => ownArea(i + 1, `Bereich ${i + 2}`)) });
    config.events[0] = { ...config.events[0], typeUp: 'area30' };
    const page = await open({ language: 'de', config });
    await goto(page, 'areas');
    await action(page, 'area-add').click();
    // the suggested name is unique
    assert.equal(await areaCell(page, 'area20', 'name').locator('input').inputValue(), 'Bereich 20 (2)');
    assert.ok(await action(page, 'area-add').isDisabled());
    assert.match(await page.locator('.note:visible').innerText(), /höchstens 20 eigene Bereiche/);
    await action(page, 'save').click();
    assert.match(await lastToast(page), /Küche – .*: Bitte einen Wert auswählen/);
    assert.equal(await cell(page, 'typeUp').locator('.help').innerText(), 'Bitte einen Wert auswählen');
    await cell(page, 'typeUp').locator('select').selectOption('area20-auto');
    assert.equal(await cell(page, 'typeUp').locator('.help').innerText(), '');
    assert.equal((await save(page)).events[0].typeUp, 'area20-auto');
};

tests['areas: export and import'] = async open => {
    const config = makeConfig({ nameSleep: 'Oben', areas: [ownArea(4, 'Büro', { automatic: 'Time', schoolfree: true }), ownArea(2, 'Bad')] });
    config.events[0] = { ...config.events[0], typeUp: 'area4' };
    const page = await open({ config });
    await action(page, 'more').click();
    await action(page, 'export').click();
    const text = await page.locator('dialog textarea').inputValue();
    assert.deepEqual(JSON.parse(text).native, config);
    await page.keyboard.press('Escape');
    const load = async json => {
        await action(page, 'more').click();
        await action(page, 'import').click();
        await page.locator('dialog textarea').fill(json);
        await page.locator('dialog .btn.filled').click();
        const result = await page.locator('dialog').innerText();
        await page.locator('dialog .btn.filled').click();
        return result;
    };
    // version 0.2.0 does not know own areas
    await load(JSON.stringify({ native: { ...original.native, events: [] } }));
    let data = await draft(page);
    assert.deepEqual([data.areas, data.nameSleep], [[], '']);
    await load(text);
    assert.deepEqual(await draft(page), config);
    assert.equal(await isDirty(page), false);
    // incomplete and invalid entries
    const areas = [
        { id: 'area9', name: 'Neu', icon: 'desk', driveDelayUp: '7', W_shutterDown: '9:05', schoolfree: 'true', foo: 1 },
        { id: 'area9', name: 'again' },
        { id: 'x', name: 'wrong' },
        null,
    ];
    const result = await load(JSON.stringify({ native: { ...config, areas, events: [] } }));
    assert.match(result, /areas\.foo/);
    data = await draft(page);
    assert.deepEqual(data.areas, [ownArea(9, 'Neu', { driveDelayUp: 7, W_shutterDown: '09:05', schoolfree: true })]);
};

tests['areas: updates of hass and input in other cards are kept'] = async open => {
    const page = await open({ language: 'de', config: makeConfig({ areas: [ownArea(1, 'Büro')] }) });
    await openSettings(page, 'areas');
    const input = areaCell(page, 'area1', 'name').locator('input');
    await input.fill('Arbeitszimmer');
    await input.press('ArrowLeft');
    const read = () =>
        page.evaluate(() => {
            const el = window.mock.panel.shadowRoot.activeElement;
            return [el.value, el.selectionStart, el.closest('.content').scrollTop];
        });
    const before = await read();
    assert.ok(before[2] > 0);
    for (let i = 0; i < 10; i++) {
        await page.evaluate(n => window.mock.setEntity('cover.kitchen', 'open', { current_position: n }), i);
        await page.evaluate(n => window.mock.setValue('info.upTimeArea1', `0${n}:00`), i);
    }
    await settled(page);
    assert.deepEqual(await read(), before);
    // the element is the same after another area was added
    await input.evaluate(el => (el.marker = true));
    await action(page, 'area-add').click();
    assert.equal(await input.evaluate(el => el.marker), true);
    // discard
    await action(page, 'discard').click();
    await page.locator('dialog .btn.danger').click();
    assert.equal(await input.inputValue(), 'Büro');
    assert.equal(await page.locator('details:visible').count(), 4);
    // the open cards stay open
    assert.ok(await input.isVisible());
};

/* ---------------------------------------------------------------- pause, sleep, earliest closing and the other later settings */

const helpOf = (page, attr) => cell(page, attr).locator('.help').first().innerText();

tests['areas: earliest closing'] = async open => {
    const page = await open({ language: 'de', config: makeConfig({ areas: [ownArea(1, 'Büro')] }) });
    await openSettings(page, 'areas');
    const card = areaCard(page, 'living');
    assert.deepEqual(await card.locator('.time-label:visible').allInnerTexts(), ['Frühestens öffnen', 'Spätestens öffnen', 'Frühestens schließen', 'Spätestens schließen']);
    // it may stay empty
    const earliest = cell(page, 'W_shutterDownLivingMin');
    assert.equal(await earliest.locator('input').inputValue(), '');
    assert.equal(await earliest.locator('input').getAttribute('aria-invalid'), 'false');
    assert.equal(await isDirty(page), false);
    assert.equal(await earliest.locator('label').textContent(), 'Frühestens schließen (Arbeitswoche)');
    assert.match(await card.locator('.expansion-head .help').innerText(), /schließt 22:00 ·/);
    // later than the latest closing, also when the latest one is changed
    await fill(earliest.locator('input'), '22:30');
    assert.equal(await helpOf(page, 'W_shutterDownLivingMin'), 'Darf nicht nach „Spätestens schließen“ liegen');
    assert.equal(await cell(page, 'WE_shutterDownLivingMin').locator('input').getAttribute('aria-invalid'), 'false');
    await action(page, 'save').click();
    assert.equal(await focused(page, 'attr'), 'W_shutterDownLivingMin');
    assert.equal((await calls(page, 'shuttercontrol/config/save')).length, 0);
    await fill(cell(page, 'W_shutterDownLiving').locator('input'), '22:30');
    assert.equal(await earliest.locator('input').getAttribute('aria-invalid'), 'false');
    await fill(cell(page, 'W_shutterDownLiving').locator('input'), '22:00');
    assert.equal(await earliest.locator('input').getAttribute('aria-invalid'), 'true');
    await fill(earliest.locator('input'), '19:30');
    assert.match(await card.locator('.expansion-head .help').innerText(), /schließt 19:30 – 22:00 ·/);
    await fill(areaCell(page, 'area1', 'WE_shutterDownMin').locator('input'), '18:15');
    // a time that is only half entered is reported and not lost
    const half = cell(page, 'W_shutterDownSleepMin').locator('input');
    await half.focus();
    await page.keyboard.type('19');
    await cell(page, 'nameSleep').locator('input').focus();
    assert.equal(await helpOf(page, 'W_shutterDownSleepMin'), 'Format: HH:MM');
    await fill(half, '');
    assert.equal(await half.getAttribute('aria-invalid'), 'false');
    let saved = await save(page);
    assert.deepEqual([saved.W_shutterDownLivingMin, saved.WE_shutterDownLivingMin, saved.W_shutterDownSleepMin], ['19:30', '', '']);
    assert.deepEqual([saved.areas[0].W_shutterDownMin, saved.areas[0].WE_shutterDownMin], ['', '18:15']);
    // a fixed time needs no limit: a right value is kept, a wrong one is shown and never deleted silently
    await openSettings(page, 'areas');
    await cell(page, 'livingAutomatic').locator('select').selectOption('livingTime');
    await areaCell(page, 'area1', 'automatic').locator('select').selectOption('Time');
    assert.equal(await cell(page, 'W_shutterDownLivingMin').isVisible(), false);
    assert.match(await card.locator('.expansion-head .help').innerText(), /schließt 22:00 ·/);
    saved = await save(page);
    assert.deepEqual([saved.W_shutterDownLivingMin, saved.areas[0].WE_shutterDownMin], ['19:30', '18:15']);
    await openSettings(page, 'areas');
    await fill(cell(page, 'W_shutterDownLiving').locator('input'), '18:00');
    assert.deepEqual(await card.locator('.time-label:visible').allInnerTexts(), ['Öffnen', 'Frühestens schließen', 'Schließen']);
    assert.equal(await helpOf(page, 'W_shutterDownLivingMin'), 'Liegt nach „Schließen“: bitte ändern oder leeren');
    assert.equal(await cell(page, 'WE_shutterDownLivingMin').isVisible(), true);
    const before = (await calls(page, 'shuttercontrol/config/save')).length;
    await action(page, 'save').click();
    assert.equal(await focused(page, 'attr'), 'W_shutterDownLivingMin');
    assert.match(await lastToast(page), /Frühestens schließen \(Arbeitswoche\): Liegt nach „Schließen“/);
    assert.equal((await calls(page, 'shuttercontrol/config/save')).length, before);
    // the row stays while it is edited and is gone after saving
    await fill(earliest.locator('input'), '17:30');
    assert.equal(await earliest.isVisible(), true);
    assert.equal(await earliest.locator('input').getAttribute('aria-invalid'), 'false');
    // the closed card of an own area opens for the message
    await fill(areaCell(page, 'area1', 'WE_shutterDown').locator('input'), '17:00');
    await action(page, 'save').click();
    assert.equal(await areaCell(page, 'area1', 'WE_shutterDownMin').isVisible(), true);
    await fill(areaCell(page, 'area1', 'WE_shutterDownMin').locator('input'), '');
    saved = await save(page);
    assert.deepEqual([saved.W_shutterDownLivingMin, saved.areas[0].WE_shutterDownMin], ['17:30', '']);
    await openSettings(page, 'areas');
    assert.equal(await earliest.isVisible(), false);
};

tests['areas: a message in one column does not move the inputs'] = async open => {
    for (const width of [1280, 360]) {
        const page = await open({ language: 'de', width, narrow: width < 870 });
        await goto(page, 'areas');
        await areaCard(page, 'living').locator('summary').click();
        const tops = () =>
            areaCard(page, 'living').locator('.time-row').evaluateAll(rows =>
                rows.map(row => [...row.querySelectorAll('input')].map(input => Math.round(input.getBoundingClientRect().top))),
            );
        const label = () =>
            areaCard(page, 'living').locator('.time-row').nth(2).evaluate(row => {
                const [text, input] = [row.querySelector('.time-label'), row.querySelector('input')].map(el => el.getBoundingClientRect());
                return Math.round(text.top + text.height / 2 - input.top - input.height / 2);
            });
        const offset = await label();
        await fill(cell(page, 'W_shutterDownLivingMin').locator('input'), '23:30');
        assert.equal(await cell(page, 'W_shutterDownLivingMin').locator('.help').isVisible(), true);
        for (const [left, right] of await tops()) {
            assert.equal(left, right, String(width));
        }
        assert.equal(await label(), offset);
        assert.ok(width < 600 || offset === 0, String(offset));
    }
};

tests['settings: latest opening, pause, restart and logbook'] = async open => {
    const page = await open({ language: 'de' });
    await openSettings(page, 'settings');
    const latest = cell(page, 'lightsensorUpMax');
    assert.equal(await latest.locator('label').innerText(), 'Spätestens öffnen');
    assert.equal(await latest.locator('input').inputValue(), '');
    for (const time of ['04:00', '05:00']) {
        await fill(latest.locator('input'), time);
        assert.equal(await helpOf(page, 'lightsensorUpMax'), 'Muss nach „Frühestens öffnen“ liegen', time);
    }
    await action(page, 'save').click();
    assert.equal(await focused(page, 'attr'), 'lightsensorUpMax');
    await fill(latest.locator('input'), '08:30');
    const card = page.locator('details[data-section="_pause"]');
    assert.equal(await card.locator('.expansion-title').innerText(), 'Pause und Neustart');
    assert.deepEqual(await card.locator('[data-attr] label').allInnerTexts(), [
        'Entität für die Pause',
        'Verpasste Fahrten nach der Pause nachholen',
        'Verpasste Fahrten nach einem Neustart nachholen',
    ]);
    await pick(page, cell(page, 'pauseEntity'), 'sensor.outside');
    assert.match(await helpOf(page, 'pauseEntity'), /meldet nicht an oder aus/);
    await pick(page, cell(page, 'pauseEntity'), 'input_boolean.presence');
    assert.match(await helpOf(page, 'pauseEntity'), /^Solange sie an ist.* · Aktueller Wert: on$/);
    for (const attr of ['pauseCatchUp', 'catchUp', 'logbook']) {
        assert.equal(await cell(page, attr).locator('input').isChecked(), false);
        await cell(page, attr).locator('input').click();
    }
    const saved = await save(page);
    assert.deepEqual(
        ['lightsensorUpMax', 'pauseEntity', 'pauseCatchUp', 'catchUp', 'logbook'].map(attr => saved[attr]),
        ['08:30', 'input_boolean.presence', true, true, true],
    );
};

tests['editor: later settings of a shutter'] = async open => {
    const page = await open({ language: 'de' });
    await openEditor(page);
    await editorTab(page, 'sun');
    const labels = scope => page.locator(`.editor .card:visible:has(h2:text-is("${scope}")) [data-attr]:visible label`).allInnerTexts();
    assert.deepEqual((await labels('Sonnenschutz')).slice(-2), ['Niedrigste Sonnenhöhe', 'Höchste Sonnenhöhe']);
    assert.deepEqual(await labels('Weitere Bedingungen'), ['Entität für eine zusätzliche Bedingung', 'Wartezeit vor dem Beginn']);
    assert.equal(await helpOf(page, 'sunElevationMin'), 'Steht die Sonne tiefer, beginnt der Sonnenschutz nicht. Abends endet er dann. · Leer: globaler Wert (10°)');
    // below the global value it never starts: only a hint, below the own one the backend rejects it
    await fill(cell(page, 'sunElevationMax').locator('input'), '9');
    assert.equal(await helpOf(page, 'sunElevationMax'), 'Muss größer sein als die niedrigste Sonnenhöhe: 10');
    assert.equal(await cell(page, 'sunElevationMax').locator('input').getAttribute('aria-invalid'), 'false');
    await fill(cell(page, 'sunElevationMin').locator('input'), '5.5');
    assert.match(await helpOf(page, 'sunElevationMax'), /^Steht die Sonne höher/);
    await fill(cell(page, 'sunElevationMin').locator('input'), '9');
    await action(page, 'save').click();
    assert.equal(await focused(page, 'attr'), 'sunElevationMax');
    await fill(cell(page, 'sunElevationMax').locator('input'), '95');
    assert.equal(await helpOf(page, 'sunElevationMax'), 'Erlaubtes Maximum: 90');
    await fill(cell(page, 'sunElevationMax').locator('input'), '50');
    await pick(page, cell(page, 'sunConditionEntity'), 'sensor.outside');
    assert.match(await helpOf(page, 'sunConditionEntity'), /meldet nicht an oder aus/);
    await pick(page, cell(page, 'sunConditionEntity'), 'binary_sensor.workday');
    await fill(cell(page, 'sunProtectStartDely').locator('input'), '-1');
    assert.equal(await helpOf(page, 'sunProtectStartDely'), 'Erlaubtes Minimum: 0');
    await fill(cell(page, 'sunProtectStartDely').locator('input'), '10');

    await editorTab(page, 'extra');
    assert.deepEqual((await labels('Verhalten')).slice(-1), ['Beim automatischen Schließen nie höher fahren']);
    assert.deepEqual(await labels('Manueller Modus'), ['Im manuellen Modus nicht automatisch öffnen', 'Im manuellen Modus nicht automatisch schließen', 'Manuellen Modus beenden nach']);
    assert.deepEqual(await labels('Pause und Schlaf'), ['Entität für die Pause', 'Entität für „Jemand schläft“']);
    assert.deepEqual((await labels('Weitere Einstellungen')).slice(-1), ['Erlaubte Abweichung der Position']);
    for (const attr of ['neverRaiseOnClose', 'manualHoldsUp', 'manualHoldsDown']) {
        await cell(page, attr).locator('input').click();
    }
    await fill(cell(page, 'manualEnd').locator('input'), '120');
    assert.equal(await cell(page, 'tolerance').locator('input').inputValue(), '2');
    await fill(cell(page, 'tolerance').locator('input'), '101');
    assert.equal(await helpOf(page, 'tolerance'), 'Erlaubtes Maximum: 100');
    // the backend accepts it
    await fill(cell(page, 'tolerance').locator('input'), '21');
    assert.equal(await helpOf(page, 'tolerance'), 'Empfohlenes Maximum: 20');
    assert.equal(await cell(page, 'tolerance').locator('input').getAttribute('aria-invalid'), 'false');
    await fill(cell(page, 'tolerance').locator('input'), '3');
    await pick(page, page.locator('.editor [data-attr="pauseEntity"]'), 'input_boolean.presence');
    await pick(page, cell(page, 'sleepEntity'), 'calendar.feiertage');
    const [event] = (await save(page)).events;
    assert.deepEqual(event, {
        ...makeConfig().events[0], sunElevationMin: '9', sunElevationMax: '50', sunConditionEntity: 'binary_sensor.workday', sunProtectStartDely: '10', neverRaiseOnClose: true,
        manualHoldsUp: true, manualHoldsDown: true, manualEnd: '120', tolerance: '3', pauseEntity: 'input_boolean.presence', sleepEntity: 'calendar.feiertage',
    });
};

tests['window contact: a second contact for tilted'] = async open => {
    const page = await open({ language: 'de' });
    await page.evaluate(() => {
        window.mock.setEntity('binary_sensor.tilted', 'off', { friendly_name: 'Küche gekippt', device_class: 'window' });
        window.mock.setEntity('input_select.window', 'gekippt', { friendly_name: 'Auswahl', options: ['zu', 'gekippt', 'auf'] });
    });
    // the first contact has three states and one of them is used for tilted
    await openEditor(page, 2);
    await cell(page, 'triggerState').locator('select').selectOption('closed');
    await cell(page, 'triggerStateTilted').locator('select').selectOption('tilted');
    assert.equal(await cell(page, 'triggerTiltedState').isVisible(), false);
    const second = id => pick(page, cell(page, 'triggerIDTilted'), id);
    await second('binary_sensor.tilted');
    // one list for the tilted window at a time
    assert.equal(await cell(page, 'triggerStateTilted').isVisible(), false);
    assert.deepEqual(await contactState(page, 'triggerTiltedState'), {
        visible: true, value: 'on', help: '', options: [['none', 'Bitte einen Wert auswählen'], ['off', 'Geschlossen (aktuell)'], ['on', 'Offen']],
    });
    assert.equal(await cell(page, 'triggerDriveTildet').isVisible(), true);
    // an entity where the state is not obvious
    await second('sensor.handle');
    assert.equal((await contactState(page, 'triggerTiltedState')).value, 'tilted');
    assert.equal(await helpOf(page, 'triggerIDTilted'), 'Das ist derselbe Kontakt wie oben. Bitte einen anderen auswählen oder das Feld leeren.');
    await action(page, 'save').click();
    assert.equal(await focused(page, 'attr'), 'triggerIDTilted');
    await second('input_select.window');
    let state = await contactState(page, 'triggerTiltedState');
    assert.deepEqual([state.value, state.help], ['none', 'Bitte den Zustand bei gekipptem Fenster auswählen.']);
    await action(page, 'save').click();
    assert.equal(await focused(page, 'attr'), 'triggerTiltedState');
    assert.equal((await calls(page, 'shuttercontrol/config/save')).length, 0);
    await cell(page, 'triggerTiltedState').locator('select').selectOption('gekippt');
    let event = (await save(page)).events[2];
    assert.deepEqual([event.triggerID, event.triggerStateTilted, event.triggerIDTilted, event.triggerTiltedState], ['sensor.handle', 'tilted', 'input_select.window', 'gekippt']);
    // without the second contact the first one is used again
    await cell(page, 'triggerIDTilted').locator('.clear').click();
    assert.equal((await contactState(page, 'triggerStateTilted')).value, 'tilted');
    assert.equal(await cell(page, 'triggerTiltedState').isVisible(), false);
    // only the second contact
    await cell(page, 'triggerID').locator('.clear').click();
    assert.equal(await cell(page, 'triggerDriveTildet').isVisible(), false);
    await second('binary_sensor.tilted');
    assert.equal(await cell(page, 'triggerDriveTildet').isVisible(), true);
    event = (await save(page)).events[2];
    assert.deepEqual([event.triggerID, event.triggerState, event.triggerIDTilted, event.triggerTiltedState], ['', 'none', 'binary_sensor.tilted', 'on']);
};

tests['awning: settings that do not apply are hidden'] = async open => {
    const page = await open({ language: 'de', config: makeConfig({ events: [awning()] }) });
    await addAwnings(page);
    await openEditor(page);
    assert.equal(await cell(page, 'triggerIDTilted').isVisible(), true);
    await editorTab(page, 'sun');
    for (const attr of ['sunConditionEntity', 'sunElevationMin', 'sunElevationMax', 'sunProtectStartDely']) {
        assert.equal(await cell(page, attr).isVisible(), true, attr);
    }
    await editorTab(page, 'extra');
    for (const attr of ['neverRaiseOnClose', 'tolerance', 'sleepEntity']) {
        assert.equal(await cell(page, attr).isVisible(), false, attr);
    }
    for (const attr of ['manualHoldsUp', 'manualHoldsDown', 'manualEnd', 'pauseEntity']) {
        assert.equal(await page.locator(`.editor [data-attr="${attr}"]`).isVisible(), true, attr);
    }
    assert.equal(await helpOf(page, 'manualHoldsUp'), '„Öffnen“ heißt einfahren. Bei einem Alarm fährt die Markise trotzdem ein.');
    const titles = await page.locator('.editor .card:visible h2').allInnerTexts();
    assert.ok(titles.includes('Pause') && !titles.includes('Pause und Schlaf'));
};

const pauseNote = page => page.locator('.chip.paused').innerText();

tests['overview: pause of all devices'] = async open => {
    const config = allAreasUsed(makeConfig({ pauseEntity: 'calendar.feiertage' }));
    const page = await openAt(open, '05:00', { config });
    const chip = page.locator('.summary input[data-state="control.pause"]');
    assert.equal(await page.locator('.chip.paused').count(), 0);
    assert.match(await nextDrives(page), /^Als Nächstes/);
    assert.ok((await page.locator('.day-drive').count()) > 0);
    await chip.click();
    assert.deepEqual(await lastCall(page, 'shuttercontrol/state/set'), { type: 'shuttercontrol/state/set', state_id: 'control.pause', val: true });
    await page.clock.runFor(100);
    await page.waitForFunction(() => window.mock.panel.shadowRoot.querySelector('.chip.paused'));
    assert.equal(await pauseNote(page), 'Automatik pausiert');
    // no drive is announced that does not happen
    assert.equal(await page.locator('.next').isVisible(), false);
    assert.equal(await page.locator('.day-drive').count(), 0);
    await action(page, 'sun').click();
    assert.match(await page.locator('dialog').innerText(), /Automatik pausiert/);
    await page.keyboard.press('Escape');
    // the summary says it, not every device
    assert.equal(await page.locator('.held:visible').count(), 0);
    await tile(page, 'Küche').locator('[data-action="details"]').click();
    assert.match(await page.locator('dialog').innerText(), /Alle Geräte sind pausiert/);
    await page.keyboard.press('Escape');
    await page.evaluate(() => window.mock.setValue('control.pause', false));
    assert.equal(await page.locator('.chip.paused').count(), 0);
    assert.equal(await page.locator('.next').isVisible(), true);
    // by the entity: the switch stays off, so the name of the entity explains it
    await page.evaluate(() => window.mock.setEntity('calendar.feiertage', 'on', {}));
    await page.clock.runFor(100);
    assert.equal(await pauseNote(page), 'Automatik pausiert durch „Feiertage“');
    assert.equal(await chip.isChecked(), false);
    // the backend knows the last value while the entity is not available
    await page.evaluate(() => window.mock.setEntity('calendar.feiertage', 'unavailable', {}));
    await page.clock.runFor(100);
    assert.equal(await pauseNote(page), 'Automatik pausiert durch „Feiertage“');
    // a message with states only does not change it
    await page.evaluate(() => window.mock.emit({ states: { 'info.Elevation': { val: 5 } } }));
    assert.equal(await page.locator('.chip.paused').count(), 1);
    await page.evaluate(() => window.mock.setEntity('calendar.feiertage', 'off', {}));
    await page.clock.runFor(100);
    assert.equal(await page.locator('.chip.paused').count(), 0);
    // only the backend decides, not the entity
    await page.evaluate(() => window.mock.emit({ states: {}, paused: true, held: {} }));
    assert.equal(await page.locator('.chip.paused').count(), 1);
    // a stopped backend does not know
    await page.evaluate(() => window.mock.setValue('control.pause', true));
    await page.evaluate(() => window.mock.emit({ states: {}, running: false }));
    assert.equal(await page.locator('.chip.paused').count(), 0);
};

tests['settings: names with the area'] = async open => {
    const page = await open({ language: 'de', config: makeConfig({ events: [] }) });
    await page.evaluate(() => {
        window.mock.registry = {
            entities: { 'cover.a': { device_id: 'd1' }, 'cover.b': { device_id: 'd1', area_id: 'office' }, 'cover.c': { area_id: 'kitchen' }, 'cover.d': {} },
            devices: { d1: { area_id: 'kitchen' } },
            areas: { kitchen: { name: 'Küche' }, office: { name: 'Arbeitszimmer' } },
        };
        for (const [id, name] of [['a', 'Rollladen'], ['b', 'Rollladen'], ['c', 'Rollladen küche rechts'], ['d', 'Rollladen']]) {
            window.mock.setEntity(`cover.${id}`, 'open', { friendly_name: name, current_position: 100, supported_features: 15 });
        }
    });
    await page.evaluate(() => window.mock.push());
    await goto(page, 'shutters');
    // the suggestions of the assistant
    await action(page, 'add-first').click();
    await action(page, 'wizard-start').click();
    await page.locator('.wizard-body', { hasText: 'Rollladen Arbeitszimmer' }).waitFor();
    await cell(page, 'name').locator('.picker').click();
    const shown = () => page.locator('dialog .entity-item').evaluateAll(els =>
        els.filter(el => /^cover\.[a-d]$/.test(el.dataset.entity)).map(el => el.querySelector('.entity-name').textContent));
    assert.deepEqual(await shown(), ['Rollladen', 'Rollladen Arbeitszimmer', 'Rollladen Küche', 'Rollladen küche rechts']);
    await page.locator('dialog input[type="search"]').fill('arbeitszimmer');
    assert.deepEqual(await shown(), ['Rollladen Arbeitszimmer']);
    await page.keyboard.press('Enter');
    assert.equal(await cell(page, 'shutterName').locator('input').inputValue(), 'Rollladen Arbeitszimmer');
    assert.equal(await cell(page, 'name').locator('.picker').innerText().then(text => text.split('\n')[0]), 'Rollladen Arbeitszimmer');
};

tests['design: lists, menus and dialogs are opaque with a translucent theme'] = async open => {
    const page = await open({ language: 'de', config: makeConfig() });
    await page.evaluate(() => {
        for (const name of ['--ha-card-background', '--card-background-color', '--primary-background-color']) {
            document.documentElement.style.setProperty(name, 'rgba(20, 40, 60, 0.3)');
        }
    });
    // the page below must not be seen: an opaque color under the color of the card
    const isOpaque = background => /^(rgb\(|color\(srgb [\d. ]+\)$)/.test(background);
    const color = (locator, pseudo) => locator.evaluate((el, name) => getComputedStyle(el, name).backgroundColor, pseudo);
    await openEditor(page);
    const select = page.locator('.editor .select-field select:visible').first();
    if (await page.evaluate(() => CSS.supports('appearance', 'base-select'))) {
        const picker = await color(select, '::picker(select)');
        assert.ok(isOpaque(picker), `picker: ${picker}`);
    }
    await cell(page, 'name').locator('.picker').click();
    const dialog = await color(page.locator('dialog[open]'));
    assert.ok(isOpaque(dialog), `dialog: ${dialog}`);
    await page.keyboard.press('Escape');
    await closeEditor(page);
    await row(page, 0).locator('[data-action$="-menu"]').click();
    const menu = await color(page.locator('.menu:visible'));
    assert.ok(isOpaque(menu), `menu: ${menu}`);
    if (process.env.SCREENSHOTS) {
        await page.screenshot({ path: `${process.env.SCREENSHOTS}/translucent.png` });
    }
};

tests['overview: lock of the closing'] = async open => {
    const config = makeConfig();
    config.events = config.events.map(event => ({ ...event, enabled: true, typeUp: 'off', typeDown: 'off' }));
    config.events[0] = { ...config.events[0], typeUp: 'living', typeDown: 'living', closeLockEntity: 'input_boolean.presence' };
    const page = await openAt(open, '05:00', { config: { ...config, astroDelayUp: 0, astroDelayDown: 0 } });
    const marks = () => tile(page, 'Küche').locator('.held:visible').evaluateAll(els => els.map(el => el.title));
    const tips = async () => (await page.locator('.day-drive').evaluateAll(els => els.map(el => el.dataset.tip))).join('\n');
    assert.deepEqual(await marks(), ['Das Schließen ist gesperrt']);
    assert.equal(await tips(), 'öffnet 06:00: Wohnbereich');
    await page.evaluate(() => window.mock.setEntity('input_boolean.presence', 'off', {}));
    await page.clock.runFor(100);
    assert.deepEqual(await marks(), []);
    assert.match(await tips(), /schließt/);
};

tests['overview: pause, sleep and manual mode of single devices'] = async open => {
    const config = makeConfig();
    config.events = config.events.map(event => ({ ...event, enabled: true, typeUp: 'off', typeDown: 'off' }));
    config.events[0] = { ...config.events[0], typeUp: 'living', pauseEntity: 'calendar.feiertage' };
    config.events[1] = { ...config.events[1], typeUp: 'children', sleepEntity: 'input_boolean.presence' };
    // the state of it is "Manu_Mode"
    config.events[2] = { ...config.events[2], typeUp: 'sunrise', typeDown: 'sunset', manualHoldsUp: true };
    const page = await openAt(open, '05:00', { config: { ...config, astroDelayUp: 0, astroDelayDown: 0 } });
    const marks = name => tile(page, name).locator('.held:visible').evaluateAll(els => els.map(el => el.title));
    const tips = async () => (await page.locator('.day-drive').evaluateAll(els => els.map(el => el.dataset.tip))).join('\n');
    // the manual mode and the sleep only hold the opening
    assert.equal(await tips(), 'öffnet 06:00: Wohnbereich\nschließt 20:25: Schlafzimmer');
    assert.deepEqual([await marks('Küche'), await marks('Wohnzimmer links')], [[], ['Jemand schläft: Die Automatik öffnet nicht']]);
    await page.evaluate(() => window.mock.setEntity('input_boolean.presence', 'off', {}));
    await page.evaluate(() => window.mock.setEntity('calendar.feiertage', 'on', {}));
    await page.clock.runFor(100);
    assert.deepEqual([await marks('Küche'), await marks('Wohnzimmer links')], [['Pausiert'], []]);
    assert.equal(await pauseNote(page), 'Pausiert: Küche');
    assert.equal(await tips(), 'öffnet 06:30: Kinderbereich\nschließt 20:25: Schlafzimmer');
    // the dialog has the switch and tells why
    await tile(page, 'Küche').locator('[data-action="details"]').click();
    const input = page.locator('dialog input[data-state="shutters.pause.Küche"]');
    assert.equal(await input.getAttribute('aria-label'), 'Küche: Pause');
    assert.equal(await input.isChecked(), false);
    assert.match(await page.locator('dialog').innerText(), /Pausiert durch „Feiertage“/);
    await page.evaluate(() => window.mock.setEntity('calendar.feiertage', 'off', {}));
    await page.clock.runFor(100);
    assert.match(await page.locator('dialog').innerText(), /Hält die Automatik dieses Geräts an, Alarme nicht/);
    await input.focus();
    await page.keyboard.press('Space');
    assert.deepEqual(await lastCall(page, 'shuttercontrol/state/set'), { type: 'shuttercontrol/state/set', state_id: 'shutters.pause.Küche', val: true });
    await page.keyboard.press('Escape');
    await page.clock.runFor(100);
    assert.deepEqual(await marks('Küche'), ['Pausiert']);
    // many paused devices stay one short line
    await page.evaluate(names => names.forEach(name => window.mock.setValue(`shutters.pause.${name}`, true)), ['Wohnzimmer_links', 'Schlafzimmer', 'Jalousie', 'Dach_fenster']);
    assert.equal(await pauseNote(page), 'Pausiert: Küche, Wohnzimmer links, Schlafzimmer +2');
    // a drive that already happened stays in the course of the day
    const late = await openAt(open, '12:00', { config });
    await late.evaluate(() => window.mock.setValue('control.pause', true));
    assert.ok((await late.locator('.day-drive.past').count()) > 0);
    assert.equal(await late.locator('.day-drive:not(.past)').count(), 0);
};

tests['overview: latest opening with the light sensor'] = async open => {
    const config = makeConfig({ lightsensorUpMax: '08:30' });
    config.events = config.events.map((event, i) => ({ ...event, enabled: true, typeUp: i < 2 ? 'lightsensor' : 'off', typeDown: 'off' }));
    const page = await openAt(open, '06:00', { config });
    // Küche is open, the other one is still closed
    await page.evaluate(() => window.mock.setValue('shutters.autoState.Wohnzimmer_links', 'down'));
    assert.equal(await nextDrives(page), 'Als Nächstes öffnet 08:30: 08:30 Wohnzimmer links (spätestens)');
    const announced = async () => (await page.locator('.next').isVisible()) && (await nextDrives(page)).includes('Wohnzimmer links (spätestens)');
    const check = async (mode, level, expected) => {
        await page.evaluate(([val, position]) => {
            window.mock.setValue('shutters.autoState.Wohnzimmer_links', val);
            window.mock.setEntity('cover.living_room_left', 'open', { current_position: position });
        }, [mode, level]);
        await page.clock.runFor(100);
        assert.equal(await announced(), expected, `${mode} ${level}`);
    };
    const { heightUp, heightDownSun } = config.events[1];
    for (const mode of ['down', 'middle', 'Xmas', 'frost', 'OpenInSunProtect']) {
        await check(mode, 0, true);
    }
    for (const mode of ['up', 'sunProtect', 'manu_sunProtect']) {
        await check(mode, 0, false);
    }
    // the mode does not tell it, e.g. after the nightly reset: the position decides
    for (const mode of ['none', 'triggered', 'alarmWind1', 'Manu_Mode']) {
        await check(mode, 0, true);
        await check(mode, Number(heightUp), false);
        await check(mode, Number(heightDownSun), false);
    }
    // a blind is closed at the same position in the sun protection
    const blinds = await openAt(open, '06:00', { config: { ...config, events: [blind({ name: 'cover.bedroom', typeUp: 'lightsensor', typeDown: 'off' })] } });
    await blinds.evaluate(() => window.mock.setValue('shutters.autoState.Jalousie_Süd', 'none'));
    assert.match(await nextDrives(blinds), /Jalousie Süd \(spätestens\)/);
    // the course of the day tells when such a drive is listed
    await action(page, 'sun').click();
    assert.match(await page.locator('dialog').innerText(), /Fahrten nach Helligkeit stehen nur in der Liste, wenn „Spätestens öffnen“ eingestellt ist/);
    const late = await openAt(open, '09:00', { config });
    await late.evaluate(() => window.mock.setValue('shutters.autoState.Wohnzimmer_links', 'down'));
    assert.equal(await late.locator('.day-drive').count(), 0);
};

tests['wizard: later settings are saved and only mentioned if they are set'] = async open => {
    const page = await open({ language: 'de', config: makeConfig({ events: [], W_shutterDownLivingMin: '19:00' }) });
    await page.evaluate(() => window.mock.setEntity('binary_sensor.tilted', 'off', { friendly_name: 'Küche gekippt', device_class: 'window' }));
    await goto(page, 'shutters');
    await action(page, 'add-first').click();
    await action(page, 'wizard-start').click();
    await choose(page, 'cover.kitchen');
    await next(page);
    await next(page);
    assert.equal(await page.locator('.choice[data-value="living"] .help').innerText(), 'Arbeitswoche: 19:00 – 22:00 · Wochenende: spätestens 22:00');
    await next(page);
    await choose(page, 'window');
    await next(page);
    assert.equal(await focused(page, 'attr'), 'triggerID');
    // a contact for the tilted window alone is enough
    await pick(page, cell(page, 'triggerIDTilted'), 'binary_sensor.tilted');
    assert.equal(await cell(page, 'triggerDriveTildet').isVisible(), true);
    await next(page);
    assert.equal(await wizardStep(page), 'sun');
    await choose(page, 'only direction');
    // the extra fields are folded away
    assert.equal(await cell(page, 'sunConditionEntity').isVisible(), false);
    await page.locator('.wizard details summary').click();
    await pick(page, cell(page, 'sunConditionEntity'), 'binary_sensor.workday');
    await fill(cell(page, 'sunElevationMin').locator('input'), '20');
    await fill(cell(page, 'sunElevationMax').locator('input'), '15');
    await page.locator('.wizard details summary').click();
    await next(page);
    // the folded card opens for the problem
    assert.equal(await focused(page, 'attr'), 'sunElevationMax');
    await fill(cell(page, 'sunElevationMax').locator('input'), '60');
    await fill(cell(page, 'sunProtectStartDely').locator('input'), '5');
    await next(page);
    assert.equal(await cell(page, 'sleepEntity').isVisible(), true);
    assert.equal(await cell(page, 'manualEnd').isVisible(), false);
    await pick(page, cell(page, 'sleepEntity'), 'input_boolean.presence');
    await page.locator('.wizard details summary').click();
    await fill(cell(page, 'manualEnd').locator('input'), '60');
    await next(page);
    await next(page);
    const summary = await page.locator('.wizard-summary').innerText();
    for (const text of [
        'Zweiter Kontakt für „gekippt“: Küche gekippt', 'Entität für eine zusätzliche Bedingung: Arbeitstag', 'Niedrigste Sonnenhöhe: 20°', 'Höchste Sonnenhöhe: 60°',
        'Wartezeit vor dem Beginn: 5 min', 'Entität für „Jemand schläft“: Anwesenheit', 'Manuellen Modus beenden nach: 60 min',
    ]) {
        assert.ok(summary.includes(text), `${text}\n${summary}`);
    }
    for (const text of ['Erlaubte Abweichung', 'nie höher', 'Entität für die Pause', 'nicht automatisch']) {
        assert.ok(!summary.includes(text), text);
    }
    await action(page, 'wizard-finish').click();
    await action(page, 'wizard-close').waitFor();
    const [event] = (await lastCall(page, 'shuttercontrol/config/save')).config.events;
    assert.deepEqual(
        ['triggerID', 'triggerIDTilted', 'triggerTiltedState', 'sunConditionEntity', 'sunElevationMin', 'sunElevationMax', 'sunProtectStartDely', 'sleepEntity', 'manualEnd', 'tolerance'].map(attr => event[attr]),
        ['', 'binary_sensor.tilted', 'on', 'binary_sensor.workday', '20', '60', '5', 'input_boolean.presence', '60', '2'],
    );
};

tests['devices: permanent ids'] = async open => {
    const events = [shutter('Küche', 'cover.kitchen', { id: 'device1' }), shutter('Bad', 'cover.bedroom', { id: 'device2' })];
    const page = await open({ language: 'de', config: makeConfig({ events, lastDevice: 2 }) });
    // a copy is another device, a renamed one is the same
    await goto(page, 'shutters');
    await rowAction(page, row(page, 0), 'copy');
    assert.deepEqual((await draft(page)).events.map(e => e.id), ['device1', '', 'device2']);
    await fill(cell(page, 'shutterName').locator('input'), 'Flur');
    // the backend gives the id, the page stays as it is
    await page.evaluate(() => {
        const { emit } = window.mock;
        window.mock.emit = message => {
            window.mock.config.events.forEach(event => (event.id ||= 'device3'));
            window.mock.config.lastDevice = 3;
            emit(message);
        };
        document.querySelector('shuttercontrol-panel')?.shadowRoot.querySelector('.editor')?.setAttribute('data-kept', '');
    });
    const kept = await page.locator('.editor[data-kept]').count();
    await save(page);
    assert.deepEqual((await draft(page)).events.map(e => e.id), ['device1', 'device3', 'device2']);
    assert.equal(await page.locator('.editor[data-kept]').count(), kept);
    // an import: only the same devices keep their ids
    const ids = await page.evaluate(async file => {
        const { importConfig } = await import(performance.getEntriesByType('resource').find(entry => entry.name.includes('/lib/store.js')).name);
        const { defaults, saved } = window.mock.panel.store;
        const result = importConfig(JSON.stringify(file), defaults, saved.events);
        return [result.config.events.map(event => event.id), result.ignored];
    }, { events: [
        { ...events[0], shutterName: 'Esszimmer' }, { ...events[1], name: 'cover.simple' }, { ...events[0], name: 'cover.simple', id: 'device3' }, { shutterName: 'Alt', name: 'cover.x' },
    ] });
    assert.deepEqual(ids, [['device1', 'device2', '', ''], []]);
};

tests['import: a file without the later settings'] = async open => {
    const page = await open({ language: 'de' });
    const old = makeConfig({ areas: [ownArea(1, 'Büro')], lastArea: 1 });
    for (const key of ['lightsensorUpMax', 'pauseEntity', 'pauseCatchUp', 'catchUp', 'logbook', 'W_shutterDownLivingMin', 'WE_shutterDownLivingMin']) {
        delete old[key];
    }
    delete old.areas[0].W_shutterDownMin;
    delete old.areas[0].WE_shutterDownMin;
    old.events = old.events.map(event => Object.fromEntries(Object.entries(event).filter(([key]) => !(key in newSettings))));
    // left over by the running backend
    Object.assign(old.events[0], { dueAction: 'up', dueLevel: '100', dueTime: 1, dueMissed: true, manualSince: 2, awningHoldUntil: 3, awningPending: true });
    const { config, ignored } = await page.evaluate(async ([text, defaults]) => {
        const { importConfig } = await import(performance.getEntriesByType('resource').find(entry => entry.name.includes('/lib/store.js')).name);
        return importConfig(text, defaults);
    }, [JSON.stringify({ native: old }), Object.fromEntries(Object.entries(defaults).filter(([key]) => key in old))]);
    assert.deepEqual(ignored, []);
    assert.deepEqual(config, makeConfig({ areas: [ownArea(1, 'Büro')], lastArea: 1 }));
    // the stored configuration of an older version is not changed by opening it
    const other = await open({ language: 'de', config: old });
    await openEditor(other);
    for (const tab of ['sun', 'extra', 'main']) {
        await editorTab(other, tab);
    }
    assert.equal(await isDirty(other), false);
    await closeEditor(other);
    await openSettings(other, 'areas');
    await openSettings(other, 'settings');
    assert.equal(await isDirty(other), false);
};

tests['header: sidebar button, language change, load error'] = async open => {
    const page = await open({ narrow: true });
    const button = page.locator('.toolbar [aria-label="Open the sidebar"]');
    await button.click();
    assert.equal(await page.evaluate(() => window.menuToggled), true);
    await page.evaluate(() => (window.mock.panel.narrow = false));
    assert.equal(await button.isVisible(), false);
    assert.equal(await page.locator('.main .title').innerText(), 'Shutter control');
    await page.evaluate(() => window.mock.setLanguage('de-CH'));
    await page.locator('.title', { hasText: 'Rollladensteuerung' }).waitFor();
    await page.locator('.tab', { hasText: 'Übersicht' }).waitFor();
    await page.evaluate(() => {
        window.mock.panel.remove();
        window.mock.fail['shuttercontrol/config/get'] = 'kaputt';
        window.mock.attach();
    });
    await page.locator('.load-error').waitFor();
    await page.evaluate(() => (window.mock.fail = {}));
    await page.locator('.load-error .btn').click();
    await page.locator('.shutter').first().waitFor();
};

tests['layout: every page scrolls below the toolbar'] = async open => {
    const page = await open({ width: 400, sidebar: false, narrow: true });
    const check = async (name, where) => {
        const content = page.locator(`.${name} .content`);
        const box = await content.boundingBox();
        await page.mouse.move(200, box.y + 150);
        await page.mouse.wheel(0, 20000);
        await page.waitForFunction(selector => window.mock.panel.shadowRoot.querySelector(selector).scrollTop > 100, `.${name} .content`);
        // the end of the page is reached and the toolbar is still visible
        assert.ok(await content.evaluate(el => el.scrollHeight - el.scrollTop - el.clientHeight < 2), where);
        assert.equal((await page.locator(`.${name} .toolbar`).boundingBox()).y, 0, where);
        assert.ok((await page.locator(`.${name} .tabs`).boundingBox()).y > box.y, where);
    };
    await check('main', 'overview');
    for (const name of ['areas', 'settings']) {
        await openSettings(page, name);
        await check('main', name);
    }
    await openEditor(page);
    for (const tab of ['main', 'sun', 'extra']) {
        await editorTab(page, tab);
        await check('editor', tab);
    }
};

tests['keyboard: tabs and menus'] = async open => {
    const page = await open();
    await page.locator('.main [data-tab="overview"]').focus();
    await page.keyboard.press('ArrowRight');
    assert.equal(await focused(page, 'tab'), 'shutters');
    assert.equal(await page.locator('.main [data-tab="shutters"]').getAttribute('aria-selected'), 'true');
    await page.keyboard.press('End');
    assert.equal(await focused(page, 'tab'), 'settings');
    await action(page, 'more').focus();
    await page.keyboard.press('Enter');
    assert.equal(await focused(page, 'action'), 'export');
    await page.keyboard.press('ArrowDown');
    assert.equal(await focused(page, 'action'), 'import');
    await page.keyboard.press('Escape');
    await page.locator('.menu').waitFor({ state: 'detached' });
    assert.equal(await focused(page, 'action'), 'more');
};

tests['i18n: complete in all languages'] = async () => {
    const used = new Set();
    for (const file of ['shuttercontrol-panel.js', ...['lib', 'views'].flatMap(d => fs.readdirSync(`${FRONTEND}/${d}`).map(f => `${d}/${f}`))]) {
        const source = fs.readFileSync(`${FRONTEND}/${file}`, 'utf8');
        for (const m of source.matchAll(/\bt\(\s*'((?:[^'\\]|\\.)*)'/g)) {
            used.add(m[1]);
        }
        for (const m of source.matchAll(/\b(?:key|label|title|help): (?:'((?:[^'\\]|\\.)*)'|"([^"]*)")/g)) {
            used.add(m[1] ?? m[2]);
        }
    }
    // the table with the texts of the areas
    const table = /AREA_TEXTS = \{([\s\S]*?)\n\};/.exec(fs.readFileSync(`${FRONTEND}/lib/areas.js`, 'utf8'))[1];
    for (const m of table.matchAll(/'([^'\n]*)'|"([^"\n]*)"/g)) {
        used.add(m[1] ?? m[2]);
    }
    used.delete('{area}');
    assert.ok(used.has('Working week') && used.has('Automatic {area}'));
    // same text in all languages, no text or names of settings
    for (const key of ['PayPal', 'GitHub Sponsors', '', 'shutterUpMin', 'shutterUpMax', 'shutterDownMin', 'shutterDown']) {
        used.delete(key);
    }
    assert.ok(used.size > 150);
    // no text that is not used any more
    const sources = ['shuttercontrol-panel.js', ...['lib', 'views'].flatMap(d => fs.readdirSync(`${FRONTEND}/${d}`).map(f => `${d}/${f}`))]
        .map(file => fs.readFileSync(`${FRONTEND}/${file}`, 'utf8').replaceAll("\\'", "'"))
        .join();
    assert.deepEqual(Object.keys(texts.en).filter(key => !sources.includes(`'${key}'`) && !sources.includes(`"${key}"`)), []);
    for (const lang of LANGUAGES) {
        assert.deepEqual(Object.keys(texts[lang]).sort(), Object.keys(texts.en).sort());
        for (const key of used) {
            assert.ok(texts[lang][key], `${lang}: ${key}`);
        }
        for (const [key, text] of Object.entries(texts[lang])) {
            assert.doesNotMatch(text, /iobroker/i, `${lang}: ${key}`);
            for (const placeholder of ['%s', '{area}']) {
                assert.equal(text.split(placeholder).length, texts.en[key].split(placeholder).length, `${lang}: ${key}`);
            }
        }
    }
};

tests['layout: summary above a single card'] = async open => {
    const config = makeConfig();
    config.events = config.events.map(event => ({ ...event, typeUp: 'living', typeDown: 'living' }));
    for (const language of ['de', 'en', 'es', 'fr', 'it', 'nl', 'pl', 'pt', 'ru', 'uk', 'zh-cn']) {
        const page = await open({ language, width: 1440, sidebar: true, config });
        assert.equal(await page.locator('.cards').count(), 1);
        const { text, outside } = await page.evaluate(() => {
            const root = window.mock.panel.shadowRoot;
            const head = root.querySelector('.summary-head').getBoundingClientRect();
            const actions = root.querySelector('.actions');
            return {
                text: root.querySelector('.summary-text').clientWidth,
                outside: actions.getBoundingClientRect().right > head.right + 1 || actions.scrollWidth > actions.clientWidth + 1,
            };
        });
        assert.ok(text >= 320, `${language} ${text}`);
        assert.equal(outside, false, language);
        await page.close();
    }
};

tests['layout: no horizontal overflow'] = async open => {
    const long = 'Wohnküchenesszimmerbereichmitwintergartenundterrasse'.slice(0, 50);
    const areas = [ownArea(1, long), ownArea(2, 'Büro und Gästezimmer im ersten Obergeschoss links x')];
    const config = makeConfig({ nameSleep: long.toUpperCase().slice(0, 49), areas });
    config.events[0] = { ...config.events[0], shutterName: long, typeUp: 'area1', typeDown: 'area1-auto' };
    // long names of areas are only in the overview with a shutter
    config.events[1] = { ...config.events[1], typeUp: 'sleep' };
    config.events[2] = { ...config.events[2], typeUp: 'area2' };
    for (const [width, sidebar] of [[320, false], [360, false], [600, false], [768, false], [1024, true], [1440, true]]) {
        for (const language of ['de', 'ru']) {
            const page = await open({ language, width, sidebar, narrow: width < 870, config });
            const check = async where => {
                const wide = await page.evaluate(() => {
                    const root = window.mock.panel.shadowRoot;
                    return [...root.querySelectorAll('.app, .content, .toolbar, .tabs, .fabs, .dialog, .dialog-body, .menu, .card, .card-body, .section, .section-main, .section-text, .shutter, .shutter-main, .actions, .actions .control, .headline, .next, .chips, .row, .times, .table, .table-row, summary')]
                        .filter(e => e.scrollWidth > e.clientWidth + 1)
                        .map(e => `${e.className} ${e.scrollWidth}>${e.clientWidth}`);
                });
                assert.deepEqual(wide, [], `${width} ${language} ${where}`);
            };
            await check('overview');
            await action(page, 'details').first().click();
            await check('details');
            await page.keyboard.press('Escape');
            await openSettings(page, 'areas');
            await check('areas');
            await rowAction(page, areaCard(page, 'area1'), 'area-delete');
            await check('delete area');
            await page.keyboard.press('Escape');
            await openSettings(page, 'settings');
            await check('settings');
            await goto(page, 'shutters');
            await check('shutters');
            await openEditor(page);
            for (const tab of ['main', 'sun', 'extra']) {
                await editorTab(page, tab);
                await check(`editor ${tab}`);
            }
            await editorTab(page, 'main');
            await cell(page, 'heightUp').locator('input').fill('5');
            await check('save');
            await cell(page, 'name').locator('.picker').click();
            await check('entities');
            await page.close();
        }
    }
};

if (process.env.SCREENSHOTS) {
    tests['screenshots'] = async open => {
        const dir = process.env.SCREENSHOTS;
        fs.mkdirSync(dir, { recursive: true });
        for (const [name, options] of Object.entries({
            'desktop-light': { width: 1440, sidebar: true },
            'desktop-dark': { width: 1440, sidebar: true, dark: true },
            'mobile-light': { width: 360, height: 780, narrow: true },
            'mobile-dark': { width: 360, height: 780, narrow: true, dark: true },
        })) {
            const areas = [ownArea(1, 'Arbeitszimmer'), ownArea(2, 'Wohnküchenesszimmerbereichmitwintergartenundterras')];
            const config = makeConfig({ nameSleep: 'Obergeschoss', areas });
            config.events[0] = { ...config.events[0], typeUp: 'area1', typeDown: 'area2-auto' };
            const page = await open({ language: 'de', config, ...options });
            const shot = async id => {
                await page.waitForTimeout(400);
                await page.screenshot({ path: `${dir}/${name}-${id}.png` });
            };
            await shot('1-overview');
            await tile(page, 'Küche').locator('[data-action="details"]').click();
            await shot('1-overview-details');
            await page.keyboard.press('Escape');
            await goto(page, 'shutters');
            await shot('2-shutters');
            await action(page, 'add').click();
            await shot('7-wizard-0-start');
            await action(page, 'wizard-start').click();
            await pick(page, cell(page, 'name'), 'cover.simple');
            await fill(cell(page, 'shutterName').locator('input'), 'Terrasse');
            for (const [index, value] of ['', 'living', 'sunset', 'door', 'outside temperature and direction', '', 'enableAlarmWind1', ''].entries()) {
                if (value) {
                    await choose(page, value);
                }
                if (value === 'door') {
                    await pick(page, cell(page, 'triggerID'), 'binary_sensor.kitchen_window');
                }
                if (index === 4) {
                    await page.locator('[data-angle="225"]').click();
                    await pick(page, cell(page, 'outsideTempSensor'), 'sensor.outside');
                }
                await page.locator('.wizard .content').evaluate(el => (el.scrollTop = 0));
                await shot(`7-wizard-${index + 1}`);
                if (index < 7) {
                    await next(page);
                }
            }
            await action(page, 'wizard-finish').click();
            await action(page, 'wizard-close').waitFor();
            await shot('7-wizard-9-done');
            await action(page, 'wizard-close').click();
            await page.locator('.wizard').waitFor({ state: 'detached' });
            await goto(page, 'shutters');
            await openEditor(page, 2);
            for (const tab of ['main', 'sun', 'extra']) {
                await editorTab(page, tab);
                await shot(`3-editor-${tab}`);
            }
            await editorTab(page, 'main');
            await cell(page, 'name').locator('.picker').click();
            await shot('4-select-entity');
            await page.keyboard.press('Escape');
            await closeEditor(page);
            await goto(page, 'areas');
            await areaCard(page, 'living').locator('summary').click();
            await shot('5-areas');
            await rowAction(page, areaCard(page, 'area1'), 'area-delete');
            await shot('5-areas-delete');
            await page.keyboard.press('Escape');
            await goto(page, 'settings');
            await shot('6-settings');
            await page.locator('details[data-section="_summer"] summary').click();
            await fill(cell(page, 'SummerStart').locator('input'), '1.3');
            await shot('6-settings-error');
            await action(page, 'more').click();
            await shot('7-menu');
            await action(page, 'import').click();
            await shot('7-import');
        }
    };
}

if (process.env.SCREENSHOTS) {
    tests['later settings: pictures'] = async open => {
        const dir = process.env.SCREENSHOTS;
        fs.mkdirSync(dir, { recursive: true });
        for (const width of [1280, 390]) {
            for (const dark of [false, true]) {
                const config = makeConfig({ lightsensorUpMax: '08:30', W_shutterDownLivingMin: '19:30', WE_shutterDownLivingMin: '23:30' });
                config.events[1] = { ...config.events[1], sleepEntity: 'input_boolean.presence' };
                config.events[2] = { ...config.events[2], triggerIDTilted: 'binary_sensor.kitchen_window', sunConditionEntity: 'sensor.outside', sunElevationMax: '55', manualEnd: '120', pauseEntity: 'input_boolean.presence' };
                const page = await openAt(open, '05:30', { config, width, height: width > 500 ? 900 : 844, narrow: width < 870, dark });
                // the cards of a page are higher than the screen
                const shot = async (id, target) => {
                    await page.clock.runFor(500);
                    await target?.evaluate(el => el.scrollIntoView({ block: 'start' }));
                    await page.screenshot({ path: `${dir}/v8-${width}-${dark ? 'dark' : 'light'}-${id}.png` });
                };
                await shot('overview-device-paused');
                await tile(page, 'Schlafzimmer').locator('[data-action="details"]').click();
                await shot('details');
                await page.keyboard.press('Escape');
                await page.evaluate(() => window.mock.setValue('control.pause', true));
                await shot('overview-paused');
                await page.evaluate(() => window.mock.setValue('control.pause', false));
                await openEditor(page, 2);
                await shot('editor-window', page.locator('.editor .card', { has: page.locator('[data-attr="triggerIDTilted"]') }));
                await editorTab(page, 'sun');
                await shot('editor-sun');
                await shot('editor-sun-conditions', cell(page, 'sunConditionEntity'));
                await editorTab(page, 'extra');
                await shot('editor-behavior');
                await shot('editor-manual', cell(page, 'manualHoldsUp'));
                await shot('editor-end', cell(page, 'tolerance'));
                await closeEditor(page);
                await goto(page, 'areas');
                await areaCard(page, 'living').locator('summary').click();
                await shot('areas');
                await fill(cell(page, 'W_shutterDownLivingMin').locator('input'), '23:00');
                await shot('areas-error', cell(page, 'W_shutterUpLivingMax'));
                await cell(page, 'livingAutomatic').locator('select').selectOption('livingTime');
                await shot('areas-fixed', cell(page, 'W_shutterUpLivingMax'));
                await goto(page, 'settings');
                await shot('settings');
                await page.locator('details[data-section="_lightsensor"] summary').click();
                await shot('settings-light', page.locator('details[data-section="_lightsensor"]'));
                await page.locator('details[data-section="_pause"] summary').click();
                await page.locator('details[data-section="_extraSettings"] summary').click();
                await shot('settings-pause', page.locator('details[data-section="_pause"]'));
                await goto(page, 'shutters');
                await action(page, 'add').click();
                await action(page, 'wizard-start').click();
                await pick(page, cell(page, 'name'), 'cover.simple');
                await fill(cell(page, 'shutterName').locator('input'), 'Terrasse');
                for (const step of ['open', 'close', 'window']) {
                    await next(page);
                    assert.equal(await wizardStep(page), step);
                }
                await choose(page, 'window');
                await pick(page, cell(page, 'triggerID'), 'binary_sensor.kitchen_window');
                await pick(page, cell(page, 'triggerIDTilted'), 'binary_sensor.workday');
                await shot('wizard-window', cell(page, 'triggerID'));
                await next(page);
                await choose(page, 'only direction');
                await page.locator('.wizard details summary').click();
                await fill(cell(page, 'sunElevationMax').locator('input'), '55');
                await shot('wizard-sun', cell(page, 'heightDownSun'));
                await next(page);
                await pick(page, cell(page, 'sleepEntity'), 'input_boolean.presence');
                await shot('wizard-extras');
                await next(page);
                await next(page);
                await shot('wizard-summary');
            }
        }
    };
}

if (process.env.SCREENSHOTS) {
    tests['slats: pictures'] = async open => {
        const dir = process.env.SCREENSHOTS;
        fs.mkdirSync(dir, { recursive: true });
        for (const width of [1280, 390]) {
            for (const dark of [false, true]) {
                const events = [
                    blind(),
                    blind({ shutterName: 'Jalousie West', name: 'cover.tilting' }),
                    blind({ shutterName: 'Bad', name: 'cover.kitchen' }),
                    shutter('Küche', 'cover.living_room_left', { typeUp: 'living' }),
                    awning(),
                ];
                const page = await open({ language: 'de', config: makeConfig({ events }), width, height: width > 500 ? 900 : 844, narrow: width < 870, dark });
                await addBlinds(page);
                await addAwnings(page);
                await page.evaluate(() => {
                    window.mock.setValue('shutters.autoState.Jalousie_Süd', 'sunProtect');
                    window.mock.setEntity('cover.tilting', 'open', { current_position: 30, current_tilt_position: 0 });
                });
                const shot = async (id, target) => {
                    await page.waitForTimeout(700);
                    await target?.evaluate(el => el.scrollIntoView({ block: 'start' }));
                    await page.screenshot({ path: `${dir}/slats-${width}-${dark ? 'dark' : 'light'}-${id}.png` });
                };
                await shot('overview', tile(page, 'Jalousie Süd'));
                await tile(page, 'Jalousie Süd').locator('[data-action="details"]').click();
                await shot('details');
                await page.keyboard.press('Escape');
                await openEditor(page, 0);
                await shot('editor');
                await shot('editor-slats', cell(page, 'blindTiltEntity'));
                await closeEditor(page);
                await openEditor(page, 2);
                await shot('editor-no-slats', cell(page, 'blindTiltEntity'));
                await closeEditor(page);
                await goto(page, 'shutters');
                await action(page, 'add').click();
                await action(page, 'wizard-start').click();
                await pick(page, cell(page, 'name'), 'cover.blind');
                await fill(cell(page, 'shutterName').locator('input'), 'Terrasse');
                await shot('wizard-device');
                await shot('wizard-type', page.locator('.choice[data-value="blind"]'));
                await next(page);
                await next(page);
                await shot('wizard-close', cell(page, 'heightDown'));
                await next(page);
                await next(page);
                await choose(page, 'only direction');
                await shot('wizard-sun', cell(page, 'heightDownSun'));
                await next(page);
                await next(page);
                await next(page);
                await shot('wizard-summary');
            }
        }
    };
}

(async () => {
    const server = await start();
    const browser = await chromium.launch();
    const filter = process.argv[2] || '';
    let failed = 0;
    for (const [name, run] of Object.entries(tests).filter(([n]) => n.includes(filter))) {
        const errors = [];
        const contexts = [];
        const open = async ({ width = 1440, height = 950, config = makeConfig(), time, ...options } = {}) => {
            // the time zone is not the one of the fake Home Assistant
            const context = await browser.newContext({ viewport: { width, height }, locale: 'de-DE', timezoneId: 'America/New_York' });
            context.setDefaultTimeout(5000);
            contexts.push(context);
            const page = await context.newPage();
            if (time) {
                await page.clock.install({ time });
            }
            page.on('pageerror', e => errors.push(String(e)));
            page.on('request', r => r.url().startsWith(server.url) || /^(blob|data):/.test(r.url()) || errors.push(`external request: ${r.url()}`));
            page.on('console', m => m.type() === 'error' && !/configuration of ShutterControl/.test(m.text()) && !/favicon/.test(m.location().url) && errors.push(m.text()));
            await page.goto(`${server.url}/shuttercontrol`);
            await page.waitForFunction(() => window.setup);
            await page.evaluate(o => window.setup(o), { config, defaults, ...options });
            await page.locator('.overview').waitFor();
            return page;
        };
        try {
            await run(open);
            assert.deepEqual(errors, []);
            console.log(`ok      ${name}`);
        } catch (e) {
            failed++;
            console.log(`FAILED  ${name}\n${e.stack}\n${errors.join('\n')}`);
        }
        await Promise.all(contexts.map(c => c.close()));
    }
    await browser.close();
    server.close();
    console.log(failed ? `${failed} failed` : 'all passed');
    process.exitCode = failed ? 1 : 0;
})();
