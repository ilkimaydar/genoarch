// A stand-in for a browser's dedicated Web Worker, for the tests of web/js/worker.js and web/js/progress.js (UX01 F31).
//
// NodeWebWorker runs web/js/worker.js in a real second thread (node:worker_threads). Messages are passed by structured clone, as a browser does, so what
// reaches the page is what a browser would deliver. The class has the part of the Worker interface that progress.js uses: new Worker(url), postMessage,
// the onmessage and onerror properties, and terminate. Inside the thread a few globals of a worker scope are defined (self, postMessage, importScripts),
// importScripts reads the named file from web/js, and the script is evaluated as a classic script, which is how a browser loads a worker.
//
// This file is both the module the tests import (the class) and the entry file of the thread: it checks `isMainThread` and does the one or the other.
// Nothing here opens a socket or reads anything but files under web/js.
import { readFileSync } from "node:fs";
import { dirname, join, basename } from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";
import { Worker, isMainThread, parentPort, workerData } from "node:worker_threads";

const here = dirname(fileURLToPath(import.meta.url));
const WEB_JS = join(here, "..", "..", "web", "js");

if (!isMainThread && workerData && workerData.genoarchWorkerHost) {
  // ---- inside the thread: a worker scope
  const script = workerData.script;
  globalThis.self = globalThis;
  globalThis.postMessage = (m) => parentPort.postMessage(m);
  globalThis.importScripts = (...names) => {
    for (const n of names) { const file = join(WEB_JS, basename(n)); vm.runInThisContext(readFileSync(file, "utf8"), { filename: file }); }
  };
  parentPort.on("message", (data) => { if (typeof globalThis.onmessage === "function") globalThis.onmessage({ data }); });
  vm.runInThisContext(readFileSync(script, "utf8"), { filename: script });
}

// The class a page would get as `Worker`. `url` is what progress.js passes (js/worker.js); only its file name is used, resolved against web/js.
export class NodeWebWorker {
  constructor(url) {
    const script = join(WEB_JS, basename(String(url)));
    this.onmessage = null; this.onerror = null;
    this._thread = new Worker(fileURLToPath(import.meta.url), { workerData: { genoarchWorkerHost: true, script } });
    this._thread.unref(); // an idle worker must not keep the test process alive
    this._slow = new Set();
    this._thread.on("message", (data) => {
      const deliver = () => { if (typeof this.onmessage === "function") this.onmessage({ data }); };
      // holdMs (a subclass sets it): the answer to an analysis with random patients is delivered late, so that "the test is running" lasts long enough to be seen
      if (this.constructor.holdMs && data && data.type === "result" && this._slow.has(data.id)) setTimeout(deliver, this.constructor.holdMs); else deliver();
    });
    this._thread.on("error", (e) => { if (typeof this.onerror === "function") this.onerror({ message: String((e && e.message) || e) }); });
  }
  postMessage(m) {
    if (m && m.type === "analyze" && m.opts && Number(m.opts.null_samples) >= 20) this._slow.add(m.id);
    this._thread.postMessage(m);
  }
  terminate() { return this._thread.terminate(); }
}

// A worker whose abstention test takes at least 600 ms to come back, as it does on the full index in a browser: for the flows that need the test to be seen running.
export class SlowWorker extends NodeWebWorker {}
SlowWorker.holdMs = 600;

// A worker that never answers (for the time-out path) and one that can be driven by hand (for the queue tests).
export class SilentWorker {
  constructor() { this.onmessage = null; this.onerror = null; this.sent = []; this.terminated = false; }
  postMessage(m) { this.sent.push(m); }
  terminate() { this.terminated = true; }
}
