// A TLS front for a local site, for the installed-engine e2e tests only (playwright.installed.config.ts):
// https://127.0.0.1:<port> passes every request through to http://127.0.0.1:<target>, so a browser sees an https
// page as it does on the hosted site. The certificate is a throwaway self-signed one the tests accept.
//   node e2e-installed/https-proxy.mjs <port> <target port> <folder with key.pem and cert.pem>
import { readFileSync } from "node:fs";
import http from "node:http";
import https from "node:https";
import { join } from "node:path";

const LOOPBACK = "127.0.0.1";
const [port, target, tlsDir] = process.argv.slice(2);
if (!port || !target || !tlsDir) {
  console.error("usage: node e2e-installed/https-proxy.mjs <port> <target port> <folder with key.pem and cert.pem>");
  process.exit(2);
}

const tls = { key: readFileSync(join(tlsDir, "key.pem")), cert: readFileSync(join(tlsDir, "cert.pem")) };

https.createServer(tls, (req, res) => {
  const upstream = http.request(
    { host: LOOPBACK, port: Number(target), method: req.method, path: req.url, headers: req.headers },
    (answer) => {
      res.writeHead(answer.statusCode ?? 502, answer.headers);
      answer.pipe(res);
    },
  );
  upstream.on("error", (error) => {
    if (!res.headersSent) res.writeHead(502, { "content-type": "text/plain" });
    res.end(`The site on port ${target} did not answer: ${error.message}`);
  });
  req.pipe(upstream);
}).listen(Number(port), LOOPBACK, () => console.log(`https://${LOOPBACK}:${port} -> http://${LOOPBACK}:${target}`));
