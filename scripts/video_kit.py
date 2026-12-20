"""Shared pieces for the recorded videos (hub_e2e_video.py, tutorial_video.py, setup_video.py).

* Popup: the extension's real toolbar popup, opened with chrome.action.openPopup() and
  driven through chrome.extension.getViews() from a hidden extension page.
* Pointer: a visible mouse pointer drawn in the page, so viewers see where each click goes
  (the real mouse does not move when Playwright clicks).
* Studio: records the screen, keeps the timeline of titles and subtitles, and renders the
  final video with a title band and a subtitle band above the picture, so text never covers
  what it describes.

Needs macOS (the screen is recorded with ffmpeg's avfoundation input), Playwright and
imageio-ffmpeg, and Screen Recording permission for the terminal app.
"""
from __future__ import annotations

import re
import subprocess
import time
from pathlib import Path

POPUP_JS = """([op, sel, val]) => {
    const w = chrome.extension.getViews({type: 'popup'})[0];
    if (!w) return {missing: true};
    const d = w.document;
    const el = sel ? d.querySelector(sel) : null;
    const vis = e => !!e && !e.hidden && e.getClientRects().length > 0;
    const need = () => { if (!el) throw new Error('popup has no ' + sel); };
    switch (op) {
        case 'text': return {v: el ? el.innerText : null};
        case 'visible': return {v: vis(el)};
        case 'value': return {v: el ? el.value : null};
        case 'count': return {v: d.querySelectorAll(sel).length};
        case 'enabled': return {v: !!el && !el.disabled};
        case 'open': return {v: !!el && el.open};
        case 'checked': return {v: !!el && el.checked};
        case 'fill':
            need(); el.focus(); el.value = val;
            el.dispatchEvent(new w.Event('input', {bubbles: true}));
            el.dispatchEvent(new w.Event('change', {bubbles: true}));
            return {v: true};
        case 'click': need(); el.scrollIntoView({block: 'nearest'}); el.click(); return {v: true};
        case 'check': need(); if (!el.checked) el.click(); return {v: true};
        case 'select':
            need(); el.value = val;
            el.dispatchEvent(new w.Event('change', {bubbles: true}));
            return {v: true};
        case 'show': need(); el.scrollIntoView({block: 'center', behavior: 'smooth'}); return {v: true};
        case 'top': w.scrollTo({top: 0, behavior: 'smooth'}); return {v: true};
        case 'flash': {
            need();
            el.scrollIntoView({block: 'nearest', behavior: 'smooth'});
            // A hidden radio or checkbox shows through its label.
            const t = (el.type === 'radio' && el.nextElementSibling) || el;
            t.style.transition = 'box-shadow .15s';
            t.style.boxShadow = '0 0 0 3px #FF9F1C, 0 0 12px 2px rgba(255,159,28,.7)';
            setTimeout(() => { t.style.boxShadow = ''; }, 1300);
            return {v: true};
        }
        case 'close': w.close(); return {v: true};
    }
    throw new Error('unknown op ' + op);
}"""


