/**
 * Fake `hass` object with the websocket commands of the integration, for the tests of the panel in a browser.
 * All calls are logged in `window.calls`.
 */
const entity = (id, state, attributes = {}) => ({ entity_id: id, state, attributes });
const cover = (id, name, position, extra = {}) =>
    entity(id, position ? 'open' : 'closed', { friendly_name: name, current_position: position, supported_features: 15, ...extra });

export const states = Object.fromEntries(
    [
        cover('cover.kitchen', 'Küche', 100),
        cover('cover.living_room_left', 'Wohnzimmer links', 40),
        cover('cover.bedroom', 'Schlafzimmer', 0),
        entity('cover.simple', 'open', { friendly_name: 'Einfaches Rollo', supported_features: 3 }),
        entity('number.blind', '20', { friendly_name: 'Jalousie', min: 0, max: 50, step: 5, unit_of_measurement: 'cm' }),
        entity('input_number.dachfenster', '75.0', { friendly_name: 'Dachfenster', min: 0, max: 100, step: 1, unit_of_measurement: '%' }),
        entity('cover.offline', 'unavailable', { friendly_name: 'Defekter Rollladen', supported_features: 15 }),
        entity('binary_sensor.kitchen_window', 'off', { friendly_name: 'Fenster Küche', device_class: 'window' }),
        entity('sensor.handle', 'tilted', { friendly_name: 'Fenstergriff', device_class: 'enum', options: ['closed', 'tilted', 'open'] }),
        entity('sensor.outside', '21.5', { friendly_name: 'Außentemperatur', device_class: 'temperature', unit_of_measurement: '°C' }),
        entity('sensor.inside', '23.1', { friendly_name: 'Innentemperatur', device_class: 'temperature', unit_of_measurement: '°C' }),
        entity('sensor.lux', '12000', { friendly_name: 'Helligkeit', device_class: 'illuminance', unit_of_measurement: 'lx' }),
        entity('input_boolean.presence', 'on', { friendly_name: 'Anwesenheit' }),
        entity('binary_sensor.workday', 'on', { friendly_name: 'Arbeitstag' }),
        entity('calendar.feiertage', 'off', { friendly_name: 'Feiertage' }),
        entity('light.lamp', 'on', { friendly_name: 'Lampe <img src=x onerror="window.xss=1">' }),
        ...Array.from({ length: 250 }, (_, i) => entity(`sensor.dummy_${i}`, String(i), { friendly_name: `Dummy ${i}` })),
    ].map(state => [state.entity_id, state]),
);

const st = val => ({ val, ack: true, ts: 1, lc: 1 });

export function adapterStates(config) {
    const result = {
        'info.Azimut': st(182.456),
        'info.Elevation': st(-3.217),
        'info.GoldenHour': st('19:41'),
        'info.GoldenHourEnd': st('07:12'),
        'info.Sunrise': st('06:28'),
        'info.Sunset': st('20:25'),
        'info.downTimeChildren': st('20:00'),
        'info.downTimeLiving': st('20:55'),
        'info.downTimeSleep': st('20:00'),
        'info.upTimeChildren': st('06:30'),
        'info.upTimeLiving': st('06:00'),
        'control.autoChildren': st(true),
        'control.autoLiving': st(true),
        'control.autoSleep': st(false),
        'control.Holiday': st(false),
        'control.schoolfree': st(false),
        'control.Xmas': st(false),
        'control.pause': st(false),
    };
    for (const area of config.areas || []) {
        const token = area.id.replace('area', 'Area');
        result[`info.upTime${token}`] = st(area.W_shutterUpMax);
        result[`info.downTime${token}`] = st(area.W_shutterDown);
        result[`control.auto${token}`] = st(true);
    }
    const modes = ['up', 'sunProtect', 'Manu_Mode', 'triggered', 'wind1', 'down', 'none'];
    config.events.forEach((event, i) => {
        const device = event.shutterName.replace(/[.;, ]/g, '_');
        result[`shutters.autoUp.${device}`] = st(true);
        result[`shutters.autoDown.${device}`] = st(true);
        result[`shutters.pause.${device}`] = st(false);
        result[`shutters.autoSun.${device}`] = st(i % 2 === 0);
        if (i < modes.length) {
            result[`shutters.autoState.${device}`] = st(modes[i]);
        }
    });
    return result;
}

