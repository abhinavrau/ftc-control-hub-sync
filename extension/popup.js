"use strict";

// Salsanator popup. Talks only to the local helper (scripts/local_helper.py).
// Works in Chrome and Firefox (Manifest V3): both expose promise-based storage APIs.

const HELPER_URL = "http://127.0.0.1:47821";
const HUB_URL = "http://192.168.43.1:8080";
const POLL_MS = 3000;          // spec 5.2: poll /status every 3 s
const POLL_BUSY_MS = 1000;     // faster while waiting for a result
const STATUS_TIMEOUT_MS = 2500;
const PENDING_MAX_AGE_MS = 60 * 60 * 1000;
const NAME_RE = /^[A-Za-z][A-Za-z0-9_]{0,29}$/;  // same rule as the helper's newName check
const TEAMCODE = "org/firstinspires/ftc/teamcode/";
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

const ext = globalThis.browser ?? globalThis.chrome;
const storage = ext.storage.local;

const $ = (id) => document.getElementById(id);
const el = {
  helperBadge: $("helperBadge"),
  hubBadge: $("hubBadge"),
  openHubBtn: $("openHubBtn"),
  setupCard: $("setupCard"),
  setupTitle: $("setupTitle"),
  setupText: $("setupText"),
  startSetupBtn: $("startSetupBtn"),
  changeSetupBtn: $("changeSetupBtn"),
  mainUi: $("mainUi"),
  settingsDrawer: $("settingsDrawer"),
  tokenInput: $("tokenInput"),
  tokenShowBtn: $("tokenShowBtn"),
  hubSsidInput: $("hubSsidInput"),
  internetSsidInput: $("internetSsidInput"),
  autoWifiCheck: $("autoWifiCheck"),
  settingsSaved: $("settingsSaved"),
  statusChips: $("statusChips"),
  connStatus: $("connStatus"),
  connText: $("connText"),
  resultMsg: $("resultMsg"),
  restoreHint: $("restoreHint"),
  commitDetail: $("commitDetail"),
  commitNote: $("commitNote"),
  commitStatus: $("commitStatus"),
  commitMeta: $("commitMeta"),
  getTeamBtn: $("getTeamBtn"),
  getTeamLabel: $("getTeamLabel"),
  pullConfirm: $("pullConfirm"),
  pullConfirmText: $("pullConfirmText"),
  pullGoBtn: $("pullGoBtn"),
  newHubCard: $("newHubCard"),
  newHubText: $("newHubText"),
  newRobotName: $("newRobotName"),
  newRobotBtn: $("newRobotBtn"),
  sameRobotGroup: $("sameRobotGroup"),
  sameRobotSelect: $("sameRobotSelect"),
  sameRobotBtn: $("sameRobotBtn"),
  newHubMsg: $("newHubMsg"),
  robotNameGroup: $("robotNameGroup"),
  robotFolderName: $("robotFolderName"),
  robotNameInput: $("robotNameInput"),
  renameRobotBtn: $("renameRobotBtn"),
  renameMsg: $("renameMsg"),
  syncAllBtn: $("syncAllBtn"),
  syncAllConfirm: $("syncAllConfirm"),
  syncAllConfirmText: $("syncAllConfirmText"),
  syncAllGoBtn: $("syncAllGoBtn"),
  syncAllCancelBtn: $("syncAllCancelBtn"),
  pullCancelBtn: $("pullCancelBtn"),
  syncSteps: $("syncSteps"),
  pullSteps: $("pullSteps"),
  pullMsg: $("pullMsg"),
  noteInput: $("noteInput"),
  pushCheck: $("pushCheck"),
  syncBtn: $("syncBtn"),
  syncHint: $("syncHint"),
  tabBackup: $("tabBackup"),
  tabRestore: $("tabRestore"),
  backupPanel: $("backupPanel"),
  restorePanel: $("restorePanel"),
  commitSelect: $("commitSelect"),
  fileList: $("fileList"),
  fileCount: $("fileCount"),
  scopeText: $("scopeText"),
  blocksStatus: $("blocksStatus"),
  javaStatus: $("javaStatus"),
  heatMeter: $("heatMeter"),
  heatName: $("heatName"),
  heatText: $("heatText"),
  unsavedWarning: $("unsavedWarning"),
  selectAllBtn: $("selectAllBtn"),
  keepNamesCheck: $("keepNamesCheck"),
  prefixGroup: $("prefixGroup"),
  restoreBtnLabel: $("restoreBtnLabel"),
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
  hubStuck: false,      // the Hub answers on the network but its adb link is stuck (restart it)
  helperBusy: false,
  setupNeeded: false,   // the helper has no config yet: the setup page fills it in
  notPaired: false,     // the helper is set up for a different copy of the extension
  pairTried: false,
  autoOpened: true,
  progress: null,       // the helper's live steps for a running sync or pull
  wifiExplained: true,  // storage says whether the one-time "why the Wi-Fi switches" note was seen     // storage says whether the setup page was ever opened for the student
  running: null,        // "sync" | "restore" while this popup waits for its own request
  recovering: null,     // {kind, startedAt}: an operation started before the popup last closed
  commitFiles: [],      // [{path, kind}] for the picked commit
  commits: [],          // [{hash, time, message}] in the restore list
  editor: undefined,    // {program, dirty} for the open Blocks program; null if none; undefined until checked
  hubStatus: null,      // POST /hub-status answer for state.editor's program
  robot: null,          // the connected Hub's robot: {name, known} or, for a new Hub, {known: false, suggestedName, robots}
  robotBusy: false,     // adding or renaming a robot
  lastSeenRobot: null,  // /status's robot at the last poll, to notice a switch once
  commitsRobot: null,   // whose backups the list shows: a restore is of that robot's backup
  hubStatusKey: null,   // which program hubStatus is for
  hubStatusSeq: 0,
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

// The three "How well does it work?" buttons. The values are what the helper expects.
const STATUS_LABELS = {
  "tested on bot": "Works on robot",
  "compiles only": "Not tested yet",
  "untested draft": "In progress",
};

function getStatus() {
  const picked = el.statusChips.querySelector("input:checked");
  return picked ? picked.value : "tested on bot";
}

function setStatus(value) {
  const box = el.statusChips.querySelector(`input[value="${value}"]`) ||
    el.statusChips.querySelector("input");
  box.checked = true;
}

// "MecanumTeleOp: Fix arm - compiles only" (the helper's commit message) ->
// {program: "MecanumTeleOp", note: "Fix arm", status: "compiles only"}. Older or
// hand-made commits may have no program or status; those parts are then null.
function splitMessage(message) {
  let rest = message;
  let status = null;
  for (const value of Object.keys(STATUS_LABELS)) {
    if (rest.endsWith(` - ${value}`)) {
      status = value;
      rest = rest.slice(0, -value.length - 3);
      break;
    }
  }
  const m = /^([A-Za-z0-9_.-]+): (.+)$/.exec(rest);
  return m ? { program: m[1], note: m[2], status } : { program: null, note: rest, status };
}

// The dropdown cuts long lines off, so the picked backup's note gets a card of its
// own, big, with how well it worked, what it covers, who made it and when.
function showCommitDetail(commit) {
  if (!commit) {
    el.commitDetail.hidden = true;
    return;
  }
  const { program, note, status } = splitMessage(commit.message);
  el.commitNote.textContent = note;
  el.commitStatus.textContent = status ? STATUS_LABELS[status] : "";
  el.commitStatus.hidden = !status;
  el.commitStatus.className = `status-tag status-${(status || "").replace(/ /g, "-")}`;
  const parts = [];
  if (program) parts.push(program === "Java" ? "Java only" : `${program} + Java`);
  if (commit.author) parts.push(`by ${commit.author}`);
  if (commit.time) parts.push(formatTime(commit.time));
  el.commitMeta.textContent = parts.join(" · ");
  el.commitDetail.hidden = false;
}

// "Fix arm - compiles only" (the helper's commit message) -> "Fix arm (Not tested yet)".
function friendlyMessage(message) {
  for (const [value, label] of Object.entries(STATUS_LABELS)) {
    if (message.endsWith(` - ${value}`)) return `${message.slice(0, -value.length - 3)} (${label})`;
  }
  return message;
}

// The one light at the top: everything a student needs to know about the connection.
function renderConnection() {
  let text;
  let kind;
  if (state.helperOnline === null) { text = "Checking..."; kind = "wait"; }
  else if (!state.helperOnline) { text = "Helper not running"; kind = "bad"; }
  else if (state.setupNeeded || state.notPaired || !state.token) { text = "Not set up"; kind = "wait"; }
  else if (state.helperBusy || state.running) { text = "Working..."; kind = "wait"; }
  else if (!state.hubReachable) { text = "Robot not connected"; kind = "bad"; }
  else if (state.hubStuck) { text = "Robot stuck: restart the Hub"; kind = "bad"; }
  else if (robotName()) { text = `Connected to ${robotName()}`; kind = "ok"; }
  else if (newHubNeeded()) { text = "Connected to a new Hub"; kind = "ok"; }
  // The first Hub: its first backup names the robot after it.
  else if (state.robot && state.robot.suggestedName) { text = `Connected to ${state.robot.suggestedName}`; kind = "ok"; }
  else { text = "Connected to robot"; kind = "ok"; }
  el.connText.textContent = text;
  el.connStatus.className = `conn conn-${kind}`;
}

// A short result under a button, in words a student can act on. A quip (the
// Salsanator's one-liner) goes on top; the text under it always says plainly what happened.
function showMessage(node, text, kind, quip = "") {
  node.textContent = "";
  if (quip && text) {
    const q = document.createElement("span");
    q.className = "quip";
    q.textContent = quip;
    node.append(q);
  }
  node.append(text);
  node.className = `result result-${kind}`;
  node.hidden = !text;
}

function clockTime(date = new Date()) {
  return date.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
}

function setSpinner(button, on) {
  button.querySelector(".spinner").hidden = !on;
}

function plural(n, word) {
  return `${n} ${word}${n === 1 ? "" : "s"}`;
}

// "Tue, Dec 16, 7:43 PM" for a commit time in seconds.
function formatTime(seconds) {
  if (!seconds) return "an unknown time";
  return new Date(seconds * 1000).toLocaleString(undefined, {
    weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit",
  });
}

// "Dec16_743pm": a restore prefix students can read, also valid as a Java name.
function datePrefix(seconds) {
  const d = new Date(seconds * 1000);
  const h = d.getHours() % 12 || 12;
  const mm = String(d.getMinutes()).padStart(2, "0");
  return `${MONTHS[d.getMonth()]}${d.getDate()}_${h}${mm}${d.getHours() < 12 ? "am" : "pm"}`;
}

function commitLabel(hash) {
  const c = state.commits.find((x) => x.hash === hash);
  return c && c.time ? formatTime(c.time) : hash;
}

// The helper stamps finishedAt as local time YYYY-MM-DDTHH-MM-SS.
function parseHelperTime(ts) {
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2})-(\d{2})-(\d{2})/.exec(ts || "");
  if (!m) return null;
  return new Date(+m[1], +m[2] - 1, +m[3], +m[4], +m[5], +m[6]).getTime();
}

