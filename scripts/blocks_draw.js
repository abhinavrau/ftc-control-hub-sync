"use strict";

// Draws pictures of Blocks programs. The helper (local_helper.py) serves this
// script on a page that first loads the Blocks editor's own files, copied from
// the team's Control Hub, then opens that page in a hidden (headless) browser.
// For each program the helper names, it loads the .blk file into a read-only
// Blockly workspace, turns the drawing into a picture the same way the editor's
// "Download Image of Blocks" button does, and posts it back to the helper. The
// picture is the SVG itself (the default: small in git), or a WebP or PNG of it.
// It never talks to the Hub and never changes any .blk file.
(() => {
  const base = location.pathname.replace(/[^/]*$/, "");  // /draw/<job>/

  async function post(path, body, type) {
    await fetch(base + path, {
      method: "POST",
      headers: { "Content-Type": type || "text/plain;charset=utf-8" },
      body,
    });
  }

  // A device that isn't in the Hub's active configuration would otherwise show
  // the first device in the list, which is a different device. Show the name
  // saved in the program instead, without the editor's "AsDcMotor" ending.
  function showSavedDeviceNames() {
    const proto = Blockly.FieldDropdown.prototype;
    const original = proto.doValueUpdate_;
    proto.doValueUpdate_ = function (value) {
      original.call(this, value);
      let found = false;
      try {
        found = this.getOptions().some((o) => o[1] === this.value_);
      } catch (_) {
        found = true;  // options we can't read: leave the editor's text alone
      }
      if (!found && typeof value === "string" && value) {
        this.imageJson_ = null;
        this.text_ = value.replace(/As[A-Z][A-Za-z0-9]*$/, "");
      }
    };
    // When no device of a type is configured, the editor shows a plain text
    // field holding the whole identifier ("colorSensorAsColorSensor").
    if (typeof window.createFieldDropdown === "function") {
      const create = window.createFieldDropdown;
      window.createFieldDropdown = function (choices) {
        const field = create.apply(this, arguments);
        if (Array.isArray(choices) && choices.length === 0 && !(field instanceof Blockly.FieldDropdown)) {
          const update = field.doValueUpdate_;
          field.doValueUpdate_ = function (value) {
            update.call(this, value);
            if (typeof value === "string") this.text_ = value.replace(/As[A-Z][A-Za-z0-9]*$/, "");
          };
        }
        return field;
      };
    }
  }

  // Blockly's quote images break the picture; the editor swaps them for
  // quote characters before it draws (FtcBlocks_common.js initializeBlockly).
  function useQuoteCharacters() {
    Blockly.Extensions.ALL_["text_quotes"] = function () {
      for (let i = 0, input; (input = this.inputList[i]); i++) {
        for (let j = 0, field; (field = input.fieldRow[j]); j++) {
          if (field.name === "TEXT") {
            input.insertFieldAt(j, new Blockly.FieldLabel("\u201C"));
            input.insertFieldAt(j + 2, new Blockly.FieldLabel("\u201D"));
            return;
          }
        }
      }
    };
  }

  function blocksXml(blk) {
    if (typeof window.extractBlockContent === "function") {
      try {
        return window.extractBlockContent(blk);
      } catch (_) { /* fall through */ }
    }
    const end = blk.indexOf("</xml>");
    return end === -1 ? blk : blk.substring(0, end + 6);
  }

  function styleFor(svgCanvas) {
    // Same rule as the editor: copy the page's CSS rules that match the drawing.
    let css = "";
    for (const sheet of Array.from(document.styleSheets)) {
      let rules = null;
      try {
        rules = sheet.cssRules;
      } catch (_) {
        continue;
      }
      for (const rule of Array.from(rules || [])) {
        if (typeof rule.style === "undefined") continue;
        let match = null;
        try {
          match = svgCanvas.querySelector(rule.selectorText);
        } catch (_) { /* not a plain selector */ }
        if (match && rule.selectorText.indexOf("blocklySelected") === -1) {
          css += rule.selectorText + " { " + rule.style.cssText + " }\n";
        }
      }
    }
    return css;
  }

  function svgText(ws) {
    const svgCanvas = ws.svgBlockCanvas_;
    let clone = svgCanvas.cloneNode(true);
    let box;
    if (svgCanvas.tagName === "svg") {
      box = svgCanvas.getBoundingClientRect();
      const m = ws.getMetrics();
      clone.setAttribute("viewBox", [m.contentLeft - m.viewLeft, m.contentTop - m.viewTop,
        m.contentWidth, m.contentHeight].join(" "));
    } else {
      clone.setAttribute("transform", (clone.getAttribute("transform") || "")
        .replace(/translate\(.*?\)/, "").replace(/scale\(.*?\)/, "").trim());
      const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      svg.appendChild(clone);
      clone = svg;
      box = svgCanvas.getBBox();
      const pad = 8;
      box = { x: box.x - pad, y: box.y - pad, width: box.width + 2 * pad, height: box.height + 2 * pad };
      clone.setAttribute("viewBox", [box.x, box.y, box.width, box.height].join(" "));
    }
    // Disabled blocks are filled with a pattern kept in the workspace's <defs>,
    // outside the block canvas. Without a copy they'd show as bare text.
    const parent = typeof ws.getParentSvg === "function" ? ws.getParentSvg() : null;
    const defs = parent && parent.querySelector("defs");
    if (defs && clone !== svgCanvas) clone.insertBefore(defs.cloneNode(true), clone.firstChild);
    clone.setAttribute("width", Math.ceil(box.width));
    clone.setAttribute("height", Math.ceil(box.height));
    clone.setAttribute("style", "background-color: #FFFFFF");
    const style = document.createElementNS("http://www.w3.org/2000/svg", "style");
    // Like the editor's font swap, but only in the CSS, where the quotes can't break an
    // attribute. An SVG's text is drawn with the viewer's fonts, so Arial comes first,
    // then fonts with Arial's exact letter widths (Linux, ChromeOS), so text fits its blocks.
    style.textContent = styleFor(svgCanvas)
      .replace(/sans-serif/g, "Arial, Arimo, 'Liberation Sans', Helvetica, 'Nimbus Sans L', sans-serif");
    clone.insertBefore(style, clone.firstChild);
    let text = new XMLSerializer().serializeToString(clone);
    // Blockly ends its filter and pattern ids with a random number, so the same blocks
    // would make a different SVG every time and show as a change in git. Drop the number,
    // from the ids and the url(#...) that use them alike.
    text = text.replace(/\b(blockly[A-Za-z]*(?:Filter|Pattern))\d+/g, "$1");
    // Icons use xlink:href; a standalone SVG must declare that prefix.
    if (text.indexOf("xmlns:xlink") === -1) {
      text = text.replace("<svg ", '<svg xmlns:xlink="http://www.w3.org/1999/xlink" ');
    }
    return text;
  }

  function imageFrom(svg, type) {
    return new Promise((resolve, reject) => {
      const image = new Image();
      image.onload = () => {
        const canvas = document.createElement("canvas");
        canvas.width = image.width;
        canvas.height = image.height;
        const ctx = canvas.getContext("2d");
        ctx.fillStyle = "#FFFFFF";
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        ctx.drawImage(image, 0, 0);
        canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error("canvas.toBlob gave nothing"))),
          type, 0.8);  // 0.8: WebP quality (PNG ignores it)
      };
      image.onerror = () => reject(new Error("the browser could not read the drawing"));
      image.src = "data:image/svg+xml;base64," + btoa(unescape(encodeURIComponent(svg)));
    });
  }

  const TYPES = { svg: "image/svg+xml", webp: "image/webp", png: "image/png" };

  async function draw(name, area, format) {
    const blk = await (await fetch(base + "blk/" + encodeURIComponent(name))).text();
    area.textContent = "";
    const ws = Blockly.inject(area, { readOnly: true, media: base + "hub/blockly/media/" });
    window.workspace = ws;  // some FTC block code reads the global workspace
    try {
      Blockly.Xml.domToWorkspace(Blockly.Xml.textToDom(blocksXml(blk)), ws);
      if (!ws.getAllBlocks().length) throw new Error("the program has no blocks");
      const svg = svgText(ws);
      if (format === "svg") return new Blob([svg], { type: TYPES.svg });
      const image = await imageFrom(svg, TYPES[format]);
      if (image.type !== TYPES[format]) throw new Error("this browser can't save " + format + " pictures");
      return image;
    } finally {
      ws.dispose();
    }
  }

  async function run() {
    const { names, format } = await (await fetch(base + "list.json")).json();
    if (typeof Blockly === "undefined") {
      await post("done", JSON.stringify({ error: "The Blocks editor files did not load." }), "application/json");
      return;
    }
    showSavedDeviceNames();
    useQuoteCharacters();
    const area = document.getElementById("area");
    for (const name of names) {
      try {
        await post("picture/" + encodeURIComponent(name), await draw(name, area, format), TYPES[format]);
      } catch (e) {
        await post("error/" + encodeURIComponent(name), String((e && e.message) || e));
      }
    }
    await post("done", "{}", "application/json");
  }

  window.addEventListener("load", () => {
    run().catch((e) => post("done", JSON.stringify({ error: String((e && e.message) || e) }), "application/json"));
  });
})();