const variables = {
    light: {
        '--primary-color': '#009ac7',
        '--text-primary-color': '#ffffff',
        '--primary-text-color': '#141414',
        '--secondary-text-color': '#5e5e5e',
        '--primary-background-color': '#fafafa',
        '--card-background-color': '#ffffff',
        '--divider-color': 'rgba(0, 0, 0, 0.12)',
        '--sidebar-background-color': '#ffffff',
        '--sidebar-text-color': '#141414',
        '--ha-card-border-radius': '12px',
        '--error-color': '#db4437',
    },
    dark: {
        '--primary-color': '#009ac7',
        '--text-primary-color': '#ffffff',
        '--primary-text-color': '#e1e1e1',
        '--secondary-text-color': '#9b9b9b',
        '--primary-background-color': '#111111',
        '--card-background-color': '#1c1c1c',
        '--divider-color': 'rgba(225, 225, 225, 0.12)',
        '--sidebar-background-color': '#1c1c1c',
        '--sidebar-text-color': '#e1e1e1',
        '--input-fill-color': 'rgba(255, 255, 255, 0.05)',
        '--ha-card-border-radius': '12px',
        '--error-color': '#db4437',
    },
};

/**
 * Creates the panel.
 *
 * @param {{ config: object, defaults: object, language?: string, dark?: boolean, narrow?: boolean, running?: boolean, sidebar?: boolean }} options
 */
