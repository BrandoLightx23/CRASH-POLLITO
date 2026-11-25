(function () {
  if (window.__evSummary) return "ya-instalado";
  window.__ev = [];
  function push(kind, e) {
    try {
      if (window.__ev.length > 300) window.__ev.shift();
      window.__ev.push({k: kind, t: Math.round(performance.now()), type: e.type,
        trusted: !!e.isTrusted,
        tgt: (e.target && e.target.tagName) || String(e.target),
        x: Math.round(e.clientX || 0), y: Math.round(e.clientY || 0)});
    } catch (err) {}
  }
  ["pointerdown", "pointerup", "mousedown", "mouseup", "click", "touchstart", "touchend"]
    .forEach(function (t) {
      document.addEventListener(t, function (e) { push("doc", e); }, true);
    });
  var p = document.getElementById("ruffle");
  var c = p && p.shadowRoot && p.shadowRoot.querySelector("canvas");
  if (c) {
    ["pointerdown", "pointerup", "mousedown", "mouseup", "click", "touchstart", "touchend"]
      .forEach(function (t) {
        c.addEventListener(t, function (e) { push("canvas", e); }, true);
      });
    push("probe", {type: "canvas-hooked", isTrusted: false, target: c, clientX: 0, clientY: 0});
  }
  window.__evSummary = function () {
    var counts = {};
    window.__ev.forEach(function (e) {
      var k = e.type + (e.trusted ? "/trusted" : "/synthetic") + "@" + e.tgt;
      counts[k] = (counts[k] || 0) + 1;
    });
    return {total: window.__ev.length, counts: counts, last: window.__ev.slice(-10)};
  };
  return "instalado canvas=" + !!c;
})()
