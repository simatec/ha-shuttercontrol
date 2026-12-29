/**
 * Creates the inputs of the configuration out of the field descriptions in config-defs.js: rows with the label and a
 * help text on the left side and the input on the right side, like the settings of Home Assistant.
 */
import { createEntityField } from './entity-field.js';
import { createIconField } from './icon-field.js';
import { areaText, MAX_AREA_NAME } from './areas.js';
import { checkField, labelText, padTime, shownField } from './config-defs.js';
import { contactKey, contactStates, describeValue, formatState, isUnavailable, wrongKind } from './ha.js';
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
    const update = (hint, checkedField = field) => {
        const shown = shownField(field, model.get());
        setText(label, labelText(t, shown.label, model.globals()));
        const problem = checkField(checkedField, value(), model.get(), model.globals());
        const text = problem && (problem.value === undefined ? t(problem.key) : `${t(problem.key)}: ${problem.value}`);
        setText(help, text || hint || (shown.help ? t(shown.help) : ''));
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
            onSelect: entityId => {
                if (field.onSelect) {
                    field.onSelect(entityId);
                } else if (field.changes) {
                    model.update(field.changes(entityId, ctx.hass?.states?.[entityId], model.get()));
                } else {
                    model.set(field.attr, entityId);
                }
            },
        });
        const sync = () => {
            const state = ctx.hass?.states?.[toStr(value())];
            const current = state && `${t('Current value')}: ${describeValue(ctx.hass, state)}`;
            const missing = !state && value() ? t('Entity not found') : '';
            const wrong = state && wrongKind(field.kind, state);
            const warning = field.warning?.(ctx.hass?.states || {}, model.get());
            const hints = [field.help && t(field.help), current || missing, wrong && t(wrong), warning && t(warning)];
            const problem = update(hints.filter(Boolean).join(' · '));
            help.classList.toggle('warn', !!(missing || wrong || warning) && !problem);
            markInvalid(picker.el.firstChild, problem);
            picker.sync();
        };
        ctx.watch(picker.el, { ids: () => [field.attr, ...(field.watches || [])].map(attr => toStr(model.value(attr))), update: sync });
        return { el: picker.el, label, help, sync, open: picker.open };
    }

    if (field.type === 'icon') {
        const picker = createIconField(ctx, {
            id,
            labelId: label.id,
            helpId: help.id,
            fallback: field.area.icon,
            value: () => toStr(value()),
            onSelect: name => model.set(field.attr, name),
        });
        const sync = () => {
            update();
            picker.sync();
        };
        return { el: picker.el, label, help, sync };
    }

    if (field.type === 'select') {
        const options = typeof field.options === 'function' ? field.options(model.globals()) : field.options;
        const isNumber = typeof options[0].value === 'number';
        const current = toStr(value()) || field.fallback || '';
        const known = options.some(opt => String(opt.value) === current);
        const { select, el } = selectInput(
            { ...base, onchange: () => (field.onSelect ? field.onSelect(select.value) : model.set(field.attr, isNumber ? Number(select.value) : select.value)) },
            options.map(opt => h('option', { value: opt.value }, labelText(t, opt.label, model.globals()))),
            // a value of an older configuration stays selectable
            known ? null : h('option', { value: current }, current),
        );
        select.value = current;
        const sync = () => markInvalid(select, update());
        return { el, label, help, sync };
    }

    if (field.type === 'contactState') {
        return { label, help, ...createContactState(ctx, field, model, base, label, help, update) };
    }

    // inputs with a text: number, time, date, coordinate, name
    const input = h('input', {
        ...base,
        class: 'input',
        ...inputAttributes(field),
        '.value': field.type === 'time' ? padTime(value()) : toStr(value()),
        oninput: () => model.set(field.attr, readValue(field, input)),
        // a time that is only half entered looks like an empty one, there is no input event for it
        onblur: () => field.optional && input.validity.badInput && model.set(field.attr, readValue(field, input)),
    });
    const unit = h('span', { class: 'unit', 'aria-hidden': 'true' }, field.unit);
    const sync = () => {
        let hint = '';
        const checkedField = field.unitOf ? withSensorUnit(ctx, field, model) : field;
        if (field.unitOf) {
            setText(unit, checkedField.unit);
            for (const name of ['min', 'max']) {
                if (checkedField[name] !== undefined) {
                    input[name] = checkedField[name];
                }
            }
        }
        if (field.globalDefault) {
            input.placeholder = toStr(model.globals()[field.globalDefault]);
            if (toStr(value()) === '') {
                const global = `${t('empty: global value')} (${input.placeholder}${field.unit === '°' ? '' : ' '}${field.unit})`;
                hint = [field.help && t(field.help), global].filter(Boolean).join(' · ');
            }
        }
        if (field.type === 'areaName' && !field.area.own) {
            input.placeholder = areaText(t, {}, field.area, 'name');
        }
        if (field.type === 'coordinate') {
            input.placeholder = String(ctx.hass?.config?.[field.attr] ?? '');
        }
        markInvalid(input, update(hint, checkedField));
    };
    const el = field.unit ? h('div', { class: 'unit-field' }, input, unit) : input;
    if (field.unitOf) {
        ctx.watch(el, { ids: () => [toStr(model.value(field.unitOf))], update: sync });
    }
    return {
        el,
        label,
        help,
        sync,
        setValue: text => {
            input.value = text;
            sync();
        },
    };
}

