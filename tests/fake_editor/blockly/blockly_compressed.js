// A fake Blockly with just what blocks_draw.js uses. Each block is drawn as a
// row: its type, then its field values (dropdowns show their label).
var Blockly = (function () {
  var SVG = "http://www.w3.org/2000/svg";
  function FieldDropdown(options) { this.options = options; this.value_ = null; this.text_ = options[0][0]; }
  FieldDropdown.prototype.getOptions = function () { return this.options; };
  FieldDropdown.prototype.doValueUpdate_ = function (v) { this.value_ = v; };
  FieldDropdown.prototype.setValue = function (v) {
    this.doValueUpdate_(v);
    for (var i = 0; i < this.options.length; i++) if (this.options[i][1] === v) this.text_ = this.options[i][0];
  };
  function FieldTextInput(text) { this.value_ = text; this.text_ = text; }
  FieldTextInput.prototype.doValueUpdate_ = function (v) { this.value_ = v; this.text_ = v; };
  FieldTextInput.prototype.setValue = function (v) { this.doValueUpdate_(v); };
  function Workspace(div) {
    var svg = document.createElementNS(SVG, "svg");
    svg.setAttribute("width", "1600"); svg.setAttribute("height", "1200");
    this.svgBlockCanvas_ = document.createElementNS(SVG, "g");
    this.svgBlockCanvas_.setAttribute("transform", "translate(0,0) scale(1)");
    svg.appendChild(this.svgBlockCanvas_);
    div.appendChild(svg);
    this.svg = svg; this.blocks = [];
  }
  Workspace.prototype.getAllBlocks = function () { return this.blocks; };
  Workspace.prototype.getMetrics = function () { return {}; };
  Workspace.prototype.dispose = function () { this.svg.remove(); };
  function domToWorkspace(dom, ws) {
    var els = dom.getElementsByTagName("block");
    if (dom.documentElement.getAttribute("fail") === "yes") throw new Error("fake load failure");
    for (var i = 0; i < els.length; i++) {
      var parts = [els[i].getAttribute("type")];
      var fields = els[i].getElementsByTagName("field");
      for (var j = 0; j < fields.length; j++) {
        var name = fields[j].getAttribute("name");
        if (/^IDENTIFIER/.test(name)) {
          // Only the configured devices of the same type are choices, like the editor.
          var type = (fields[j].textContent.match(/As[A-Z]\w*$/) || [""])[0];
          var choices = (window.FAKE_DEVICES || [["?", "?"]]).filter(function (o) {
            return o[1].slice(-type.length) === type;
          });
          var f = createFieldDropdown(choices);
          f.setValue(fields[j].textContent);
          parts.push(f.text_);
        } else {
          parts.push(fields[j].textContent);
        }
      }
      var g = document.createElementNS(SVG, "g");
      var rect = document.createElementNS(SVG, "rect");
      rect.setAttribute("class", "fakeBlock");
      rect.setAttribute("x", "0"); rect.setAttribute("y", String(i * 30));
      rect.setAttribute("width", "400"); rect.setAttribute("height", "26");
      var text = document.createElementNS(SVG, "text");
      text.setAttribute("x", "6"); text.setAttribute("y", String(i * 30 + 18));
      text.setAttribute("font-family", "sans-serif");
      text.textContent = parts.join(" ");
      g.appendChild(rect); g.appendChild(text);
      ws.svgBlockCanvas_.appendChild(g);
      ws.blocks.push(g);
      window.FAKE_DRAWN = (window.FAKE_DRAWN || []).concat([text.textContent]);
    }
  }
  return {
    FieldDropdown: FieldDropdown,
    FieldTextInput: FieldTextInput,
    FieldLabel: function () {},
    Extensions: { ALL_: {} },
    inject: function (div) { return new Workspace(div); },
    Xml: {
      textToDom: function (t) { return new DOMParser().parseFromString(t, "text/xml"); },
      domToWorkspace: domToWorkspace,
    },
  };
})();