async function api(method, path, body, timeoutMs) {
  const r = await rawApi(method, path, body, timeoutMs);
  // A wrong or missing token never ran anything, so after fetching the right one from
  // the helper (it gives it only to the extension it was set up with), ask again once.
  if (r.status === 401 && method === "POST" && await tryPair(true)) {
    return rawApi(method, path, body, timeoutMs);
  }
  return r;
}

// Get the token from the helper, which hands it only to the copy of the extension
// that did the setup. Saves typing it after a reinstall or cleared browser data.
async function tryPair(force = false) {
  if (state.pairTried && !force) return false;
  state.pairTried = true;
  let r;
  try { r = await rawApi("POST", "/pair", {}, STATUS_TIMEOUT_MS); } catch (_) { return false; }
  if (r.status === 403 && r.data.code === "not_paired") state.notPaired = true;
  if (!r.ok || !r.data.token || r.data.token === state.token) return false;
  state.token = r.data.token;
  el.tokenInput.value = state.token;
  await storage.set({ helperToken: state.token });
  log("Paired with the helper.");
  return true;
}

function openSetup() {
  ext.tabs.create({ url: ext.runtime.getURL("onboarding.html") });
}

async function rawApi(method, path, body, timeoutMs) {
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
  if (code === "hub_stuck") noteHubStuck(true);
  if (status === 401 || code === "unauthorized") {
    return "Wrong helper token: fix it under More options, or redo setup from there.";
  }
  if (code === "name_collision") {
    const names = (data.collisions || []).join(", ") || "(see helper window)";
    if (el.keepNamesCheck.checked) {
      return `Already on the Hub: ${names}. Keeping original names never replaces a program, ` +
        "so nothing was changed. Untick those files, or turn off Keep original names.";
    }
    return `These names already exist on the Hub: ${names}. ` +
      "Nothing was changed. Change the name prefix under Advanced.";
  }
  if (code === "program_not_found") return data.error;
  if (code === "push_failed" && Array.isArray(data.restoredFiles) && data.restoredFiles.length) {
    return `${data.error} Already on the Hub: ${data.restoredFiles.join(", ")}.`;
  }
  return data.error || (status ? `HTTP ${status}` : "Unknown error");
}

// ---------------------------------------------------------------- results

