/**
 * Creates the inputs of the configuration out of the field descriptions in config-defs.js: rows with the label and a
 * help text on the left side and the input on the right side, like the settings of Home Assistant.
 */
import { createEntityField } from './entity-field.js';
import { areaText, MAX_AREA_NAME } from './areas.js';
import { checkField, labelText, padTime } from './config-defs.js';
import { describeValue, domainOf, entityValue, formatState } from './ha.js';
import { h, icon, isTrue, setText, switchInput, toStr, uid } from './dom.js';

const OTHER = '__other__';

/** Select with the arrow of Home Assistant */
export function selectInput(props, ...options) {
    const select = h('select', { ...props, class: 'input' }, options);
    return { select, el: h('div', { class: 'select-field' }, select, icon('menu-down', 'caret')) };
}

/**
 * Creates one field: `el` is the input, `label` and `help` are placed by the caller.
 *
 * @param {object} ctx context of the panel
 * @param {object} field description
 * @param {{ get: () => object, value: (attr: string) => any, set: (attr: string, value: any) => void,
 *   globals: () => object }} model `get` returns the settings, `value` one of them, `globals` the configuration
 * @returns {{ el: HTMLElement, label: HTMLElement, help: HTMLElement, sync: () => void }} `sync` updates label, errors
 *   and hints, not the value
 */
