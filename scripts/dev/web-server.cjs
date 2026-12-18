// Use OS-assigned port 0: Node retains the listener for the entire server lifetime.
const http = require('node:http');
const { createRequire } = require('node:module');
const path = require('node:path');
const requireWeb = createRequire(path.join(process.cwd(), 'package.json'));
const next = requireWeb('next');
const app = next({ dev: true, dir: process.cwd(), hostname: '127.0.0.1' });
app.prepare().then(() => {
  const server = http.createServer(app.getRequestHandler());
  server.listen(0, '127.0.0.1', () => {
    console.log(`Web: http://127.0.0.1:${server.address().port}`);
  });
}).catch(() => { console.error('Web startup failed'); process.exit(1); });