function showSyncResult(d) {
  const files = plural(d.filesTransferred ?? 0, "file");
  // blocksPrograms is null when every Blocks program was backed up (Back up all Blocks programs).
  const what = d.blocksPrograms === null ? "All Blocks programs + all Java"
    : d.blocksPrograms && d.blocksPrograms.length ? `${d.blocksPrograms.join(", ")} + all Java` : "All Java";
  let text;
  let kind = "ok";
  // "I'll be back(ed up)." is the README's tagline; a plain success needs no headline.
  const quip = d.committed ? "" : "Nothing new detected.";
  if (d.committed) {
    log(`Sync complete at ${clockTime()}: ${d.commitMessage} (${files} backed up).`);
    text = `Backed up at ${clockTime()}: ${what}.`;
  } else {
    log(`Nothing changed since the last backup (${files} checked).`);
    text = "Already backed up. Nothing changed since last time.";
  }
  logPictures(d.pictures);
  if (d.pushed) {
    log("Pushed to GitHub.");
    text += " Also sent to GitHub.";
  } else if (d.pushError) {
    log(`Push to GitHub failed: ${d.pushError} The commit is saved on this laptop; ` +
      "it goes up on the next sync with Push ticked.");
    text += " Sending to GitHub failed; it is saved on this laptop and goes up next time.";
    kind = "warn";
  }
  showMessage(el.resultMsg, text, kind, quip);
}

// Pictures of Blocks code (blocks-docs/ in the robot repo). They never stop a
// backup, so a problem only goes in the log.
function logPictures(p) {
  if (!p) return;
  if (p.drawn && p.drawn.length) log(`Drew pictures of ${p.drawn.join(", ")} for blocks-docs.`);
  for (const [name, why] of Object.entries(p.failed || {})) log(`No picture for ${name}: ${why}`);
  if (p.skipped) log(`Pictures: ${p.skipped}`);
}

function showRestoreResult(d) {
  const names = d.restoredFiles || [];
  log(`Restored ${plural(d.restoredCount ?? names.length, "file")}: ${names.join(", ")}.`);
  if (Array.isArray(d.javaRenamed) && d.javaRenamed.length) {
    log("Java class names were updated; press Refresh Projects on the Hub.");
  } else {
    log("Press Refresh Projects on the Hub to see the restored files.");
  }
  const shown = names.filter((n) => !n.endsWith(".js")).map((n) => n.replace(/\.blk$/, ""));
  showMessage(el.restoreHint, `Restored: ${shown.join(", ")}. ` +
    "On the Hub, go to the Blocks page (or OnBot Java) and refresh to see it.", "ok", "Mission complete.");
}

function showResult(kind, status, data, prefix = "") {
  const label = kind === "sync" ? "Sync" : "Restore";
  if (kind === "sync") finishSteps("sync", !!(data && data.success && !data.pushError));
  if (data && data.success) {
    if (prefix) log(prefix);
    if (kind === "sync") showSyncResult(data); else showRestoreResult(data);
    return true;
  }
  const why = describeError(status, data || {});
  log(`${prefix ? prefix + " " : ""}${label} failed: ${why}`);
  showMessage(kind === "sync" ? el.resultMsg : el.restoreHint, `${label === "Sync" ? "Backup" : label} failed: ${why}`, "error",
    "Malfunction detected.");
  return false;
}

// ---------------------------------------------------------------- live steps
// While a backup pushes or "Get latest changes" runs with Wi-Fi switching on, the
// laptop leaves the robot's Wi-Fi for a while. Show each step as the helper reports
// it on /status, so the wait and the dropped robot connection don't look broken.

const STEP_TEXT = {  // [while running, when done]
  joining_robot_wifi: ["Joining Robot Wi-Fi", "On Robot Wi-Fi"],
  copying: ["Copying code from the robot", "Copied code from the robot"],
  drawing: ["Drawing pictures of Blocks code", "Drew pictures of Blocks code"],
  saving: ["Saving the backup", "Saved the backup"],
  joining_internet_wifi: ["Switching to Internet Wi-Fi", "Switched to Internet Wi-Fi"],
  getting_changes: ["Getting changes from GitHub", "Got changes from GitHub"],
  pushing: ["Sending to GitHub", "Sent to GitHub"],
  back_to_robot_wifi: ["Going back to Robot Wi-Fi", "Back on Robot Wi-Fi"],
};
const OFF_ROBOT_STEPS = ["joining_internet_wifi", "getting_changes", "pushing", "back_to_robot_wifi"];

function switchesWifi(p) {
  return !!p && p.steps.some((s) => s === "joining_internet_wifi" || s === "joining_robot_wifi");
}

function stepsBox(kind) {
  return kind === "pull" ? el.pullSteps : el.syncSteps;
}

// outcome: "running", "done" or "failed".
function renderSteps(p, outcome) {
  const box = stepsBox(p.kind);
  if (!box) return;
  box.replaceChildren();
  const current = outcome === "done" ? p.steps.length : Math.max(0, p.steps.indexOf(p.step));
  if (outcome === "running") {
    box.append(Object.assign(document.createElement("div"), {
      className: "steps-head", textContent: "Takes about half a minute.",
    }));
  }
  const list = document.createElement("ol");
  p.steps.forEach((name, i) => {
    const [doing, done] = STEP_TEXT[name] || [name, name];
    let cls = "todo";
    let text = doing;
    if (i < current) { cls = "done"; text = done; }
    else if (i === current) { cls = outcome === "failed" ? "failed" : "now"; text = outcome === "failed" ? doing : `${doing}...`; }
    list.append(Object.assign(document.createElement("li"), { className: cls, textContent: text }));
  });
  box.append(list);
  const offRobot = p.steps.includes("joining_internet_wifi") && OFF_ROBOT_STEPS.includes(p.step);
  if (outcome === "running" && offRobot) {
    box.append(Object.assign(document.createElement("div"), {
      className: "steps-note",
      textContent: "The robot is disconnected for a moment while the laptop is on Internet Wi-Fi. That's normal.",
    }));
  }
  if (!state.wifiExplained && p.steps.includes("joining_internet_wifi")) {
    const why = Object.assign(document.createElement("div"), { className: "steps-why" });
    why.append(Object.assign(document.createElement("strong"), { textContent: "Why does the Wi-Fi switch? " }),
      "The robot's Wi-Fi has no internet, so Salsanator hops to your Internet Wi-Fi to reach GitHub, " +
      "then comes right back. Your code is safe the whole time.");
    const ok = Object.assign(document.createElement("button"), { type: "button", className: "link", textContent: "Got it" });
    ok.addEventListener("click", async () => {
      state.wifiExplained = true;
      why.remove();
      await storage.set({ wifiExplained: true });
    });
    why.append(" ", ok);
    box.append(why);
  }
  box.hidden = false;
  if (p.kind === "pull" && outcome === "running") {
    el.getTeamLabel.textContent = `${(STEP_TEXT[p.step] || ["Getting latest changes"])[0]}...`;
  }
}