function createControl(ctx, field, model) {
    const { t } = ctx;
    const id = uid('field');
    const label = h('label', { for: id, id: `${id}-label` });
    const help = h('div', { class: 'help', id: `${id}-help` });
    const base = { id, 'aria-describedby': `${id}-help` };
    const value = () => model.value(field.attr);

    /** Shows the label and the problem of the value or the hint. Returns the problem. */
    const update = hint => {
        setText(label, labelText(t, field.label, model.globals()));
        const problem = checkField(field, value(), model.get(), model.globals());
        const text = problem && (problem.value === undefined ? t(problem.key) : `${t(problem.key)}: ${problem.value}`);
        setText(help, text || hint || (field.help ? t(field.help) : ''));
        help.classList.toggle('error', !!problem?.blocking);
        help.classList.toggle('warn', !!problem && !problem.blocking);
        return problem;
    };
    const markInvalid = (el, problem) => el.setAttribute('aria-invalid', problem?.blocking ? 'true' : 'false');

    if (field.type === 'checkbox') {
        const input = switchInput(null, isTrue(value()), () => model.set(field.attr, input.checked), base);
        return { el: input, label, help, sync: () => update() };
    }

    if (field.type === 'entity') {
        const picker = createEntityField(ctx, {
            id,
            labelId: label.id,
            helpId: help.id,
            kind: field.kind,
            value: () => toStr(value()),
            onSelect: entityId => (field.onSelect || (val => model.set(field.attr, val)))(entityId),
        });
        const sync = () => {
            const state = ctx.hass?.states?.[toStr(value())];
            const current = state && `${t('Current value')}: ${describeValue(ctx.hass, state)}`;
            const missing = !state && value() ? t('Entity not found') : '';
            const problem = update([field.help && t(field.help), current || missing].filter(Boolean).join(' · '));
            help.classList.toggle('warn', !!missing && !problem);
            markInvalid(picker.el.firstChild, problem);
            picker.sync();
        };
        ctx.watch(picker.el, { ids: () => [toStr(value())], update: sync });
        return { el: picker.el, label, help, sync, open: picker.open };
    }

    if (field.type === 'select') {
        const options = typeof field.options === 'function' ? field.options(model.globals()) : field.options;
        const isNumber = typeof options[0].value === 'number';
        const current = toStr(value());
        const known = options.some(opt => String(opt.value) === current);
        const { select, el } = selectInput(
            { ...base, onchange: () => model.set(field.attr, isNumber ? Number(select.value) : select.value) },
            options.map(opt => h('option', { value: opt.value }, labelText(t, opt.label, model.globals()))),
            // a value of an older configuration stays selectable
            known ? null : h('option', { value: current }, current),
        );
        select.value = current;
        const sync = () => markInvalid(select, update());
        return { el, label, help, sync };
    }

    if (field.type === 'sensorValue') {
        return { label, help, ...createSensorValue(ctx, field, model, base, label, update) };
    }

    // inputs with a text: number, time, date, coordinate, name
    const input = h('input', {
        ...base,
        class: 'input',
        ...inputAttributes(field),
        '.value': field.type === 'time' ? padTime(value()) : toStr(value()),
        oninput: () => model.set(field.attr, readValue(field, input)),
    });
    const sync = () => {
        let hint = '';
        if (field.globalDefault) {
            input.placeholder = toStr(model.globals()[field.globalDefault]);
            if (toStr(value()) === '') {
                hint = `${t('empty: global value')} (${input.placeholder} ${field.unit})`;
            }
        }
        if (field.type === 'areaName' && !field.area.own) {
            input.placeholder = areaText(t, {}, field.area, 'name');
        }
        if (field.type === 'coordinate') {
            input.placeholder = String(ctx.hass?.config?.[field.attr] ?? '');
        }
        markInvalid(input, update(hint));
    };
    return {
        el: field.unit ? h('div', { class: 'unit-field' }, input, h('span', { class: 'unit', 'aria-hidden': 'true' }, field.unit)) : input,
        label,
        help,
        sync,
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
    if (field.type === 'number' && input.validity.badInput) {
        // the browser does not tell what was entered, this value is reported as problem
        return '?';
    }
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
function createSensorValue(ctx, field, model, base, label, update) {
    const { t } = ctx;
    const { select, el: selectEl } = selectInput({
        ...base,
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
        'aria-labelledby': label.id,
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
        showState();
    }

    function showState() {
        const state = sensor();
        update(state ? `${t('Current value')}: ${describeValue(ctx.hass, state)}` : '');
    }

    const el = h('div', { class: 'stack' }, selectEl, other);
    ctx.watch(el, {
        ids: () => [toStr(model.get()[field.source])],
        update: () => (ctx.isFocused(select) || ctx.isFocused(other) ? showState() : render()),
    });
    let source;
    return {
        el,
        sync: () => {
            if (source !== model.get()[field.source]) {
                source = model.get()[field.source];
                render();
            }
        },
    };
}

/** Row with label and help on the left side and the input on the right side */
export function settingsRow({ label, help, el }, props = {}) {
    return h('div', { class: 'row', ...props }, h('div', { class: 'row-text' }, label, help), h('div', { class: 'row-control' }, el));
}

/**
 * Creates the rows of several fields.
 *
 * @param {Record<string, (field: object) => { el: HTMLElement, sync?: () => void }>} custom rows for own types
 * @param {(field: object, control: object) => HTMLElement} place creates the element of a field, default: a row
 * @returns {{ rows: HTMLElement[], sync: () => void, controls: Map<string, object> }}
 */
export function createFields(ctx, fields, model, { custom = {}, place = (field, control) => settingsRow(control) } = {}) {
    const entries = fields.map(field => {
        const isCustom = field.type in custom;
        const control = isCustom ? custom[field.type](field) : createControl(ctx, field, model);
        const row = isCustom ? control.el : place(field, control);
        row.dataset.attr = field.attr;
        row.dataset.type = field.type;
        return { field, control, row };
    });
    const sync = () => {
        for (const { field, control, row } of entries) {
            row.hidden = !!field.visible && !field.visible(model.get());
            control.sync?.();
        }
    };
    sync();
    return {
        rows: entries.map(entry => entry.row),
        sync,
        controls: new Map(entries.map(entry => [entry.field.attr, entry.control])),
    };
}

/** Shows a field to the user and sets the focus */
export function focusField(root, attr) {
    const row = root.querySelector(`[data-attr="${attr}"]`);
    row?.scrollIntoView({ block: 'center' });
    row?.querySelector('input, select, button')?.focus();
}
