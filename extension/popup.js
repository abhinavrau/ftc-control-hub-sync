"use strict";

// FTC Control Hub Sync popup. Talks only to the local helper (scripts/local_helper.py).
// Works in Chrome and Firefox (Manifest V3): both expose promise-based storage APIs.

const HELPER_URL = "http://127.0.0.1:47821";
const HUB_URL = "http://192.168.43.1:8080";
const POLL_MS = 3000;          // spec 5.2: poll /status every 3 s
const POLL_BUSY_MS = 1000;     // faster while waiting for a result
const STATUS_TIMEOUT_MS = 2500;
const PENDING_MAX_AGE_MS = 60 * 60 * 1000;
const NAME_RE = /^[A-Za-z][A-Za-z0-9_]{0,29}$/;  // same rule as the helper's newName check
const TEAMCODE = "org/firstinspires/ftc/teamcode/";

const ext = globalThis.browser ?? globalThis.chrome;
const storage = ext.storage.local;

const $ = (id) => document.getElementById(id);
const el = {
  helperBadge: $("helperBadge"),
  hubBadge: $("hubBadge"),
  openHubBtn: $("openHubBtn"),
  tokenWarning: $("tokenWarning"),
  settingsDrawer: $("settingsDrawer"),
  tokenInput: $("tokenInput"),
  tokenShowBtn: $("tokenShowBtn"),
  hubSsidInput: $("hubSsidInput"),
  internetSsidInput: $("internetSsidInput"),
  autoWifiCheck: $("autoWifiCheck"),
  settingsSaved: $("settingsSaved"),
  statusSelect: $("statusSelect"),
  noteInput: $("noteInput"),
  pushCheck: $("pushCheck"),
  syncBtn: $("syncBtn"),
  syncHint: $("syncHint"),
  restoreDrawer: $("restoreDrawer"),
  commitSelect: $("commitSelect"),
  fileList: $("fileList"),
  fileCount: $("fileCount"),
  restorePrefixInput: $("restorePrefixInput"),
  prefixError: $("prefixError"),
  restoreBtn: $("restoreBtn"),
  restoreConfirm: $("restoreConfirm"),
  restoreConfirmText: $("restoreConfirmText"),
  restoreConfirmBtn: $("restoreConfirmBtn"),
  restoreCancelBtn: $("restoreCancelBtn"),
  logConsole: $("logConsole"),
};

const state = {
  token: "",
  helperOnline: null,   // null until the first /status answer
  hubReachable: false,
  helperBusy: false,
  running: null,        // "sync" | "restore" while this popup waits for its own request
  recovering: null,     // {kind, startedAt}: an operation started before the popup last closed
  commitFiles: [],      // [{path, kind}] for the picked commit
  filesLoadSeq: 0,
};

// ---------------------------------------------------------------- helpers

let firstLog = true;
function log(msg) {
  const ts = new Date().toLocaleTimeString();
  const line = `[${ts}] ${msg}\n`;
  el.logConsole.textContent = firstLog ? line : line + el.logConsole.textContent;
  firstLog = false;
}

function setBadge(badge, text, kind) {
  badge.textContent = text;
  badge.className = `badge badge-${kind}`;
}

function setSpinner(button, on) {
  button.querySelector(".spinner").hidden = !on;
}

function plural(n, word) {
  return `${n} ${word}${n === 1 ? "" : "s"}`;
}

// The helper stamps finishedAt as local time YYYY-MM-DDTHH-MM-SS.
function parseHelperTime(ts) {
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2})-(\d{2})-(\d{2})/.exec(ts || "");
  if (!m) return null;
  return new Date(+m[1], +m[2] - 1, +m[3], +m[4], +m[5], +m[6]).getTime();
}

async function api(method, path, body, timeoutMs) {
  const headers = {};
  if (method === "POST") {
    headers["Content-Type"] = "application/json";
    headers["X-FTC-Token"] = state.token;
  }
  const ctl = timeoutMs ? new AbortController() : null;
  const timer = ctl ? setTimeout(() => ctl.abort(), timeoutMs) : null;
  try {
    const res = await fetch(HELPER_URL + path, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: ctl ? ctl.signal : undefined,
      cache: "no-store",
    });
    let data = null;
    try { data = await res.json(); } catch (_) { /* empty or non-JSON body */ }
    return { ok: res.ok, status: res.status, data: data || {} };
  } finally {
    if (timer) clearTimeout(timer);
  }
}