function onProgress(p) {
  if (!p || (p.kind !== "sync" && p.kind !== "pull")) return;
  if (!switchesWifi(p)) return;
  state.progress = p;
  renderSteps(p, "running");
}

// Called when a sync or pull answers. Leaves the finished list up, all ticked.
function finishSteps(kind, ok) {
  const p = state.progress;
  state.progress = null;
  if (!p || p.kind !== kind) return;
  renderSteps(p, ok ? "done" : "failed");
}

function clearSteps(kind) {
  if (state.progress && state.progress.kind === kind) state.progress = null;
  const box = stepsBox(kind);
  box.hidden = true;
  box.replaceChildren();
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

// ---------------------------------------------------------------- the open Blocks program
// The Hub's web page opens a Blocks program at
//   http://192.168.43.1:8080/?page=FtcBlocks.html?project=<name>&pop=true
// (or FtcBlocks.html?project=<name> on its own). editor_main.js, running in that
// editor, also reports whether the blocks are saved.

function programFromUrl(raw) {
  try {
    const url = new URL(raw);
    if (/^\/FtcBlocks\.html$/i.test(url.pathname)) return url.searchParams.get("project") || null;
    const page = url.searchParams.get("page") || "";
    const q = page.indexOf("?");
    if (q < 0 || !/^\/?FtcBlocks\.html$/i.test(page.slice(0, q))) return null;
    return new URLSearchParams(page.slice(q + 1)).get("project") || null;
  } catch (_) {
    return null;
  }
}

async function findEditor() {
  if (!ext.tabs || !ext.tabs.query) return null;
  let tabs = [];
  try {
    tabs = await ext.tabs.query({ url: HUB_URL + "/*" });
  } catch (_) {
    return null;
  }
  const found = tabs.map((tab) => ({ tab, program: programFromUrl(tab.url || "") }))
    .filter((c) => c.program);
  if (!found.length) return null;
  // The tab in front wins, then the one used most recently.
  found.sort((a, b) => (Number(b.tab.active) - Number(a.tab.active)) ||
    ((b.tab.lastAccessed || 0) - (a.tab.lastAccessed || 0)));
  const pick = found[0];
  let live = null;
  try {
    live = await ext.tabs.sendMessage(pick.tab.id, { type: "ftc-editor-state" });
  } catch (_) { /* the editor script is not there (yet) */ }
  return { program: (live && live.project) || pick.program, dirty: live ? live.dirty : null };
}

async function refreshEditor() {
  const before = state.editor;
  const now = await findEditor();
  state.editor = now;
  const programChanged = (before?.program ?? null) !== (now?.program ?? null);
  const justSaved = before?.dirty === true && now?.dirty === false;
  if (before === undefined || programChanged || justSaved) refreshHubStatus();
  renderScope();
}

async function refreshHubStatus() {
  const program = state.editor ? state.editor.program : null;
  const seq = ++state.hubStatusSeq;
  // Not gated on helperBusy: that flag can be a poll behind (it is still set just after a
  // sync), and a busy helper answers 409, which retries below.
  if (!state.token || !state.helperOnline || !state.hubReachable) {
    state.hubStatus = null;
    renderScope();
    return;
  }
  let res = null;
  try {
    res = await api("POST", "/hub-status", { blocksProgram: program }, 20000);
  } catch (_) { /* helper went away; the badges say so */ }
  if (seq !== state.hubStatusSeq) return;
  if (res && res.status === 409) {  // another check or a sync is running: try again soon
    setTimeout(() => { if (seq === state.hubStatusSeq) refreshHubStatus(); }, 1500);
    return;
  }
  if (res && res.data && res.data.code === "hub_stuck") {
    showMessage(el.resultMsg, describeError(res.status, res.data), "error");
  } else if (res && res.ok) {
    noteHubStuck(false);
  }
  state.hubStatus = res && res.ok ? res.data : null;
  state.hubStatusKey = program;
  if (res && res.ok && res.data.robot) setRobot(res.data.robot);
  renderScope();
}

// ---------------------------------------------------------------- robots

// Teams with more than one robot: each Hub's code goes in robots/<robot name>/.
function setRobot(robot) {
  const before = state.robot && state.robot.known ? state.robot.name : null;
  state.robot = robot;
  renderRobot();
  const now = robot && robot.known ? robot.name : null;
  if (before !== now && restoreTabOpen()) loadCommits();  // another robot: its own backups
}

// A Hub Salsanator hasn't seen, in a repo that already has robots: ask which robot it is.
function newHubNeeded() {
  return !!(state.robot && !state.robot.known && (state.robot.robots || []).length);
}

function robotName() {
  return state.robot && state.robot.known ? state.robot.name : null;
}

function renderRobot() {
  const r = state.robot;
  renderConnection();
  el.connStatus.title = r && r.known ? `This laptop is on ${r.name}'s Control Hub` : "";
  const ask = newHubNeeded();
  if (ask && el.newHubCard.hidden) {
    el.newHubText.textContent = "Salsanator hasn't backed up this Hub before. Is it on a new robot, " +
      "or did it replace the Hub on a robot you already have?";
    el.newRobotName.value = r.suggestedName || "";
    el.sameRobotSelect.textContent = "";
    for (const name of r.robots) {
      const opt = document.createElement("option");
      opt.value = opt.textContent = name;
      el.sameRobotSelect.appendChild(opt);
    }
    el.newHubMsg.hidden = true;
  }
  el.newHubCard.hidden = !ask;
  el.robotNameGroup.hidden = !(r && r.known);
  if (r && r.known) {
    el.robotFolderName.textContent = r.name;
    if (document.activeElement !== el.robotNameInput) el.robotNameInput.value = r.name;
  }
  updateControls();
}

async function assignHub(body) {
  state.robotBusy = true;
  updateControls();
  el.newHubMsg.hidden = true;
  let res = null;
  try {
    res = await api("POST", "/robots/assign", body, 30000);
  } catch (_) { /* below */ }
  state.robotBusy = false;
  if (res && res.ok) {
    log(body.newRobot ? `Added the robot ${res.data.robot}.` : `This Hub is now ${res.data.robot}'s.`);
    setRobot({ name: res.data.robot, known: true });
    refreshHubStatus();
  } else {
    showMessage(el.newHubMsg, res ? describeError(res.status, res.data) : "The helper is not reachable.", "error");
  }
  updateControls();
}

async function renameRobot() {
  const from = robotName();
  const to = el.robotNameInput.value.trim();
  if (!from || !to || to === from) return;
  state.robotBusy = true;
  updateControls();
  let res = null;
  try {
    res = await api("POST", "/robots/rename", { from, to }, 30000);
  } catch (_) { /* below */ }
  state.robotBusy = false;
  if (res && res.ok) {
    el.renameMsg.className = "saved-msg";
    el.renameMsg.textContent = `Renamed to ${res.data.robot}`;
    log(`Renamed the robot ${from} to ${res.data.robot}.`);
    setRobot({ name: res.data.robot, known: true });
  } else {
    el.renameMsg.className = "saved-msg rename-error";
    el.renameMsg.textContent = res ? describeError(res.status, res.data) : "The helper is not reachable.";
  }
  updateControls();
}

// The Hub's adb link got stuck (seen after the laptop's Wi-Fi switched away and back):
// only turning the Hub off and on fixes it, so the light at the top says so.
function noteHubStuck(stuck) {
  if (state.hubStuck === stuck) return;
  state.hubStuck = stuck;
  if (!stuck && el.resultMsg.textContent.startsWith("The Control Hub's connection is stuck")) {
    showMessage(el.resultMsg, "", "ok");
  }
  renderConnection();
}

function statusLine(node, name, info) {
  if (!info) {
    node.hidden = true;
    return;
  }
  node.hidden = false;
  let text;
  let kind;
  if (info.onHub === false) {
    text = `${name}: not on the Hub yet. Click Save OpMode.`;
    kind = "none";
  } else if (!info.lastBackup) {
    text = `${name}: never backed up`;
    kind = "none";
  } else if (info.matchesBackup) {
    text = `${name}: backed up ${formatTime(info.lastBackup.time)}`;
    kind = "same";
  } else {
    text = `${name}: changed since the backup on ${formatTime(info.lastBackup.time)}`;
    kind = "changed";
  }
  node.textContent = text;
  node.className = `prog-status ${kind}`;
}

// Heat level: how far the code on the Hub has got.
//   Mild         changes only on the robot (not backed up)
//   Hot          backed up on this laptop, not on GitHub yet
//   Ghost Pepper backed up on this laptop and on GitHub
function renderHeat(hs) {
  if (!hs) {
    el.heatMeter.hidden = true;
    return;
  }
  const parts = [hs.java, hs.blocks].filter((p) => p && p.onHub !== false);
  let level;
  let name;
  let text;
  if (parts.some((p) => !p.matchesBackup)) {
    level = "mild"; name = "Mild:"; text = "changes only on the robot. Back them up!";
  } else if (hs.github && hs.github.unpushed === 0) {
    level = "ghost"; name = "Ghost Pepper:"; text = "backed up here and on GitHub.";
  } else {
    level = "hot"; name = "Hot:"; text = "backed up on this laptop, not on GitHub yet.";
  }
  el.heatMeter.className = `heat heat-${level}`;
  el.heatName.textContent = name;
  el.heatText.textContent = text;
  el.heatMeter.hidden = false;
}

function renderScope() {
  const ed = state.editor;
  if (ed === undefined) return;
  el.scopeText.textContent = ed
    ? `Backing up: ${ed.program} + all Java`
    : "Backing up: all Java. To add a Blocks program, open it on the Hub first.";
  const hs = state.hubStatus && state.hubStatusKey === (ed ? ed.program : null) ? state.hubStatus : null;
  statusLine(el.blocksStatus, ed ? ed.program : "", hs && hs.blocks);
  statusLine(el.javaStatus, "All Java", hs && hs.java);
  renderHeat(hs);
  el.unsavedWarning.hidden = !(ed && ed.dirty === true);
  el.unsavedWarning.textContent = ed && ed.dirty === true
    ? `"${ed.program}" is not saved. Click Save OpMode in the Blocks editor first, ` +
      "or the backup gets the last saved version."
    : "";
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
    // Online, but set up for a different copy of the extension.
    else if (r.status === 403 && r.data.code === "not_paired") state.notPaired = true;
  } catch (_) { /* helper not running */ }
  state.setupNeeded = !!(s && s.setupNeeded);
  if (s && s.progress) onProgress(s.progress);
  if (s && (s.setupNeeded || state.token)) state.notPaired = false;
  if (s && !s.setupNeeded && !state.token) await tryPair();
  const wasOnline = state.helperOnline;
  const hubWas = state.hubReachable;
  state.helperOnline = !!s || state.notPaired;
  state.hubReachable = !!(s && s.hubReachable);
  state.helperBusy = !!(s && s.busy);

  if (!s) setBadge(el.helperBadge, "Offline", "offline");
  else if (s.busy) setBadge(el.helperBadge, "Busy", "busy");
  else setBadge(el.helperBadge, "Online", "online");
  setBadge(el.hubBadge, state.hubReachable ? "Reachable" : "Offline",
    state.hubReachable ? "online" : "offline");
  renderConnection();
  if (state.hubReachable && !hubWas) log("Target acquired: Control Hub.");
  // The laptop can join another robot's Hub Wi-Fi when Hubs are switched on and off.
  const seen = s && s.robot;
  const seenKey = seen ? JSON.stringify(seen) : null;
  const canAct = state.editor !== undefined && !!state.token;
  const seenChanged = seenKey !== state.lastSeenRobot;  // act once per change, not on every poll
  if (seen && canAct) state.lastSeenRobot = seenKey;
  if (seen && canAct && seenChanged &&
      (seen.known ? seen.name !== robotName() : robotName() !== null || !state.robot)) {
    if (seen.known) {
      if (robotName()) log(`Now connected to ${seen.name}'s Hub (was ${robotName()}).`);
      setRobot(seen);
    }
    refreshHubStatus();  // that robot's backup state, or new-Hub details
  }

  if (needsSetup() && !state.autoOpened) {
    // The very first time, go straight to the setup page instead of making them find the button.
    state.autoOpened = true;
    await storage.set({ setupOpened: true });
    openSetup();
  }
  if (s && wasOnline === false && restoreTabOpen()) loadCommits();
  if (state.editor !== undefined && state.hubReachable && (!hubWas || wasOnline !== true)) refreshHubStatus();
  try {
    if (s) await checkRecovery(s);
  } finally {
    polling = false;
    updateControls();
  }
}

