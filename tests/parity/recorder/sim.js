'use strict';
/**
 * Runs the ORIGINAL compiled ioBroker.shuttercontrol adapter in virtual time.
 *
 * Only the platform is replaced: '@iobroker/adapter-core' (states, objects, timers of the js-controller), the
 * global Date and the global timers (used by the real node-schedule / cron-parser). The adapter code, node-schedule
 * and suncalc are the original ones.
 *
 * Model of time: every state access is one entry of a FIFO queue (one round trip to the state database). An entry is
 * only processed when everything the previous one triggered is done. Virtual time advances to the next timer when the
 * queue is empty. tests/parity/virtual_host.py implements exactly the same model for the Python core.
 *
 * Environment: SHUTTERCONTROL_SRC = checkout of ioBroker.shuttercontrol with build/ and node_modules/
 */
const path = require('node:path');
const fs = require('node:fs');
const Module = require('node:module');

process.env.TZ = 'Europe/Berlin';

const SRC = process.env.SHUTTERCONTROL_SRC;
if (!SRC || !fs.existsSync(path.join(SRC, 'build/main.js'))) {
    throw new Error('SHUTTERCONTROL_SRC must point to a built checkout of ioBroker.shuttercontrol');
}
const BUILD = path.join(fs.realpathSync(SRC), 'build') + path.sep;
const NS = 'shuttercontrol.0';
const OWN = `system.adapter.${NS}`;
const DEVICE = 'system.adapter.device.0';

// ------------------------------------------------------------------------------------------------ virtual clock
const RealDate = Date;
const realSetTimeout = setTimeout;
const realClearTimeout = clearTimeout;
let now = 0;

class FakeDate extends RealDate {
    constructor(...args) {
        if (args.length) {
            super(...args);
        } else {
            super(now);
        }
    }
    static now() {
        return now;
    }
}

/** Timers ordered by time, priority (0 = node-schedule, 1 = adapter, 2 = outside world) and creation */
class Timers {
    constructor() {
        this.heap = [];
        this.seq = 0;
    }
    add(ms, prio, fn) {
        const delay = Number(ms);
        const t = { at: now + (delay > 0 ? Math.floor(delay) : 0), prio, seq: ++this.seq, fn, dead: false };
        t[Symbol.toPrimitive] = () => t.seq;
        const h = this.heap;
        let i = h.push(t) - 1;
        while (i > 0) {
            const p = (i - 1) >> 1;
            if (Timers.less(h[i], h[p])) {
                [h[i], h[p]] = [h[p], h[i]];
                i = p;
            } else {
                break;
            }
        }
        return t;
    }
    static less(a, b) {
        return a.at !== b.at ? a.at < b.at : a.prio !== b.prio ? a.prio < b.prio : a.seq < b.seq;
    }
    peek() {
        while (this.heap.length && this.heap[0].dead) {
            this.pop();
        }
        return this.heap[0];
    }
    pop() {
        const h = this.heap;
        const top = h[0];
        const last = h.pop();
        if (h.length) {
            h[0] = last;
            let i = 0;
            for (;;) {
                const l = 2 * i + 1;
                const r = l + 1;
                let m = i;
                if (l < h.length && Timers.less(h[l], h[m])) {
                    m = l;
                }
                if (r < h.length && Timers.less(h[r], h[m])) {
                    m = r;
                }
                if (m === i) {
                    break;
                }
                [h[i], h[m]] = [h[m], h[i]];
                i = m;
            }
        }
        return top;
    }
}

const drain = () => new Promise(resolve => setImmediate(resolve));
const clone = v => (v === undefined ? undefined : JSON.parse(JSON.stringify(v)));

// ------------------------------------------------------------------------------------------------ world
let world = null;

