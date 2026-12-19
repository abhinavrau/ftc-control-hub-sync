"use strict";

// Runs inside the Hub's Blocks editor page (FtcBlocks.html), in the page's own
// JavaScript world, so it can use the editor's globals: workspace,
// currentProjectName, savedBlkFileContent and getCurrentBlkFileContent().
//
// It asks the editor the same question the editor asks before you leave the
// page ("are the blocks the same as the last save?"), shows a "Not saved"
// label beside the editor's own save message, and posts the answer to
// editor_bridge.js, which hands it to the popup. It never saves or changes
// any blocks.
(() => {
  if (window.__ftcSyncWatching) return;
  window.__ftcSyncWatching = true;

  const LABEL_ID = "ftcSyncNotSaved";
  let timer = null;

  function isDirty() {
    try {
      if (!window.blocksFinishedLoading) return null;
      if (typeof window.getCurrentBlkFileContent !== "function") return null;
      if (typeof window.savedBlkFileContent !== "string") return null;
      return window.getCurrentBlkFileContent() !== window.savedBlkFileContent;
    } catch (_) {
      return null;  // not the editor we know; say nothing rather than guess
    }
  }

  function render(dirty) {
    let label = document.getElementById(LABEL_ID);
    if (!label) {
      label = document.createElement("span");
      label.id = LABEL_ID;
      label.textContent = "● Not saved";
      label.title = "These blocks have changes the Hub does not have yet. Click Save.";
      label.style.cssText =
        "display:none;margin-left:8px;padding:2px 8px;border-radius:10px;" +
        "background:#f59e0b;color:#1f1300;font:bold 13px sans-serif;vertical-align:middle;";
      const anchor = document.getElementById("saveFailure") || document.getElementById("saveSuccess");
      if (anchor && anchor.parentNode) {
        anchor.parentNode.insertBefore(label, anchor.nextSibling);
      } else {
        label.style.cssText += "position:fixed;top:6px;right:12px;z-index:100000;";
        document.body.appendChild(label);
      }
    }
    label.style.display = dirty === true ? "inline-block" : "none";
  }

  function report() {
    const dirty = isDirty();
    const project = (typeof window.currentProjectName === "string" && window.currentProjectName) ||
      new URLSearchParams(location.search).get("project");
    render(dirty);
    window.postMessage({ source: "ftc-sync-editor", project, dirty }, location.origin);
  }

  function schedule() {
    clearTimeout(timer);
    timer = setTimeout(report, 400);
  }

  function hook() {
    const ws = window.workspace;
    if (!ws || typeof ws.addChangeListener !== "function" || !window.blocksFinishedLoading) return false;
    ws.addChangeListener((ev) => {
      if (ev && ev.isUiEvent) return;  // selecting or scrolling changes nothing
      schedule();
    });
    // A save shows #saveSuccess; check again then.
    const ok = document.getElementById("saveSuccess");
    if (ok) new MutationObserver(schedule).observe(ok, { attributes: true, attributeFilter: ["style"] });
    schedule();
    return true;
  }

  window.addEventListener("message", (e) => {
    if (e.source === window && e.data && e.data.source === "ftc-sync-ask") report();
  });

  // The workspace and the program load after this script runs.
  let tries = 0;
  const wait = setInterval(() => {
    if (hook() || ++tries > 240) clearInterval(wait);  // give up after 2 minutes
  }, 500);
})();