function schedulePoll() {
  clearTimeout(pollTimer);
  const delay = (state.recovering || state.helperBusy || state.running) ? POLL_BUSY_MS : POLL_MS;
  pollTimer = setTimeout(async () => {
    await refreshStatus();
    await refreshEditor();
    schedulePoll();
  }, delay);
}

// ---------------------------------------------------------------- controls

function prefixState() {
  if (el.keepNamesCheck.checked) return { ok: true, prefix: "" };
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

function needsSetup() {
  if (state.helperOnline === null) return false;
  return state.setupNeeded || state.notPaired || !state.token;
}

function renderSetupCard() {
  const show = needsSetup();
  el.setupCard.hidden = !show;
  el.mainUi.hidden = show;
  if (!show) return;
  let title = "Let's get you set up.";
  let text = "About a minute: pick your robot code folder and Wi-Fi. No copying or pasting.";
  if (state.notPaired) {
    title = "Pair this browser.";
    text = "The helper is already set up, but not with this browser. The setup page shows how to pair it.";
  } else if (!state.helperOnline) {
    text = "First, the helper program has to be running on this laptop. The setup page shows how to start it.";
  }
  el.setupTitle.textContent = title;
  el.setupText.textContent = text;
}

function updateControls() {
  renderSetupCard();
  const tokenSet = state.token.length > 0;
  const online = state.helperOnline === true;
  const opBusy = !!(state.running || state.recovering || state.helperBusy);
  const noteOk = el.noteInput.value.trim().length > 0;

  el.syncBtn.disabled = !noteOk || opBusy || !tokenSet || !online || state.setupNeeded || newHubNeeded();
  el.syncAllBtn.disabled = opBusy || !tokenSet || !online || state.setupNeeded || newHubNeeded();
  const robotOpBusy = opBusy || state.robotBusy || !tokenSet || !online;
  el.newRobotBtn.disabled = robotOpBusy || !el.newRobotName.value.trim();
  el.sameRobotBtn.disabled = robotOpBusy;
  el.sameRobotGroup.hidden = !(state.robot && (state.robot.robots || []).length);
  el.renameRobotBtn.disabled = robotOpBusy || !robotName() ||
    !el.robotNameInput.value.trim() || el.robotNameInput.value.trim() === robotName();
  el.syncAllGoBtn.disabled = el.syncBtn.disabled;
  let hint = "";
  if (state.helperOnline === false) hint = "Start the helper on this laptop: double-click start-helper in the tool's folder.";
  else if (!tokenSet || state.setupNeeded) hint = "Finish setup first.";
  else if (state.running === "sync" || state.recovering?.kind === "sync") hint = "Backing up...";
  else if (opBusy) hint = "Waiting for the helper to finish.";
  else if (!state.hubReachable && state.helperOnline) hint = "Connect this laptop to the robot's Wi-Fi.";
  else if (newHubNeeded()) hint = "First tell Salsanator which robot this Hub is, above.";
  else if (!noteOk) hint = "Type what you changed, then click Back Up.";
  el.syncHint.textContent = hint;

  const prefix = prefixState();
  el.prefixError.hidden = prefix.ok;
  el.prefixError.textContent = prefix.ok ? "" : prefix.msg;

  el.prefixGroup.hidden = el.keepNamesCheck.checked;
  el.restoreBtnLabel.textContent = el.keepNamesCheck.checked
    ? "Restore with original names" : "Restore as a copy";
  const picked = pickedFiles().length;
  el.selectAllBtn.hidden = state.commitFiles.length === 0;
  el.selectAllBtn.textContent = picked === state.commitFiles.length && picked > 0 ? "Select none" : "Select all";
  el.fileCount.textContent = state.commitFiles.length
    ? `${picked} of ${state.commitFiles.length} picked` : "";
  el.restoreBtn.disabled = !el.commitSelect.value || picked === 0 || !prefix.ok ||
    opBusy || !tokenSet || !online || !el.restoreConfirm.hidden;
  el.restoreConfirmBtn.disabled = opBusy || !tokenSet || !online;
  el.getTeamBtn.disabled = opBusy || !tokenSet || !online || !el.pullConfirm.hidden;
}

// ---------------------------------------------------------------- settings

let savedTimer = null;
function flashSaved() {
  el.settingsSaved.textContent = "Saved";
  clearTimeout(savedTimer);
  savedTimer = setTimeout(() => { el.settingsSaved.textContent = ""; }, 2000);
}

async function saveSettings() {
  state.token = el.tokenInput.value.trim();
  if (state.token) state.notPaired = false;  // a pasted token: the next request tells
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
    statusDraft: getStatus(),
    pushChecked: el.pushCheck.checked,
  });
}

