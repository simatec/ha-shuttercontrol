/**
 * Changes of the list of shutters, used by the list and by the settings of a shutter.
 */
import { toStr } from './dom.js';
import { getNewShutter, shownField } from './config-defs.js';
import { confirmDialog } from './dialogs.js';
import { entityName } from './ha.js';
import { clone } from './store.js';

/** Name for a shutter with this entity */
export function nameOfEntity(ctx, id, index) {
    const state = ctx.hass?.states?.[id];
    const name = state ? entityName(state, ctx.hass) : '';
    return name && name !== id ? name : `${ctx.t('Device')}${index + 1}`;
}

const toFahrenheit = value => String(Math.round(Number(value) * 1.8 + 32));

/** The default values of a new shutter. The setpoints are °C, sensors report °F if Home Assistant is set to it. */
export function newShutter({ store, t, hass }) {
    const shutter = getNewShutter(`${t('Device')}${store.shutters.length + 1}`, store.draft);
    if (hass?.config?.unit_system?.temperature === '°F') {
        for (const attr of ['tempInside', 'tempOutside', 'tempHeatProtection']) {
            shutter[attr] = toFahrenheit(shutter[attr]);
        }
    }
    return shutter;
}

/** Adds a shutter and shows its settings, starting with the selection of the entity if it has none */
export function addShutter(ctx, shutter = newShutter(ctx)) {
    const { store } = ctx;
    const index = store.shutters.length;
    store.setShutters([...store.shutters, shutter]);
    ctx.editShutter(index, { isNew: !shutter.name });
}

/** Adds a copy below the shutter and shows its settings */
export function copyShutter(ctx, index) {
    const { store, t } = ctx;
    const copy = { ...clone(store.shutters[index]), id: '' };
    copy.shutterName = `${copy.shutterName} (${t('copy')})`;
    const shutters = [...store.shutters];
    shutters.splice(index + 1, 0, copy);
    store.setShutters(shutters);
    ctx.editShutter(index + 1, { attr: 'shutterName' });
}

/** Moves a shutter to another position */
export function moveShutter(ctx, from, to) {
    const shutters = [...ctx.store.shutters];
    const [shutter] = shutters.splice(from, 1);
    shutters.splice(to, 0, shutter);
    ctx.store.setShutters(shutters);
}

const DELETE_TEXTS = {
    title: 'Delete shutter',
    text: 'Do you really want to delete the shutter "%s"?',
    awning: { title: 'Delete awning', text: 'Do you really want to delete the awning "%s"?' },
    blind: { title: 'Delete blind', text: 'Do you really want to delete the blind "%s"?' },
};

/** Deletes a shutter after a question. Resolves with false if the user canceled. */
export async function deleteShutter(ctx, index) {
    const { store, t } = ctx;
    const shutter = store.shutters[index];
    const texts = shownField(DELETE_TEXTS, shutter);
    const ok = await confirmDialog(ctx, {
        title: t(texts.title),
        text: t(texts.text, toStr(shutter.shutterName)),
        ok: t('Delete'),
        danger: true,
    });
    if (ok) {
        store.setShutters(store.shutters.filter((_, i) => i !== index));
    }
    return ok;
}
