/**
 * Browser tests of the sidebar panel against a fake `hass`. Needs Node.js and Playwright:
 *
 *   node tests/frontend/test_panel.cjs            all tests
 *   node tests/frontend/test_panel.cjs dialog     only tests with "dialog" in the name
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
    areas: [],
    lastArea: 0,
};
const ownArea = (id, name, changes = {}) => ({
    id: `area${id}`,
    name,
    automatic: 'SunriseSunset',
    W_shutterUpMin: '06:00',
    W_shutterUpMax: '06:30',
    W_shutterDown: '20:00',
    WE_shutterUpMin: '06:00',
    WE_shutterUpMax: '06:30',
    WE_shutterDown: '21:00',
    driveDelayUp: 10,
    triggerAuto: '',
    schoolfree: false,
    ...changes,
});
const shutter = (shutterName, name, changes = {}) => ({ ...original.newShutter, shutterName, name, ...changes });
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

/** Sets an input like a user: with input and change event */
const fill = async (locator, value) => {
    await locator.fill(value);
    await locator.dispatchEvent('change');
};
const calls = (page, type) => page.evaluate(t => window.calls.filter(c => c.type === t), type);
const lastCall = async (page, type) => (await calls(page, type)).at(-1);
const action = (page, name) => page.locator(`[data-action="${name}"]:visible`);
const cell = (page, attr) => page.locator(`[data-attr="${attr}"]`);
const goto = (page, name) => page.locator(`.tab[data-page="${name}"]`).click();
const draft = page => page.evaluate(() => structuredClone(window.mock.panel.store.draft));
const settled = page => page.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))));

async function save(page) {
    const before = (await calls(page, 'shuttercontrol/config/save')).length;
    await action(page, 'save').click();
    await page.waitForFunction(n => window.calls.filter(c => c.type === 'shuttercontrol/config/save').length > n, before);
    await page.locator('.save-bar').waitFor({ state: 'hidden' });
    return (await lastCall(page, 'shuttercontrol/config/save')).config;
}

/** Page with open sections, so all fields of the settings are visible */
async function openSettings(page, name) {
    await goto(page, name);
    if (await page.locator('.section:visible:not([open])').count()) {
        await page.locator('.page:visible .page-head .btn').click();
    }
    assert.equal(await page.locator('.section:visible:not([open])').count(), 0);
}

/** The same rules as in jsonConfig: `hidden` is an expression with `data` */
const isHidden = (item, data) => !!item.hidden && new Function('data', `return ${item.hidden}`)(data);

const tests = {};

tests['overview: shows all states of the adapter tab'] = async open => {
    const page = await open({ language: 'de' });
    assert.equal(await page.locator('.info-tile').count(), 12);
    const value = id => page.locator(`.info-value[data-state="${id}"]`).innerText();
    assert.equal(await value('info.Azimut'), '182,46°');
    assert.equal(await value('info.Elevation'), '-3,22°');
    assert.equal(await value('info.Sunrise'), '06:28');
    assert.equal(await value('info.upTimeSleep'), '--');
    await page.evaluate(() => window.mock.setValue('info.upTimeSleep', '07:15'));
    assert.equal(await value('info.upTimeSleep'), '07:15');
    // every text of the adapter tab, which is no tooltip, status or error, is on the page
    await page.evaluate(() => window.mock.panel.shadowRoot.querySelectorAll('[hidden]').forEach(e => e.classList.contains('menu') || (e.hidden = false)));
    const html = await page.evaluate(() => window.mock.panel.shadowRoot.innerHTML.replaceAll('&amp;', '&'));
    for (const key of original.tabTexts.filter(k => !/^status_|^Error$|^No shutters|^Instance is not/.test(k))) {
        assert.ok(html.includes(texts.de[key]), `missing text: ${key}`);
    }
};