async function clearNoteDraft() {
  el.noteInput.value = "";
  setStatus("tested on bot");
  await storage.remove(["noteDraft", "statusDraft"]);
  updateControls();
}

// ---------------------------------------------------------------- sync

async function runOperation(kind, path, payload) {
  const button = kind === "sync" ? el.syncBtn : el.restoreBtn;
  state.running = kind;
  if (kind === "sync") clearSteps("sync");
  setTimeout(refreshStatus, 400);  // pick up the live steps without waiting for the next poll
  setSpinner(button, true);
  renderConnection();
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

// "Back up all Blocks programs" (More options): every Blocks program on the Hub, not just the
// open one, so teammates' unfinished programs too. Say so, and let them confirm.
function askSyncAll() {
  const note = el.noteInput.value.trim();
  el.syncAllConfirmText.textContent = note
    ? `This backs up every Blocks program on the Hub, even teammates' unfinished ones, plus all ` +
      `Java, with your note "${note}" and "${STATUS_LABELS[getStatus()] || getStatus()}".`
    : "First type what you changed in the note box above (like \"Start of season\"), then come back here.";
  el.syncAllGoBtn.hidden = !note;
  el.syncAllConfirm.hidden = false;
}

function hideSyncAll() {
  el.syncAllConfirm.hidden = true;
}

async function doSyncAll() {
  hideSyncAll();
  await doSync(true);
}

async function doSync(all = false) {
  const note = el.noteInput.value.trim();
  if (!note) return;  // the button is disabled anyway
  await refreshEditor();
  const program = state.editor ? state.editor.program : null;
  const what = all ? "all Blocks programs + " : program ? program + " + " : "";
  log(`Starting sync of ${what}all Java: ${note} - ${getStatus()}`);
  el.resultMsg.hidden = true;
  if (state.editor && state.editor.dirty === true) {
    log(`Note: ${program} has unsaved changes in the Blocks editor; they are not in this backup.`);
  }
  const res = await runOperation("sync", "/sync", {
    note,
    robot: robotName() || undefined,  // the helper stops if the laptop is on another robot's Hub now
    // Left out, the helper backs up every Blocks program.
    blocksPrograms: all ? undefined : program ? [program] : [],
    status: getStatus(),
    push: el.pushCheck.checked,
    hubSsid: el.hubSsidInput.value.trim(),
    internetSsid: el.internetSsidInput.value.trim(),
    autoWifi: el.autoWifiCheck.checked,
  });
  if (res && res.ok) {
    await clearNoteDraft();
    if (res.data.robot) setRobot({ name: res.data.robot, known: true });
    if (restoreTabOpen()) loadCommits();
    refreshHubStatus();
  } else if (res && res.data && res.data.code === "wrong_robot") {
    setRobot({ name: res.data.robot, known: true });
    refreshHubStatus();
  } else if (res && res.data && res.data.code === "new_hub") {
    setRobot({ name: null, known: false, suggestedName: res.data.suggestedName, robots: res.data.robots || [] });
  }
}

// ---------------------------------------------------------------- restore

// The backup list and its files are the connected robot's, once the popup knows it.
function robotQuery(name = robotName()) {
  return name ? `?robot=${encodeURIComponent(name)}` : "";
}

async function loadCommits() {
  const previous = el.commitSelect.value;
  let res;
  try {
    state.commitsRobot = robotName();
    res = await api("GET", "/commits" + robotQuery(), undefined, 10000);
  } catch (_) {
    log("Failed to load commits: the helper is not reachable.");
    return;
  }
  if (!res.ok) {
    log(`Failed to load commits: ${describeError(res.status, res.data)}`);
    return;
  }
  const commits = res.data.commits || [];
  state.commits = commits;
  el.commitSelect.textContent = "";
  const first = document.createElement("option");
  first.value = "";
  first.textContent = commits.length ? "Pick a backup..." : "Nothing backed up yet";
  el.commitSelect.appendChild(first);
  for (const c of commits) {
    const opt = document.createElement("option");
    opt.value = c.hash;
    const when = c.time ? formatTime(c.time) : c.hash;
    const who = c.author ? ` by ${c.author}` : "";
    opt.textContent = `${when}${who} - ${friendlyMessage(c.message)}`;
    el.commitSelect.appendChild(opt);
  }
  if (previous && commits.some((c) => c.hash === previous)) {
    el.commitSelect.value = previous;
  } else if (previous) {
    onCommitPicked();
  }
  updateControls();
}

// "Get latest changes from GitHub": fetch what other laptops pushed, so the list has it.
// Uses the same Wi-Fi switching as pushes when "Switch Wi-Fi automatically" is ticked.
// Without it the laptop needs internet now, so say so first and let them confirm.
function askGetLatest() {
  el.pullMsg.hidden = true;
  if (el.autoWifiCheck.checked) return getTeammatesBackups();
  el.pullConfirmText.textContent = state.hubReachable
    ? "You're on the robot's Wi-Fi, which has no internet, and Switch Wi-Fi automatically is off. " +
      "Join your internet Wi-Fi first, or tick Switch Wi-Fi automatically under More options."
    : "Switch Wi-Fi automatically is off, so this laptop must be on Wi-Fi with internet now " +
      "(not the robot's). Tick it under More options to have Salsanator switch for you.";
  el.pullConfirm.hidden = false;
  updateControls();
}

function hidePullConfirm() {
  el.pullConfirm.hidden = true;
  updateControls();
}

async function getTeammatesBackups() {
  el.pullConfirm.hidden = true;
  const autoWifi = el.autoWifiCheck.checked;
  state.running = "pull";
  el.getTeamLabel.textContent = "Getting latest changes...";
  setSpinner(el.getTeamBtn, true);
  el.pullMsg.hidden = true;
  clearSteps("pull");
  setTimeout(refreshStatus, 400);
  renderConnection();
  updateControls();
  log("Getting the latest changes from GitHub...");
  try {
    const res = await api("POST", "/pull", {
      hubSsid: el.hubSsidInput.value.trim(),
      internetSsid: el.internetSsidInput.value.trim(),
      autoWifi,
    });
    finishSteps("pull", res.ok && res.data.success);
    if (res.ok && res.data.success) {
      const n = res.data.newBackups || 0;
      const text = n ? `Got ${plural(n, "new backup")} from GitHub.` : "Up to date: no new backups on GitHub.";
      showMessage(el.pullMsg, text, "ok");
      log(text);
      await loadCommits();
    } else {
      let why = describeError(res.status, res.data);
      if (/resolve host|unable to access|could not connect|network is unreachable/i.test(why)) {
        why = "No internet. Join a Wi-Fi network with internet" +
          (autoWifi ? "" : ", or tick Switch Wi-Fi automatically under More options") + ". " + why;
      }
      showMessage(el.pullMsg, `Couldn't get the latest changes: ${why}`, "error");
      log(`Get latest changes failed: ${why}`);
    }
  } catch (_) {
    log("Could not reach the helper. Is it running?");
  } finally {
    state.running = null;
    el.getTeamLabel.textContent = "Get latest changes from GitHub";
    setSpinner(el.getTeamBtn, false);
    updateControls();
    refreshStatus();
  }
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
    empty.textContent = "This version has no Blocks or Java files to restore.";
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
      box.checked = !!(state.editor && f.path === `blocks/${state.editor.program}.blk`);
      box.addEventListener("change", () => { hideConfirm(); updateControls(); });
      label.append(box, document.createTextNode(displayName(f.path)));
      el.fileList.appendChild(label);
    }
  }
  // The open program is ticked already; scroll the list so the student can see it.
  const ticked = el.fileList.querySelector("input:checked");
  if (ticked) {
    const label = ticked.closest("label");
    el.fileList.scrollTop = label.offsetTop - el.fileList.clientHeight / 2;
  }
}