// Turns an error body (from a response or from lastOperation) into one line for students.
function describeError(status, data) {
  const code = data.code;
  if (status === 401 || code === "unauthorized") {
    return "Token mismatch: check Helper token in settings.";
  }
  if (code === "name_collision") {
    const names = (data.collisions || []).join(", ");
    return `These names already exist on the Hub: ${names || "(see helper window)"}. ` +
      "Pick a different prefix. Nothing was changed.";
  }
  if (code === "push_failed" && Array.isArray(data.restoredFiles) && data.restoredFiles.length) {
    return `${data.error} Already on the Hub: ${data.restoredFiles.join(", ")}.`;
  }
  return data.error || (status ? `HTTP ${status}` : "Unknown error");
}

// ---------------------------------------------------------------- results

function showSyncResult(d) {
  const files = plural(d.filesTransferred ?? 0, "file");
  if (d.committed) {
    log(`Sync complete. Commit ${d.commitHash}: ${d.commitMessage} (${files} pulled).`);
  } else {
    log(`No changes on the Hub since the last commit (${files} pulled).`);
  }
  if (d.pushed) {
    log("Pushed to GitHub.");
  } else if (d.pushError) {
    log(`Push to GitHub failed: ${d.pushError} The commit is saved on this laptop; ` +
      "it goes up on the next sync with Push ticked.");
  }
}

function showRestoreResult(d) {
  const names = d.restoredFiles || [];
  log(`Restored ${plural(d.restoredCount ?? names.length, "file")}: ${names.join(", ")}.`);
  if (Array.isArray(d.javaRenamed) && d.javaRenamed.length) {
    log("Java class names were updated; press Refresh Projects on the Hub.");
  } else {
    log("Press Refresh Projects on the Hub to see the restored files.");
  }
}

function showResult(kind, status, data, prefix = "") {
  const label = kind === "sync" ? "Sync" : "Restore";
  if (data && data.success) {
    if (prefix) log(prefix);
    if (kind === "sync") showSyncResult(data); else showRestoreResult(data);
    return true;
  }
  log(`${prefix ? prefix + " " : ""}${label} failed: ${describeError(status, data || {})}`);
  return false;
}

// ---------------------------------------------------------------- pending operations
// The popup closes as soon as the student clicks back into the Hub page, which throws
// away the response. Before each operation we store a marker; a reopened popup that
// finds one waits for the helper to go idle and shows lastOperation instead.

async function markPending(kind) {
  await storage.set({ pendingOp: { kind, startedAt: Date.now() } });
}

async function clearPending() {
  state.recovering = null;
  await storage.remove("pendingOp");
}

async function checkRecovery(status) {
  const pending = state.recovering;
  if (!pending || status.busy) return;
  const op = status.lastOperation;
  const finished = op ? parseHelperTime(op.finishedAt) : null;
  // finishedAt is truncated to the second, so allow one second of slack.
  if (op && op.kind === pending.kind && finished !== null && finished >= pending.startedAt - 1000) {
    const ok = showResult(op.kind, 0, op.result,
      `Result of the ${op.kind} started before the popup closed:`);
    if (ok && op.kind === "sync") await clearNoteDraft();
    if (ok && op.kind === "restore") el.restoreConfirm.hidden = true;
  } else {
    log(`The ${pending.kind} started before the popup closed left no result. ` +
      "It may not have reached the helper, or the helper restarted. Check the helper window.");
  }
  setSpinner(pending.kind === "sync" ? el.syncBtn : el.restoreBtn, false);
  await clearPending();
}

// ---------------------------------------------------------------- status polling

let pollTimer = null;
let polling = false;

async function refreshStatus() {
  if (polling) return;
  polling = true;
  let s = null;
  try {
    const r = await api("GET", "/status", undefined, STATUS_TIMEOUT_MS);
    if (r.ok) s = r.data;
  } catch (_) { /* helper not running */ }
  const wasOnline = state.helperOnline;
  state.helperOnline = !!s;
  state.hubReachable = !!(s && s.hubReachable);
  state.helperBusy = !!(s && s.busy);

  if (!s) setBadge(el.helperBadge, "Offline", "offline");
  else if (s.busy) setBadge(el.helperBadge, "Busy", "busy");
  else setBadge(el.helperBadge, "Online", "online");
  setBadge(el.hubBadge, state.hubReachable ? "Reachable" : "Offline",
    state.hubReachable ? "online" : "offline");

  if (s && wasOnline === false && el.restoreDrawer.open) loadCommits();
  try {
    if (s) await checkRecovery(s);
  } finally {
    polling = false;
    updateControls();
  }
}