class Popup:
    """The extension's real toolbar popup, opened and read through a hidden extension page."""

    def __init__(self, driver, window_id: int, highlight: bool = False, pause=None):
        self.driver = driver
        self.window_id = window_id
        self.highlight = highlight  # flash each control before it is used (for tutorials)
        self.pause = pause or time.sleep

    def _call(self, op: str, sel: str | None = None, val=None):
        r = self.driver.evaluate(POPUP_JS, [op, sel, val])
        if r.get("missing"):
            raise RuntimeError("the popup is not open")
        return r["v"]

    def is_open(self) -> bool:
        return not self.driver.evaluate(POPUP_JS, ["count", "body", None]).get("missing")

    def open(self) -> None:
        """Close and reopen it, like a student clicking the toolbar icon."""
        if self.is_open():
            self._call("close")
            time.sleep(0.6)
        # Chrome shows the popup only on its focused window, and only while it is the
        # app in front; another app may have come forward, so bring the browser back.
        for attempt in range(3):
            try:
                self.driver.evaluate(
                    """async wid => {
                        await new Promise(r => chrome.windows.update(wid, {focused: true}, r));
                        await chrome.action.openPopup({windowId: wid});
                    }""", self.window_id)
                break
            except Exception as e:
                if "inactive window" not in str(e) or attempt == 2:
                    raise
                bring_to_front(self.driver)
                time.sleep(1.0)
        self.wait("count", "#helperBadge", lambda v: v == 1, 10, "popup to open")
        time.sleep(1.2)  # let it poll the helper once

    def close(self) -> None:
        if self.is_open():
            self._call("close")

    def ensure_open(self) -> None:
        if not self.is_open():
            self.open()

    def wait(self, op, sel, pred, timeout: float, what: str):
        deadline = time.time() + timeout
        last = None
        while True:
            try:
                last = self._call(op, sel)
                if pred(last):
                    return last
            except RuntimeError:
                self.ensure_open()  # it closed (focus moved); reopen and keep checking
            if time.time() > deadline:
                raise AssertionError(f"timed out waiting for {what}; last {sel} {op} = {last!r}")
            time.sleep(0.3)

    def text_is(self, sel, text, timeout=15.0):
        return self.wait("text", sel, lambda v: (v or "").strip() == text, timeout, f"{sel} == {text!r}")

    def text_has(self, sel, text, timeout=15.0):
        return self.wait("text", sel, lambda v: text in (v or ""), timeout, f"{sel} contains {text!r}")

    def visible(self, sel, want=True, timeout=15.0):
        return self.wait("visible", sel, lambda v: v is want, timeout, f"{sel} visible={want}")

    def _point(self, sel):
        if self.highlight:
            self._call("flash", sel)
            self.pause(0.9)

    def type(self, sel, text, delay=0.03):
        self._point(sel)
        for i in range(1, len(text) + 1):
            self._call("fill", sel, text[:i])
            time.sleep(delay)

    def click(self, sel):
        self._point(sel)
        self._call("click", sel)

    def check(self, sel):
        self._point(sel)
        self._call("check", sel)

    def select(self, sel, value):
        self._point(sel)
        self._call("select", sel, value)

    def show(self, sel):
        self._call("show", sel)

    def top(self):
        self._call("top")

    def value(self, sel):
        return self._call("value", sel)

    def text(self, sel):
        return self._call("text", sel)


def require_unlocked_screen() -> None:
    """A locked screen records as black: stop before starting."""
    r = subprocess.run(["ioreg", "-n", "Root", "-d1", "-a"], capture_output=True, text=True)
    if re.search(r"<key>CGSSessionScreenIsLocked</key>\s*<true/>", r.stdout):
        raise SystemExit("The screen is locked. Unlock it and leave the Mac alone while it records.")


def bring_to_front(page) -> None:
    """Make the browser the app in front (macOS), without Apple Events permissions."""
    exe = page.context.browser.browser_type.executable_path if page.context.browser else ""
    app = exe.split(".app/")[0] + ".app" if ".app/" in exe else ""
    if app:
        subprocess.run(["open", "-a", app], check=False)


# ---------------------------------------------------------------- a visible pointer

POINTER_JS = """([x, y, click]) => {
    let c = document.getElementById('tutPointer');
    if (!c) {
        c = document.createElement('div');
        c.id = 'tutPointer';
        c.innerHTML = '<svg width="28" height="34" viewBox="0 0 28 34"><path d="M3 2 L3 27 L9.5 21 L14 31.5 L18.5 29.5 L14 19.5 L23 19.5 Z" fill="#111" stroke="#fff" stroke-width="2" stroke-linejoin="round"/></svg>';
        c.style.cssText = 'position:fixed;z-index:2147483647;pointer-events:none;left:0;top:0;' +
            'transition:left .7s cubic-bezier(.3,.7,.3,1),top .7s cubic-bezier(.3,.7,.3,1);' +
            'filter:drop-shadow(0 2px 3px rgba(0,0,0,.35))';
        document.documentElement.appendChild(c);
    }
    c.style.left = (x - 3) + 'px';
    c.style.top = (y - 2) + 'px';
    if (click) {
        const r = document.createElement('div');
        r.style.cssText = `position:fixed;z-index:2147483646;pointer-events:none;left:${x - 18}px;top:${y - 18}px;` +
            'width:36px;height:36px;border-radius:50%;border:3px solid #FF9F1C;opacity:1;' +
            'transition:transform .5s ease-out,opacity .5s ease-out';
        document.documentElement.appendChild(r);
        requestAnimationFrame(() => { r.style.transform = 'scale(1.8)'; r.style.opacity = '0'; });
        setTimeout(() => r.remove(), 700);
    }
}"""


