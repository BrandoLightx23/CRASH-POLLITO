/* Sonda de diagnostico inyectada antes de que cargue la pagina.
   - Registra eventos de puntero/raton con isTrusted (capa DOM).
   - Inserta un AnalyserNode en la ruta de audio de WebAudio y mide pico/RMS
     reales (no "canal creado", sino muestras de audio).
   No simula ningun evento: solo observa. */
(function () {
  window.__ev = [];
  window.__audio = { samples: [] };

  function push(kind, e) {
    try {
      if (window.__ev.length > 400) window.__ev.shift();
      window.__ev.push({
        k: kind,
        t: Math.round(performance.now()),
        type: e.type,
        trusted: !!e.isTrusted,
        tgt: (e.target && e.target.tagName) || String(e.target),
        x: Math.round(e.clientX || 0),
        y: Math.round(e.clientY || 0)
      });
    } catch (err) {}
  }

  ["pointerdown", "pointerup", "mousedown", "mouseup", "click", "touchstart", "touchend"]
    .forEach(function (t) {
      document.addEventListener(t, function (e) { push("doc", e); }, true);
    });

  // Escucha tambien directamente en el canvas del shadow DOM de Ruffle.
  var hooked = false;
  function hookCanvas() {
    if (hooked) return;
    var p = document.querySelector("ruffle-player");
    var c = p && p.shadowRoot && p.shadowRoot.querySelector("canvas");
    if (!c) return;
    hooked = true;
    ["pointerdown", "pointerup", "mousedown", "mouseup", "click", "touchstart", "touchend"]
      .forEach(function (t) {
        c.addEventListener(t, function (e) { push("canvas", e); }, true);
      });
    push("probe", { type: "canvas-hooked", isTrusted: false, target: c, clientX: 0, clientY: 0 });
  }
  var hookTimer = setInterval(hookCanvas, 100);

  // Ruta de audio: al conectar al destino, derivamos a un analizador.
  var origConnect = AudioNode.prototype.connect;
  AudioNode.prototype.connect = function (dest) {
    try {
      var ctx = dest && dest.context;
      if (ctx && ctx.destination === dest) {
        if (!ctx.__probe) {
          var an = ctx.createAnalyser();
          an.fftSize = 2048;
          ctx.__probe = an;
          ctx.__buf = new Float32Array(an.fftSize);
          (function sample() {
            try {
              an.getFloatTimeDomainData(ctx.__buf);
              var buf = ctx.__buf, peak = 0, sum = 0;
              for (var i = 0; i < buf.length; i++) {
                var v = buf[i];
                sum += v * v;
                var av = v < 0 ? -v : v;
                if (av > peak) peak = av;
              }
              window.__audio.samples.push({
                t: Math.round(performance.now()),
                state: ctx.state,
                current: Math.round((ctx.currentTime || 0) * 1000),
                peak: +peak.toFixed(4),
                rms: +Math.sqrt(sum / buf.length).toFixed(4)
              });
              if (window.__audio.samples.length > 600) window.__audio.samples.shift();
            } catch (err) {}
            setTimeout(sample, 250);
          })();
        }
        origConnect.call(this, ctx.__probe);
      }
    } catch (err) {}
    return origConnect.apply(this, arguments);
  };

  window.__audioSummary = function () {
    var s = window.__audio.samples;
    var peak = 0, nonSilent = 0, last = s.slice(-6);
    s.forEach(function (x) {
      if (x.peak > peak) peak = x.peak;
      if (x.peak > 0.001) nonSilent++;
    });
    return {
      sampleCount: s.length,
      ctxState: s.length ? s[s.length - 1].state : null,
      maxPeak: peak,
      nonSilentSamples: nonSilent,
      last: last
    };
  };

  window.__evSummary = function () {
    var counts = {};
    window.__ev.forEach(function (e) {
      var k = e.type + (e.trusted ? "/trusted" : "/synthetic");
      counts[k] = (counts[k] || 0) + 1;
    });
    return { total: window.__ev.length, counts: counts, last: window.__ev.slice(-14) };
  };
})();