function schedulePoll() {
  clearTimeout(pollTimer);
  const delay = (state.recovering || state.helperBusy) ? POLL_BUSY_MS : POLL_MS;
  pollTimer = setTimeout(async () => {
    await refreshStatus();
    schedulePoll();
  }, delay);
}

// ---------------------------------------------------------------- controls

function prefixState() {
  const raw = el.restorePrefixInput.value.trim();
  if (!raw) return { ok: false, msg: "Enter a prefix." };
  if (!NAME_RE.test(raw)) {
    return { ok: false, msg: "Start with a letter; use only letters, digits and _ (at most 30)." };
  }
  return { ok: true, prefix: raw.replace(/_+$/, "") };
}

function pickedFiles() {
  return [...el.fileList.querySelectorAll("input[type=checkbox]:checked")].map((c) => c.value);
}

function updateControls() {
  const tokenSet = state.token.length > 0;
  const online = state.helperOnline === true;
  const opBusy = !!(state.running || state.recovering || state.helperBusy);
  const noteOk = el.noteInput.value.trim().length > 0;

  el.tokenWarning.hidden = tokenSet;

  el.syncBtn.disabled = !noteOk || opBusy || !tokenSet || !online;
  let hint = "";
  if (state.helperOnline === false) hint = "Helper is offline. Start it: python3 scripts/local_helper.py";
  else if (!tokenSet) hint = "Set the helper token in Settings first.";
  else if (state.running === "sync" || state.recovering?.kind === "sync") hint = "Syncing...";
  else if (opBusy) hint = "Waiting for the helper to finish the current task.";
  else if (!noteOk) hint = "Write a note to enable Sync.";
  el.syncHint.textContent = hint;

  const prefix = prefixState();
  el.prefixError.hidden = prefix.ok;
  el.prefixError.textContent = prefix.ok ? "" : prefix.msg;

  const picked = pickedFiles().length;
  el.fileCount.textContent = state.commitFiles.length
    ? `${picked} of ${state.commitFiles.length} picked` : "";
  el.restoreBtn.disabled = !el.commitSelect.value || picked === 0 || !prefix.ok ||
    opBusy || !tokenSet || !online || !el.restoreConfirm.hidden;
  el.restoreConfirmBtn.disabled = opBusy || !tokenSet || !online;
}

// ---------------------------------------------------------------- settings

let savedTimer = null;
function flashSaved() {
  el.settingsSaved.textContent = "Saved.";
  clearTimeout(savedTimer);
  savedTimer = setTimeout(() => { el.settingsSaved.textContent = ""; }, 1500);
}

async function saveSettings() {
  state.token = el.tokenInput.value.trim();
  await storage.set({
    helperToken: state.token,
    hubSsid: el.hubSsidInput.value.trim(),
    internetSsid: el.internetSsidInput.value.trim(),
    autoWifi: el.autoWifiCheck.checked,
  });
  flashSaved();
  updateControls();
}

async function saveDraft() {
  await storage.set({
    noteDraft: el.noteInput.value,
    statusDraft: el.statusSelect.value,
    pushChecked: el.pushCheck.checked,
  });
}

async function clearNoteDraft() {
  el.noteInput.value = "";
  el.statusSelect.selectedIndex = 0;
  await storage.remove(["noteDraft", "statusDraft"]);
  updateControls();
}

// ---------------------------------------------------------------- sync

async function runOperation(kind, path, payload) {
  const button = kind === "sync" ? el.syncBtn : el.restoreBtn;
  state.running = kind;
  setSpinner(button, true);
  updateControls();
  await markPending(kind);
  let res = null;
  try {
    res = await api("POST", path, payload);
    showResult(kind, res.status, res.data);
  } catch (_) {
    log(`Could not reach the helper. Is it running? (${kind} not started)`);
  } finally {
    state.running = null;
    setSpinner(button, false);
    await clearPending();
    updateControls();
    refreshStatus();
  }
  return res;
}