class Pointer:
    """A pointer drawn into the page (top document), moved before each click."""

    def __init__(self, page, pause):
        self.page = page
        self.pause = pause
        self.x, self.y = 640.0, 420.0

    def _draw(self, click=False):
        try:
            self.page.evaluate(POINTER_JS, [self.x, self.y, click])
        except Exception:
            pass  # mid-navigation; the next move draws it again

    def show(self):
        self._draw()

    def move_to(self, locator, dx: float = 0.5, dy: float = 0.5):
        locator.scroll_into_view_if_needed(timeout=10000)
        box = locator.bounding_box(timeout=10000)
        if not box:
            raise RuntimeError("nothing to point at")
        self.x, self.y = box["x"] + box["width"] * dx, box["y"] + box["height"] * dy
        self._draw()
        self.pause(0.85)
        return self.x, self.y

    def click(self, locator, dx: float = 0.5, dy: float = 0.5, real_click=None):
        """Move there, show a click ring, then click for real."""
        self.move_to(locator, dx, dy)
        self._draw(click=True)
        if real_click:
            real_click()
        else:
            self.page.mouse.click(self.x, self.y)
        self.pause(0.5)

    def drag(self, locator, to_dx: float, to_dy: float):
        self.move_to(locator, 0.15, 0.5)
        x, y = self.x, self.y
        self.page.mouse.move(x, y)
        self.page.mouse.down()
        steps = 25
        for i in range(1, steps + 1):
            self.x, self.y = x + to_dx * i / steps, y + to_dy * i / steps
            self.page.mouse.move(self.x, self.y)
            if i % 5 == 0:
                self._draw()
            self.pause(0.03)
        self.page.mouse.up()
        self._draw()


# ---------------------------------------------------------------- screen recording

def start_screen_recording(ffmpeg: str, path: Path, cursor: bool = True) -> subprocess.Popen:
    proc = subprocess.Popen(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "avfoundation",
         "-pixel_format", "nv12", "-capture_cursor", "1" if cursor else "0", "-framerate", "15",
         "-i", "Capture screen 0:none", "-c:v", "libx264", "-preset", "ultrafast",
         "-pix_fmt", "yuv420p", str(path)],
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    time.sleep(2.0)
    if proc.poll() is not None:
        raise RuntimeError("screen recording did not start: " + proc.stderr.read().decode()[-400:])
    return proc


def stop_screen_recording(proc: subprocess.Popen) -> None:
    try:
        proc.communicate(b"q", timeout=30)
    except subprocess.TimeoutExpired:
        proc.terminate()
        proc.wait(10)


def video_size(ffmpeg: str, path: Path) -> tuple[int, int]:
    r = subprocess.run([ffmpeg, "-hide_banner", "-i", str(path)], capture_output=True, text=True)
    m = re.search(r"Video:.*?(\d{3,5})x(\d{3,5})", r.stderr)
    if not m:
        raise RuntimeError("could not read the screen recording's size")
    return int(m.group(1)), int(m.group(2))


def window_bounds(driver, window_id: int, page) -> dict:
    """The browser window's real position in screen points (Chrome may shrink it to fit)."""
    b = driver.evaluate(
        "wid => new Promise(r => chrome.windows.get(wid, w => r({x: w.left, y: w.top, w: w.width, h: w.height})))",
        window_id)
    b["sw"] = page.evaluate("() => screen.width")
    return b


def fit_window(driver, window_id: int, page) -> None:
    """Fill the screen's free area (no menu bar or Dock), so Chrome does not shrink it."""
    area = page.evaluate("() => ({left: screen.availLeft, top: screen.availTop, "
                         "width: screen.availWidth, height: screen.availHeight})")
    driver.evaluate(
        "([wid, a]) => new Promise(r => chrome.windows.update(wid, a, r))", [window_id, area])


# ---------------------------------------------------------------- titles, subtitles, render

def reading_time(text: str) -> float:
    """Seconds a 12-year-old needs to read a subtitle, at a brisk pace."""
    return max(2.4, len(text.split()) / 3.1 + 0.6)