class World {
    constructor(scenario) {
        this.scenario = scenario;
        this.timers = new Timers();
        this.ops = [];
        this.states = new Map();
        this.objects = new Set();
        this.trace = [];
        this.start = RealDate.parse(scenario.start);
        this.instance = null;
        this.moves = new Map();
        this.position = new Map();
    }
    t() {
        return now - this.start;
    }
    log(...entry) {
        this.trace.push([entry[0], this.t(), ...entry.slice(1)]);
    }
    /** state write of anybody: value, lc and the event for the adapter */
    write(id, val, ack, from) {
        const old = this.states.get(id);
        // the js-controller keeps the old value for undefined, JSON turns NaN into null
        const value = val === undefined ? (old ? old.val : null) : clone(val);
        const lc = !old || old.val !== value ? now : old.lc;
        const state = { val: value, ack: !!ack, ts: now, q: 0, from, lc };
        this.states.set(id, state);
        const inst = this.instance;
        if (inst && inst.wants(id)) {
            this.ops.push(() => {
                if (!inst.dead) {
                    inst.event(id, { ...state });
                }
            });
        }
    }
    // ---- simulated devices
    device(id) {
        const d = this.scenario.device || {};
        return { run: 20, steps: 0, off: 0, ...(d['*'] || {}), ...(d[id] || {}) };
    }
    isShutter(id) {
        return this.shutterIds.has(id);
    }
    /** command for a level: the device moves and reports positions */
    drive(id, target) {
        const dev = this.device(id);
        if (dev.dead) {
            return;
        }
        for (const t of this.moves.get(id) || []) {
            t.dead = true;
        }
        const to = Number(target) + (dev.off || 0);
        const from = Number(this.position.get(id) ?? 0);
        const list = [];
        const ms = dev.run * 1000 + 137;
        for (let n = 1; n <= dev.steps; n++) {
            const pos = Math.round(from + ((to - from) * n) / (dev.steps + 1));
            list.push(this.timers.add(Math.floor((ms * n) / (dev.steps + 1)), 2, () => {
                this.position.set(id, pos);
                this.write(id, pos, true, DEVICE);
            }));
        }
        list.push(this.timers.add(ms, 2, () => {
            this.position.set(id, to);
            this.write(id, to, true, DEVICE);
        }));
        this.moves.set(id, list);
    }
}