async function doSync() {
  const note = el.noteInput.value.trim();
  if (!note) return;  // the button is disabled anyway
  log(`Starting sync: ${note} - ${el.statusSelect.value}`);
  const res = await runOperation("sync", "/sync", {
    note,
    status: el.statusSelect.value,
    push: el.pushCheck.checked,
    hubSsid: el.hubSsidInput.value.trim(),
    internetSsid: el.internetSsidInput.value.trim(),
    autoWifi: el.autoWifiCheck.checked,
  });
  if (res && res.ok) {
    await clearNoteDraft();
    if (el.restoreDrawer.open) loadCommits();
  }
}

// ---------------------------------------------------------------- restore

async function loadCommits() {
  const previous = el.commitSelect.value;
  let res;
  try {
    res = await api("GET", "/commits", undefined, 10000);
  } catch (_) {
    log("Failed to load commits: the helper is not reachable.");
    return;
  }
  if (!res.ok) {
    log(`Failed to load commits: ${describeError(res.status, res.data)}`);
    return;
  }
  const commits = res.data.commits || [];
  el.commitSelect.textContent = "";
  const first = document.createElement("option");
  first.value = "";
  first.textContent = commits.length ? "Pick a snapshot..." : "No commits in the robot repo yet";
  el.commitSelect.appendChild(first);
  for (const c of commits) {
    const opt = document.createElement("option");
    opt.value = c.hash;
    opt.textContent = `${c.hash} - ${c.message}`;
    el.commitSelect.appendChild(opt);
  }
  if (previous && commits.some((c) => c.hash === previous)) {
    el.commitSelect.value = previous;
  } else if (previous) {
    onCommitPicked();
  }
  updateControls();
}

function displayName(path) {
  let rest = path.replace(/^blocks\//, "").replace(/^java\/src\//, "").replace(/^src\/src\//, "");
  if (rest.startsWith(TEAMCODE)) rest = rest.slice(TEAMCODE.length);
  return rest;
}

function renderFiles(files) {
  el.fileList.textContent = "";
  if (!files.length) {
    const empty = document.createElement("div");
    empty.className = "muted";
    empty.textContent = "This snapshot has no Blocks or Java files to restore.";
    el.fileList.appendChild(empty);
    return;
  }
  for (const [kind, title] of [["blk", "Blocks"], ["java", "Java"]]) {
    const group = files.filter((f) => f.kind === kind);
    if (!group.length) continue;
    const heading = document.createElement("div");
    heading.className = "file-group";
    heading.textContent = title;
    el.fileList.appendChild(heading);
    for (const f of group) {
      const label = document.createElement("label");
      label.title = f.path;
      const box = document.createElement("input");
      box.type = "checkbox";
      box.value = f.path;
      box.addEventListener("change", () => { hideConfirm(); updateControls(); });
      label.append(box, document.createTextNode(displayName(f.path)));
      el.fileList.appendChild(label);
    }
  }
}

async function onCommitPicked() {
  hideConfirm();
  const hash = el.commitSelect.value;
  state.commitFiles = [];
  const seq = ++state.filesLoadSeq;
  if (!hash) {
    el.fileList.innerHTML = '<div class="muted">Pick a snapshot first.</div>';
    updateControls();
    return;
  }
  el.restorePrefixInput.value = `Restored_${hash}`;
  el.fileList.innerHTML = '<div class="muted">Loading files...</div>';
  updateControls();
  let res;
  try {
    res = await api("GET", `/commits/${encodeURIComponent(hash)}/files`, undefined, 10000);
  } catch (_) {
    res = null;
  }
  if (seq !== state.filesLoadSeq) return;  // the student picked another commit meanwhile
  if (!res || !res.ok) {
    const why = res ? describeError(res.status, res.data) : "the helper is not reachable";
    el.fileList.innerHTML = '<div class="muted">Could not load files.</div>';
    log(`Failed to load files for ${hash}: ${why}`);
    updateControls();
    return;
  }
  state.commitFiles = res.data.files || [];
  renderFiles(state.commitFiles);
  updateControls();
}

function hideConfirm() {
  el.restoreConfirm.hidden = true;
}

function askRestoreConfirm() {
  const prefix = prefixState();
  const files = pickedFiles();
  if (!prefix.ok || !files.length || !el.commitSelect.value) return;
  const names = files.slice(0, 4).map((p) => `${prefix.prefix}_${p.split("/").pop()}`);
  const more = files.length > 4 ? `, and ${files.length - 4} more` : "";
  el.restoreConfirmText.textContent =
    `Restore ${plural(files.length, "file")} from ${el.commitSelect.value} as ` +
    `${prefix.prefix}_...? (${names.join(", ")}${more})`;
  el.restoreConfirm.hidden = false;
  updateControls();
  el.restoreConfirmBtn.focus();
}

async function doRestore() {
  const prefix = prefixState();
  const files = pickedFiles();
  const commitHash = el.commitSelect.value;
  hideConfirm();
  if (!prefix.ok || !files.length || !commitHash) return;
  const newName = el.restorePrefixInput.value.trim();
  log(`Restoring ${plural(files.length, "file")} from ${commitHash} with prefix ${prefix.prefix}...`);
  await runOperation("restore", "/restore", {
    commitHash,
    newName,
    files,
    hubSsid: el.hubSsidInput.value.trim(),
    autoWifi: el.autoWifiCheck.checked,
  });
}

// ---------------------------------------------------------------- wiring

el.openHubBtn.addEventListener("click", () => {
  if (ext.tabs && ext.tabs.create) ext.tabs.create({ url: HUB_URL });
  else window.open(HUB_URL, "_blank");
});

el.tokenInput.addEventListener("input", saveSettings);
el.tokenShowBtn.addEventListener("click", () => {
  const show = el.tokenInput.type === "password";
  el.tokenInput.type = show ? "text" : "password";
  el.tokenShowBtn.textContent = show ? "Hide" : "Show";
  el.tokenShowBtn.setAttribute("aria-pressed", String(show));
});
for (const input of [el.hubSsidInput, el.internetSsidInput, el.autoWifiCheck]) {
  input.addEventListener("change", saveSettings);
}

el.noteInput.addEventListener("input", () => { updateControls(); saveDraft(); });
el.noteInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !el.syncBtn.disabled) doSync();
});
el.statusSelect.addEventListener("change", saveDraft);
el.pushCheck.addEventListener("change", saveDraft);
el.syncBtn.addEventListener("click", doSync);

