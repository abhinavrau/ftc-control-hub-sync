# Settings

The popup has two folded sections for the settings you rarely need. Click one
to open it. There's no Save button: every change saves by itself, and a green
**✓ Saved** shows under the Wi-Fi boxes when it does.

## Advanced (on the Get old code back tab)

<p align="center">
  <img src="images/popup-advanced.png" alt="The Advanced section: a Keep original names checkbox and a Name prefix for the copy box set to the backup's date and time" width="340">
</p>

| Setting | What it does |
| --- | --- |
| **Keep original names** | Puts the programs back with their real names, like `MecanumTeleOp`. Only for a new or wiped Hub: if a program with that name is already there, nothing is restored. |
| **Name prefix for the copy** | The start of the restored copy's name. It's the backup's date and time unless you change it, so `Dec19_1131pm` gives `Dec19_1131pm_MecanumTeleOp`. It must start with a letter and use only letters, digits and `_`. Change it if a copy with that name is already on the Hub. |

## More options (at the bottom of both tabs)

<p align="center">
  <img src="images/popup-more-options.png" alt="More options: the helper token box with a Show button, Push to GitHub after each backup and Switch Wi-Fi automatically ticked, the Hub and internet Wi-Fi names, the Robot name box with a Rename button, a Back up all Blocks programs button, Helper Online and Hub Reachable badges, an Open Hub web page link and the activity log" width="340">
</p>

| Setting | What it does |
| --- | --- |
| **Change robot code folder or redo setup** | Opens the setup page again ([setup Step 3](../README.md#step-3-add-the-extension)). |
| **Helper token** | The password the popup uses to talk to the helper. Setup fills it in; you only type it if you wrote `config.local.json` by hand. **Show** lets you check it. |
| **Push to GitHub after each backup** | Also sends every backup to your team's GitHub, so the heat level can reach Ghost Pepper ([how](../README.md#-share-with-your-team-on-github)). |
| **Switch Wi-Fi automatically** | Lets the helper join the Hub's Wi-Fi to back up and the internet Wi-Fi to push, then switch back. Fill in **Robot Wi-Fi** (the Hub's network, like `FTC-12345-RC`) and **Internet Wi-Fi** (your school or home network) ([more](../README.md#optional-let-the-helper-switch-wi-fi-for-you)). |
| **Robot name** | The robot this Hub belongs to; its code is in `robots/<name>/` in the robot repo. Type a new name and click **Rename** to rename the robot: its folder moves in one backup, and its older backups stay in its list. Shown once the Hub has been backed up. ([More than one robot](../README.md#-more-than-one-robot)) |
| **Back up all Blocks programs** | Backs up every Blocks program on the Hub at once, not just the open one, plus all Java, with the note and **How well does it work?** from the Back Up tab. It says that this includes teammates' unfinished programs and asks you to confirm. Handy at the start of a season, or before a competition so every program has a page in `blocks-docs/`. |
| **Helper / Hub badges** | Whether the helper is running on this laptop and whether it can reach the Hub. |
| **Open Hub web page** | Opens the Hub's Blocks and OnBot Java page in a new tab. |
| **Activity log** | Everything the popup did, newest first. Copy it for a mentor when something goes wrong. |
