# Firefox manual check (about 10 minutes)

Playwright cannot drive extension popups in Firefox, so this pass is by hand.
Run it after any change to `extension/` and before a competition.

Setup: Firefox 140 or newer, the helper running (`bash start-helper.sh`, or double-click `start-helper.command` / `start-helper.cmd`)
against a throwaway robot repo, and a Hub (or the laptop on the Hub's Wi-Fi).

1. `about:debugging#/runtime/this-firefox` > **Load Temporary Add-on** >
   `extension/manifest.json`. No warnings appear on that page.
2. `about:addons` > the extension > **Permissions**: access to
   `127.0.0.1:47821` and `192.168.43.1:8080` is granted. If the Hub one is
   off, turn it on (Firefox may leave it to you).
3. Start the helper with no `helper_token` in `config.local.json` (or no file
   at all). Open the popup: it shows **Let's get you set up** and opens the
   **Set up Salsanator** tab by itself. The robot repo is listed, Git and adb
   show as installed, and the current Wi-Fi name is shown.
4. Click **Finish setup**: **Mission complete.** `config.local.json` now has a
   token and `allowed_origins` holding this add-on's `moz-extension://` origin
   (this checks Firefox sends `Origin` on POST). Reopen the popup: no setup
   card, and the token is filled in under **More options**. Clear it there,
   close and reopen: the popup gets it back from the helper by itself.
5. Open a Blocks program in the Hub's Blocks editor. The popup says "Backing
   up: <program> + all Java". Move a block without saving: an orange
   "Not saved" label shows by the editor's Save button and the popup warns.
   Save: both go away. Type a note, click **Back Up**. A green box says
   "Backed up at ..." (or "Already backed up"), and the status lines say
   "backed up <date>".
6. Type a note, click **Back Up**, and click into the page behind the popup
   straight away so the popup closes. Reopen it: a spinner shows, then the
   result (the log under More options says "Result of the sync started before
   the popup closed").
7. **Get an old version back**: backups are listed by date and "by" who made
   them, the picked one's full note shows under the list, and the open
   program is ticked. Click **Restore as a copy**. An inline confirm appears
   (no browser dialog). Confirm. A green box names the restored program.
8. Restore the same file again: the box says the name already exists on the
   Hub. Under **Advanced**, tick **Keep original names** and restore a file that
   is on the Hub: nothing is copied and it says it never replaces a program.
9. More options: change the token to a wrong value, back up: "Token mismatch".
10. More options > **Open Hub web page** opens `http://192.168.43.1:8080` in a new tab.
11. With the robot repo's `origin` on GitHub and the laptop on internet Wi-Fi,
    click **Get teammates' backups**: it says how many new backups came, or
    "Up to date". On the Hub's Wi-Fi it says there's no internet.

Record the Firefox version and the result in the PR or the real-Hub session notes.