el.restoreDrawer.addEventListener("toggle", () => {
  if (el.restoreDrawer.open) loadCommits();
});
el.commitSelect.addEventListener("change", onCommitPicked);
el.restorePrefixInput.addEventListener("input", () => { hideConfirm(); updateControls(); });
el.restoreBtn.addEventListener("click", askRestoreConfirm);
el.restoreConfirmBtn.addEventListener("click", doRestore);
el.restoreCancelBtn.addEventListener("click", () => { hideConfirm(); updateControls(); });

async function init() {
  const cfg = await storage.get([
    "helperToken", "hubSsid", "internetSsid", "autoWifi",
    "noteDraft", "statusDraft", "pushChecked", "pendingOp",
  ]);
  state.token = (cfg.helperToken || "").trim();
  el.tokenInput.value = state.token;
  if (cfg.hubSsid) el.hubSsidInput.value = cfg.hubSsid;
  if (cfg.internetSsid) el.internetSsidInput.value = cfg.internetSsid;
  if (typeof cfg.autoWifi === "boolean") el.autoWifiCheck.checked = cfg.autoWifi;
  if (typeof cfg.noteDraft === "string") el.noteInput.value = cfg.noteDraft;
  if (cfg.statusDraft) el.statusSelect.value = cfg.statusDraft;
  if (typeof cfg.pushChecked === "boolean") el.pushCheck.checked = cfg.pushChecked;
  if (!state.token) el.settingsDrawer.open = true;

  const pending = cfg.pendingOp;
  if (pending && pending.kind && Date.now() - pending.startedAt < PENDING_MAX_AGE_MS) {
    state.recovering = pending;
    setSpinner(pending.kind === "sync" ? el.syncBtn : el.restoreBtn, true);
    log(`A ${pending.kind} was still running when the popup closed. Waiting for its result...`);
  } else if (pending) {
    await storage.remove("pendingOp");
  }

  updateControls();
  await refreshStatus();
  schedulePoll();
}

init();
