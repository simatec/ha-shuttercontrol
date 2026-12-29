/**
 * Assistant that leads through all settings of a new shutter. The shutter is only added to the configuration at the
 * end, so nothing is left behind if the user cancels.
 *
 * The complete progress is in `state`: the panel shows the assistant again with it, e.g. after the user came back from
 * another page of Home Assistant.
 */
import { areaIcon, areaText, areaTypes, getSetting, isSunProtectOnly } from '../lib/areas.js';
import {
    checkField,
    DEVICE_TYPES,
    deviceTypeChanges,
    ENTITY_LABEL,
    hasTiltedContact,
    isAwning,
    isBlind,
    isOnlyTime,
    labelText,
    parseNumber,
    retractedLevel,
    shownField,
    SHUTTER_TABS,
    TIME_COLUMNS,
    typeDownOptions,
    typeUpOptions,
} from '../lib/config-defs.js';
import { button, h, icon, iconButton, isTrue, setText, toStr, uid } from '../lib/dom.js';
import { toast } from '../lib/dialogs.js';
import { createFields, focusField, settingsRow } from '../lib/fields.js';
import { canTilt, describeValue, domainOf, entityName, findEntities, isUnavailable, levelInfo, suggestedType } from '../lib/ha.js';
import { nameOfEntity, newShutter } from '../lib/shutter-actions.js';

/** More suggestions are confusing, the list with the search is always offered too */
const MAX_SUGGESTIONS = 12;
/** Covers that are not a shutter in front of a window */
const OTHER_COVERS = ['door', 'garage', 'gate', 'window', 'damper'];

/** The steps, `awning` and `blind` are the texts that are different for these types */
const STEPS = [
    {
        id: 'device',
        icon: 'window-shutter',
        label: 'Device',
        title: 'Which shutter do you want to set up?',
        help: 'wizard device help',
        awning: { label: 'Awning', title: 'Which awning do you want to set up?', help: 'wizard awning device help', icon: 'awning' },
        blind: { label: 'Venetian blind', title: 'Which blind do you want to set up?', help: 'wizard blind device help', icon: 'slats' },
    },
    {
        id: 'open',
        icon: 'weather-sunset-up',
        label: 'Open',
        title: 'When should the shutter open?',
        help: 'wizard open help',
        awning: { title: 'When should the awning be opened in the morning?', help: 'wizard awning open help' },
        blind: { title: 'When should the blind open?' },
    },
    {
        id: 'close',
        icon: 'weather-sunset-down',
        label: 'Close',
        title: 'When should the shutter close?',
        help: 'wizard close help',
        awning: { title: 'When should the awning retract in the evening?', help: 'wizard awning close help' },
        blind: { title: 'When should the blind close?' },
    },
    { id: 'window', icon: 'window-closed-variant', label: 'Window contact / trigger', title: 'Is there a contact at the window?', help: 'wizard window help' },
    {
        id: 'sun',
        icon: 'sun-angle',
        label: 'Sun protection',
        title: 'Should the shutter protect from the sun?',
        help: 'wizard sun help',
        awning: { title: 'When should the awning extend?', help: 'wizard awning sun help' },
        blind: { title: 'Should the blind protect from the sun?', help: 'wizard blind sun help' },
    },
    {
        id: 'extras',
        icon: 'tune',
        label: 'Extra Settings',
        title: 'Are there any special cases?',
        help: 'wizard extras help',
        awning: { title: 'Does the awning tilt?', help: 'wizard awning extras help' },
    },
    {
        id: 'alarms',
        icon: 'bell-alert-outline',
        label: 'Alarm Settings',
        title: 'Which alarms should the shutter react to?',
        help: 'wizard alarms help',
        awning: { title: 'Which alarms should retract the awning?', help: 'wizard awning alarms help' },
        blind: { title: 'Which alarms should the blind react to?', help: 'wizard blind alarms help' },
    },
    { id: 'summary', icon: 'check', label: 'Summary', title: 'Is everything correct?', help: 'wizard summary help' },
];
const stepsFor = shutter => STEPS.map(step => shownField(step, shutter));
const stepIndex = id => STEPS.findIndex(step => step.id === id);

const TYPES = {
    sunrise: { icon: 'weather-sunset-up', help: 'Every day at sunrise' },
    'goldenhour End': { icon: 'weather-sunny', help: 'In the morning when the sun is well above the horizon' },
    sunset: { icon: 'weather-sunset-down', help: 'Every day at sunset' },
    goldenhour: { icon: 'weather-sunset', help: 'In the evening shortly before sunset' },
    elevation: { icon: 'sun-angle-outline', help: 'In the afternoon as soon as the sun is as low as you choose' },
    lightsensor: { icon: 'brightness-6' },
    'manual-only': { icon: 'hand-back-right', help: 'wizard manual-only help' },
    off: { icon: 'power-off', help: 'wizard off help' },
};

const SUN_TYPES = {
    off: { icon: 'cancel', help: 'The shutter ignores the sun', awning: { help: 'The awning only extends when you move it' }, blind: { help: 'The blind ignores the sun' } },
    'only direction': { icon: 'compass-outline', help: 'When the sun shines on the window', awning: { help: 'When the sun shines on the awning' } },
    'only outside temperature': { icon: 'sun-thermometer', help: 'When it is warm outside' },
    'only inside temperature': { icon: 'home-thermometer', help: 'When it is warm in the room' },
    'outside temperature and direction': {
        icon: 'sun-compass',
        help: 'When it is warm outside and the sun shines on the window',
        awning: { help: 'When it is warm outside and the sun shines on the awning' },
        recommended: true,
    },
    'in- & outside temperature': { icon: 'thermometer', help: 'When it is warm outside and in the room' },
    'in- & outside temperature and direction': {
        icon: 'sun-angle',
        help: 'When it is warm outside and in the room and the sun shines on the window',
        awning: { help: 'When it is warm outside and in the room and the sun shines on the awning' },
    },
};

const CONTACTS = [
    { value: 'none', icon: 'cancel', label: 'No contact', help: 'The shutter ignores the window', awning: { help: 'The awning ignores the window' }, blind: { help: 'The blind ignores the window' } },
    { value: 'window', icon: 'window-closed-variant', label: 'Window', help: 'wizard contact window help', awning: { help: 'wizard awning contact help' } },
    { value: 'door', icon: 'door', label: 'Door', help: 'wizard contact door help', blind: { help: 'wizard blind contact door help' } },
];

const ALARMS = [
    { attr: 'enableAlarmWind1', icon: 'weather-windy', alarm: 'alarmWind1', level: 'Alarm Wind 1 Level' },
    { attr: 'enableAlarmWind2', icon: 'weather-windy-variant', alarm: 'alarmWind2', level: 'Alarm Wind 2 Level' },
    { attr: 'enableAlarmRain', icon: 'weather-rainy', alarm: 'alarmRain', level: 'Alarm Rain Level' },
    { attr: 'enableAlarmFrost', icon: 'snowflake', alarm: 'alarmFrost', level: 'Alarm Frost Level' },
    { attr: 'enableAlarmFire', icon: 'fire', alarm: 'alarmFire', level: 'Alarm Fire Level' },
];

