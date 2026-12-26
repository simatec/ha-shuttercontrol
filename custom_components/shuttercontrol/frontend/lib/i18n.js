/**
 * Translations. The files in ../i18n contain the texts of ioBroker.shuttercontrol (configuration, dialog and tab)
 * plus the texts of the Home Assistant panel.
 */
export const LANGUAGES = ['en', 'de', 'es', 'fr', 'it', 'nl', 'pl', 'pt', 'ru', 'uk', 'zh-cn'];

const cache = new Map();

/** Maps the language of Home Assistant (e.g. `pt-BR`, `zh-Hans`) to one of the language files */
export function resolveLanguage(language) {
    const lang = String(language || 'en').toLowerCase();
    if (LANGUAGES.includes(lang)) {
        return lang;
    }
    const base = lang.split(/[-_]/)[0];
    if (base === 'zh') {
        return 'zh-cn';
    }
    return LANGUAGES.includes(base) ? base : 'en';
}

async function loadFile(lang) {
    if (!cache.has(lang)) {
        const load = async () => {
            const response = await fetch(new URL(`../i18n/${lang}.json`, import.meta.url));
            if (!response.ok) {
                throw new Error(`Cannot load the language file ${lang}.json: ${response.status}`);
            }
            return response.json();
        };
        const promise = load().catch(e => {
            // try again next time
            cache.delete(lang);
            console.warn(e);
            return {};
        });
        cache.set(lang, promise);
    }
    return cache.get(lang);
}

/**
 * Loads a language and returns its translate function. `%s` is replaced by the arguments,
 * `{name}` by the values of an object.
 *
 * @param {string} lang one of LANGUAGES
 */
export async function loadTranslator(lang) {
    const [en, words] = await Promise.all([loadFile('en'), loadFile(lang)]);
    return (key, ...args) => {
        let text = words[key] ?? en[key] ?? key;
        for (const arg of args) {
            if (typeof arg === 'object') {
                for (const [name, value] of Object.entries(arg)) {
                    text = text.replace(`{${name}}`, () => String(value));
                }
                continue;
            }
            // a function as replacement, so `$` in user strings has no special meaning
            text = text.replace('%s', () => String(arg));
        }
        return text;
    };
}
