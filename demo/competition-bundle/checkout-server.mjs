import { build } from "vite";
import server from "./competition-server.cjs";

const python = process.argv[2];
const verifyConfigSave = python ? server.configSaveVerifier(python, process.cwd()) : undefined;

const verifyInquiry = python ? server.inquiryVerifier(python, process.cwd()) : undefined;

// Serve the checkout through the same route and API boundary used by the extracted package.
const output = await build({
  configLoader: "runner", envDir: false, publicDir: false, logLevel: "error",
  define: { __RPF_INQUIRY__: JSON.stringify(Boolean(verifyInquiry)) },
  build: { write: false, sourcemap: false },
});
const site = new Map();
for (const item of output.output) {
  site.set(item.fileName, Buffer.from(item.type === "chunk" ? item.code : item.source));
}
server.createServer(site, process.env.RPF100_GATEWAY_TOKEN, verifyConfigSave, undefined, verifyInquiry)
  .listen({ host: "127.0.0.1", port: 4187, exclusive: true });