export function setup({ config, defaults, language = 'en', dark = false, narrow = false, running = true, sidebar = false }) {
    const mock = {
        config: structuredClone(config),
        states: { ...states },
        values: adapterStates(config),
        running,
        listeners: new Set(),
        fail: {},
    };
    window.mock = mock;
    window.calls = [];

    const handlers = {
        'shuttercontrol/config/get': () => ({ config: structuredClone(mock.config), defaults, entry_id: 'test', version: '1.0.0' }),
        'shuttercontrol/config/save': message => {
            mock.config = structuredClone(message.config);
            mock.reload();
            return { success: true };
        },
        'shuttercontrol/state/set': message => {
            mock.setValue(message.state_id, message.val);
            return { success: true };
        },
        'shuttercontrol/drive': () => ({ success: true }),
        'shuttercontrol/tilt': () => ({ success: true }),
        'shuttercontrol/stop': () => ({ success: true }),
        call_service: () => ({ context: {} }),
    };
    const makeHass = () => ({
        states: mock.states,
        ...mock.registry,
        language,
        locale: { language, number_format: 'language' },
        themes: { darkMode: dark },
        config: { latitude: 52.52, longitude: 13.4, time_zone: 'Europe/Berlin' },
        dockedSidebar: 'docked',
        formatEntityState: (state, value) => {
            const raw = value ?? state.state;
            if (state.attributes.device_class === 'window') {
                return raw === 'on' ? 'Offen' : 'Geschlossen';
            }
            const unit = state.attributes.unit_of_measurement;
            return unit && value === undefined ? `${raw} ${unit}` : raw;
        },
        callWS: async message => {
            window.calls.push(structuredClone(message));
            await new Promise(resolve => setTimeout(resolve, 10));
            if (mock.fail[message.type]) {
                throw { code: mock.fail[message.type] === 'alarm' ? 'alarm' : 'invalid_config', message: mock.fail[message.type] };
            }
            return handlers[message.type](message);
        },
        connection: {
            subscribeMessage: async (callback, message) => {
                window.calls.push(structuredClone(message));
                mock.listeners.add(callback);
                callback({ states: mock.values, running: mock.running, ...mock.holds() });
                return async () => mock.listeners.delete(callback);
            },
        },
    });

    mock.emit = message => mock.listeners.forEach(listener => listener(message));
    mock.setValue = (id, val) => {
        mock.values = { ...mock.values, [id]: st(val) };
        mock.emit({ states: { [id]: st(val) } });
        mock.checkHolds();
    };
    /** What holds the automatic, like in the backend. An entity that is not available keeps its last known value. */
    const known = {};
    mock.holds = () => {
        if (!mock.running) {
            return { paused: false, held: {} };
        }
        const isOn = id => {
            const state = mock.states[id]?.state;
            if (state && !['unavailable', 'unknown'].includes(state)) {
                known[id] = state === 'on';
            }
            return !!known[id];
        };
        const paused = !!mock.values['control.pause']?.val || isOn(mock.config.pauseEntity);
        const held = mock.config.events.map(event => {
            const device = event.shutterName.replace(/[.;, ]/g, '_');
            const own = !!mock.values[`shutters.pause.${device}`]?.val || isOn(event.pauseEntity);
            return [device, { paused: paused || own, sleep: event.deviceType !== 'awning' && isOn(event.sleepEntity), locked: event.deviceType !== 'awning' && isOn(event.closeLockEntity) }];
        });
        return { paused, held: Object.fromEntries(held) };
    };
    let sent = JSON.stringify(mock.holds());
    mock.checkHolds = () => {
        const holds = mock.holds();
        if (JSON.stringify(holds) !== sent) {
            sent = JSON.stringify(holds);
            mock.emit({ states: {}, ...holds });
        }
    };
    /** Reload of the config entry */
    mock.reload = () => {
        mock.emit({ states: {}, running: false, paused: false, held: {} });
        mock.values = adapterStates(mock.config);
        mock.running = true;
        sent = JSON.stringify(mock.holds());
        mock.emit({ states: mock.values, running: true, ...mock.holds() });
    };
    mock.push = () => {
        if (mock.panel) {
            mock.panel.hass = makeHass();
        }
    };
    mock.setEntity = (id, state, attributes) => {
        const old = mock.states[id] || entity(id, state);
        mock.states = { ...mock.states, [id]: { ...old, state, attributes: { ...old.attributes, ...attributes } } };
        mock.push();
        mock.checkHolds();
    };
    mock.setLanguage = lang => {
        language = lang;
        mock.push();
    };
    mock.attach = () => {
        mock.panel = document.createElement('shuttercontrol-panel');
        mock.panel.hass = makeHass();
        mock.panel.narrow = narrow;
        mock.panel.route = { prefix: '/shuttercontrol', path: '' };
        mock.panel.panel = { config: {} };
        document.querySelector('#host').replaceChildren(mock.panel);
    };

    document.body.style.cssText = `margin:0;display:flex;background:${dark ? '#111' : '#fafafa'}`;
    for (const [name, value] of Object.entries(variables[dark ? 'dark' : 'light'])) {
        document.documentElement.style.setProperty(name, value);
    }
    document.body.innerHTML = `<nav id="sidebar" style="width:${sidebar ? 256 : 0}px;overflow:hidden;flex-shrink:0;background:${dark ? '#1c1c1c' : '#fff'}">
        <a id="other" href="/lovelace/0">Lovelace</a></nav><div id="host" style="flex:1;min-width:0"></div>`;
    window.toasts = [];
    window.addEventListener('hass-notification', e => window.toasts.push(e.detail));
    window.addEventListener('hass-more-info', e => (window.moreInfo = e.detail.entityId));
    window.addEventListener('hass-toggle-menu', () => (window.menuToggled = true));
    window.addEventListener('location-changed', () => (window.navigated = location.pathname));
    mock.attach();
}