def _ass_time(t: float) -> str:
    t = max(0.0, t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def _ass_text(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "(").replace("}", ")").replace("\n", "\\N")


class Studio:
    """Screen recording plus a timeline of titles (top band) and subtitles (a band under the titles)."""

    WIDTH = 1280          # output width of the browser picture
    TOP_BAND = 66
    SUB_BAND = 104

    def __init__(self, ffmpeg: str, out: Path, pause):
        self.ffmpeg = ffmpeg
        self.out = out
        self.pause = pause
        self.t0 = 0.0
        self.recorder = None
        self.titles: list[list] = []   # [start, end, text]
        self.subs: list[list] = []
        self.crops: list[tuple[float, str]] = []  # (start, name of the crop rectangle)
        self.raw = out / "screen.mp4"

    def now(self) -> float:
        return time.time() - self.t0 if self.t0 else 0.0

    def start(self, crop: str = "window") -> None:
        # Keep the display awake (and unlocked) for the whole recording.
        self.awake = subprocess.Popen(["caffeinate", "-d", "-i"])
        self.recorder = start_screen_recording(self.ffmpeg, self.raw, cursor=False)
        self.t0 = time.time()
        self.crops = [(0.0, crop)]

    def stop(self) -> None:
        if self.recorder:
            end = self.now()
            for track in (self.titles, self.subs):
                if track and track[-1][1] is None:
                    track[-1][1] = end
            stop_screen_recording(self.recorder)
            self.recorder = None
            self.awake.terminate()

    def crop(self, name: str) -> None:
        self.crops.append((self.now(), name))

    def _set(self, track: list, text: str | None) -> None:
        t = self.now()
        if track and track[-1][1] is None:
            track[-1][1] = t
        if text:
            track.append([t, None, text])

    def title(self, text: str | None) -> None:
        self._set(self.titles, text)

    def say(self, text: str | None, wait: bool = True, extra: float = 0.0) -> None:
        """Show a subtitle; by default wait long enough to read it."""
        self._set(self.subs, text)
        print(f"  [{self.now():6.1f}] {text}", flush=True)
        if text and wait:
            self.pause(reading_time(text) + extra)

    # ---- render

    def _ass(self, height: int) -> str:
        # Subtitles sit in their band under the title, above the picture: a video
        # player's controls cover the bottom of the picture.
        sub_margin = height - self.TOP_BAND - self.SUB_BAND + 18
        head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {self.WIDTH}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Title,Helvetica Neue,33,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,1,0,0,0,100,100,0,0,1,0,0,8,30,30,15,1
Style: Sub,Helvetica Neue,29,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,2,60,60,{sub_margin},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
        lines = []
        for style, track in (("Title", self.titles), ("Sub", self.subs)):
            for start, end, text in track:
                fade = r"{\fad(250,150)}"
                lines.append(f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},{style},,0,0,0,,"
                             f"{fade}{_ass_text(text)}")
        return head + "\n".join(lines) + "\n"

    def render(self, final: Path, rects: dict[str, dict], crf: int = 27) -> Path:
        """Crop each stretch of the recording to its rectangle, add the bands and text.

        rects maps a crop name to {x, y, w, h, sw} in screen points (sw = screen width).
        """
        vw, vh = video_size(self.ffmpeg, self.raw)
        end = self.now() if self.recorder else None
        sizes = {}
        for name, b in rects.items():
            scale = vw / b["sw"]
            x, y = int(b["x"] * scale), int(b["y"] * scale)
            w = min(int(b["w"] * scale), vw - x) // 2 * 2
            h = min(int(b["h"] * scale), vh - y) // 2 * 2
            sizes[name] = (x, y, w, h)
        # Every stretch is scaled to the same width; the tallest decides the picture height.
        scaled = {n: round(h * self.WIDTH / w / 2) * 2 for n, (_, _, w, h) in sizes.items()}
        pic_h = max(scaled.values())
        total_h = pic_h + self.TOP_BAND + self.SUB_BAND
        ass = self.out / "captions.ass"
        ass.write_text(self._ass(total_h), encoding="utf-8")

        parts, labels = [], []
        crops = self.crops + [(end if end else 1e9, None)]
        for i, (start, name) in enumerate(crops[:-1]):
            stop = crops[i + 1][0]
            if stop - start < 0.05:
                continue
            x, y, w, h = sizes[name]
            lab = f"s{i}"
            trim = f"trim=start={start:.3f}" + (f":end={stop:.3f}" if stop < 1e8 else "")
            parts.append(
                f"[0:v]{trim},setpts=PTS-STARTPTS,crop={w}:{h}:{x}:{y},"
                f"scale={self.WIDTH}:{scaled[name]},pad={self.WIDTH}:{pic_h}:0:(oh-ih)/2:color=0x1F2328,setsar=1[{lab}]")
            labels.append(f"[{lab}]")
        concat = f"{''.join(labels)}concat=n={len(labels)}:v=1:a=0[pic]"
        fonts = "/System/Library/Fonts"
        bands = (f"[pic]pad={self.WIDTH}:{total_h}:0:{self.TOP_BAND + self.SUB_BAND}:color=0x111827,"
                 f"ass={ass}:fontsdir={fonts},fps=15[out]")
        graph = ";".join(parts + [concat, bands])
        subprocess.run([self.ffmpeg, "-y", "-loglevel", "error", "-i", str(self.raw),
                        "-filter_complex", graph, "-map", "[out]", "-c:v", "libx264",
                        "-preset", "slow", "-crf", str(crf), "-pix_fmt", "yuv420p",
                        "-movflags", "+faststart", str(final)], check=True)
        return final
