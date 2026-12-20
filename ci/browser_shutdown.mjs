import { execFile } from "node:child_process";
import { promisify } from "node:util";

// A subprocess may inherit stderr. Only release our reader once the browser
// has exited. Still wait for the reader and both DevTools pipes to close.
export function releaseBrowserLog(child) {
  const release = () => child.stderr.destroy();
  if (child.exitCode !== null || child.signalCode !== null) release();
  else child.once("exit", release);
}

async function stopTree(child) {
  const windows = process.platform === "win32";
  try {
    if (!windows) return child.kill("SIGKILL") ? "SIGKILL" : "kill failed";
    await promisify(execFile)("C:/Windows/System32/taskkill.exe",
      ["/PID", String(child.pid), "/T", "/F"], { windowsHide: true, timeout: 4000 });
    return "taskkill succeeded";
  } catch (error) {
    if (!windows) return "kill failed: " + error.code;
    return error.killed ? "taskkill timed out" : "taskkill failed: " + error.code;
  }
}

async function within(promise, ms) {
  let timer;
  const expired = new Promise(resolve => { timer = setTimeout(() => resolve(false), ms); });
  try {
    return await Promise.race([promise.then(() => true), expired]);
  } finally {
    clearTimeout(timer);
  }
}

// Subscribe at spawn, before even the first DevTools request. Exit and close
// are separate events and a cleanup command can change the evidence for both.
export function watchBrowser(child, { grace = 2500, cleanup = 4000, stop = stopTree } = {}) {
  const [, , , commands, replies] = child.stdio;
  const start = performance.now();
  const ms = {};
  const mark = name => { ms[name] = Math.round(performance.now() - start); };
  const observe = (emitter, name, event = "close") => new Promise(resolve => {
    emitter.once(event, () => { mark(name); resolve(); });
  });
  const exited = observe(child, "exit", "exit");
  const closed = observe(child, "close");
  const finished = Promise.all([closed, observe(child.stderr, "stderr"),
    observe(commands, "commands"), observe(replies, "replies")]);
  const running = () => child.exitCode === null && child.signalCode === null;
  const state = () => ({
    pid: child.pid, exitCode: child.exitCode, signal: child.signalCode, ms: { ...ms },
    stderrClosed: child.stderr.closed, commandsClosed: commands.closed, repliesClosed: replies.closed,
  });

  return async requestClose => {
    mark("shutdown");
    if (!commands.destroyed && running()) {
      mark("request");
      // Chrome may disconnect before acknowledging Browser.close.
      await within(Promise.race([requestClose().catch(() => {}), exited, closed]), 1200);
    }
    commands.destroy();
    replies.destroy();
    releaseBrowserLog(child);
    if (!await within(finished, grace)) {
      mark("timeout");
      const before = state();
      const waiting = running() ? "process" : "pipes";
      const action = running() && child.pid ? await stop(child) : "none";
      const stopped = await within(finished, cleanup);
      throw new Error("Browser shutdown timed out " + JSON.stringify({ waiting, before, action, stopped, after: state() }));
    }
    if (ms.request === undefined || ms.exit === undefined || child.exitCode !== 0 || child.signalCode !== null) {
      throw new Error("Abnormal browser exit " + JSON.stringify(state()));
    }
    return state();
  };
}