async function onCommitPicked() {
  hideConfirm();
  el.restoreHint.hidden = true;
  const hash = el.commitSelect.value;
  state.commitFiles = [];
  const seq = ++state.filesLoadSeq;
  if (!hash) {
    showCommitDetail(null);
    el.fileList.innerHTML = '<div class="muted">Pick a backup first.</div>';
    updateControls();
    return;
  }
  const commit = state.commits.find((c) => c.hash === hash);
  showCommitDetail(commit);
  el.restorePrefixInput.value = commit && commit.time ? datePrefix(commit.time) : `Restored_${hash}`;
  el.fileList.innerHTML = '<div class="muted">Loading files...</div>';
  updateControls();
  let res;
  try {
    res = await api("GET", `/commits/${encodeURIComponent(hash)}/files${robotQuery(state.commitsRobot)}`, undefined, 10000);
  } catch (_) {
    res = null;
  }
  if (seq !== state.filesLoadSeq) return;  // the student picked another commit meanwhile
  if (!res || !res.ok) {
    const why = res ? describeError(res.status, res.data) : "the helper is not reachable";
    el.fileList.innerHTML = '<div class="muted">Could not load files.</div>';
    log(`Failed to load files for ${commitLabel(hash)}: ${why}`);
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
  const join = (name) => (prefix.prefix ? `${prefix.prefix}_${name}` : name);
  const names = files.slice(0, 4).map((p) => join(p.split("/").pop()));
  const more = files.length > 4 ? `, and ${files.length - 4} more` : "";
  const when = commitLabel(el.commitSelect.value);
  const hub = robotName() ? `${robotName()}'s Hub` : "the Hub";
  el.restoreConfirmText.textContent = prefix.prefix
    ? `Put ${names.join(", ")}${more} from ${when} on ${hub}? ` +
      "Your current programs stay as they are."
    : `Put ${names.join(", ")}${more} from ${when} on ${hub} with the original names? ` +
      "Nothing on the Hub is replaced: if a name is already there, nothing is copied.";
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
  const newName = el.keepNamesCheck.checked ? "" : el.restorePrefixInput.value.trim();
  log(`Restoring ${plural(files.length, "file")} from ${commitLabel(commitHash)} ` +
    (newName ? `with prefix ${prefix.prefix}...` : "with their original names..."));
  const res = await runOperation("restore", "/restore", {
    commitHash,
    newName,
    files,
    robot: state.commitsRobot || undefined,  // the robot whose backup was picked
    hubSsid: el.hubSsidInput.value.trim(),
    autoWifi: el.autoWifiCheck.checked,
  });
  if (res && res.data && res.data.code === "wrong_robot") setRobot({ name: res.data.robot, known: true });
}

// ---------------------------------------------------------------- wiring

el.openHubBtn.addEventListener("click", () => {
  if (ext.tabs && ext.tabs.create) ext.tabs.create({ url: HUB_URL });
  else window.open(HUB_URL, "_blank");
});

el.tokenInput.addEventListener("input", saveSettings);
el.startSetupBtn.addEventListener("click", openSetup);
el.changeSetupBtn.addEventListener("click", openSetup);
el.tokenShowBtn.addEventListener("click", () => {
  const show = el.tokenInput.type === "password";
  el.tokenInput.type = show ? "text" : "password";
  el.tokenShowBtn.textContent = show ? "Hide" : "Show";
  el.tokenShowBtn.setAttribute("aria-pressed", String(show));
});
// No Save button: Wi-Fi names save on every keystroke, like the token.
el.hubSsidInput.addEventListener("input", saveSettings);
el.internetSsidInput.addEventListener("input", saveSettings);
el.autoWifiCheck.addEventListener("change", saveSettings);

el.noteInput.addEventListener("input", () => { updateControls(); saveDraft(); });
el.noteInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !el.syncBtn.disabled) doSync();
});
el.statusChips.addEventListener("change", saveDraft);
el.pushCheck.addEventListener("change", async () => { await saveDraft(); flashSaved(); });
el.syncBtn.addEventListener("click", () => doSync());
el.syncAllBtn.addEventListener("click", askSyncAll);
el.newRobotName.addEventListener("input", updateControls);
el.newRobotBtn.addEventListener("click", () => assignHub({ newRobot: el.newRobotName.value.trim() }));
el.sameRobotBtn.addEventListener("click", () => assignHub({ robot: el.sameRobotSelect.value }));
el.robotNameInput.addEventListener("input", () => { el.renameMsg.textContent = ""; updateControls(); });
el.robotNameInput.addEventListener("keydown", (e) => { if (e.key === "Enter") renameRobot(); });
el.renameRobotBtn.addEventListener("click", renameRobot);
el.syncAllGoBtn.addEventListener("click", doSyncAll);
el.syncAllCancelBtn.addEventListener("click", hideSyncAll);

