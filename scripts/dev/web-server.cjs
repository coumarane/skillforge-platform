// serve.py passes a pre-bound loopback listener (SKILLFORGE_WEB_FD) so the web
// origin, and therefore the OIDC redirect URI, is fixed before startup. Without
// it, use OS-assigned port 0. Node keeps the listener for the server lifetime.
const http = require('node:http');
const { createRequire } = require('node:module');
const path = require('node:path');
const requireWeb = createRequire(path.join(process.cwd(), 'package.json'));
const next = requireWeb('next');
const app = next({ dev: true, dir: process.cwd(), hostname: '127.0.0.1' });
const fd = process.env.SKILLFORGE_WEB_FD;
app.prepare().then(() => {
  const server = http.createServer(app.getRequestHandler());
  const target = fd ? { fd: Number(fd) } : { port: 0, host: '127.0.0.1' };
  server.listen(target, () => {
    const url = fd ? process.env.SKILLFORGE_PUBLIC_APP_URL : `http://127.0.0.1:${server.address().port}`;
    console.log(`Web: ${url}`);
  });
}).catch(() => { console.error('Web startup failed'); process.exit(1); });
