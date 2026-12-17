# Firefox manual check (about 10 minutes)

Playwright cannot drive extension popups in Firefox, so this pass is by hand.
Run it after any change to `extension/` and before a competition.

Setup: Firefox 140 or newer, the helper running (`python3 scripts/local_helper.py`)
against a throwaway robot repo, and a Hub (or the laptop on the Hub's Wi-Fi).

1. `about:debugging#/runtime/this-firefox` > **Load Temporary Add-on** >
   `extension/manifest.json`. No warnings appear on that page.
2. `about:addons` > the extension > **Permissions**: access to
   `127.0.0.1:47821` and `192.168.43.1:8080` is granted. If the Hub one is
   off, turn it on (Firefox may leave it to you).
3. Open the popup. Helper shows **Online**, and "Token not set" shows with
   Settings expanded.
4. Paste the token. The warning goes away. Close and reopen: the token is still there.
5. Open a Blocks program in the Hub's Blocks editor. The popup says "Will back
   up: <program> (Blocks) + all Java". Move a block without saving: an orange
   "Not saved" label shows by the editor's Save button and the popup warns.
   Save: both go away. Type a note, sync. The log shows "Sync complete at ..."
   (or "Nothing changed since the last backup"), and the status lines say
   "same as backup from <date>".
6. Type a note, sync, and click into the page behind the popup straight away
   so the popup closes. Reopen it: a spinner shows, then "Result of the sync
   started before the popup closed".
7. Restore drawer: versions are listed by date, and the prefix defaults to a
   date like `Dec16_743pm`. Pick one, tick one file, Restore. An inline Confirm
   row appears (no browser dialog). Confirm. The log names the restored file.
8. Restore the same file again: the log says the name already exists on the Hub.
   Tick **Keep original names** and restore a file that is on the Hub: nothing
   is copied and the log says it never replaces a program.
9. Settings: change the token to a wrong value, sync: "Token mismatch".
10. **Open Hub Web** opens `http://192.168.43.1:8080` in a new tab.

Record the Firefox version and the result in the PR or the real-Hub session notes.
