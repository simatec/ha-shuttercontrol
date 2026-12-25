'use strict';
/**
 * node coverage.js [--miss] <coverage.json> ... - which part of the original did the scenarios execute?
 *
 * Handlers of failed database accesses (`.catch((e) => adapter.log.warn(e))`) are not counted: the database of the
 * simulation does not fail.
 */
const fs = require('node:fs');
const files = {};
for (const file of process.argv.slice(2).filter(f => !f.startsWith('-'))) {
    for (const [name, data] of Object.entries(JSON.parse(fs.readFileSync(file, 'utf8')))) {
        const sum = (files[name] ??= data);
        if (sum !== data) {
            for (const k of Object.keys(data.s)) {
                sum.s[k] += data.s[k];
            }
            for (const k of Object.keys(data.b)) {
                data.b[k].forEach((n, i) => (sum.b[k][i] += n));
            }
        }
    }
}
const total = [0, 0, 0, 0];
for (const [name, c] of Object.entries(files).sort()) {
    const source = fs.readFileSync(name, 'utf8').split('\n');
    const text = l => (l.start.line === l.end.line ? source[l.start.line - 1].slice(l.start.column, l.end.column) : source[l.start.line - 1].slice(l.start.column));
    const n = [0, 0, 0, 0];
    const missed = new Map();
    for (const [k, hits] of Object.entries(c.s)) {
        const loc = c.statementMap[k];
        if (/^(this|adapter)\.log\.\w+\((e|`check .* alarm is not possible)/.test(text(loc))) {
            continue;
        }
        n[1]++;
        hits ? n[0]++ : missed.set(loc.start.line, source[loc.start.line - 1].trim());
    }
    for (const [k, hits] of Object.entries(c.b)) {
        hits.forEach((h, i) => {
            n[3]++;
            if (h) {
                n[2]++;
            } else if (process.argv.includes('--branches')) {
                const loc = c.branchMap[k].locations[i];
                if (loc?.start?.line) {
                    missed.set(loc.start.line, source[loc.start.line - 1].trim());
                }
            }
        });
    }
    n.forEach((v, i) => (total[i] += v));
    console.log(`${name.split('/').pop().padEnd(28)} statements ${n[0]}/${n[1]} branches ${n[2]}/${n[3]}`);
    if (process.argv.includes('--miss')) {
        for (const [line, code] of [...missed].sort((a, b) => a[0] - b[0])) {
            console.log(`    ${line}: ${code.slice(0, 160)}`);
        }
    }
}
const pct = (a, b) => ((100 * a) / b).toFixed(1);
console.log(`total: statements ${pct(total[0], total[1])} %, branches ${pct(total[2], total[3])} %`);
