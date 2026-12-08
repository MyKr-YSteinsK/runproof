import { execFile } from "node:child_process";
import { isAbsolute } from "node:path";
import { build } from "vite";
import server from "./competition-server.cjs";

const python = process.argv[2];
if (python && !isAbsolute(python)) throw Error("ABSOLUTE_PYTHON_REQUIRED");

function verifyConfigSave(body, signal) {
  return new Promise((resolve, reject) => {
    const child = execFile(python, ["-E", "-S", "-B", "-X", "utf8", "-m", "integrations.config_center.web_verify"],
      { encoding: "buffer", maxBuffer: 4096, timeout: 5000, signal, windowsHide: true },
      (error, stdout) => error ? reject(error) : resolve(stdout));
    child.stdin.on("error", () => {}); // Process failure is reported by execFile.
    child.stdin.end(body);
  });
}

// Serve the checkout through the same route and API boundary used by the extracted package.
const output = await build({
  configLoader: "runner", envDir: false, publicDir: false, logLevel: "error",
  build: { write: false, sourcemap: false },
});
const site = new Map();
for (const item of output.output) {
  site.set(item.fileName, Buffer.from(item.type === "chunk" ? item.code : item.source));
}
server.createServer(site, process.env.RPF100_GATEWAY_TOKEN, python ? verifyConfigSave : undefined)
  .listen({ host: "127.0.0.1", port: 4187, exclusive: true });
