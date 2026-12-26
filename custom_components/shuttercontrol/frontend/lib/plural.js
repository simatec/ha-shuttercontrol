/**
 * Texts that depend on a number. The translation has the forms in the order one, few, other, separated by `|`.
 * Languages with less forms have less entries, the last one is used for all other numbers.
 */
const RULES = new Map();

function category(lang, count) {
    if (!RULES.has(lang)) {
        RULES.set(lang, new Intl.PluralRules(lang));
    }
    return RULES.get(lang).select(count);
}

/** Number with the matching form of the text, e.g. `1 abierta` or `3 abiertas` */
export function countText(ctx, key, count) {
    const forms = ctx.t(key).split('|');
    const index = { one: 0, few: forms.length > 2 ? 1 : forms.length - 1 }[category(ctx.lang, count)] ?? forms.length - 1;
    return `${count} ${forms[index]}`;
}
