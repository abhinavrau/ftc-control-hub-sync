# Firefox manual check (about 10 minutes)

Playwright cannot drive extension popups in Firefox, so this pass is by hand.
Run it after any change to `extension/` and before a competition.

Setup: Firefox 140 or newer, the helper running (`python3 scripts/local_helper.py`)
against a throwaway robot repo, and a Hub (or the laptop on the Hub's Wi-Fi).

1. `about:debugging#/runtime/this-firefox` > **Load Temporary Add-on** >
   `extension/manifest.json`. No warnings appear on that page.
2. `about:addons` > the extension > **Permissions**: access to
   `127.0.0.1:47821` is granted without you turning it on.
3. Open the popup. Helper shows **Online**, and "Token not set" shows with
   Settings expanded.
4. Paste the token. The warning goes away. Close and reopen: the token is still there.
5. Type a note, sync. The log shows "Sync complete. Commit ..." (or "No changes
   on the Hub").
6. Type a note, sync, and click into the page behind the popup straight away
   so the popup closes. Reopen it: a spinner shows, then "Result of the sync
   started before the popup closed".
7. Restore drawer: pick a commit, tick one file, Restore. An inline Confirm
   row appears (no browser dialog). Confirm. The log names the restored file.
8. Restore the same file again: the log says the name already exists on the Hub.
9. Settings: change the token to a wrong value, sync: "Token mismatch".
10. **Open Hub Web** opens `http://192.168.43.1:8080` in a new tab.

Record the Firefox version and the result in the PR or the real-Hub session notes.
