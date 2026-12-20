# Salsanator brand

The tool is **Salsanator**, made by FTC team Taco Terminators. Its mascot, also
called the Salsanator, is a smiling taco with half its tortilla torn away to
show a chrome robot skeleton. It wears dark Terminator sunglasses with its
red eye glowing through the right lens. Two sync
arrows wrap around it: one for code going to the laptop, one for code coming
back to the Hub.

## Logo files

| File | Use |
| --- | --- |
| [`extension/icons/logo.svg`](../extension/icons/logo.svg) | Full-color logo. Works on light and dark backgrounds. |
| [`docs/diagrams/banner.svg`](diagrams/banner.svg) | README title: the logo, the name with "nator" in Taco Shell, and the tagline, on a Charred badge. Built by `scripts/make_diagrams.py`. |
| [`extension/icons/app-icon.svg`](../extension/icons/app-icon.svg) | The full-color taco robot without the sync arrows, filling the square so it still reads at 16 px in the toolbar. Source of `icon16/32/48/128.png`. |
| [`extension/icons/pepper.svg`](../extension/icons/pepper.svg) | Pepper used by the heat level (a CSS mask, so any color works). |

To remake the PNG icons after changing `app-icon.svg`, render it at 16, 32, 48
and 128 px with a transparent background (for example a Playwright screenshot
with `omitBackground: true`).

## Colors

| Name | Hex | Use |
| --- | --- | --- |
| Taco Shell | `#F6B93B` | The tortilla, highlights, the Mild heat level. Text on it is always Charred. |
| Salsa Red | `#C9372C` | Primary buttons, the red eye, the Hot heat level. White text passes contrast. |
| Guac Green | `#2F7D32` | Success messages. |
| Endoskeleton | `#AEB8C1` | The chrome half of the logo. Art only, never behind text. |
| Charred | `#2B1B12` | Text, outlines, the Ghost Pepper heat level. |
| Crema | `#FFF4E0` | Page background. Cards sit on white over it. |

## Type

* **Fredoka** (SemiBold) for the name, headings and catchphrases.
* **Nunito** for everything else.

Both are free Google Fonts under the SIL Open Font License. The extension
bundles them in `extension/fonts/` (with their licenses) so the popup works
with no internet on the Hub's Wi-Fi.

## Voice

The Salsanator talks like a movie robot, but only in the headline. The line
under it always says plainly what happened, so nobody has to decode a joke to
know their code is safe.

| When | Headline | Plain line (example) |
| --- | --- | --- |
| Tagline (README title banner) | I'll be back(ed up). | |
| After a backup | (none, a ✓) | Backed up at 7:42 PM: MecanumTeleOp + all Java. |
| Nothing changed | Nothing new detected. | Already backed up. Nothing changed since last time. |
| Restore drawer | Come with me if you want your code. | Which backup? |
| Restore done | Mission complete. | Restored: Dec19_742pm_MecanumTeleOp. |
| Hub found (log) | Target acquired: Control Hub. | |
| Anything failed | Malfunction detected. | The real reason and what to do. |

Warnings that ask a student to act (unsaved program, missing token) stay
plain, with no joke.

## Heat levels

| Level | Peppers | Means |
| --- | --- | --- |
| Mild | 1 | Changes only on the robot. |
| Hot | 2 | Backed up on this laptop, not on GitHub yet. |
| Ghost Pepper | 3 | Backed up on this laptop and on GitHub. |

## Test status colors

The **How well does it work?** chips on the Back up tab and the tag on a
picked backup share one color and emoji per status:

| Status | Emoji | Color |
| --- | --- | --- |
| Works on robot | ✅ | Light green `#E6F2E4`, border Guac Green |
| Not tested yet | 🤷 | Light yellow `#FFE9B8`, border `#D9921F` |
| In progress | 🚧 | Tan `#EFE3CF`, border `#8A6E4F` |
