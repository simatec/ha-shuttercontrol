/**
 * Creates the inputs of the configuration out of the field descriptions in config-defs.js.
 */
import { createEntityField } from './entity-field.js';
import { areaText, MAX_AREA_NAME } from './areas.js';
import { checkField, labelText, padTime } from './config-defs.js';
import { describeValue, domainOf, entityName, entityValue, formatState } from './ha.js';
import { h, isTrue, setText, toStr, uid } from './dom.js';

const OTHER = '__other__';

/** Number and unit next to each other, help or error below */
function wrapField(field, label, id, control, help) {
    return h(
        'div',
        { class: 'field' },
        h('label', { for: id }, label),
        h('div', { class: 'input-row' }, control, field.unit ? h('span', { class: 'unit', 'aria-hidden': 'true' }, field.unit) : null),
        help,
    );
}

/**
 * Creates one field.
 *
 * @param {object} ctx context of the panel
 * @param {object} field description
 * @param {{ get: () => object, value: (attr: string) => any, set: (attr: string, value: any) => void,
 *   globals: () => object }} model `get` returns the settings, `value` one of them, `globals` the configuration
 * @returns {{ el: HTMLElement, field: object, sync: () => void }} `sync` updates errors and hints, not the value
 */
export function createField(ctx, field, model) {
    const { t } = ctx;
    const getLabel = () => labelText(t, field.label, model.globals());
    const label = getLabel();
    const id = uid('field');
    const value = model.value(field.attr);

    if (field.type === 'checkbox') {
        const input = h('input', {
            id,
            type: 'checkbox',
            '.checked': isTrue(value),
            onchange: () => model.set(field.attr, input.checked),
        });
        const el = h('div', { class: 'field check-field' }, h('label', { class: 'check', for: id }, input, h('span', null, label)));
        return { el, field, sync: () => setText(el.querySelector('span'), getLabel()) };
    }

    if (field.type === 'entity') {
        const { el, setLabel } = createEntityField(ctx, {
            label,
            value: toStr(value),
            kind: field.kind,
            help: field.help ? t(field.help) : '',
            check: entityId => checkField(field, entityId),
            onInput: entityId => model.set(field.attr, entityId),
        });
        return { el, field, sync: () => setLabel(getLabel()) };
    }

    if (field.type === 'select') {
        const options = typeof field.options === 'function' ? field.options(model.globals()) : field.options;
        const isNumber = typeof options[0].value === 'number';
        const current = toStr(value);
        const known = options.some(opt => String(opt.value) === current);
        // always there in the sections of the areas, so the input is on the same line as the name next to it
        const help = field.strict || field.area ? h('div', { class: 'help', id: `${id}-help` }) : null;
        const input = h(
            'select',
            {
                id,
                class: 'input',
                'aria-describedby': help?.id,
                onchange: () => model.set(field.attr, isNumber ? Number(input.value) : input.value),
            },
            options.map(opt => h('option', { value: opt.value }, labelText(t, opt.label, model.globals()))),
            // a value of an older configuration stays selectable
            known ? null : h('option', { value: current }, current),
        );
        input.value = current;
        const el = wrapField(field, label, id, input, help);
        const sync = () => {
            setText(el.querySelector('label'), getLabel());
            options.forEach((opt, i) => setText(input.options[i], labelText(t, opt.label, model.globals())));
            if (help) {
                const check = checkField(field, model.value(field.attr), model.get(), model.globals());
                setText(help, check ? t(check.key) : '');
                help.classList.toggle('error', !!check);
                input.setAttribute('aria-invalid', check ? 'true' : 'false');
            }
        };
        sync();
        return { el, field, sync };
    }

    if (field.type === 'sensorValue') {
        return createSensorValueField(ctx, field, model);
    }

    // inputs with a text: number, time, date, coordinate
    const help = h('div', { class: 'help', id: `${id}-help` });
    const input = h('input', {
        id,
        class: 'input',
        'aria-describedby': `${id}-help`,
        ...inputAttributes(field),
        '.value': field.type === 'time' ? padTime(value) : toStr(value),
        oninput: () => {
            model.set(field.attr, readValue(field, input));
            sync();
        },
    });

    function sync() {
        const current = model.value(field.attr);
        let check = checkField(field, current, model.get(), model.globals());
        if (input.validity.badInput) {
            check = { key: 'Invalid number', blocking: true };
        }
        const blocking = !!check?.blocking;
        let text = field.help ? t(field.help) : '';
        if (check) {
            text = check.value === undefined ? t(check.key) : `${t(check.key)}: ${check.value}`;
        } else if (field.globalDefault && toStr(current) === '') {
            const global = toStr(model.globals()[field.globalDefault]);
            text = `${t('empty: global value')} (${global} ${field.unit})`;
        }
        if (field.globalDefault) {
            input.placeholder = toStr(model.globals()[field.globalDefault]);
        }
        if (field.type === 'areaName' && !field.area.own) {
            input.placeholder = areaText(t, {}, field.area, 'name');
        }
        if (field.type === 'coordinate') {
            const home = ctx.hass?.config?.[field.attr];
            input.placeholder = home === undefined || home === null ? '' : String(home);
        }
        setText(help, text);
        help.classList.toggle('error', blocking);
        help.classList.toggle('warn', !!check && !blocking);
        input.setAttribute('aria-invalid', blocking ? 'true' : 'false');
        el.classList.toggle('has-error', blocking);
    }

    const el = wrapField(field, label, id, input, help);
    sync();
    return {
        el,
        field,
        sync,
        invalid: () => input.validity.badInput,
        setValue: text => {
            input.value = text;
            sync();
        },
    };
}