const SUGGESTED_LUX = '20000';

const DEVICE_ICONS = { shutter: 'window-shutter', blind: 'slats', awning: 'awning' };

const EXTRAS = ['LateDown', 'inSummerNotDown', 'betweenPosition', 'useXmasLevel'];

const hasDirection = data => toStr(data.type).includes('direction');
const hasOutside = data => toStr(data.type).includes('outside');
const hasInside = data => toStr(data.type).includes('in- &') || data.type === 'only inside temperature';
const hasSun = data => data.type !== 'off';
const hasLight = data => hasOutside(data) && toStr(data.lightSensor) !== '';

/** Only what the chosen type of the sun protection needs is shown */
const VISIBLE = {
    heightDownSun: hasSun,
    KeepSunProtect: hasSun,
    blindTiltSun: hasSun,
    direction: hasDirection,
    directionRange: hasDirection,
    outsideTempSensor: hasOutside,
    tempOutside: hasOutside,
    hysteresisOutside: hasOutside,
    lightSensor: hasOutside,
    valueLight: hasLight,
    hysteresisLight: hasLight,
    sunProtectEndDely: data => hasLight(data) && !isTrue(data.KeepSunProtect),
    heatProtection: hasOutside,
    tempHeatProtection: data => hasOutside(data) && isTrue(data.heatProtection),
    tempSensor: hasInside,
    tempInside: hasInside,
    hysteresisInside: hasInside,
    sunConditionEntity: hasSun,
    sunProtectStartDely: hasSun,
    sunElevationMin: hasSun,
    sunElevationMax: hasSun,
    // a contact that reports the tilted window itself needs no second one
    triggerIDTilted: data => hasTiltedContact(data) || ['', 'none'].includes(toStr(data.triggerStateTilted)),
    elevation: data => data.typeDown === 'elevation',
};

const FIELDS = new Map(
    SHUTTER_TABS.flatMap(tab => tab.sections.flatMap(section => section.fields)).map(field => [
        field.attr,
        VISIBLE[field.attr]
            ? { ...field, visible: data => VISIBLE[field.attr](data) && (!field.visible || field.visible(data)) }
            : field,
    ]),
);

/** Settings that are only mentioned in the summary if they were changed */
const SUN_EXTRAS = ['sunConditionEntity', 'sunElevationMin', 'sunElevationMax', 'sunProtectStartDely'];
const DEVICE_EXTRAS = ['neverRaiseOnClose', 'manualHoldsUp', 'manualHoldsDown', 'manualEnd', 'pauseEntity', 'tolerance'];

/** Fields of the steps, `more` are the ones most users do not need */
const STEP_FIELDS = {
    device: { main: ['name', 'shutterName', 'blindTiltEntity'], more: ['enabled'] },
    open: { main: ['lightValueUp', 'heightUp', 'blindTiltUp'] },
    close: { main: ['lightValueDown', 'elevation', 'area', 'heightDown', 'blindTiltDown'] },
    window: {
        main: ['triggerID', 'triggerState', 'triggerStateTilted', 'triggerIDTilted', 'triggerTiltedState', 'triggerChange', 'autoDrive', 'triggerDrive', 'triggerDriveTildet', 'blindTiltVent'],
        more: ['driveAfterClose', 'useOpenWindowLevel', 'ignoreTriggerAutoState', 'trigDelyUp', 'trigDelyDown'],
    },
    sun: {
        main: ['heightDownSun', 'blindTiltSun', 'outsideTempSensor', 'tempOutside', 'lightSensor', 'valueLight', 'tempSensor', 'tempInside', 'KeepSunProtect'],
        more: [
            ...SUN_EXTRAS,
            'heatProtection',
            'tempHeatProtection',
            'sunProtectEndDely',
            'hysteresisOutside',
            'hysteresisLight',
            'hysteresisInside',
        ],
    },
    extras: {
        main: ['LateDown', 'inSummerNotDown', 'betweenPosition', 'betweenPositionLevel', 'useXmasLevel', 'XmasLevel', 'sleepEntity', 'closeLockEntity', 'awningTiltEntity', 'awningTiltMiddle', 'awningTiltSun'],
        more: ['awningTiltUp', 'awningTiltDown', 'awningTiltWait', 'awningTravelTime', 'blindTiltWait', ...DEVICE_EXTRAS],
    },
    alarms: { main: ['awningRetracted', 'awningAlarmHold'] },
};

/** The step with a setting */
function stepOf(attr) {
    if (attr === 'typeUp' || attr === 'typeDown') {
        return attr === 'typeUp' ? 'open' : 'close';
    }
    const found = Object.entries(STEP_FIELDS).find(([, { main, more = [] }]) => [...main, ...more].includes(attr));
    return found ? found[0] : attr.startsWith('enableAlarm') ? 'alarms' : 'sun';
}

/** Settings with the slats at a position */
const LEVEL_SLATS = { heightUp: 'blindTiltUp', heightDown: 'blindTiltDown', heightDownSun: 'blindTiltSun', triggerDrive: 'blindTiltVent', triggerDriveTildet: 'blindTiltVent', betweenPositionLevel: 'blindTiltDown', XmasLevel: 'blindTiltDown' };

const LEVELS = ['heightUp', 'heightDown', 'heightDownSun', 'triggerDrive', 'triggerDriveTildet', 'betweenPositionLevel', 'XmasLevel'];

/**
 * The other positions of a shutter that is open at `heightUp` and closed at `heightDown`, null if these are no numbers.
 * `hasSlats`: it is a blind that can really tilt its slats.
 */
function derivedLevels(shutter, { min, max }, hasSlats = false) {
    const [up, down] = [parseNumber(shutter.heightUp), parseNumber(shutter.heightDown)];
    if (isAwning(shutter)) {
        // retracted except in the sun protection, which extends it to the other end
        const retracted = String(up);
        return Number.isFinite(up)
            ? { heightDown: retracted, triggerDrive: retracted, triggerDriveTildet: retracted, heightDownSun: String(up - min < max - up ? max : min) }
            : null;
    }
    if (!Number.isFinite(up) || !Number.isFinite(down)) {
        return null;
    }
    const at = part => String(Math.round((down + (up - down) * part) * 100) / 100);
    return {
        triggerDrive: at(1),
        triggerDriveTildet: at(0.5),
        betweenPositionLevel: at(0.5),
        // a closed blind gives shade with half open slats
        heightDownSun: at(hasSlats ? 0 : 0.3),
        XmasLevel: at(0),
    };
}