tests['overview: buttons and switches send the commands'] = async open => {
    const page = await open();
    const expected = ['Living', 'Sleep', 'Children'].flatMap(a => [`open${a}`, `close${a}`, `sunProtect${a}`]);
    expected.push('openAll', 'closeAll', 'sunProtect', 'autoAll');
    const ids = await page.locator('.action-tile').evaluateAll(els => els.map(e => e.dataset.action));
    assert.deepEqual(ids, expected);
    for (const id of expected) {
        await page.locator(`.action-tile[data-action="${id}"]`).click();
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
    await page.locator('.toast.error').waitFor();
    assert.equal(await page.locator('input[data-state="control.Holiday"]').isChecked(), false);
};

tests['overview: running state and reload of the entry'] = async open => {
    const page = await open({ running: false });
    assert.equal(await page.locator('.action-tile:disabled').count(), 13);
    assert.equal(await page.locator('.led.on').count(), 0);
    await page.evaluate(() => window.mock.emit({ states: { 'info.Sunrise': { val: '05:00' } }, running: true }));
    assert.equal(await page.locator('.action-tile:disabled').count(), 0);
    assert.equal(await page.locator('.led.on').count(), 1);
    // the complete set replaces the old states
    assert.equal(await page.locator('[data-state="info.Sunset"]').innerText(), '--');
    await page.evaluate(() => window.mock.emit({ states: {}, removed: ['info.Sunrise'] }));
    assert.equal(await page.locator('[data-state="info.Sunrise"]').innerText(), '--');
};

tests['overview: shutter table with switches and level'] = async open => {
    const page = await open({ language: 'de' });
    await page.locator('[data-subpage="shutters"]').click();
    const row = name => page.locator(`li[data-shutter="${name}"]`);
    assert.equal(await page.locator('li.shutter-row').count(), 7);
    assert.equal(await row('Küche').locator('.pill').innerText(), 'Geöffnet');
    assert.equal(await row('Wohnzimmer links').locator('.level-text').innerText(), '40%');
    assert.equal(await row('Jalousie').locator('.level-text').innerText(), '20 cm');
    assert.equal(await row('Defekt').locator('.level-text').innerText(), '--');
    assert.ok(await row('Defekt').locator('.slider').isDisabled());
    // state IDs use the device name
    for (const channel of ['autoDown', 'autoUp', 'autoSun']) {
        const input = row('Dach.fenster').locator(`input[data-state="shutters.${channel}.Dach_fenster"]`);
        const old = await input.isChecked();
        await input.click();
        const call = await lastCall(page, 'shuttercontrol/state/set');
        assert.deepEqual([call.state_id, call.val], [`shutters.${channel}.Dach_fenster`, !old]);
    }
    // fast changes are sent as one value
    const slider = row('Küche').locator('.slider');
    await slider.focus();
    for (let i = 0; i < 5; i++) {
        await page.keyboard.press('ArrowLeft');
    }
    assert.equal((await calls(page, 'shuttercontrol/drive')).length, 0);
    await page.waitForTimeout(500);
    assert.deepEqual(await calls(page, 'shuttercontrol/drive'), [{ type: 'shuttercontrol/drive', name: 'cover.kitchen', level: 95 }]);
    assert.equal(await row('Küche').locator('.level-text').innerText(), '95%');
    // the real position wins as soon as the shutter reports it
    await page.evaluate(() => window.mock.setEntity('cover.kitchen', 'open', { current_position: 97 }));
    await settled(page);
    assert.equal(await row('Küche').locator('.level-text').innerText(), '97%');
    // a cover without position only knows open and closed
    await row('Einfaches Rollo').locator('.slider').focus();
    await page.keyboard.press('ArrowLeft');
    await page.waitForTimeout(500);
    assert.deepEqual(await lastCall(page, 'shuttercontrol/drive'), { type: 'shuttercontrol/drive', name: 'cover.simple', level: 0 });
    // number entity with own range
    await row('Jalousie').locator('.slider').focus();
    await page.keyboard.press('ArrowRight');
    await page.waitForTimeout(500);
    assert.equal((await lastCall(page, 'shuttercontrol/drive')).level, 25);
    // all known modes are translated
    const modes = ['none', 'up', 'down', 'middle', 'Xmas', 'sunProtect', 'manu_sunProtect', 'OpenInSunProtect', 'Manu_Mode', 'triggered'];
    modes.push('frost', 'alarmFrost', 'rain', 'alarmRain', 'fire', 'alarmFire', 'wind1', 'wind2');
    for (const mode of modes) {
        await page.evaluate(m => window.mock.setValue('shutters.autoState.Küche', m), mode);
        const text = await row('Küche').locator('.pill').innerText();
        assert.equal(text, texts.de[`status_${mode.replace(/^alarm(.)/, (_, c) => c.toLowerCase())}`]);
    }
    await page.evaluate(() => window.mock.setValue('shutters.autoState.Küche', 'something'));
    assert.equal(await row('Küche').locator('.pill').innerText(), 'something');
};

tests['overview: a pending level is sent when the panel is closed'] = async open => {
    const page = await open();
    await page.locator('[data-subpage="shutters"]').click();
    await page.locator('li[data-shutter="Küche"] .slider').focus();
    await page.keyboard.press('ArrowLeft');
    await page.evaluate(() => window.mock.panel.remove());
    assert.equal((await calls(page, 'shuttercontrol/drive')).length, 1);
    assert.equal(await page.evaluate(() => window.mock.listeners.size), 0);
};

for (const name of ['time', 'extra']) {
    tests[`settings: ${name} has every field of the adapter`] = async open => {
        const page = await open({ config: makeConfig({ publicHolidays: true, schoolfree: true, LateAllDown: true, currentShutterState: true }) });
        await openSettings(page, name);
        const added = ['publicHolInstanceTomorrow', 'publicHolInvert', 'schoolfreeInstanceTomorrow', '_position', 'nameLiving', 'nameSleep', 'nameChildren'];
        const sections = await page.locator('.section:visible').evaluateAll(els =>
            els.map(el => ({
                id: el.dataset.section,
                title: el.querySelector('summary span').textContent,
                attrs: [...el.querySelectorAll('[data-attr]')].map(c => c.dataset.attr),
            })),
        );
        assert.deepEqual(
            sections.map(s => ({ ...s, attrs: s.attrs.filter(a => !added.includes(a)) })),
            original[name].map(s => ({
                id: s.id,
                title: texts.en[s.label],
                attrs: s.items.flatMap(i => (i.type === 'coordinates' ? ['latitude', 'longitude'] : i.type === 'staticText' ? [] : [i.attr])),
            })),
        );
        for (const item of original[name].flatMap(s => s.items).filter(i => !i.attr.startsWith('_'))) {
            const field = cell(page, item.attr);
            assert.ok((await field.innerText()).includes(texts.en[item.label] ?? item.label), item.attr);
            const input = field.locator('input, select');
            const type = await input.evaluate(el => el.type);
            const expected = { select: 'select-one', timePicker: 'time', number: 'number', checkbox: 'checkbox', text: 'text', objectId: 'text', instance: 'text' };
            assert.equal(type, expected[item.type], item.attr);
            if (item.unit) {
                assert.equal(await field.locator('.unit').innerText(), item.unit);
            }
            if (item.options) {
                const options = await input.locator('option').evaluateAll(els => els.map(o => [o.value, o.textContent]));
                assert.deepEqual(options, item.options.map(o => [String(o.value), texts.en[o.label]]));
            }
        }
    };

    tests[`settings: ${name} round trip with the right types`] = async open => {
        const page = await open({ config: makeConfig({ schoolfree: true, LateAllDown: true, currentShutterState: true }) });
        await openSettings(page, name);
        const expected = {};
        const items = original[name].flatMap(s => s.items).flatMap(i =>
            i.type === 'coordinates' ? [{ attr: 'latitude', type: 'coord' }, { attr: 'longitude', type: 'coord' }] : [i]);
        const extra = name === 'extra' ? [{ attr: 'publicHolInstanceTomorrow', type: 'objectId' }, { attr: 'schoolfreeInstanceTomorrow', type: 'objectId' }, { attr: 'publicHolInvert', type: 'checkbox' }] : [];
        for (const item of [...items, ...extra].filter(i => !i.attr.startsWith('_') && i.attr !== 'schoolfreeDP')) {
            const input = cell(page, item.attr).locator('input, select');
            const old = defaults[item.attr];
            if (item.type === 'checkbox') {
                // the switches that show other fields are toggled last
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
            } else if (item.type === 'coord') {
                await fill(input, '48,1');
                expected[item.attr] = '48,1';
            } else if (item.type === 'select') {
                const value = item.options.map(o => o.value).find(v => v !== old && !/Time$/.test(v));
                await input.selectOption(String(value));
                expected[item.attr] = value;
            } else {
                await fill(input, 'input_boolean.presence');
                expected[item.attr] = 'input_boolean.presence';
            }
        }
        const saved = await save(page);
        for (const [attr, value] of Object.entries(expected)) {
            assert.strictEqual(saved[attr], value, attr);
        }
        // everything else is unchanged
        const before = makeConfig({ schoolfree: true, LateAllDown: true, currentShutterState: true });
        for (const attr of Object.keys(saved).filter(a => !(a in expected))) {
            assert.deepEqual(saved[attr], before[attr], attr);
        }
    };
}

tests['settings: visibility rules of the adapter'] = async open => {
    const page = await open();
    for (const name of ['time', 'extra']) {
        await openSettings(page, name);
        const items = original[name].flatMap(s => s.items).filter(i => !i.attr.startsWith('_'));
        const check = async () => {
            const data = await draft(page);
            for (const item of items) {
                assert.equal(await cell(page, item.attr).isVisible(), !isHidden(item, data), `${item.attr}: ${item.hidden}`);
            }
        };
        await check();
        if (name === 'time') {
            for (const area of ['living', 'sleep', 'children']) {
                for (const mode of ['Time', 'GoldenHour', 'SunriseSunset', 'Time']) {
                    await cell(page, `${area}Automatic`).locator('select').selectOption(`${area}${mode}`);
                    await check();
                }
            }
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
    await openSettings(page, 'extra');
    const attempt = async (attr, value, message) => {
        const input = cell(page, attr).locator('input');
        const old = await input.inputValue();
        await fill(input, value);
        assert.equal(await cell(page, attr).locator('.help').first().innerText(), message);
        const count = (await calls(page, 'shuttercontrol/config/save')).length;
        await goto(page, 'overview');
        await action(page, 'save').click();
        // leads to the field
        assert.equal(await page.evaluate(() => window.mock.panel.shadowRoot.activeElement.closest('[data-attr]').dataset.attr), attr);
        await page.locator('.toast.error').waitFor();
        assert.equal((await calls(page, 'shuttercontrol/config/save')).length, count);
        assert.equal(await page.locator('.tab[data-page="extra"] .badge').innerText(), '1');
        await fill(input, old);
        assert.equal(await page.locator('.save-bar').isVisible(), false);
    };
    await attempt('SummerStart', '1.3.', 'Format: TT.MM.');
    await attempt('XMasEnd', '45.01.', 'Format: TT.MM.');
    await attempt('lightsensorDownTime', '', 'Format: HH:MM');
    await attempt('astroDelayUp', '', 'Ungültige Zahl');
    await attempt('alarmRainLevel', '-1', 'Erlaubtes Minimum: 0');
    await attempt('noGoTime', '-1', 'Erlaubtes Minimum: 0');
    await attempt('latitude', '95', 'Ungültiger Wert');
    await attempt('alarmRain', 'hm-rpc.0.X.STATE', 'Das ist keine gültige Entitäts-ID');
    // an invalid value of a hidden field must not block the user
    await cell(page, 'LateAllDown').locator('input').click();
    await fill(cell(page, 'LateAllDownTime').locator('input'), '');
    await cell(page, 'LateAllDown').locator('input').click();
    assert.equal((await save(page)).LateAllDownTime, '22:15');
};

tests['settings: position and brightness for all shutters'] = async open => {
    const page = await open();
    await openSettings(page, 'extra');
    assert.equal(await cell(page, 'latitude').locator('input').getAttribute('placeholder'), '52.52');
    await action(page, 'ha-position').click();
    assert.equal(await cell(page, 'longitude').locator('input').inputValue(), '13.4');
    await fill(cell(page, 'lightsensorDown').locator('input'), '321');
    await action(page, 'brightness-apply').click();
    assert.match(await page.locator('dialog .dialog-text').innerText(), /all 7 shutters are set to 321 lux \(down\) and 500 lux/);
    await page.locator('dialog .btn.primary').click();
    assert.match(await cell(page, '_lightsensorApply').innerText(), /7 shutters changed/);
    const saved = await save(page);
    assert.deepEqual([saved.latitude, saved.longitude], [52.52, 13.4]);
    assert.ok(saved.events.every(e => e.lightValueDown === '321' && e.lightValueUp === '500'));
    assert.equal((await cell(page, '_lightsensorApply').innerText()).includes('changed'), false);
};

tests['shutters: add, copy, move, delete, enable, names'] = async open => {
    const page = await open({ config: makeConfig({ events: [], lightsensorDown: 333 }) });
    await goto(page, 'shutters');
    assert.equal(await page.locator('.empty-list').count(), 1);
    // add opens the selection, the name of the entity becomes the name of the shutter
    await action(page, 'add').click();
    const ids = await page.locator('dialog .entity-item').evaluateAll(els => els.map(e => e.dataset.entity));
    assert.ok(ids.every(id => /^(cover|number|input_number)\./.test(id)) && ids.length === 7, ids.join());
    await page.locator('dialog input[type="search"]').fill('küche');
    await page.keyboard.press('Enter');
    let events = (await draft(page)).events;
    assert.deepEqual(events[0], { ...original.newShutter, shutterName: 'Küche', name: 'cover.kitchen', lightValueDown: '333' });
    // cancel: the shutter stays without entity, like in the adapter
    await action(page, 'add').click();
    await page.keyboard.press('Escape');
    events = (await draft(page)).events;
    assert.deepEqual([events[1].shutterName, events[1].name], ['Shutter2', '']);
    const row = i => page.locator('li.config-row').nth(i);
    assert.match(await row(1).innerText(), /Please select an entity/);
    await row(0).locator('[data-action="copy"]').click();
    events = (await draft(page)).events;
    assert.deepEqual(events.map(e => e.shutterName), ['Küche', 'Küche (copy)', 'Shutter2']);
    assert.equal(events[1].name, 'cover.kitchen');
    assert.ok(await row(0).locator('[data-action="up"]').isDisabled());
    assert.ok(await row(2).locator('[data-action="down"]').isDisabled());
    await row(2).locator('[data-action="up"]').click();
    await row(1).locator('[data-action="up"]').click();
    await row(0).locator('[data-action="down"]').click();
    assert.deepEqual((await draft(page)).events.map(e => e.shutterName), ['Küche', 'Shutter2', 'Küche (copy)']);
    await row(1).locator('input[type="checkbox"]').click();
    assert.equal((await draft(page)).events[1].enabled, false);
    assert.equal(await page.locator('.toolbar .muted').innerText(), '3 shutters configured, 2 active');
    // names: empty, duplicate, same device name
    const name = row(2).locator('.name-field input');
    for (const [text, message] of [['', 'name must not be empty'], ['Küche', 'used more than once'], ['Shutter2', 'used more than once']]) {
        await name.fill(text);
        assert.match(await row(2).locator('.name-field .help').innerText(), new RegExp(message));
    }
    await name.fill('a b');
    await row(1).locator('.name-field input').fill('a.b');
    assert.match(await row(2).innerText(), /too similar/);
    await action(page, 'save').click();
    assert.equal((await calls(page, 'shuttercontrol/config/save')).length, 0);
    await row(1).locator('[data-action="delete"]').click();
    assert.match(await page.locator('dialog .dialog-text').innerText(), /delete the shutter "a.b"/);
    await page.locator('dialog .btn:not(.danger)').click();
    assert.equal((await draft(page)).events.length, 3);
    await row(1).locator('[data-action="delete"]').click();
    await page.locator('dialog .btn.danger').click();
    const saved = await save(page);
    assert.deepEqual(saved.events.map(e => e.shutterName), ['Küche', 'a b']);
    // the overview shows the saved shutters
    await goto(page, 'overview');
    await page.locator('[data-subpage="shutters"]').click();
    assert.equal(await page.locator('li.shutter-row').count(), 2);
};

const LABELS = { objectId: 'text', number: 'number', select: 'select-one', checkbox: 'checkbox' };

tests['dialog: has every field of the adapter'] = async open => {
    const page = await open({ config: makeConfig({ events: [shutter('A', 'cover.kitchen', { typeUp: 'lightsensor', typeDown: 'lightsensor', heatProtection: true, betweenPosition: true })] }) });
    await goto(page, 'shutters');
    await action(page, 'edit').click();
    for (const [tab, sections] of Object.entries(original.dialog)) {
        await page.locator(`dialog .tab[data-tab="${tab}"]`).click();
        const shown = await page.locator('dialog .group:visible').evaluateAll(els =>
            els.map(el => ({ title: el.querySelector('legend').textContent, attrs: [...el.querySelectorAll('[data-attr]')].map(c => c.dataset.attr) })),
        );
        assert.deepEqual(shown, sections.map(s => ({ title: texts.en[s.title], attrs: s.fields.map(f => f.attr) })));
        for (const field of sections.flatMap(s => s.fields)) {
            const box = cell(page, field.attr);
            const input = box.locator('input:visible, select:visible');
            assert.ok((await box.innerText()).startsWith(texts.en[field.label]), field.attr);
            assert.equal(await input.evaluate(el => el.type), LABELS[field.type], field.attr);
            if (field.type === 'number') {
                const attributes = await input.evaluate(el => [el.min, el.max, el.step]);
                assert.deepEqual(attributes, [String(field.min), String(field.max), String(field.step || 1)], field.attr);
                assert.equal((await box.locator('.unit').allInnerTexts()).join(), field.unit || '', field.attr);
            }
            if (field.options) {
                const options = await input.locator('option').evaluateAll(els => els.map(o => [o.value, o.textContent]));
                const own = field.attr.startsWith('triggerState') ? options.slice(0, -1) : options;
                assert.deepEqual(own, field.options.map(o => [o.value, texts.en[o.label] ?? o.label]), field.attr);
            }
        }
    }
};

tests['dialog: round trip of all fields as strings and booleans'] = async open => {
    const page = await open({ config: makeConfig({ events: [shutter('A', 'cover.kitchen', { typeUp: 'lightsensor', typeDown: 'lightsensor', heatProtection: true, betweenPosition: true })] }) });
    await goto(page, 'shutters');
    await action(page, 'edit').click();
    const expected = {};
    const visibleIf = ['useXmasLevel', 'heatProtection', 'betweenPosition'];
    for (const [tab, sections] of Object.entries(original.dialog)) {
        await page.locator(`dialog .tab[data-tab="${tab}"]`).click();
        for (const field of sections.flatMap(s => s.fields).filter(f => !visibleIf.includes(f.attr) && !['typeUp', 'typeDown'].includes(f.attr))) {
            const input = cell(page, field.attr).locator('input:visible, select:visible');
            if (field.type === 'checkbox') {
                expected[field.attr] = !(await input.isChecked());
                await input.click();
            } else if (field.type === 'select') {
                expected[field.attr] = field.options.at(-1).value;
                await input.selectOption(expected[field.attr]);
            } else if (field.type === 'number') {
                expected[field.attr] = field.attr === 'heightDown' ? '0' : '7';
                await fill(input, expected[field.attr]);
            } else {
                expected[field.attr] = 'sensor.outside';
                await fill(input, 'sensor.outside');
            }
        }
    }
    await page.locator('dialog [data-action="ok"]').click();
    const [event] = (await save(page)).events;
    const base = { ...shutter('A', 'cover.kitchen'), typeUp: 'lightsensor', typeDown: 'lightsensor', heatProtection: true, betweenPosition: true };
    assert.deepEqual(event, { ...base, ...expected });
};

tests['dialog: visibility, hints, limits, cancel'] = async open => {
    const page = await open({ language: 'de' });
    await goto(page, 'shutters');
    const edit = page.locator('li.config-row').first().locator('[data-action="edit"]');
    await edit.click();
    const dialog = page.locator('dialog');
    assert.match(await dialog.locator('h2').innerText(), /Rollladen bearbeiten: Küche/);
    assert.equal(await cell(page, 'lightValueUp').isVisible(), false);
    await cell(page, 'typeUp').locator('select').selectOption('lightsensor');
    assert.equal(await cell(page, 'lightValueUp').isVisible(), true);
    assert.equal(await cell(page, 'lightValueDown').isVisible(), false);
    await cell(page, 'typeDown').locator('select').selectOption('lightsensor');
    assert.equal(await cell(page, 'lightValueDown').isVisible(), true);
    const up = cell(page, 'lightValueUp');
    await fill(up.locator('input'), '');
    assert.equal(await up.locator('.help').innerText(), 'leer: globaler Wert (500 lux)');
    assert.equal(await up.locator('input').getAttribute('placeholder'), '500');
    await fill(cell(page, 'elevation').locator('input'), '-60');
    assert.equal(await cell(page, 'elevation').locator('.help').innerText(), 'Empfohlenes Minimum: -50');
    const ok = dialog.locator('[data-action="ok"]');
    assert.ok(await ok.isEnabled());
    // a cover only has the positions 0..100
    await fill(cell(page, 'heightUp').locator('input'), '130');
    assert.ok(await ok.isDisabled());
    assert.equal(await dialog.locator('.tab[data-tab="main"] .badge').innerText(), '1');
    await fill(cell(page, 'heightUp').locator('input'), '100');
    assert.ok(await ok.isEnabled());
    await dialog.locator('.tab[data-tab="extra"]').click();
    for (const [toggle, field] of [['useXmasLevel', 'XmasLevel'], ['heatProtection', 'tempHeatProtection'], ['betweenPosition', 'betweenPositionLevel']]) {
        for (let i = 0; i < 2; i++) {
            const box = cell(page, toggle).locator('input');
            assert.equal(await cell(page, field).isVisible(), await box.isChecked());
            await box.click();
        }
    }
    await page.keyboard.press('Escape');
    assert.equal(await page.locator('dialog').count(), 0);
    assert.equal(await page.locator('.save-bar').isVisible(), false);
};

tests['levels: above 100 only a warning, except for covers'] = async open => {
    const LEVELS = {
        main: ['heightUp', 'heightDown', 'triggerDrive', 'triggerDriveTildet'],
        sun: ['heightDownSun'],
        extra: ['XmasLevel', 'betweenPositionLevel'],
    };
    const changes = { useXmasLevel: true, betweenPosition: true };
    const events = [
        shutter('Cover', 'cover.kitchen', changes),
        shutter('Number', 'number.blind', changes),
        shutter('Input', 'input_number.dachfenster', changes),
    ];
    const page = await open({ language: 'de', config: makeConfig({ events }) });
    await goto(page, 'shutters');
    const ok = page.locator('dialog [data-action="ok"]');
    for (const [index, isCover] of [true, false, false].entries()) {
        await page.locator('li.config-row').nth(index).locator('[data-action="edit"]').click();
        for (const [tab, attrs] of Object.entries(LEVELS)) {
            await page.locator(`dialog .tab[data-tab="${tab}"]`).click();
            for (const attr of attrs) {
                const input = cell(page, attr).locator('input');
                const help = cell(page, attr).locator('.help');
                await fill(input, '-1');
                assert.equal(await help.innerText(), 'Erlaubtes Minimum: 0', attr);
                assert.ok(await ok.isDisabled(), attr);
                await fill(input, '255');
                assert.equal(await help.innerText(), `${isCover ? 'Erlaubtes' : 'Empfohlenes'} Maximum: 100`, attr);
                assert.equal(await ok.isDisabled(), isCover, attr);
                if (isCover) {
                    await fill(input, '100');
                    assert.ok(await ok.isEnabled(), attr);
                }
            }
        }
        await ok.click();
    }
    await openSettings(page, 'extra');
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
    await goto(page, 'shutters');
    const entity = page.locator('li.config-row').nth(1).locator('.entity-field input, [data-attr="name"] input').first();
    await fill(entity, 'cover.bedroom');
    const count = (await calls(page, 'shuttercontrol/config/save')).length;
    await action(page, 'save').click();
    await page.locator('dialog [data-attr="heightUp"]').waitFor();
    assert.equal((await calls(page, 'shuttercontrol/config/save')).length, count);
};

tests['dialog: contact values from the sensor and free text'] = async open => {
    const page = await open({ language: 'de' });
    await goto(page, 'shutters');
    await page.locator('li.config-row').nth(2).locator('[data-action="edit"]').click();
    const field = cell(page, 'triggerStateTilted');
    const select = field.locator('select');
    assert.match(await field.locator('.help').innerText(), /Aktueller Wert: tilted/);
    assert.deepEqual(await select.locator('optgroup option').evaluateAll(els => els.map(o => o.value)), ['closed', 'tilted', 'open']);
    await select.selectOption('tilted');
    await cell(page, 'triggerState').locator('select').selectOption('__other__');
    await cell(page, 'triggerState').locator('input').fill('zu');
    // other sensor: other suggestions, the chosen values stay
    await fill(cell(page, 'triggerID').locator('input'), 'binary_sensor.kitchen_window');
    assert.match(await field.locator('.help').innerText(), /Geschlossen \(false\)/);
    assert.equal(await select.inputValue(), 'tilted');
    assert.match(await select.innerText(), /false \(Geschlossen\)/);
    await page.locator('dialog [data-action="ok"]').click();
    const event = (await draft(page)).events[2];
    assert.deepEqual([event.triggerID, event.triggerState, event.triggerStateTilted], ['binary_sensor.kitchen_window', 'zu', 'tilted']);
};

tests['entity field: suggestions with keyboard, unknown and deleted entities'] = async open => {
    const page = await open();
    await openSettings(page, 'extra');
    const field = cell(page, 'lightsensorUpDown');
    const input = field.locator('input');
    await input.pressSequentially('hell');
    assert.equal(await field.locator('.suggestions .entity-item').count(), 1);
    await page.keyboard.press('ArrowDown');
    await page.keyboard.press('Enter');
    assert.equal(await input.inputValue(), 'sensor.lux');
    assert.match(await field.locator('.help').first().innerText(), /Helligkeit: 12000 lx/);
    await page.evaluate(() => window.mock.setEntity('sensor.lux', '5'));
    await settled(page);
    assert.match(await field.locator('.help').first().innerText(), /5 lx/);
    await fill(input, 'sensor.gone');
    assert.match(await field.innerText(), /not found/);
    assert.equal((await draft(page)).lightsensorUpDown, 'sensor.gone');
    await field.locator('.icon-btn').first().click();
    assert.equal((await draft(page)).lightsensorUpDown, '');
    // dialog: filter, show all, limited list
    await field.locator('.pick').click();
    await page.locator('dialog label.check input').check();
    assert.equal(await page.locator('dialog .entity-item').count(), 200);
    await page.locator('dialog input[type="search"]').fill('lamp');
    assert.match(await page.locator('dialog .entity-item').innerText(), /<img src=x/);
    assert.equal(await page.evaluate(() => window.xss), undefined);
    await page.locator('dialog .entity-item').click();
    assert.equal((await draft(page)).lightsensorUpDown, 'light.lamp');
};

tests['updates of hass keep focus, text, cursor and scroll position'] = async open => {
    const page = await open();
    await openSettings(page, 'extra');
    const input = cell(page, 'triggerAutoLiving').locator('input');
    await input.scrollIntoViewIfNeeded();
    await input.pressSequentially('input_bool');
    await page.keyboard.press('ArrowLeft');
    const read = () =>
        page.evaluate(() => {
            const el = window.mock.panel.shadowRoot.activeElement;
            return [el.value, el.selectionStart, el.closest('.scroller').scrollTop, el.closest('.field').querySelector('.suggestions').hidden];
        });
    const before = await read();
    assert.ok(before[2] > 0);
    for (let i = 0; i < 20; i++) {
        await page.evaluate(n => window.mock.setEntity('cover.kitchen', 'open', { current_position: n }), i);
        await page.evaluate(n => window.mock.setValue('info.Azimut', n), i);
    }
    await settled(page);
    assert.deepEqual(await read(), before);
};

tests['save: payload, errors of the backend, discard'] = async open => {
    const config = makeConfig();
    config.W_shutterDownLiving = '5:00';
    config.events[0] = { ...config.events[0], heightDown: 0, direction: 0, currentAction: 'up', triggerHeight: 5 };
    const page = await open({ config });
    assert.equal(await page.locator('.save-bar').isVisible(), false);
    await openSettings(page, 'time');
    assert.equal(await cell(page, 'W_shutterDownLiving').locator('input').inputValue(), '05:00');
    await fill(cell(page, 'driveDelayUpLiving').locator('input'), '5');
    await page.evaluate(() => (window.mock.fail['shuttercontrol/config/save'] = 'events[0]: broken <b>'));
    await action(page, 'save').click();
    assert.match(await page.locator('.toast.error').innerText(), /Saving failed: events\[0\]: broken <b>/);
    assert.ok(await page.locator('.save-bar').isVisible());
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
    assert.equal(await page.locator('.save-bar').isVisible(), false);
};

tests['unsaved changes: leaving and coming back'] = async open => {
    const page = await open();
    await openSettings(page, 'time');
    const input = cell(page, 'driveDelayUpLiving').locator('input');
    const prevented = () => page.evaluate(() => !window.dispatchEvent(new Event('beforeunload', { cancelable: true })));
    assert.equal(await prevented(), false);
    await fill(input, '77');
    assert.equal(await prevented(), true);
    await page.locator('#other').dispatchEvent('click', { button: 0 });
    await page.locator('dialog .btn').first().click();
    assert.equal(await page.evaluate(() => window.navigated), undefined);
    // e.g. the back button: the draft comes back with the panel
    await page.evaluate(() => {
        window.mock.panel.remove();
        window.mock.attach();
    });
    await page.locator('.save-bar').waitFor();
    assert.equal((await draft(page)).driveDelayUpLiving, 77);
    await page.locator('#other').dispatchEvent('click', { button: 0 });
    await page.locator('dialog .btn.primary').click();
    await page.waitForFunction(() => window.navigated === '/lovelace/0');
    assert.equal((await lastCall(page, 'shuttercontrol/config/save')).config.driveDelayUpLiving, 77);
    assert.equal(await prevented(), false);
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
        await page.locator('dialog .btn.primary').click();
    };
    await load('{');
    assert.match(await page.locator('dialog .help.error').innerText(), /kein gültiges JSON/);
    await page.keyboard.press('Escape');
    await load('{"a": 1}');
    assert.match(await page.locator('dialog .help.error').innerText(), /keine Shuttercontrol-Konfiguration/);
    await page.keyboard.press('Escape');

    // instance object of ioBroker with an old configuration
    const old = structuredClone(original.native);
    delete old.betweenPositionTime;
    Object.assign(old, { astroDelayUp: '15', W_shutterDownSleep: '8:30', satIsWeek: 'true', somethingOld: 1, publicHolInstance: 'feiertage.0' });
    old.events = [{ enabled: 'true', shutterName: 'Bad', name: 'hm-rpc.0.X.1.LEVEL', heightDown: 0, triggerState: false, currentAction: 'up', foo: 1 }];
    await load(JSON.stringify({ 'system.adapter.shuttercontrol.0': { _id: 'x', native: old } }));
    const result = await page.locator('dialog').innerText();
    assert.match(result, /1 Rollläden wurden importiert/);
    assert.match(result, /somethingOld, events.foo/);
    assert.match(result, /Entität, die es in Home Assistant nicht gibt: 5/);
    await page.locator('dialog .btn.primary').click();
    const data = await draft(page);
    assert.deepEqual([data.astroDelayUp, data.W_shutterDownSleep, data.satIsWeek, data.betweenPositionTime], [15, '08:30', true, '22:00']);
    assert.equal('somethingOld' in data, false);
    const [event] = data.events;
    assert.deepEqual([event.enabled, event.heightDown, event.triggerState, event.heightUp, event.LateDown], [true, '0', 'false', '100', false]);
    assert.ok(!('currentAction' in event) && !('foo' in event));
    assert.deepEqual(Object.keys(event).sort(), Object.keys(original.newShutter).filter(k => !/current|oldH|firstC|triggerHeight|triggerAction|timerid|alarmTr|lastAuto/.test(k)).sort());
    assert.match(await page.locator('li.config-row').innerText(), /keine gültige Entitäts-ID/);
};

const areaCell = (page, id, key) => cell(page, `${id}.${key}`);
const optionTexts = locator => locator.locator('option').evaluateAll(els => els.map(o => [o.value, o.textContent]));

tests['areas: add, edit, reorder and save'] = async open => {
    const page = await open({ language: 'de' });
    await goto(page, 'time');
    assert.deepEqual(await page.locator('.section:visible .tag').allInnerTexts(), Array(3).fill('Fest eingebaut'));
    assert.equal(await action(page, 'area-delete').count(), 0);
    // with the keyboard: the name is selected and can be replaced
    await action(page, 'area-add').focus();
    await page.keyboard.press('Enter');
    assert.equal(await areaCell(page, 'area1', 'name').locator('input').inputValue(), 'Bereich 1');
    await page.keyboard.type('  Büro ');
    assert.equal(await page.locator('.section[data-section="_area1"] .section-title').innerText(), 'Einstellungen für Büro');
    assert.deepEqual(await optionTexts(areaCell(page, 'area1', 'automatic')), [
        ['Time', 'Nur die Zeit für Büro'],
        ['SunriseSunset', 'Zeit Büro mit Sonnenauf- & Sonnenuntergang'],
        ['GoldenHour', 'Zeit Büro mit Golden Hour'],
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
    // the rest is in the extra settings, with the name of the area
    await openSettings(page, 'extra');
    assert.equal(await areaCell(page, 'area1', 'schoolfree').innerText(), 'Schulferien für Büro verwenden');
    await areaCell(page, 'area1', 'schoolfree').locator('input').click();
    expected.schoolfree = true;
    assert.match(await areaCell(page, 'area1', 'triggerAuto').innerText(), /Automatik von Büro/);
    await fill(areaCell(page, 'area1', 'triggerAuto').locator('input'), 'input_boolean.presence');
    expected.triggerAuto = 'input_boolean.presence';

    // two more, the order is changed with the keyboard
    await goto(page, 'time');
    for (const name of ['Bad', 'Keller']) {
        await action(page, 'area-add').click();
        await page.keyboard.type(name);
    }
    const order = async () => (await draft(page)).areas.map(a => a.id).join();
    const button = (id, name) => page.locator(`.section[data-section="_${id}"] [data-action="area-${name}"]`);
    assert.ok(await button('area1', 'up').isDisabled());
    assert.ok(await button('area3', 'down').isDisabled());
    await button('area3', 'up').focus();
    await page.keyboard.press('Enter');
    assert.equal(await order(), 'area1,area3,area2');
    await page.keyboard.press('Enter');
    assert.equal(await order(), 'area3,area1,area2');
    // the button is disabled now, the focus is on the next one
    assert.equal(await page.evaluate(() => window.mock.panel.shadowRoot.activeElement.dataset.action), 'area-down');
    assert.deepEqual(
        await page.locator('.section:visible').evaluateAll(els => els.map(el => el.dataset.section)),
        ['_living', '_sleep', '_children', '_area3', '_area1', '_area2'],
    );
    const saved = await save(page);
    assert.deepEqual(saved, { ...makeConfig(), areas: [ownArea(3, 'Keller'), expected, ownArea(2, 'Bad')] });
    assert.equal(await areaCell(page, 'area1', 'name').locator('input').inputValue(), 'Büro');
    // ids of saved areas are not used again
    await button('area3', 'delete').click();
    await page.locator('dialog .btn.danger').click();
    await action(page, 'area-add').click();
    assert.equal(await order(), 'area1,area2,area4');
};

tests['areas: the id of a deleted area is not used again'] = async open => {
    const page = await open({ language: 'de', config: { ...makeConfig(), lastArea: 4 } });
    await goto(page, 'time');
    await action(page, 'area-add').click();
    assert.equal((await draft(page)).areas[0].id, 'area5');
};

tests['areas: rename a built-in area'] = async open => {
    const config = makeConfig();
    config.events[1] = { ...config.events[1], typeUp: 'living-auto', typeDown: 'sleep' };
    const page = await open({ language: 'de', config });
    await openSettings(page, 'time');
    const input = cell(page, 'nameLiving').locator('input');
    assert.equal(await input.getAttribute('placeholder'), 'Wohnbereich');
    const label = () => cell(page, 'livingAutomatic').locator('label').innerText();
    assert.equal(await label(), 'Art der Automatiksteuerung für den Wohnbereich');
    await input.pressSequentially('Erdgeschoss $& {area} %s');
    const name = 'Erdgeschoss $& {area} %s';
    assert.equal(await label(), `Art der Automatiksteuerung für ${name}`);
    assert.equal((await optionTexts(cell(page, 'livingAutomatic')))[0][1], `Nur die Zeit für ${name}`);
    assert.equal(await page.locator('.section[data-section="_living"] .section-title').innerText(), `Einstellungen für ${name}`);
    assert.equal(await page.locator('.section[data-section="_sleep"] .section-title').innerText(), texts.de['Settings for Sleeparea']);
    await openSettings(page, 'extra');
    assert.equal(await cell(page, 'schoolfreeLivingArea').innerText(), `Schulferien für ${name} verwenden`);
    assert.ok((await cell(page, 'triggerAutoLiving').innerText()).includes(name));
    assert.equal(await cell(page, 'schoolfreeSleepArea').innerText(), texts.de['Use schoolfree for Sleep Area']);
    await goto(page, 'shutters');
    assert.deepEqual(await page.locator('li.config-row').nth(1).locator('.type-col').allInnerTexts(), [`${name} (Automatik)`, 'Schlafbereich']);
    // the overview shows the saved configuration
    await goto(page, 'overview');
    assert.equal(await page.locator('.action-title').first().innerText(), 'Wohnbereich');
    const saved = await save(page);
    assert.deepEqual(saved, { ...config, nameLiving: name });
    assert.equal(await page.locator('.action-title').first().innerText(), name);
    assert.equal(await page.locator('[data-action="closeLiving"]').getAttribute('aria-label'), `${name} schließen`);
    assert.equal(await page.locator('input[data-state="control.autoLiving"]').getAttribute('aria-label'), `Automatik ${name}`);
    const info = page.locator('.info-tile', { has: page.locator('[data-state="info.upTimeLiving"]') });
    assert.equal(await info.locator('.info-label').innerText(), `Öffnungszeit ${name}`);
    // empty: the texts of the adapter are back
    await openSettings(page, 'time');
    await input.fill('');
    assert.equal(await label(), 'Art der Automatiksteuerung für den Wohnbereich');
    assert.deepEqual(await save(page), config);
    await goto(page, 'overview');
    assert.equal(await page.locator('.action-title').first().innerText(), 'Wohnbereich');
};

tests['areas: overview and dialog of an own area'] = async open => {
    const evil = '<img src=x onerror="window.xss=1">';
    const areas = [ownArea(7, evil), ownArea(1, 'Büro')];
    const page = await open({ language: 'de', config: makeConfig({ areas }) });
    assert.deepEqual(await page.locator('.action-title').allInnerTexts(), ['Wohnbereich', 'Schlafbereich', 'Kinderbereich', 'Alle Rollläden', evil, 'Büro']);
    for (const [id, text] of [['openArea1', 'Büro öffnen'], ['closeArea1', 'Büro schließen'], ['sunProtectArea1', 'Sonnenschutz Büro'], ['openArea7', `${evil} öffnen`]]) {
        const tile = page.locator(`.action-tile[data-action="${id}"]`);
        assert.equal(await tile.getAttribute('aria-label'), text);
        await tile.click();
        assert.deepEqual(await lastCall(page, 'shuttercontrol/state/set'), { type: 'shuttercontrol/state/set', state_id: `control.${id}`, val: true });
    }
    await page.locator('input[data-state="control.autoArea1"]').click();
    assert.deepEqual(await lastCall(page, 'shuttercontrol/state/set'), { type: 'shuttercontrol/state/set', state_id: 'control.autoArea1', val: false });
    assert.equal(await page.locator('[data-state="info.upTimeArea1"]').innerText(), '06:30');
    assert.equal(await page.locator('[data-state="info.downTimeArea1"]').innerText(), '20:00');
    // the shutter dialog
    await goto(page, 'shutters');
    await page.locator('li.config-row').first().locator('[data-action="edit"]').click();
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
    await page.locator('dialog [data-action="ok"]').click();
    assert.deepEqual(await page.locator('li.config-row').first().locator('.type-col').allInnerTexts(), ['Büro', 'Büro (Automatik)']);
    await openSettings(page, 'time');
    await openSettings(page, 'extra');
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
    const page = await open({ language: 'de', config });
    await openSettings(page, 'time');
    const remove = id => page.locator(`.section[data-section="_${id}"] [data-action="area-delete"]`).click();
    const dialog = page.locator('dialog');
    await remove('area3');
    assert.match(await dialog.innerText(), /Möchtest du den Bereich „Leer“ wirklich löschen/);
    assert.equal(await dialog.locator('select').count(), 0);
    await page.keyboard.press('Escape');
    assert.equal((await draft(page)).areas.length, 3);
    await remove('area3');
    await dialog.locator('.btn.danger').click();
    assert.equal(await page.evaluate(() => window.mock.panel.shadowRoot.activeElement.dataset.action), 'area-add');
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
    assert.equal(await page.locator('.action-group').count(), 4);
    assert.equal(await page.locator('.info-tile').count(), 12);
};

tests['areas: checks lead to the field'] = async open => {
    const config = makeConfig({ areas: [ownArea(1, 'Büro'), ownArea(2, 'Bad')], nameSleep: 'Oben' });
    const page = await open({ language: 'de', config });
    const attempt = async (tab, attr, value, message, toast) => {
        await openSettings(page, tab);
        const input = cell(page, attr).locator('input');
        const old = await input.inputValue();
        await fill(input, value);
        assert.equal(await cell(page, attr).locator('.help').first().innerText(), message);
        // the section is closed and another page is shown
        await page.locator('.page:visible .page-head .btn').click();
        await goto(page, 'overview');
        await action(page, 'save').click();
        assert.equal(await page.evaluate(() => window.mock.panel.shadowRoot.activeElement.closest('[data-attr]').dataset.attr), attr);
        assert.ok(await input.isVisible());
        assert.equal((await calls(page, 'shuttercontrol/config/save')).length, 0);
        assert.match(await page.locator('.toast.error').innerText(), toast);
        await fill(input, old);
        assert.equal(await page.locator('.save-bar').isVisible(), false);
    };
    const twice = 'Der Name wird mehrfach verwendet';
    await attempt('time', 'area2.name', ' ', 'Der Name darf nicht leer sein', /^Bereich 2 – Name des Bereichs: Der Name darf nicht leer sein/);
    await attempt('time', 'area2.name', 'oben', twice, /^oben – /);
    await attempt('time', 'nameChildren', 'BAD', twice, /^BAD|^Bad/);
    await attempt('time', 'area2.WE_shutterDown', '', 'Format: HH:MM', /^Bad – /);
    await attempt('time', 'area1.driveDelayUp', '-1', 'Erlaubtes Minimum: 0', /^Büro – /);
    await attempt('extra', 'area1.triggerAuto', 'a b', 'Das ist keine gültige Entitäts-ID', /^Büro – Entität zum Aktivieren/);
    // the input does not accept more than 50 characters
    await openSettings(page, 'time');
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
    await goto(page, 'time');
    await action(page, 'area-add').click();
    // the suggested name is unique
    assert.equal(await areaCell(page, 'area20', 'name').locator('input').inputValue(), 'Bereich 20 (2)');
    assert.ok(await action(page, 'area-add').isDisabled());
    assert.match(await page.locator('.area-footer').innerText(), /höchstens 20 eigene Bereiche/);
    await action(page, 'save').click();
    assert.match(await page.locator('.toast.error').innerText(), /Küche – .*: Bitte einen Wert auswählen/);
    assert.equal(await cell(page, 'typeUp').locator('.help').innerText(), 'Bitte einen Wert auswählen');
    await cell(page, 'typeUp').locator('select').selectOption('area20-auto');
    assert.equal(await cell(page, 'typeUp').locator('.help').innerText(), '');
    await page.locator('dialog [data-action="ok"]').click();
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
        await page.locator('dialog .btn.primary').click();
        const result = await page.locator('dialog').innerText();
        await page.locator('dialog .btn.primary').click();
        return result;
    };
    // ioBroker does not know own areas
    await load(JSON.stringify({ native: { ...original.native, events: [] } }));
    let data = await draft(page);
    assert.deepEqual([data.areas, data.nameSleep], [[], '']);
    await load(text);
    assert.deepEqual(await draft(page), config);
    assert.equal(await page.locator('.save-bar').isVisible(), false);
    // incomplete and invalid entries
    const areas = [
        { id: 'area9', name: 'Neu', driveDelayUp: '7', W_shutterDown: '9:05', schoolfree: 'true', foo: 1 },
        { id: 'area9', name: 'again' },
        { id: 'x', name: 'wrong' },
        null,
    ];
    const result = await load(JSON.stringify({ native: { ...config, areas, events: [] } }));
    assert.match(result, /areas\.foo/);
    data = await draft(page);
    assert.deepEqual(data.areas, [ownArea(9, 'Neu', { driveDelayUp: 7, W_shutterDown: '09:05', schoolfree: true })]);
};

tests['areas: updates of hass and input in other sections are kept'] = async open => {
    const page = await open({ language: 'de', config: makeConfig({ areas: [ownArea(1, 'Büro')] }) });
    await openSettings(page, 'time');
    const input = areaCell(page, 'area1', 'name').locator('input');
    await input.fill('Arbeitszimmer');
    await input.press('ArrowLeft');
    const read = () =>
        page.evaluate(() => {
            const el = window.mock.panel.shadowRoot.activeElement;
            return [el.value, el.selectionStart, el.closest('.scroller').scrollTop];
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
    assert.equal(await page.locator('.section:visible').count(), 4);
};

tests['header: sidebar button, language change, load error'] = async open => {
    const page = await open({ narrow: true });
    await page.locator('.header .icon-btn').first().click();
    assert.equal(await page.evaluate(() => window.menuToggled), true);
    await page.evaluate(() => (window.mock.panel.narrow = false));
    assert.equal(await page.locator('.header .icon-btn').first().getAttribute('hidden'), '');
    await page.evaluate(() => window.mock.setLanguage('de-CH'));
    await page.locator('.tab', { hasText: 'Übersicht' }).waitFor();
    await page.evaluate(() => {
        window.mock.panel.remove();
        window.mock.fail['shuttercontrol/config/get'] = 'kaputt';
        window.mock.attach();
    });
    await page.locator('.load-error').waitFor();
    await page.evaluate(() => (window.mock.fail = {}));
    await page.locator('.load-error .btn').click();
    await page.locator('.info-tile').first().waitFor();
};

tests['i18n: complete in all languages'] = async () => {
    const used = new Set();
    for (const file of ['shuttercontrol-panel.js', ...['lib', 'views'].flatMap(d => fs.readdirSync(`${FRONTEND}/${d}`).map(f => `${d}/${f}`))]) {
        const source = fs.readFileSync(`${FRONTEND}/${file}`, 'utf8');
        for (const m of source.matchAll(/\bt\(\s*'((?:[^'\\]|\\.)*)'/g)) {
            used.add(m[1]);
        }
        for (const m of source.matchAll(/\b(?:key|label|title|help|short): (?:'((?:[^'\\]|\\.)*)'|"([^"]*)")/g)) {
            used.add(m[1] ?? m[2]);
        }
    }
    // the table with the texts of the areas
    const table = /AREA_TEXTS = \{([\s\S]*?)\n\};/.exec(fs.readFileSync(`${FRONTEND}/lib/areas.js`, 'utf8'))[1];
    for (const m of table.matchAll(/'([^'\n]*)'|"([^"\n]*)"/g)) {
        used.add(m[1] ?? m[2]);
    }
    used.delete('{area}');
    assert.ok(used.has('Use schoolfree for Sleep Area') && used.has('Closing time {area}'));
    // same text in all languages or no text
    for (const key of ['PayPal.Me', 'Wiki', '']) {
        used.delete(key);
    }
    assert.ok(used.size > 150);
    for (const lang of LANGUAGES) {
        for (const key of used) {
            assert.ok(texts[lang][key], `${lang}: ${key}`);
        }
        for (const [key, text] of Object.entries(texts[lang])) {
            for (const placeholder of ['%s', '{area}']) {
                assert.equal(text.split(placeholder).length, texts.en[key].split(placeholder).length, `${lang}: ${key}`);
            }
        }
    }
};

tests['layout: no horizontal overflow'] = async open => {
    const long = 'Wohnküchenesszimmerbereichmitwintergartenundterrasse'.slice(0, 50);
    const areas = [ownArea(1, long), ownArea(2, 'Büro und Gästezimmer im ersten Obergeschoss links x')];
    const config = makeConfig({ nameSleep: long.toUpperCase().slice(0, 49), areas });
    config.events[0] = { ...config.events[0], shutterName: long, typeUp: 'area1', typeDown: 'area1-auto' };
    for (const [width, sidebar] of [[320, false], [360, false], [600, false], [768, false], [1024, true], [1440, true]]) {
        for (const language of ['de', 'ru']) {
            const page = await open({ language, width, sidebar, narrow: width < 870, config });
            const check = async where => {
                const wide = await page.evaluate(() => {
                    const root = window.mock.panel.shadowRoot;
                    return [...root.querySelectorAll('.app, .scroller, .dialog-body, .header, .save-bar, .toolbar, .grid, .card, .action-tile, .section > summary')]
                        .filter(e => e.scrollWidth > e.clientWidth + 1)
                        .map(e => `${e.className} ${e.scrollWidth}>${e.clientWidth}`);
                });
                assert.deepEqual(wide, [], `${width} ${language} ${where}`);
            };
            await check('overview');
            await page.locator('[data-subpage="shutters"]').click();
            await check('overview shutters');
            await openSettings(page, 'time');
            await check('time');
            await action(page, 'area-delete').first().click();
            await check('delete area');
            await page.keyboard.press('Escape');
            await openSettings(page, 'extra');
            await check('extra');
            await goto(page, 'shutters');
            await check('shutters');
            await page.locator('li.config-row [data-action="edit"]').first().click();
            for (const tab of ['main', 'sun', 'extra']) {
                await page.locator(`dialog .tab[data-tab="${tab}"]`).click();
                await check(`dialog ${tab}`);
            }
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
                await page.waitForTimeout(700);
                await page.screenshot({ path: `${dir}/${name}-${id}.png` });
            };
            await shot('1-overview');
            await page.locator('.scroller:visible').evaluate(el => (el.scrollTop = el.scrollHeight));
            await shot('1-overview-end');
            await page.locator('[data-subpage="shutters"]').click();
            await shot('2-overview-shutters');
            await goto(page, 'shutters');
            await shot('3-shutters');
            await page.locator('li.config-row [data-action="edit"]').nth(2).click();
            for (const [i, tab] of ['main', 'sun', 'extra'].entries()) {
                await page.locator(`dialog .tab[data-tab="${tab}"]`).click();
                await shot(`${4 + i}-dialog-${tab}`);
            }
            await page.keyboard.press('Escape');
            await page.locator('.pick:visible').first().click();
            await shot('7-select-entity');
            await page.keyboard.press('Escape');
            await goto(page, 'time');
            await page.locator('.section[data-section="_living"] summary').click();
            await shot('8-time');
            await page.locator('.section[data-section="_area1"] summary').click();
            await page.locator('.area-footer').scrollIntoViewIfNeeded();
            await shot('8-time-areas');
            await action(page, 'area-delete').first().click();
            await shot('8-delete-area');
            await page.keyboard.press('Escape');
            await openSettings(page, 'extra');
            await fill(cell(page, 'SummerStart').locator('input'), '1.3');
            await cell(page, 'publicHolInstance').locator('input').fill('calendar.feiertage');
            await page.locator('.scroller:visible').evaluate(el => (el.scrollTop = 0));
            await shot('9-extra');
            await cell(page, 'publicHolInstance').scrollIntoViewIfNeeded();
            await shot('9-extra2');
            await areaCell(page, 'area2', 'triggerAuto').scrollIntoViewIfNeeded();
            await shot('9-extra3');
            await action(page, 'more').click();
            await shot('9-menu');
            await action(page, 'import').click();
            await shot('9-import');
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
        const open = async ({ width = 1440, height = 950, config = makeConfig(), ...options } = {}) => {
            const context = await browser.newContext({ viewport: { width, height }, locale: 'de-DE' });
            context.setDefaultTimeout(5000);
            contexts.push(context);
            const page = await context.newPage();
            page.on('pageerror', e => errors.push(String(e)));
            page.on('request', r => r.url().startsWith(server.url) || /^(blob|data):/.test(r.url()) || errors.push(`external request: ${r.url()}`));
            page.on('console', m => m.type() === 'error' && !/configuration of ShutterControl/.test(m.text()) && !/favicon/.test(m.location().url) && errors.push(m.text()));
            await page.goto(`${server.url}/shuttercontrol`);
            await page.waitForFunction(() => window.setup);
            await page.evaluate(o => window.setup(o), { config, defaults, ...options });
            await page.locator('.info-tile').first().waitFor();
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