function inputAttributes(field) {
    switch (field.type) {
        case 'number':
            return { type: 'number', min: field.min, max: field.max, step: field.step || (field.asString ? 1 : 'any'), inputmode: field.min >= 0 ? 'decimal' : undefined };
        case 'time':
            return { type: 'time' };
        case 'date':
            return { type: 'text', autocomplete: 'off', maxlength: 6, placeholder: '01.03.' };
        case 'areaName':
            return { type: 'text', autocomplete: 'off', maxlength: MAX_AREA_NAME };
        default:
            return { type: 'text', autocomplete: 'off' };
    }
}

/** Value in the type the adapter stores: numbers of a shutter as string, the global ones as number */
function readValue(field, input) {
    if (field.type === 'number' && !field.asString) {
        const num = parseFloat(input.value);
        return Number.isNaN(num) ? '' : num;
    }
    if (field.type === 'coordinate') {
        return input.value.trim();
    }
    return input.value;
}

/**
 * Value of the window contact in a certain state. Besides the values of the adapter, the values of the selected
 * sensor are offered and any other text can be entered: the sensors of Home Assistant can have states like `tilted`.
 */
function createSensorValueField(ctx, field, model) {
    const { t } = ctx;
    const id = uid('field');
    const label = t(field.label);
    const help = h('div', { class: 'help', id: `${id}-help` });
    const select = h('select', {
        id,
        class: 'input',
        'aria-describedby': `${id}-help`,
        onchange: () => {
            if (select.value === OTHER) {
                other.hidden = false;
                other.value = '';
                other.focus();
            } else {
                other.hidden = true;
                model.set(field.attr, select.value);
            }
        },
    });
    const other = h('input', {
        type: 'text',
        class: 'input',
        'aria-label': `${label}: ${t('Other value')}`,
        placeholder: t('Other value'),
        autocomplete: 'off',
        autocapitalize: 'off',
        spellcheck: 'false',
        hidden: true,
        oninput: () => model.set(field.attr, other.value.trim()),
        onblur: () => render(),
    });
    let rendered = '';

    const sensor = () => ctx.hass?.states?.[toStr(model.get()[field.source])];

    /** Values the sensor can have: [value for the adapter, text of Home Assistant] */
    function sensorValues() {
        const state = sensor();
        if (!state) {
            return new Map();
        }
        const raw = Array.isArray(state.attributes.options) ? state.attributes.options.map(String) : [];
        if (['binary_sensor', 'input_boolean', 'switch'].includes(domainOf(state.entity_id))) {
            raw.push('on', 'off');
        }
        const values = new Map(raw.map(text => [toStr(entityValue({ ...state, state: text })) || text, formatState(ctx.hass, state, text)]));
        const current = entityValue(state);
        if (current !== undefined && !values.has(toStr(current)) && toStr(current).length <= 40) {
            values.set(toStr(current), formatState(ctx.hass, state));
        }
        return values;
    }

    function render() {
        const value = toStr(model.value(field.attr));
        const values = sensorValues();
        const standard = new Set(field.options.map(opt => opt.value));
        const extra = [...values].filter(([val]) => !standard.has(val));
        const withText = (val, text) => (text && text !== val ? `${val} (${text})` : val);
        const known = standard.has(value) || values.has(value);
        // rendered only on changes, an opened list would be closed otherwise
        const key = JSON.stringify([value, [...values]]);
        if (key !== rendered) {
            rendered = key;
            select.replaceChildren(
                ...field.options.map(opt => h('option', { value: opt.value }, withText(t(opt.label), values.get(opt.value)))),
                ...(extra.length
                    ? [h('optgroup', { label: t('Values of the sensor') }, extra.map(([val, text]) => h('option', { value: val }, withText(val, text))))]
                    : []),
                ...(known ? [] : [h('option', { value }, value)]),
                h('option', { value: OTHER }, `${t('Other value')} …`),
            );
            select.value = value;
        }
        other.hidden = true;
        sync();
    }

    function sync() {
        const state = sensor();
        setText(help, state ? `${t('Current value')}: ${describeValue(ctx.hass, state)}` : '');
        help.title = state ? entityName(state) : '';
    }

    const el = wrapField(field, label, id, select, help);
    select.after(other);
    render();
    ctx.watch(el, {
        ids: () => [toStr(model.get()[field.source])],
        update: () => (ctx.isFocused(select) || ctx.isFocused(other) ? sync() : render()),
    });
    let source = model.get()[field.source];
    return {
        el,
        field,
        sync: () => {
            if (source !== model.get()[field.source]) {
                source = model.get()[field.source];
                render();
            }
        },
    };
}

/**
 * Creates a section of fields in a grid with three columns.
 *
 * @returns {{ el: HTMLElement, sync: () => void, fields: object[] }}
 */
export function createFieldGrid(ctx, fields, model, custom = {}) {
    const entries = fields.map(field => {
        const control = custom[field.type] ? custom[field.type](field) : createField(ctx, field, model);
        const cell = h('div', { class: `cell${field.full ? ' full' : ''}`, 'data-attr': field.attr }, control.el);
        const br = field.newLine ? h('div', { class: 'new-line' }) : null;
        return { field, control, cell, br };
    });
    const sync = () => {
        const data = model.get();
        for (const { field, control, cell, br } of entries) {
            const visible = !field.visible || field.visible(data);
            cell.hidden = !visible;
            if (br) {
                br.hidden = !visible || !(typeof field.newLine === 'function' ? field.newLine(data) : field.newLine);
            }
            control.sync?.();
        }
    };
    const el = h('div', { class: 'grid' }, entries.map(({ br, cell }) => [br, cell]));
    sync();
    return {
        el,
        sync,
        hasInvalidInput: () => entries.some(({ control, cell }) => !cell.hidden && control.invalid?.()),
        controls: new Map(entries.map(entry => [entry.field.attr, entry.control])),
    };
}