// ------------------------------------------------------------------------------------------------ adapter-core mock
class Adapter {
    constructor(options) {
        this.options = options;
        this.namespace = NS;
        this.config = world.config;
        this.handlers = {};
        this.exact = new Set();
        this.wild = [];
        this.dead = false;
        this.stopping = false;
        this.myTimers = new Set();
        this.log = {};
        for (const level of ['silly', 'debug', 'info', 'warn', 'error']) {
            this.log[level] = msg => {
                if (!this.dead && (level !== 'debug' || world.scenario.debug)) {
                    world.log('L', level, String(msg));
                }
            };
        }
        world.instance = this;
    }
    on(name, fn) {
        this.handlers[name] = fn;
    }
    wants(id) {
        return this.exact.has(id) || this.wild.some(p => id.startsWith(p));
    }
    event(id, state) {
        const p = this.handlers.stateChange(id, state);
        if (p && p.catch) {
            p.catch(e => world.log('E', 'stateChange', String(e)));
        }
    }
    /** one round trip to the database */
    op(fn) {
        return new Promise((resolve, reject) => {
            world.ops.push(() => {
                if (this.dead) {
                    return;
                }
                try {
                    resolve(fn());
                } catch (e) {
                    reject(e);
                }
            });
        });
    }
    static check(id) {
        if (typeof id !== 'string' || !id || id.endsWith('.')) {
            throw new Error(`invalid id "${id}"`);
        }
    }
    delay(ms) {
        return new Promise(resolve => {
            this.setTimeout(resolve, ms);
        });
    }
    setTimeout(fn, ms, ...args) {
        if (this.stopping) {
            return undefined;
        }
        const t = world.timers.add(ms, 1, () => {
            this.myTimers.delete(t);
            fn(...args);
        });
        this.myTimers.add(t);
        return t;
    }
    clearTimeout(t) {
        if (t) {
            t.dead = true;
            this.myTimers.delete(t);
        }
    }
    kill() {
        this.dead = true;
        for (const t of this.myTimers) {
            t.dead = true;
        }
    }
    // ---- states
    getForeignStateAsync(id) {
        return this.op(() => {
            Adapter.check(id);
            const s = world.states.get(id);
            return s ? { ...s } : null;
        });
    }
    getStateAsync(id) {
        return this.getForeignStateAsync(`${NS}.${id}`);
    }
    getForeignState(id, cb) {
        this.getForeignStateAsync(id).then(s => cb(null, s), e => cb(e));
    }
    setForeignStateAsync(id, state, ack) {
        const isObj = state !== null && typeof state === 'object';
        const val = isObj ? state.val : state;
        const ackn = ack !== undefined ? ack : isObj ? state.ack : false;
        return this.op(() => {
            Adapter.check(id);
            if (id.startsWith(`${NS}.`)) {
                world.log('W', id.substring(NS.length + 1), val === undefined ? null : clone(val), !!ackn);
                world.write(id, val, ackn, OWN);
            } else {
                world.log('D', id, val === undefined ? null : clone(val));
                world.write(id, val, ackn, OWN);
                if (world.isShutter(id)) {
                    world.drive(id, val);
                }
            }
            return id;
        });
    }
    setStateAsync(id, state, ack) {
        return this.setForeignStateAsync(`${NS}.${id}`, state, ack);
    }
    setState(id, state, ack) {
        return this.setStateAsync(id, state, ack);
    }
    subscribeForeignStates(pattern) {
        if (typeof pattern !== 'string') {
            throw new Error('Parameter "pattern" needs to be of type "string"');
        }
        if (pattern.endsWith('*')) {
            this.wild.push(pattern.slice(0, -1));
        } else {
            this.exact.add(pattern);
        }
    }
    subscribeStates(pattern) {
        this.subscribeForeignStates(`${NS}.${pattern}`);
    }
    // ---- objects (no round trip in this model: the Python core has far fewer object accesses)
    async getForeignObjectAsync(id) {
        if (id === 'system.config') {
            return { _id: id, common: { ...(world.scenario.system || {}) } };
        }
        return null;
    }
    getForeignObject(id, cb) {
        this.getForeignObjectAsync(id).then(o => cb(null, o), e => cb(e));
    }
    async getForeignObjectsAsync(pattern) {
        const prefix = pattern.replace(/\*$/, '');
        const out = {};
        for (const id of [...world.objects].sort()) {
            if (id.startsWith(prefix)) {
                out[id] = { _id: id, type: 'state', common: {} };
            }
        }
        return out;
    }
    async setObjectNotExistsAsync(id) {
        world.objects.add(`${NS}.${id}`);
    }
    async getObjectAsync() {
        return null;
    }
    async extendObjectAsync() {
        return undefined;
    }
    delObject(id, cb) {
        const full = id.startsWith(`${NS}.`) ? id : `${NS}.${id}`;
        world.log('X', full.substring(NS.length + 1));
        world.objects.delete(full);
        world.states.delete(full);
        cb && cb(null);
    }
    async updateConfig(changes) {
        world.log('C', Object.keys(changes));
        world.savedConfig = { ...world.savedConfig, ...clone(changes) };
    }
}

// ------------------------------------------------------------------------------------------------ module loading
const origLoad = Module._load;
/**
 * The real cron-parser with a cache: it needs far more time than the adapter itself, and the next time after a given
 * time is always the same. Its result only depends on the expression and the current second.
 */
