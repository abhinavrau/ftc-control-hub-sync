"use strict";

// First-run setup. The popup opens it by itself the first time it finds the helper
// not set up, and from its "Start setup" and "Change robot code folder" buttons. It asks only
// what the student knows (robot code folder, Wi-Fi names, GitHub), and the helper
// makes and hands back the token, so nobody copies or pastes one.

const HELPER_URL = "http://127.0.0.1:47821";
const RETRY_MS = 2000;

const ext = globalThis.browser ?? globalThis.chrome;
const storage = ext.storage.local;
const $ = (id) => document.getElementById(id);

const state = { token: "", info: null, retry: null, stored: {} };

async function api(method, path, body) {
  const headers = {};
  if (state.token) headers["X-FTC-Token"] = state.token;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const res = await fetch(HELPER_URL + path, {
    method, headers, cache: "no-store",
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  let data = {};
  try { data = (await res.json()) || {}; } catch (_) { /* empty body */ }
  return { ok: res.ok, status: res.status, data };
}

function show(id) {
  for (const s of ["offlineCard", "notPairedCard", "setupForm", "doneCard"]) $(s).hidden = s !== id;
}

function isWindows() { return /Win/i.test(navigator.platform || navigator.userAgent); }

function isMac() { return /Mac/i.test(navigator.platform || navigator.userAgent); }

function fillStartSteps() {
  const steps = [
    "If you ran Salsanator's setup and said yes to starting the helper at login, log out and back in (or restart the laptop).",
    isWindows() ? "Otherwise double-click start-helper.cmd in the Salsanator folder and leave its window open."
      : isMac() ? "Otherwise double-click start-helper.command in the Salsanator folder and leave its window open."
        : "Otherwise run this in a terminal in the Salsanator folder, and leave the window open:",
  ];
  $("startSteps").replaceChildren(...steps.map((t) => Object.assign(document.createElement("li"), { textContent: t })));
  const start = isWindows() ? "start-helper.cmd" : "bash start-helper.sh";
  $("startCmd").textContent = start;
  // Stop a helper that starts at login first (it has no window), then start one that pairs.
  $("pairCmd").textContent = isWindows() ? `${start} --pair`
    : isMac() ? "launchctl bootout gui/$(id -u)/org.ftc.controlhubsync.helper; bash start-helper.sh --pair"
      : "systemctl --user stop ftc-control-hub-sync; bash start-helper.sh --pair";
}

function retryLater(ms = RETRY_MS) {
  clearTimeout(state.retry);
  state.retry = setTimeout(check, ms);
}

// Where are we? Helper off, another extension paired, needs setup, or already set up.
async function check() {
  let r;
  try {
    r = await api("GET", "/status");
  } catch (_) {
    show("offlineCard");
    return retryLater();
  }
  if (r.status === 403 && r.data.code === "not_paired") {
    show("notPairedCard");
    return retryLater(3000);
  }
  if (!r.ok) {
    show("offlineCard");
    return retryLater();
  }
  if (!r.data.setupNeeded && !state.token) await pair();
  if (!r.data.setupNeeded && !state.token && !r.data.pairing) {
    // Set up for another copy of the extension (or by hand), and not in pairing mode.
    show("notPairedCard");
    return retryLater(3000);
  }
  await loadForm();
}

// The helper hands the token back to the copy of the extension that set it up.
async function pair() {
  const p = await api("POST", "/pair", {});
  if (p.ok && p.data.token) {
    state.token = p.data.token;
    await storage.set({ helperToken: state.token });
  }
}

// ---------------------------------------------------------------- the form

function repoOption(repo) {
  const label = document.createElement("label");
  label.className = "repo";
  const input = Object.assign(document.createElement("input"), { type: "radio", name: "repo", value: repo.path });
  input.dataset.remote = repo.remote || "";
  const text = document.createElement("div");
  const name = Object.assign(document.createElement("span"), { className: "repo-name", textContent: repo.name });
  text.append(name);
  if (repo.robot) text.append(Object.assign(document.createElement("span"), { className: "repo-tag", textContent: "looks like robot code" }));
  const where = repo.remote ? `${repo.remote.replace(/^https:\/\/|^git@|\.git$/g, "")}  ·  ${repo.path}` : repo.path;
  text.append(Object.assign(document.createElement("div"), { className: "repo-where", textContent: where }));
  label.append(input, text);
  return label;
}

function addCheck(list, ok, text) {
  list.append(Object.assign(document.createElement("li"), { className: ok ? "ok" : "warn", textContent: text }));
}

function installHint(tool) {
  if (isWindows()) return tool === "adb" ? "winget install Google.PlatformTools" : "winget install Git.Git";
  if (/Mac/i.test(navigator.platform)) return tool === "adb" ? "brew install android-platform-tools" : "xcode-select --install";
  return tool === "adb" ? "sudo dnf install android-tools" : "sudo dnf install git";
}

function renderChecks(info) {
  const list = $("checks");
  list.replaceChildren();
  if (info.git.found) {
    addCheck(list, true, "Git is installed.");
    if (info.git.userName) addCheck(list, true, `Backups will say they're by ${info.git.userName}.`);
    else addCheck(list, false, "Git doesn't know your name, so backups would show \"unknown\". Run: " +
      'git config --global user.name "Your Name"');
  } else {
    addCheck(list, false, `Git isn't installed. Install it (${installHint("git")}), then reload this page.`);
  }
  if (info.adb.found) addCheck(list, true, "adb is installed, so the helper can reach the robot.");
  else addCheck(list, false, `adb isn't installed, so the helper can't reach the robot yet. Install it (${installHint("adb")}), then restart the helper.`);
}

function pickedRepo() {
  const r = document.querySelector('input[name="repo"]:checked');
  return r ? r.value : "";
}

function onRepoChange() {
  const v = pickedRepo();
  $("repoPathInput").hidden = v !== "__path";
  $("cloneBox").hidden = v !== "__clone";
  if (v === "__path") $("repoPathInput").focus();
  if (v === "__clone") $("cloneUrlInput").focus();
  if (!state.pushTouched) {
    const picked = document.querySelector('input[name="repo"]:checked');
    $("pushCheck").checked = v === "__clone" || !!(picked && picked.dataset.remote);
  }
}

// Robot Wi-Fi names: FTC-..., ...-RC, Wi-Fi Direct, or a team number first (17346-CH-G).
const HUB_SSID_RE = /^FTC-|-RC$|^DIRECT-|^\d{3,6}-/i;

async function loadForm() {
  let r = await api("GET", "/setup");
  if (r.status === 401) {  // a stale token from an earlier setup
    state.token = "";
    await pair();
    if (!state.token) { show("notPairedCard"); return retryLater(3000); }
    r = await api("GET", "/setup");
  }
  if (!r.ok) {
    $("setupError").textContent = r.data.error || `The helper said HTTP ${r.status}.`;
    $("setupError").hidden = false;
  }
  const info = r.ok ? r.data : { repos: [], git: { found: true }, adb: { found: true } };
  state.info = info;
  const s = state.stored;

  const list = $("repoList");
  list.replaceChildren(...(info.repos || []).map(repoOption));
  const current = info.codeRepoPath || "";
  const match = [...list.querySelectorAll("input")].find((i) => i.value === current);
  if (match) match.checked = true;
  else if (current) {
    document.querySelector('input[value="__path"]').checked = true;
    $("repoPathInput").value = current;
  } else {
    const first = list.querySelector("input");
    (first || document.querySelector(`input[value="${(info.repos || []).length ? "__path" : "__clone"}"]`)).checked = true;
  }
  $("cloneParent").textContent = info.cloneParent || "";
  renderChecks(info);

  $("hubSsidInput").value = s.hubSsid || info.hubSsid || "";
  $("internetSsidInput").value = s.internetSsid || info.internetSsid || "";
  const now = info.wifiNow;
  $("wifiNow").hidden = !now;
  $("useHubNowBtn").hidden = !now;
  $("useNetNowBtn").hidden = !now;
  if (now) {
    $("wifiNowName").textContent = now;
    const box = HUB_SSID_RE.test(now) ? $("hubSsidInput") : $("internetSsidInput");
    if (!box.value) box.value = now;
  }
  const mac = info.platform === "darwin";
  const saved = info.wifiPasswordSaved || {};
  for (const [id, which] of [["hubPasswordInput", "hub"], ["internetPasswordInput", "internet"]]) {
    $(id).hidden = !mac;
    $(id).value = "";
    if (saved[which]) $(id).placeholder = "Password saved (type to change)";
  }
  $("macPasswordNote").hidden = !mac;
  $("autoWifiCheck").checked = typeof s.autoWifi === "boolean" ? s.autoWifi
    : (info.configured ? !!info.autoWifi : true);
  if (typeof s.pushChecked === "boolean") { $("pushCheck").checked = s.pushChecked; state.pushTouched = true; }
  onRepoChange();
  $("finishBtn").querySelector(".label").textContent = info.configured ? "Save" : "Finish setup";
  show("setupForm");
}

async function finish(e) {
  e.preventDefault();
  const err = $("setupError");
  err.hidden = true;
  const v = pickedRepo();
  const body = {
    hubSsid: $("hubSsidInput").value.trim(),
    internetSsid: $("internetSsidInput").value.trim(),
    autoWifi: $("autoWifiCheck").checked,
    autoPush: $("pushCheck").checked,
  };
  if (!$("hubPasswordInput").hidden) {
    body.hubWifiPassword = $("hubPasswordInput").value;
    body.internetWifiPassword = $("internetPasswordInput").value;
  }
  if (v === "__clone") body.cloneUrl = $("cloneUrlInput").value.trim();
  else if (v === "__path") body.codeRepoPath = $("repoPathInput").value.trim();
  else body.codeRepoPath = v;
  if (!body.cloneUrl && !body.codeRepoPath) {
    err.textContent = v === "__clone" ? "Paste your team's GitHub link first." : "Pick or type the folder with your robot code.";
    err.hidden = false;
    return;
  }
  const btn = $("finishBtn");
  btn.disabled = true;
  btn.querySelector(".spinner").hidden = false;
  if (body.cloneUrl) btn.querySelector(".label").textContent = "Downloading your robot code...";
  let r;
  try {
    r = await api("POST", "/setup", body);
  } catch (_) {
    r = { ok: false, status: 0, data: { error: "The helper stopped answering. Is it still running?" } };
  }
  btn.disabled = false;
  btn.querySelector(".spinner").hidden = true;
  btn.querySelector(".label").textContent = state.info && state.info.configured ? "Save" : "Finish setup";
  if (!r.ok || !r.data.token) {
    err.textContent = r.data.error || `Setup failed (HTTP ${r.status}).`;
    err.hidden = false;
    return;
  }
  state.token = r.data.token;
  await storage.set({
    helperToken: state.token,
    hubSsid: body.hubSsid,
    internetSsid: body.internetSsid,
    autoWifi: body.autoWifi,
    pushChecked: body.autoPush,
  });
  $("doneText").textContent = `Backups go to ${r.data.codeRepoPath}.`;
  show("doneCard");
}

$("setupForm").addEventListener("submit", finish);
$("setupForm").addEventListener("change", (e) => {
  if (e.target.name === "repo") onRepoChange();
  if (e.target.id === "pushCheck") state.pushTouched = true;
});
$("useHubNowBtn").addEventListener("click", () => { $("hubSsidInput").value = state.info.wifiNow || ""; });
$("useNetNowBtn").addEventListener("click", () => { $("internetSsidInput").value = state.info.wifiNow || ""; });
$("copyCmdBtn").addEventListener("click", async () => {
  try { await navigator.clipboard.writeText($("startCmd").textContent); $("copyCmdBtn").textContent = "Copied"; } catch (_) { /* no clipboard */ }
});
$("closeBtn").addEventListener("click", async () => {
  const tab = await ext.tabs.getCurrent();
  if (tab) ext.tabs.remove(tab.id); else window.close();
});

(async () => {
  fillStartSteps();
  state.stored = await storage.get(["helperToken", "hubSsid", "internetSsid", "autoWifi", "pushChecked"]);
  state.token = (state.stored.helperToken || "").trim();
  await check();
})();
