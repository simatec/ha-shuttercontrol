'use strict';
/**
 * node record.js <scenarios.ndjson[.gz]> <traces.ndjson[.gz]> [--coverage <coverage.json>]
 *
 * Runs every scenario (one JSON object per line) with the original adapter and writes one trace per line.
 */
const fs = require('node:fs');
const zlib = require('node:zlib');
const { runScenario, enableCoverage } = require('./sim');

async function main() {
    const [input, output] = process.argv.slice(2);
    const covIdx = process.argv.indexOf('--coverage');
    if (covIdx > 0) {
        // istanbul-lib-instrument is no dependency of this repository: npm i istanbul-lib-instrument, NODE_PATH=...
        enableCoverage(require('istanbul-lib-instrument'));
    }
    const read = f => (f.endsWith('.gz') ? zlib.gunzipSync(fs.readFileSync(f)) : fs.readFileSync(f)).toString('utf8');
    const out = [];
    for (const line of read(input).split('\n')) {
        if (line.trim()) {
            out.push(JSON.stringify(await runScenario(JSON.parse(line))));
        }
    }
    const text = `${out.join('\n')}\n`;
    fs.writeFileSync(output, output.endsWith('.gz') ? zlib.gzipSync(text, { level: 9 }) : text);
    if (covIdx > 0) {
        fs.writeFileSync(process.argv[covIdx + 1], JSON.stringify(globalThis.__coverage__));
    }
}
process.on('unhandledRejection', e => {
    console.error('unhandled rejection', e);
    process.exit(1);
});
main().catch(e => {
    console.error(e);
    process.exit(1);
});