const cronCache = new Map();
function cachedCronParser(real) {
    return {
        parseExpression(spec, options) {
            const start = options && options.currentDate;
            let state = start ? start.getTime() : now;
            const next = () => {
                const key = `${spec}|${Math.floor(state / 1000)}`;
                let ms = cronCache.get(key);
                if (ms === undefined) {
                    ms = real.parseExpression(spec, { currentDate: new Date(state) }).next().getTime();
                    cronCache.set(key, ms);
                }
                state = ms;
                return new Date(ms);
            };
            if (!cronCache.has(spec)) {
                real.parseExpression(spec); // throws for invalid expressions
                cronCache.set(spec, true);
            }
            return { _endDate: null, next };
        },
    };
}
Module._load = function (request, parent, isMain) {
    if (request === '@iobroker/adapter-core') {
        return { Adapter };
    }
    if (request === 'cron-parser' && !process.env.NO_CRON_CACHE) {
        return cachedCronParser(origLoad.call(this, request, parent, isMain));
    }
    return origLoad.call(this, request, parent, isMain);
};
let instrumenter = null;
function enableCoverage(istanbul) {
    instrumenter = istanbul.createInstrumenter({ esModules: false, coverageVariable: '__coverage__', compact: true });
}
const sources = new Map();
const origJs = Module._extensions['.js'];
Module._extensions['.js'] = function (module, filename) {
    if (!filename.startsWith(BUILD)) {
        return origJs(module, filename);
    }
    let code = sources.get(filename);
    if (code === undefined) {
        code = fs.readFileSync(filename, 'utf8');
        if (instrumenter) {
            code = instrumenter.instrumentSync(code, filename);
        }
        sources.set(filename, code);
    }
    module._compile(code, filename);
};
const NODE_SCHEDULE = path.join(fs.realpathSync(SRC), 'node_modules/node-schedule') + path.sep;

/** A new process of the adapter: all modules with state are loaded again */
function loadAdapter() {
    for (const key of Object.keys(require.cache)) {
        if (key.startsWith(BUILD) || key.startsWith(NODE_SCHEDULE)) {
            delete require.cache[key];
        }
    }
    const factory = require(path.join(BUILD, 'main.js'));
    return factory({});
}

// ------------------------------------------------------------------------------------------------ scenario
const DEFAULTS = JSON.parse(fs.readFileSync(path.join(__dirname, '../defaults.json'), 'utf8'));

function rows(list) {
    return list.map(r => {
        const row = { ...clone(DEFAULTS.row), ...clone(r) };
        for (const k of Object.keys(row)) {
            if (row[k] === null) {
                delete row[k];
            }
        }
        return row;
    });
}

async function settle() {
    await drain();
    while (world.ops.length) {
        world.ops.shift()();
        await drain();
    }
}

function startInstance() {
    world.config = clone(world.savedConfig);
    world.shutterIds = new Set((world.config.events || []).map(r => r.name).filter(Boolean));
    const adapter = loadAdapter();
    const p = adapter.handlers.ready();
    p.catch(e => world.log('E', 'ready', String(e)));
}

async function stopInstance() {
    const adapter = world.instance;
    adapter.stopping = true;
    await new Promise(resolve => {
        let done = false;
        adapter.handlers.unload(() => {
            done = true;
        });
        (async () => {
            await drain();
            while (!done && world.ops.length) {
                world.ops.shift()();
                await drain();
            }
            resolve();
        })();
    });
    adapter.kill();
    world.schedTimers.forEach(t => (t.dead = true));
    world.schedTimers = [];
}

function external(ev) {
    if (ev.set) {
        const [id, val, opt] = ev.set;
        const o = opt || {};
        const own = id.startsWith('control.') || id.startsWith('shutters.') || id.startsWith('info.');
        const full = own ? `${NS}.${id}` : id;
        if (world.isShutter(id)) {
            world.position.set(id, val);
            for (const t of world.moves.get(id) || []) {
                t.dead = true;
            }
        }
        world.write(full, val, o.ack ?? !own, o.from || (own ? 'system.adapter.web.0' : DEVICE));
    } else if (ev.move) {
        // command from another place: target with ack=false, then the device moves
        const [id, level] = ev.move;
        world.write(id, level, false, 'system.adapter.web.0');
        world.drive(id, level);
    }
}

