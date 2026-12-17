"use strict";

// Runs in the Hub's Blocks editor page beside editor_main.js, in the
// extension's isolated world. It keeps editor_main.js's latest answer and
// gives it to the popup when the popup asks.
(() => {
  const ext = globalThis.browser ?? globalThis.chrome;
  let latest = null;

  window.addEventListener("message", (e) => {
    if (e.source === window && e.data && e.data.source === "ftc-sync-editor") {
      latest = { project: e.data.project || null, dirty: e.data.dirty ?? null };
    }
  });

  ext.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
    if (!msg || msg.type !== "ftc-editor-state") return undefined;
    // Ask for a fresh answer, then reply with whatever is newest.
    window.postMessage({ source: "ftc-sync-ask" }, location.origin);
    setTimeout(() => sendResponse(latest), 150);
    return true;  // reply comes later
  });
})();