/** The field with the unit of its sensor and the recommended range in this unit, the backend compares the plain numbers */
function withSensorUnit(ctx, field, model) {
    const isTemperature = field.unit === '°C';
    const unit =
        ctx.hass?.states?.[toStr(model.value(field.unitOf))]?.attributes.unit_of_measurement ||
        (isTemperature && ctx.hass?.config?.unit_system?.temperature) ||
        field.unit;
    if (unit === field.unit || unit === 'lx') {
        return field;
    }
    const convert = value => (unit === '°F' ? value * 1.8 + 32 : value + 273);
    const range = isTemperature && ['°F', 'K'].includes(unit) ? { min: convert(field.min), max: convert(field.max) } : {};
    return { ...field, unit, ...range };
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

/** Value in the type the backend expects: numbers of a shutter as string, the global ones as number */
function readValue(field, input) {
    if ((field.type === 'number' || field.optional) && input.validity.badInput) {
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
 * State of the window contact that means "closed" or "tilted". The states of the selected entity are offered with the
 * texts of Home Assistant; for an entity that does not tell its states the current one or any other can be used.
 * `none` means "not configured".
 */
function createContactState(ctx, field, model, base, label, help, update) {
    const { t } = ctx;
    const { select, el: selectEl } = selectInput({
        ...base,
        onchange: () => {
            if (select.value === OTHER) {
                other.hidden = false;
                other.value = '';
                other.focus();
            } else {
                model.set(field.attr, select.value);
            }
        },
    });
    const other = h('input', {
        type: 'text',
        class: 'input',
        'aria-labelledby': label.id,
        placeholder: t('Other state'),
        autocomplete: 'off',
        autocapitalize: 'off',
        spellcheck: 'false',
        hidden: true,
        oninput: () => model.set(field.attr, other.value.trim() || 'none'),
        onblur: () => sync(),
    });
    const el = h('div', { class: 'stack' }, selectEl, other);
    let rendered = '';

    const contactId = () => toStr(model.get()[field.source]);
    const contact = () => ctx.hass?.states?.[contactId()];
    const same = (a, b) => contactKey(contactId(), a) === contactKey(contactId(), b);
    const stored = () => toStr(model.value(field.attr)) || 'none';

    /** Options of the list: [state, text] and the one that is selected */
    function getOptions() {
        const state = contact();
        const known = contactStates(contactId(), state);
        const states = [...(known || [])];
        const current = isUnavailable(state) ? null : state.state;
        const add = value => {
            if (!states.some(entry => same(entry, value))) {
                states.push(value);
            }
        };
        if (current !== null && current !== 'none' && current.length <= 40) {
            add(current);
        }
        const value = stored();
        // a state the contact does not have stays visible, so the user can correct it
        const unknown = value !== 'none' && !!known && !known.some(entry => same(entry, value));
        if (value !== 'none') {
            add(value);
        }
        const texts = states.map(entry => (state && !(unknown && entry === value) ? formatState(ctx.hass, state, entry) : entry));
        return {
            unknown,
            value: value === 'none' ? value : states.find(entry => same(entry, value)),
            // with two states there is no third one for a tilted window
            useful: field.required || value !== 'none' || !known || states.length > 2,
            options: [
                ...states.map((entry, i) => {
                    const text = texts.indexOf(texts[i]) === texts.lastIndexOf(texts[i]) ? texts[i] : `${texts[i]} (${entry})`;
                    return [entry, current !== null && same(entry, current) ? t('%s (current)', text) : text];
                }),
                ...(known ? [] : [[OTHER, `${t('Other state')} …`]]),
            ],
        };
    }

    function sync() {
        const { options, value, unknown, useful } = getOptions();
        const typing = ctx.isFocused(other) && !other.hidden;
        if (!typing) {
            const list = [['none', t(field.required ? 'Please select a value' : 'not used')], ...options];
            // rendered only on changes, an opened list would be closed otherwise
            const key = JSON.stringify(list);
            if (key !== rendered) {
                rendered = key;
                select.replaceChildren(...list.map(([entry, text]) => h('option', { value: entry }, text)));
            }
            if (select.value !== value) {
                select.value = value;
            }
            other.hidden = true;
        }
        const problem = update(unknown ? t('The entity does not have this state') : '');
        select.setAttribute('aria-invalid', problem?.blocking ? 'true' : 'false');
        if (unknown && !problem) {
            help.classList.add('warn');
        }
        const row = el.closest('[data-attr]');
        if (row && (!field.visible || field.visible(model.get()))) {
            row.hidden = !useful;
        }
    }

    ctx.watch(el, { ids: () => [contactId()], update: sync });
    return { el, sync };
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
            // may also hide the row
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