const RUNTIME = ['currentAction', 'currentHeight', 'oldHeight', 'triggerHeight', 'triggerAction', 'firstCompleteUp',
    'sunProtectEndtimerid', 'alarmTriggerAction', 'alarmTriggerLevel', 'lastAutoAction'];

async function runScenario(scenario) {
    const saved = { Date: globalThis.Date, st: globalThis.setTimeout, ct: globalThis.clearTimeout };
    world = new World(scenario);
    now = world.start;
    world.schedTimers = [];
    globalThis.Date = FakeDate;
    globalThis.setTimeout = (fn, ms, ...args) => {
        const t = world.timers.add(ms, 0, () => fn(...args));
        world.schedTimers = world.schedTimers.filter(x => !x.dead);
        world.schedTimers.push(t);
        return t;
    };
    globalThis.clearTimeout = t => {
        if (t) {
            t.dead = true;
        }
    };
    try {
        const old = now - 86400000;
        const put = (id, val, ack = true, lc = old, from = OWN) => world.states.set(id, { val, ack, ts: lc, q: 0, from, lc });
        for (const [id, def] of Object.entries(DEFAULTS.states)) {
            put(`${NS}.${id}`, def);
        }
        for (const [id, s] of Object.entries(scenario.states || {})) {
            const own = /^(control|shutters|info)\./.test(id);
            const full = own ? `${NS}.${id}` : id;
            const st = s !== null && typeof s === 'object' ? s : { val: s };
            put(full, st.val, st.ack ?? true, now - (st.ago ?? 86400) * 1000, st.from || (own ? OWN : DEVICE));
            world.position.set(id, st.val);
            if (/^shutters\.auto/.test(id)) {
                world.objects.add(full);
            }
        }
        world.savedConfig = { ...clone(DEFAULTS.native), ...clone(scenario.config || {}), events: rows(scenario.shutters || []) };
        if (scenario.noEvents) {
            delete world.savedConfig.events;
        }
        for (const ev of scenario.timeline || []) {
            world.timers.add(ev.t * 1000, 2, ev.restart
                ? async () => {
                    await stopInstance();
                    if (ev.restart.config) {
                        world.savedConfig = { ...world.savedConfig, ...clone(ev.restart.config) };
                    }
                    if (ev.restart.shutters) {
                        world.savedConfig.events = rows(ev.restart.shutters);
                    }
                    world.timers.add((ev.restart.down ?? 5) * 1000, 2, startInstance);
                }
                : () => external(ev));
        }
        startInstance();
        const end = world.start + scenario.duration * 1000;
        for (;;) {
            await settle();
            const next = world.timers.peek();
            if (!next || next.at > end) {
                break;
            }
            world.timers.pop();
            now = Math.max(now, next.at);
            await next.fn();
        }
        const adapter = world.instance;
        const final = {};
        for (const row of adapter.shutterSettings || []) {
            const r = {};
            for (const k of RUNTIME) {
                if (row[k] !== undefined) {
                    r[k] = row[k] !== null && typeof row[k] === 'object' ? 'timer' : Number.isNaN(row[k]) ? null : row[k];
                }
            }
            final[row.shutterName] = r;
        }
        const states = {};
        for (const [id, s] of [...world.states].sort((a, b) => (a[0] < b[0] ? -1 : 1))) {
            if (id.startsWith(`${NS}.`)) {
                states[id.substring(NS.length + 1)] = [s.val, s.ack];
            }
        }
        adapter.kill();
        return { name: scenario.name, trace: world.trace, final, states };
    } finally {
        globalThis.Date = saved.Date;
        globalThis.setTimeout = saved.st;
        globalThis.clearTimeout = saved.ct;
        world = null;
    }
}

module.exports = { runScenario, enableCoverage, realSetTimeout, realClearTimeout, BUILD, FakeDate, setNow: ms => (now = ms) };
