// baseline-server.js — bare-Node control server.
//
// Two jobs:
//   1. Control measurement — what does a bare Node HTTP round-trip cost on
//      this machine? Every n8n number only means something against this floor.
//   2. Slow endpoint — the saturator target for the deadlock reproduction.
//      The bench-slow workflow calls this, and it holds the connection open
//      so the n8n execution slot stays occupied.
//
// Usage:
//   node baseline-server.js [port]     (default 5999)
//
// Endpoints:
//   /echo          responds immediately with JSON
//   /slow          responds after 8000ms
//   /slow?ms=3000  responds after 3000ms (any value)
//
// Zero dependencies. Node 18+.

const http = require('http');

const port = parseInt(process.argv[2] || '5999', 10);

http.createServer((req, res) => {
  let body = '';
  req.on('data', c => (body += c));
  req.on('end', () => {
    const url = new URL(req.url, `http://localhost:${port}`);
    if (url.pathname === '/slow') {
      const delay = parseInt(url.searchParams.get('ms') || '8000', 10);
      setTimeout(() => {
        res.writeHead(200, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ slow: true, delayMs: delay }));
      }, delay);
    } else {
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ message: 'ok' }));
    }
  });
}).listen(port, '0.0.0.0', () => console.log(`baseline control on :${port}  (/echo instant, /slow?ms=N delayed)`));
