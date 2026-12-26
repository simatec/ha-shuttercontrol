/** Static web server for the tests: the panel below /panel/, this folder below /test/ */
const fs = require('node:fs');
const http = require('node:http');
const path = require('node:path');

const ROOTS = {
    panel: path.resolve(__dirname, '../../custom_components/shuttercontrol/frontend'),
    test: __dirname,
};
const TYPES = { '.js': 'text/javascript', '.json': 'application/json', '.html': 'text/html' };
const ICON_LIST = [
    { name: 'desk-lamp', keywords: ['office'] },
    { name: 'desk', keywords: [] },
    { name: 'sofa-outline', keywords: ['couch outline'] },
];
const PAGE = `<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<body></body><script type="module">import '/panel/shuttercontrol-panel.js'; import { setup } from '/test/mock.js'; window.setup = setup;</script>`;

exports.start = () =>
    new Promise(resolve => {
        const server = http.createServer((req, res) => {
            const [, root, ...rest] = new URL(req.url, 'http://localhost').pathname.split('/');
            const file = ROOTS[root] && path.join(ROOTS[root], rest.join('/'));
            if (req.url === '/static/mdi/iconList.json') {
                // like the list of Home Assistant
                res.writeHead(200, { 'content-type': 'application/json' }).end(JSON.stringify(ICON_LIST));
            } else if (!file) {
                res.writeHead(200, { 'content-type': 'text/html' }).end(PAGE);
            } else if (!fs.existsSync(file)) {
                res.writeHead(404).end();
            } else {
                res.writeHead(200, { 'content-type': TYPES[path.extname(file)] || 'text/plain' }).end(fs.readFileSync(file));
            }
        });
        server.listen(0, '127.0.0.1', () => resolve({ url: `http://127.0.0.1:${server.address().port}`, close: () => server.close() }));
    });