/** Small window, the shutter in it is as far down as the position. The slats of a blind can be open. */
function windowPreview(hasSlats = false) {
    const el = h('span', { class: `window${hasSlats ? ' slats' : ''}`, 'aria-hidden': 'true' }, h('span', { class: 'window-blind' }));
    const part = value => Math.min(1, Math.max(0, value));
    return {
        el,
        show: (closed, open = 0.5) => {
            el.style.setProperty('--closed', part(closed));
            el.style.setProperty('--open', part(open));
        },
    };
}

/** Every step has its buttons at the same place: the second click of a double click must not reach the next step */
const once = action => event => {
    if (event.detail < 2) {
        action();
    }
};

/** State of the assistant for a new shutter */
export function newWizardState(ctx) {
    /** Range of the last selected entity */
    const range = { min: 0, max: 100 };
    const shutter = {
        ...newShutter(ctx),
        // the default needs two temperature sensors
        type: 'off',
    };
    return {
        step: 'start',
        shutter,
        initial: shutter,
        contact: 'none',
        levels: derivedLevels(shutter, range),
        range,
        /** The user has chosen the type of the device, it no longer follows the entity */
        typeChosen: false,
        /** The setpoint of the brightness is a suggestion of the assistant */
        lightSuggested: false,
        /** The user has seen the summary, every step leads back to it */
        reviewing: false,
        /** Index of the last step the user has reached */
        reached: 0,
    };
}

export class WizardView {
    /**
     * @param {object} ctx context of the panel
     * @param {object} state see newWizardState()
     * @param {{ go: (step: string) => void, back: (step: string) => void, cancel: () => void, manual: () => void,
     *   finish: (shutter: object) => Promise<void>, another: () => void, close: () => void }} nav
     */
    constructor(ctx, state, nav) {
        this.ctx = ctx;
        this.state = state;
        this.nav = nav;
        this.index = ctx.store.shutters.length;
        const { t } = ctx;
        this.model = {
            get: () => state.shutter,
            value: attr => state.shutter[attr],
            set: (attr, value) => this.change({ [attr]: value }),
            update: changes => this.change(changes),
            globals: () => ctx.store.draft,
        };
        this.progress = h('nav', { class: 'wizard-progress', 'aria-label': t('Progress') });
        this.content = h('main', { class: 'content', onkeydown: e => this.onKeyDown(e), onscroll: () => this.updateMore() });
        /** Shows that there is more below the visible part */
        this.more = h('div', { class: 'wizard-more', 'aria-hidden': 'true', hidden: true }, icon('chevron-down'));
        this.resizeObserver = new ResizeObserver(() => this.updateMore());
        this.resizeObserver.observe(this.content);
        this.footer = h('footer', { class: 'wizard-footer' });
        this.title = h('h1', { class: 'title' });
        this.el = h(
            'div',
            { class: 'screen wizard' },
            h(
                'header',
                { class: 'toolbar' },
                h(
                    'div',
                    { class: 'toolbar-start' },
                    iconButton('close', t('Cancel'), () => nav.cancel(), { 'data-action': 'wizard-cancel' }),
                    this.title,
                ),
            ),
            this.progress,
            this.content,
            this.footer,
        );
        this.show(state.step);
    }

    get touched() {
        const { shutter, initial, step } = this.state;
        return !this.saving && step !== 'done' && JSON.stringify(shutter) !== JSON.stringify(initial);
    }

    /** The step before the current one */
    get previous() {
        const { step, reviewing } = this.state;
        const index = stepIndex(step);
        return reviewing && step !== 'summary' ? 'summary' : index > 0 ? STEPS[index - 1].id : 'start';
    }

    /* -------------------------------------------------------------- page */

    show(id) {
        const { state } = this;
        const index = stepIndex(id);
        state.step = id;
        if (id === 'done') {
            this.saving = false;
            this.el.inert = false;
        }
        state.reached = Math.max(state.reached, index);
        state.reviewing ||= id === 'summary';
        /** Empty required fields are only reported after the user wanted to continue */
        this.attempted = false;
        this.fieldSets = [];
        this.syncers = [];
        const step = STEPS[index] && shownField(STEPS[index], state.shutter);
        const body = this[`${id}Step`]();
        this.heading = step
            ? h('h2', { class: 'wizard-title', tabindex: -1 }, this.ctx.t(step.title))
            : body.querySelector('.wizard-title');
        this.content.replaceChildren(
            step
                ? h(
                      'div',
                      { class: 'column', 'data-step': id },
                      h('div', { class: 'wizard-head' }, h('span', { class: 'wizard-symbol' }, icon(step.icon)), this.heading, h('p', { class: 'muted' }, this.ctx.t(step.help))),
                      body,
                  )
                : body,
        );
        this.content.scrollTop = 0;
        this.resizeObserver.disconnect();
        [this.content, this.content.firstElementChild].forEach(el => this.resizeObserver.observe(el));
        this.renderProgress(index);
        this.renderFooter();
        this.sync();
    }

    focus() {
        this.heading.focus({ focusVisible: false });
    }

    renderProgress(current) {
        const { t } = this.ctx;
        this.progress.hidden = current < 0;
        if (current < 0) {
            return;
        }
        const steps = stepsFor(this.state.shutter);
        this.progress.replaceChildren(
            h('div', { class: 'wizard-count' }, h('b', null, t('Step %s of %s', current + 1, STEPS.length)), h('span', null, t(steps[current].label))),
            h(
                'ol',
                null,
                steps.map((step, index) =>
                    h(
                        'li',
                        { class: index === current ? 'current' : index <= this.state.reached ? 'done' : '' },
                        h(
                            'button',
                            {
                                type: 'button',
                                'data-goto': step.id,
                                title: t(step.label),
                                disabled: index > this.state.reached,
                                'aria-current': index === current ? 'step' : null,
                                onclick: () => this.jump(index),
                            },
                            h('span', { class: 'wizard-dot' }, icon(step.icon)),
                            h('span', { class: 'wizard-label' }, t(step.label)),
                        ),
                    ),
                ),
            ),
        );
    }

    updateMore() {
        const { scrollHeight, scrollTop, clientHeight } = this.content;
        this.more.hidden = scrollHeight - scrollTop - clientHeight < 32;
    }