// ---------------------------------------------------------------- tabs
// Back up and Get old code back each show only their own fields.

function restoreTabOpen() {
  return !el.restorePanel.hidden;
}

function showTab(name, focus = false) {
  const restore = name === "restore";
  const wasRestore = restoreTabOpen();
  el.tabBackup.setAttribute("aria-selected", String(!restore));
  el.tabRestore.setAttribute("aria-selected", String(restore));
  el.tabBackup.tabIndex = restore ? -1 : 0;
  el.tabRestore.tabIndex = restore ? 0 : -1;
  el.backupPanel.hidden = restore;
  el.restorePanel.hidden = !restore;
  if (focus) (restore ? el.tabRestore : el.tabBackup).focus();
  if (restore && !wasRestore) loadCommits();
}

el.tabBackup.addEventListener("click", () => showTab("backup"));
el.tabRestore.addEventListener("click", () => showTab("restore"));
for (const tab of [el.tabBackup, el.tabRestore]) {
  tab.addEventListener("keydown", (e) => {
    if (["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) {
      e.preventDefault();
      const toRestore = e.key === "End" || (e.key !== "Home" && tab === el.tabBackup);
      showTab(toRestore ? "restore" : "backup", true);
    }
  });
}

el.commitSelect.addEventListener("change", onCommitPicked);
el.getTeamBtn.addEventListener("click", askGetLatest);
el.pullGoBtn.addEventListener("click", getTeammatesBackups);
el.pullCancelBtn.addEventListener("click", hidePullConfirm);
el.restorePrefixInput.addEventListener("input", () => { hideConfirm(); updateControls(); });
el.keepNamesCheck.addEventListener("change", () => { hideConfirm(); updateControls(); });
el.selectAllBtn.addEventListener("click", () => {
  const boxes = [...el.fileList.querySelectorAll("input[type=checkbox]")];
  const all = boxes.length > 0 && boxes.every((b) => b.checked);
  for (const b of boxes) b.checked = !all;
  hideConfirm();
  updateControls();
});
el.restoreBtn.addEventListener("click", askRestoreConfirm);
el.restoreConfirmBtn.addEventListener("click", doRestore);
el.restoreCancelBtn.addEventListener("click", () => { hideConfirm(); updateControls(); });

async function init() {
  const cfg = await storage.get([
    "helperToken", "hubSsid", "internetSsid", "autoWifi",
    "noteDraft", "statusDraft", "pushChecked", "pendingOp", "setupOpened", "wifiExplained",
  ]);
  state.autoOpened = !!cfg.setupOpened;
  state.wifiExplained = !!cfg.wifiExplained;
  // Storage answers after the popup is drawn, so a student (or a test) may already have
  // typed a token or a note. Keep what they typed; the input handlers saved it already.
  state.token = el.tokenInput.value.trim() || (cfg.helperToken || "").trim();
  el.tokenInput.value = state.token;
  if (cfg.hubSsid) el.hubSsidInput.value = cfg.hubSsid;
  if (cfg.internetSsid) el.internetSsidInput.value = cfg.internetSsid;
  if (typeof cfg.autoWifi === "boolean") el.autoWifiCheck.checked = cfg.autoWifi;
  if (typeof cfg.noteDraft === "string" && !el.noteInput.value) el.noteInput.value = cfg.noteDraft;
  if (cfg.statusDraft) setStatus(cfg.statusDraft);
  if (typeof cfg.pushChecked === "boolean") el.pushCheck.checked = cfg.pushChecked;
  // The popup opens on Back up, unless a restore was running when it closed.
  if (cfg.pendingOp && cfg.pendingOp.kind === "restore") showTab("restore");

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
  await refreshEditor();
  schedulePoll();
}

init();