    /** Scrolls to the settings that appeared with a choice, the choice itself stays visible */
    reveal(choice, before) {
        const card = [...this.content.querySelectorAll('.card')].find(el => el.offsetParent && !before.has(el));
        if (!card) {
            return;
        }
        const visible = this.content.getBoundingClientRect();
        const hiddenPart = card.getBoundingClientRect().bottom - visible.bottom + 16;
        const free = choice.getBoundingClientRect().top - visible.top - 16;
        const top = Math.min(hiddenPart, free);
        if (top > 0) {
            this.content.scrollBy({ top, behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
        }
    }

    renderFooter() {
        const { t } = this.ctx;
        const { step, reviewing } = this.state;
        this.footer.hidden = stepIndex(step) < 0;
        const isSummary = step === 'summary';
        this.nextButton = isSummary
            ? button(t('Save'), 'content-save', once(() => void this.finish()), 'filled', { 'data-action': 'wizard-finish' })
            : button(t(reviewing ? 'To the summary' : 'Continue'), null, once(() => this.next()), 'filled', { 'data-action': 'wizard-next' });
        this.footer.replaceChildren(
            this.more,
            h(
                'div',
                { class: 'wizard-buttons' },
                button(t('Back'), 'arrow-left', once(() => this.nav.back(this.previous)), '', { 'data-action': 'wizard-back' }),
                this.nextButton,
            ),
        );
    }

    /* -------------------------------------------------------------- values */

    /** The blind can tilt its slats, itself or with another entity */
    hasSlats(shutter) {
        return isBlind(shutter) && (toStr(shutter.blindTiltEntity) !== '' || canTilt(this.ctx.hass?.states?.[shutter.name]));
    }

    /** Takes over new values. The other positions follow the open and the closed one as long as they are not changed. */
    change(changes) {
        const { state } = this;
        const next = { ...state.shutter, ...changes };
        if (['heightUp', 'heightDown', 'deviceType', 'name', 'blindTiltEntity'].some(attr => attr in changes)) {
            const levels = derivedLevels(next, state.range, this.hasSlats(next));
            if (levels) {
                for (const [attr, level] of Object.entries(levels)) {
                    if (next[attr] === state.levels[attr]) {
                        next[attr] = level;
                    }
                }
                state.levels = levels;
            }
        }
        state.shutter = next;
        this.sync();
    }

    sync() {
        const { shutter, step } = this.state;
        // the type is not known before the first step is done
        const open = !step || ['start', 'device'].includes(step);
        const title = isAwning(shutter) ? 'Set up awning' : isBlind(shutter) ? 'Set up blind' : open ? 'Set up device' : 'Set up shutter';
        setText(this.title, this.ctx.t(title));
        this.syncers.forEach(sync => sync());
        for (const { el, fields } of this.fieldSets) {
            fields.sync();
            el.hidden = fields.rows.every(row => row.hidden);
        }
    }

    /** Field with the changes for the assistant */
    field(attr) {
        const { store } = this.ctx;
        const { state } = this;
        // a second contact is enough to know a tilted window
        const isMissing = attrOfSensor => toStr(state.shutter[attrOfSensor]) === '' && !(attrOfSensor === 'triggerID' && hasTiltedContact(state.shutter));
        const required = attrOfSensor => ({
            check: () =>
                isMissing(attrOfSensor)
                    ? this.attempted
                        ? { key: 'Please select an entity', blocking: true }
                        : null
                    : checkField({ type: 'entity' }, state.shutter[attrOfSensor]),
        });
        switch (attr) {
            case 'name':
                return {
                    attr,
                    ...ENTITY_LABEL,
                    label: 'Entity',
                    type: 'entity',
                    kind: 'level',
                    check: () => (toStr(state.shutter.name) || this.attempted ? store.checkEntity(this.index, state.shutter) : null),
                    onSelect: id => this.selectDevice(id),
                };
            case 'shutterName':
                return {
                    attr,
                    label: 'Name',
                    type: 'text',
                    check: () => {
                        const key = store.checkName(this.index, state.shutter);
                        return key && { key, blocking: true };
                    },
                };
            case 'enabled':
                return { attr, label: 'active', type: 'checkbox', help: 'enabled help', awning: { help: 'awning enabled help' }, blind: { help: 'blind enabled help' } };
            case 'triggerID':
            case 'outsideTempSensor':
            case 'tempSensor':
                return { ...FIELDS.get(attr), ...required(attr) };
            case 'LateDown':
                return { ...FIELDS.get(attr), help: isTrue(store.draft.LateAllDown) ? this.ctx.t('At %s, see "Settings"', store.draft.LateAllDownTime) : 'Switched off on the page "Settings"' };
            case 'inSummerNotDown':
                return { ...FIELDS.get(attr), help: this.ctx.t('From %s to %s, see "Settings"', store.draft.SummerStart, store.draft.SummerEnd) };
            case 'lightSensor':
                return { ...FIELDS.get(attr), help: 'wizard light help', onSelect: id => this.selectLight(id) };
            default:
                return FIELDS.get(attr);
        }
    }

    /** Card with the fields of a step */
    fieldCard(attrs, more = false) {
        const { ctx } = this;
        const fields = createFields(ctx, attrs.map(attr => this.field(attr)), this.model, {
            place: (field, control) => (LEVELS.includes(field.attr) ? this.levelRow(field, control) : settingsRow(control)),
        });
        const el = more
            ? h(
                  'details',
                  { class: 'card expansion' },
                  h('summary', null, icon('tune'), h('div', { class: 'expansion-head' }, h('div', { class: 'expansion-title' }, ctx.t('More options'))), icon('chevron-down', 'chevron')),
                  h('div', { class: 'card-body' }, fields.rows),
              )
            : h('section', { class: 'card' }, h('div', { class: 'card-body' }, fields.rows));
        this.fieldSets.push({ el, fields, attrs });
        return el;
    }

    stepCards(id) {
        const { main, more } = STEP_FIELDS[id];
        return [this.fieldCard(main), more && this.fieldCard(more, true)];
    }

    /** A position with a picture of the window */
    levelRow(field, control) {
        if (isAwning(this.state.shutter)) {
            return settingsRow(control);
        }
        const preview = windowPreview(isBlind(this.state.shutter));
        this.syncers.push(() => preview.show(this.closedPart(field.attr), this.openPart(LEVEL_SLATS[field.attr])));
        return settingsRow({ ...control, el: h('div', { class: 'level-field' }, preview.el, control.el) });
    }

    /** How far the shutter is closed at a position: 0 to 1 */
    closedPart(attr) {
        const { shutter } = this.state;
        const [up, down, value] = [shutter.heightUp, shutter.heightDown, shutter[attr]].map(parseNumber);
        const part = (up - value) / (up - down);
        return Number.isFinite(part) ? part : 0;
    }

    /** How far the slats are open: 0 to 1, half if this is not known */
    openPart(attr) {
        const { shutter } = this.state;
        const value = parseNumber(shutter[attr]);
        const { min, max } = levelInfo(this.ctx.hass?.states?.[toStr(shutter.blindTiltEntity)]);
        const part = (value - min) / (max - min);
        return Number.isFinite(part) ? part : 0.5;
    }

    /**
     * Large cards to choose from, technically radio buttons or checkboxes.
     *
     * @param {{ label: string, multiple?: boolean, isChecked: (value: string) => boolean,
     *   onSelect: (value: string, checked: boolean) => void,
     *   options: { value: string, text: string, icon: string | Node, note?: string, warn?: boolean, recommended?: boolean }[] }} options
     */
    choice({ label, multiple = false, options, isChecked, onSelect }) {
        const name = uid('choice');
        const inputs = options.map(option =>
            h('input', { type: multiple ? 'checkbox' : 'radio', name, value: option.value, class: 'visually-hidden', onchange: e => {
                const before = new Set([...this.content.querySelectorAll('.card')].filter(el => el.offsetParent));
                onSelect(option.value, e.target.checked);
                this.reveal(e.target.closest('.choice'), before);
            } }),
        );
        this.syncers.push(() => inputs.forEach(input => (input.checked = isChecked(input.value))));
        return h(
            'div',
            { class: 'choices', role: multiple ? 'group' : 'radiogroup', 'aria-label': label },
            options.map((option, index) =>
                h(
                    'label',
                    { class: 'choice', 'data-value': option.value },
                    inputs[index],
                    h('span', { class: 'choice-icon' }, option.icon instanceof Node ? option.icon : icon(option.icon)),
                    h(
                        'span',
                        { class: 'choice-text' },
                        h('span', { class: 'choice-title' }, option.text),
                        option.recommended && h('span', { class: 'tag' }, this.ctx.t('Recommended')),
                        option.note && h('span', { class: `help${option.warn ? ' warn' : ''}` }, option.note),
                    ),
                    h('span', { class: `choice-mark${multiple ? ' box' : ''}` }, icon('check')),
                ),
            ),
        );
    }

    /* -------------------------------------------------------------- steps */

    startStep() {
        const { t } = this.ctx;
        const card = (id, iconName, title, help, onclick, recommended) =>
            h(
                'button',
                { type: 'button', class: `card start-card${recommended ? ' recommended' : ''}`, 'data-action': id, onclick },
                h('span', { class: 'wizard-symbol' }, icon(iconName)),
                h('span', { class: 'start-title' }, title),
                recommended && h('span', { class: 'tag' }, t('Recommended')),
                h('span', { class: 'muted' }, help),
            );
        return h(
            'div',
            { class: 'column', 'data-step': 'start' },
            h('div', { class: 'wizard-head' }, h('h2', { class: 'wizard-title', tabindex: -1 }, t('How do you want to set up the shutter?'))),
            h(
                'div',
                { class: 'start-cards' },
                card('wizard-start', 'auto-fix', t('With the assistant'), t('wizard assistant help'), () => this.nav.go('device'), true),
                card('wizard-manual', 'tune', t('Manually'), t('wizard manual help'), () => this.nav.manual()),
            ),
        );
    }

    deviceStep() {
        const { ctx, state } = this;
        const { t } = ctx;
        const used = new Set(ctx.store.shutters.map(shutter => toStr(shutter.name)));
        const suggestions = findEntities(ctx.hass, 'level', '')
            .filter(({ id, state: entity }) => domainOf(id) === 'cover' && !used.has(id) && !OTHER_COVERS.includes(entity.attributes.device_class))
            .slice(0, MAX_SUGGESTIONS);
        return h(
            'div',
            { class: 'stack wizard-body' },
            suggestions.length > 0 && [
                h('h3', { class: 'wizard-subtitle' }, t('Not set up yet')),
                this.choice({
                    label: t('Not set up yet'),
                    options: suggestions.map(({ id, name, state: entity }) => {
                        const type = suggestedType(entity);
                        const preview = windowPreview(type === 'blind');
                        const position = entity.attributes.current_position;
                        preview.show(typeof position === 'number' ? 1 - position / 100 : entity.state === 'closed' ? 1 : 0);
                        return { value: id, text: name, icon: isUnavailable(entity) ? 'alert-outline' : type === 'awning' ? DEVICE_ICONS.awning : preview.el, note: describeValue(ctx.hass, entity) };
                    }),
                    isChecked: id => id === state.shutter.name,
                    onSelect: id => this.selectDevice(id),
                }),
            ],
            this.stepCards('device'),
            h('h3', { class: 'wizard-subtitle' }, t('Device type')),
            this.choice({
                label: t('Device type'),
                options: DEVICE_TYPES.map(({ value, label }) => ({ value, text: t(label), icon: DEVICE_ICONS[value] })),
                isChecked: value => value === state.shutter.deviceType,
                onSelect: value => {
                    state.typeChosen = true;
                    this.setDeviceType(value);
                },
            }),
        );
    }

    /** The name of the entity becomes the name of the shutter, a number has its own range */
    selectDevice(id) {
        const { ctx, state } = this;
        const entity = ctx.hass?.states?.[id];
        const changes = { name: id };
        if (id) {
            const type = suggestedType(entity);
            if (!state.typeChosen && type !== state.shutter.deviceType) {
                this.setDeviceType(type);
            }
            changes.shutterName = nameOfEntity(ctx, id, this.index);
            Object.assign(changes, this.selectRange(levelInfo(entity)));
        }
        this.change(changes);
        this.control('shutterName').setValue(state.shutter.shutterName);
    }

    /** Changes for an entity with another range, positions of the user are kept */
    selectRange({ min, max }) {
        const { state } = this;
        const { heightUp, heightDown } = state.shutter;
        const [low, high] = [String(state.range.min), String(state.range.max)];
        if (isAwning(state.shutter)) {
            if (heightUp !== low && heightUp !== high) {
                return {};
            }
            state.range = { min, max };
            return { heightUp: String(heightUp === low ? min : max) };
        }
        if (heightUp !== high || heightDown !== low) {
            return {};
        }
        state.range = { min, max };
        return { heightUp: String(max), heightDown: String(min) };
    }

    /** The positions and the behavior of a shutter are wrong for an awning and the other way round */
    setDeviceType(type) {
        const { state } = this;
        const { min, max } = state.range;
        const changes = deviceTypeChanges(type, state.shutter);
        if (type === 'awning' || isAwning(state.shutter)) {
            Object.assign(changes, { heightUp: String(type === 'awning' ? min : max), heightDown: String(min) });
            state.levels = derivedLevels(changes, state.range, this.hasSlats({ ...state.shutter, ...changes }));
            Object.assign(changes, state.levels);
            state.initial = { ...state.initial, ...changes };
            state.shutter = { ...state.shutter, ...changes };
            this.selectContact('none');
        } else {
            state.initial = { ...state.initial, ...changes };
            this.change(changes);
        }
        const index = stepIndex(state.step);
        const step = stepsFor(state.shutter)[index];
        setText(this.heading, this.ctx.t(step.title));
        setText(this.content.querySelector('.wizard-head .muted'), this.ctx.t(step.help));
        this.content.querySelector('.wizard-symbol').replaceChildren(icon(step.icon));
        this.renderProgress(index);
        this.sync();
    }

    control(attr) {
        return this.fieldSets.find(({ attrs }) => attrs.includes(attr)).fields.controls.get(attr);
    }

    openStep() {
        return this.typeStep('open', 'typeUp', typeUpOptions);
    }

    closeStep() {
        return this.typeStep('close', 'typeDown', typeDownOptions);
    }

    /** The areas and the other possibilities to open or to close */
    typeStep(id, attr, getOptions) {
        const { ctx, state } = this;
        const { t } = ctx;
        const { draft } = ctx.store;
        const areas = areaTypes(draft)
            .filter(([, , kind]) => kind === 'type')
            .map(([value, area]) => ({ value, area }));
        const baseType = () => toStr(state.shutter[attr]).replace(/-auto$/, '');
        const isArea = () => areas.some(({ value }) => value === baseType());
        const isAuto = () => state.shutter[attr] !== baseType();
        const others = getOptions(draft)
            .filter(option => option.value in TYPES)
            // "off" is the last possibility
            .sort((a, b) => Number(a.value === 'off') - Number(b.value === 'off'));
        const light = () => {
            const hint = t(attr === 'typeUp' ? 'As soon as it is bright enough outside' : 'As soon as it is dark enough outside');
            const missing = toStr(draft.lightsensorUpDown) === '';
            return { note: missing ? `${hint}. ${t('wizard light sensor missing')}` : hint, warn: missing };
        };
        // the automatic of an area only concerns its times
        const isSunOnly = value => areas.some(area => area.value === value && isSunProtectOnly(draft, area.area));
        const choose = value =>
            this.change({ [attr]: isAuto() && !isSunOnly(value) && areas.some(area => area.value === value) ? `${value}-auto` : value });
        const isChecked = value => value === baseType();
        const automatic = createFields(
            ctx,
            [{ attr: '_auto', label: 'Only while the automatic of the area is switched on', type: 'checkbox', help: 'wizard automatic help' }],
            {
                ...this.model,
                value: () => isAuto(),
                set: (_, checked) => this.change({ [attr]: checked ? `${baseType()}-auto` : baseType() }),
            },
        );
        const automaticCard = h('section', { class: 'card' }, h('div', { class: 'card-body' }, automatic.rows));
        const automaticInput = automaticCard.querySelector('input');
        this.syncers.push(() => {
            automaticCard.hidden = !isArea() || isSunOnly(baseType());
            automaticInput.checked = isAuto();
        });
        return h(
            'div',
            { class: 'stack wizard-body' },
            h('h3', { class: 'wizard-subtitle' }, t('With the times of an area')),
            this.choice({
                label: t('Area'),
                options: areas.map(({ value, area }) => ({
                    value,
                    text: areaText(t, draft, area, 'name'),
                    icon: areaIcon(draft, area),
                    note: areaTimes(t, draft, area, id),
                })),
                isChecked,
                onSelect: choose,
            }),
            automaticCard,
            h('h3', { class: 'wizard-subtitle' }, t('Without the times of an area')),
            this.choice({
                label: t('Without the times of an area'),
                options: others.map(({ value, label }) => ({
                    value,
                    text: t(label),
                    icon: TYPES[value].icon,
                    ...(value === 'lightsensor' ? light() : { note: t(TYPES[value].help) }),
                })),
                isChecked,
                onSelect: choose,
            }),
            this.stepCards(id),
        );
    }

    windowStep() {
        const { t } = this.ctx;
        const { state } = this;
        const cards = h('div', { class: 'stack wizard-body' });
        const showFields = () => {
            this.fieldSets = [];
            // the inputs of the old cards must not be updated any more
            this.syncers = this.syncers.slice(0, 1);
            cards.replaceChildren(...(state.contact === 'none' ? [] : this.stepCards('window')));
            this.sync();
        };
        const choice = this.choice({
            label: t('Window contact / trigger'),
            options: CONTACTS.filter(({ value }) => value !== 'door' || !isAwning(state.shutter))
                .map(contact => shownField(contact, state.shutter))
                .map(({ value, icon: iconName, label, help }) => ({ value, text: t(label), icon: iconName, note: t(help) })),
            isChecked: value => value === state.contact,
            onSelect: value => {
                this.attempted = false;
                this.selectContact(value);
                showFields();
            },
        });
        showFields();
        return h('div', { class: 'stack wizard-body' }, choice, cards);
    }

    /** Sets the behavior that fits to a window or a door, the selected entity is kept */
    selectContact(value) {
        const { state } = this;
        const { main, more } = STEP_FIELDS.window;
        const keep = value === 'none' ? [] : ['triggerID', 'triggerState', 'triggerStateTilted', 'triggerIDTilted', 'triggerTiltedState'];
        const changes = Object.fromEntries([...main, ...more].filter(attr => !keep.includes(attr)).map(attr => [attr, state.initial[attr]]));
        Object.assign(changes, { triggerDrive: state.levels.triggerDrive, triggerDriveTildet: state.levels.triggerDriveTildet });
        if (value === 'door') {
            Object.assign(changes, { triggerChange: 'upDown', autoDrive: 'onlyUp', trigDelyDown: '30' });
        }
        state.contact = value;
        state.shutter = { ...state.shutter, ...changes };
    }

    sunStep() {
        const { ctx, state } = this;
        const { t } = ctx;
        const options = FIELDS.get('type').options.map(({ value, label }) => {
            const { icon: iconName, help, recommended } = shownField(SUN_TYPES[value], state.shutter);
            return { value, text: value === 'off' ? t('No sun protection') : t(label), icon: iconName, note: t(help), recommended };
        });
        const order = Object.keys(SUN_TYPES);
        options.sort((a, b) => order.indexOf(a.value) - order.indexOf(b.value));
        return h(
            'div',
            { class: 'stack wizard-body' },
            this.choice({ label: t('Type of control'), options, isChecked: value => value === state.shutter.type, onSelect: type => this.change({ type }) }),
            this.compassCard(),
            this.stepCards('sun'),
        );
    }

    /** The default of the brightness is far too low for the sensors of Home Assistant, which report lux */
    selectLight(id) {
        const { ctx, state } = this;
        const isLux = ['lx', 'lux'].includes(ctx.hass?.states?.[id]?.attributes.unit_of_measurement);
        const changes = { lightSensor: id };
        if (isLux && state.shutter.valueLight === state.initial.valueLight) {
            changes.valueLight = SUGGESTED_LUX;
            state.lightSuggested = true;
        } else if (!isLux && id && state.lightSuggested && state.shutter.valueLight === SUGGESTED_LUX) {
            changes.valueLight = state.initial.valueLight;
            state.lightSuggested = false;
        }
        this.change(changes);
        this.control('valueLight').setValue(state.shutter.valueLight);
    }

    /** The direction of the window: a compass to click on and the exact values */
    compassCard() {
        const { ctx, state } = this;
        const { t } = ctx;
        // in one text: N NE E SE S SW W NW
        const points = t('compass points').split(' ');
        const buttons = points.map((text, index) =>
            h(
                'button',
                {
                    type: 'button',
                    class: 'compass-point',
                    'data-angle': index * 45,
                    'aria-label': `${text} (${index * 45}°)`,
                    onclick: () => {
                        const value = String(index * 45);
                        this.change({ direction: value });
                        this.control('direction').setValue(value);
                    },
                },
                h('span', null, text),
            ),
        );
        for (const [index, el] of buttons.entries()) {
            el.style.setProperty('--angle', `${index * 45}deg`);
        }
        const sector = h('span', { class: 'compass-sector' });
        const value = h('span', { class: 'compass-value', 'aria-hidden': 'true' });
        const sun = h('span', { class: 'compass-sun', title: t('Sun') }, icon('weather-sunny'));
        const compass = h('div', { class: 'compass', role: 'group', 'aria-label': t(shownField(FIELDS.get('direction'), state.shutter).label) }, sector, buttons, sun, value);
        const fields = this.fieldCard(['direction', 'directionRange']);
        fields.querySelector('.card-body').prepend(
            h('div', { class: 'compass-row' }, compass, h('p', { class: 'muted' }, t(isAwning(state.shutter) ? 'wizard awning compass help' : 'wizard compass help'))),
        );
        const showSun = () => {
            const azimuth = ctx.hass?.states?.['sun.sun']?.attributes.azimuth;
            sun.hidden = typeof azimuth !== 'number';
            sun.style.setProperty('--angle', `${azimuth || 0}deg`);
        };
        this.syncers.push(() => {
            const direction = parseNumber(state.shutter.direction);
            const range = Math.min(180, Math.max(0, parseNumber(state.shutter.directionRange) || 0));
            const valid = Number.isFinite(direction);
            // the backend compares the plain numbers, so the range ends in the north
            const from = Math.max(0, (direction || 0) - range);
            const to = Math.min(360, (direction || 0) + range);
            sector.hidden = !valid;
            sector.style.setProperty('--from', `${from}deg`);
            sector.style.setProperty('--size', `${Math.max(0, to - from)}deg`);
            setText(value, valid ? `${direction}°` : '');
            buttons.forEach((el, index) => el.setAttribute('aria-pressed', String(direction === index * 45)));
            showSun();
        });
        ctx.watch(compass, { ids: () => ['sun.sun'], update: showSun });
        return fields;
    }

    extrasStep() {
        return h('div', { class: 'stack wizard-body' }, this.stepCards('extras'));
    }

    alarmsStep() {
        const { ctx, state } = this;
        const { t } = ctx;
        const { draft } = ctx.store;
        // an awning has one position for all alarms, the card below shows it
        const alarmPosition = (alarm, level) => (isAwning(state.shutter) ? '' : `${t(level)}: ${draft[`${alarm}Level`]} %`);
        return h(
            'div',
            { class: 'stack wizard-body' },
            this.choice({
                label: t('Alarm Settings'),
                multiple: true,
                options: ALARMS.map(({ attr, icon: iconName, alarm, level }) => {
                    const missing = toStr(draft[alarm]) === '';
                    return {
                        value: attr,
                        text: t(attr),
                        icon: iconName,
                        note: missing ? t('wizard alarm missing') : alarmPosition(alarm, level),
                        warn: missing,
                    };
                }),
                isChecked: attr => isTrue(state.shutter[attr]),
                onSelect: (attr, checked) => this.change({ [attr]: checked }),
            }),
            this.stepCards('alarms'),
        );
    }

    summaryStep() {
        const { t } = this.ctx;
        const preview = windowPreview(isBlind(this.state.shutter));
        preview.show(isBlind(this.state.shutter) ? 1 : 0.4);
        const missing = this.missingEntity();
        return h(
            'ul',
            { class: 'card wizard-summary' },
            stepsFor(this.state.shutter).slice(0, -1).map(step =>
                h(
                    'li',
                    null,
                    h(
                        'button',
                        { type: 'button', class: 'summary-row', 'data-edit': step.id, onclick: () => this.nav.go(step.id) },
                        step.id === 'device' && !isAwning(this.state.shutter) ? preview.el : h('span', { class: 'choice-icon' }, icon(step.icon)),
                        h('span', { class: 'choice-text' }, h('span', { class: 'choice-title' }, t(step.label)), this.describe(step.id).map(text => h('span', { class: 'help' }, text)), missing && stepOf(missing) === step.id && h('span', { class: 'help error' }, `${t(FIELDS.get(missing).label)}: ${t('Please select an entity')}`)),
                        h('span', { class: 'summary-edit' }, icon('pencil'), h('span', { class: 'visually-hidden' }, t('Edit'))),
                    ),
                ),
            ),
        );
    }

    /** The settings of a step in words */
    describe(id) {
        const { ctx, state } = this;
        const { t, store } = ctx;
        const { shutter } = state;
        const position = attr => `${t(shownField(FIELDS.get(attr), shutter).label)}: ${shutter[attr]} %`;
        /** The slats of a blind, empty means that they are not tilted */
        const slats = attr => {
            const unit = ctx.hass?.states?.[toStr(shutter.blindTiltEntity)]?.attributes.unit_of_measurement ?? '%';
            return isBlind(shutter) && toStr(shutter[attr]) !== '' ? [`${t(FIELDS.get(attr).label)}: ${shutter[attr]} ${unit}`.trim()] : [];
        };
        const optionText = (options, value) => labelText(t, options.find(option => option.value === value)?.label ?? value, store.draft);
        const list = attrs => attrs.filter(attr => isTrue(shutter[attr])).map(attr => t(shownField(FIELDS.get(attr), shutter).label));
        const nameOf = entityId => (ctx.hass?.states?.[entityId] ? entityName(ctx.hass.states[entityId], ctx.hass) : entityId);
        /** The settings that are different from the ones of a new shutter */
        const changed = attrs =>
            attrs
                .map(attr => FIELDS.get(attr))
                .filter(({ attr, visible }) => shutter[attr] !== state.initial[attr] && (!visible || visible(shutter)))
                .map(field => {
                    const label = t(shownField(field, shutter).label);
                    const value = toStr(shutter[field.attr]);
                    return field.type === 'checkbox' ? label : value && `${label}: ${field.type === 'entity' ? nameOf(value) : `${value}${field.unit === '°' ? '' : ' '}${field.unit}`}`;
                })
                .filter(Boolean);
        const orOff = texts => (texts.length ? texts : [t('off')]);
        const sunOnlyText = type => {
            const area = areaTypes(store.draft).find(([value]) => value === type)?.[1];
            return area && isSunProtectOnly(store.draft, area) ? [t('Only sun protection')] : [];
        };
        const assignedArea = () => {
            const field = FIELDS.get('area');
            return shutter.area && field.visible(shutter) ? [`${t(field.label)}: ${optionText(field.options(store.draft), shutter.area)}`] : [];
        };
        switch (id) {
            case 'device':
                return [shutter.shutterName, shutter.name, ...changed(['blindTiltEntity']), !isTrue(shutter.enabled) && t('Disabled')].filter(Boolean);
            case 'open':
                return [optionText(typeUpOptions(store.draft), shutter.typeUp), ...sunOnlyText(shutter.typeUp), position('heightUp'), ...slats('blindTiltUp')];
            case 'close':
                return [optionText(typeDownOptions(store.draft), shutter.typeDown), ...sunOnlyText(shutter.typeDown), ...assignedArea(), position('heightDown'), ...slats('blindTiltDown')];
            case 'window': {
                if (state.contact === 'none') {
                    return [t('No contact')];
                }
                return [
                    [t(CONTACTS.find(({ value }) => value === state.contact).label), nameOf(shutter.triggerID)].filter(Boolean).join(': '),
                    ...changed(['triggerIDTilted']),
                    `${t(shownField(FIELDS.get('triggerChange'), shutter).label)}: ${optionText(FIELDS.get('triggerChange').options, shutter.triggerChange)}`,
                    ...slats('blindTiltVent'),
                ];
            }
            case 'sun':
                return hasSun(shutter)
                    ? [optionText(FIELDS.get('type').options, shutter.type), hasDirection(shutter) && `${t(shownField(FIELDS.get('direction'), shutter).label)}: ${shutter.direction}°`, position('heightDownSun'), ...slats('blindTiltSun'), ...changed(SUN_EXTRAS)].filter(Boolean)
                    : [t('No sun protection')];
            case 'extras': {
                const tiltUnit = domainOf(shutter.awningTiltEntity || shutter.name) === 'cover' ? ' %' : '';
                return isAwning(shutter)
                    ? [...list(['LateDown']), ...['awningTiltMiddle', 'awningTiltSun'].filter(attr => toStr(shutter[attr])).map(attr => `${t(FIELDS.get(attr).label)}: ${shutter[attr]}${tiltUnit}`), ...changed(DEVICE_EXTRAS)]
                    : orOff([...list(EXTRAS), ...changed(['sleepEntity', 'closeLockEntity', 'blindTiltWait', ...DEVICE_EXTRAS])]);
            }
            default:
                return [...orOff(list(ALARMS.map(({ attr }) => attr))), isAwning(shutter) && `${t('Alarm position')}: ${retractedLevel(shutter)} %`].filter(Boolean);
        }
    }

    doneStep() {
        const { t } = this.ctx;
        return h(
            'div',
            { class: 'center empty wizard-done', 'data-step': 'done' },
            icon('check-circle'),
            h('h2', { class: 'wizard-title', tabindex: -1 }, t('"%s" is set up', this.state.shutter.shutterName)),
            h('p', null, t('wizard done help')),
            isAwning(this.state.shutter) && hasSun(this.state.shutter) && h('p', null, t('awning start help')),
            h(
                'div',
                { class: 'wizard-done-actions' },
                button(t('Set up another shutter'), 'plus', () => this.nav.another(), 'tonal', { 'data-action': 'wizard-another' }),
                button(t('Go to the overview'), 'view-dashboard', () => this.nav.close(), 'filled', { 'data-action': 'wizard-close' }),
            ),
        );
    }

    /* -------------------------------------------------------------- navigation */

    /** Marks the first problem of the step and returns whether there is one */
    hasProblem() {
        this.attempted = true;
        this.sync();
        const { shutter, step } = this.state;
        const { ctx } = this;
        const type = { open: 'typeUp', close: 'typeDown' }[step];
        const missing = type && checkField(FIELDS.get(type), shutter[type], shutter, ctx.store.draft);
        if (missing) {
            // the area was deleted in the meantime
            toast(ctx, ctx.t(missing.key), true);
            this.content.querySelector('.choice input').focus();
            return true;
        }
        for (const { el, fields, attrs } of this.fieldSets) {
            const attr = attrs.find((name, index) => {
                const row = fields.rows[index];
                return !row.hidden && checkField(this.field(name), shutter[name], shutter, this.ctx.store.draft)?.blocking;
            });
            if (attr) {
                if (el.tagName === 'DETAILS') {
                    el.open = true;
                }
                focusField(this.content, attr);
                return true;
            }
        }
        return false;
    }

    next() {
        if (!this.hasProblem()) {
            this.nav.go(this.state.reviewing ? 'summary' : STEPS[stepIndex(this.state.step) + 1].id);
        }
    }

    /** Selection in the list of the steps */
    jump(index) {
        const current = stepIndex(this.state.step);
        if (index < current || (index > current && !this.hasProblem())) {
            this.nav.go(STEPS[index].id);
        }
    }

    /** Enter in a text field continues, like in a form */
    onKeyDown(e) {
        if (e.key === 'Enter' && e.target instanceof HTMLInputElement && ['text', 'number', 'radio'].includes(e.target.type)) {
            e.preventDefault();
            this.next();
        }
    }

    /** Values the user cannot see any more must not prevent saving */
    cleanShutter() {
        const { shutter, initial } = this.state;
        const result = { ...shutter };
        for (const [attr, field] of FIELDS) {
            if (field.visible && !field.visible(shutter) && checkField(field, shutter[attr], shutter, this.ctx.store.draft)?.blocking) {
                result[attr] = initial[attr];
            }
        }
        return result;
    }

    /** Entity that is needed for the chosen contact or sun protection but not selected */
    missingEntity() {
        const { shutter, contact } = this.state;
        const needed = [
            ['triggerID', contact !== 'none' && !hasTiltedContact(shutter)],
            ['outsideTempSensor', hasOutside(shutter)],
            ['tempSensor', hasInside(shutter)],
        ];
        return needed.find(([attr, isNeeded]) => isNeeded && toStr(shutter[attr]) === '')?.[0];
    }

    async finish() {
        const { ctx, state } = this;
        if (this.saving) {
            return;
        }
        const shutter = this.cleanShutter();
        const attr = ctx.store.checkShutter(this.index, shutter)[0]?.attr || this.missingEntity();
        if (attr) {
            // e.g. an area was deleted or another shutter got the same name in the meantime
            this.nav.go(stepOf(attr));
            this.hasProblem();
            return;
        }
        state.shutter = shutter;
        this.saving = true;
        this.nextButton.disabled = true;
        this.el.inert = true;
        setText(this.nextButton.lastChild, ctx.t('Saving …'));
        await this.nav.finish(shutter);
    }
}

/** The times of an area for the card: `Working week: 06:00 – 06:30 · Weekend: …` */
function areaTimes(t, config, area, id) {
    if (isSunProtectOnly(config, area)) {
        return t('Only sun protection');
    }
    const onlyTime = isOnlyTime(config, area);
    return TIME_COLUMNS.map(({ prefix, title }) => {
        const time = name => toStr(getSetting(config, area.attrs[`${prefix}_${name}`]));
        const earliest = id === 'close' && !onlyTime && time('shutterDownMin');
        if (earliest) {
            return `${t(title)}: ${earliest} – ${time('shutterDown')}`;
        }
        const text = id === 'close' ? time('shutterDown') : onlyTime ? time('shutterUpMax') : `${time('shutterUpMin')} – ${time('shutterUpMax')}`;
        return `${t(title)}: ${id === 'close' && !onlyTime ? t('at the latest %s', text) : text}`;
    }).join(' · ');
}
