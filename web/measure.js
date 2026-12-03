/* Wifi ProMax web check: measuring and deciding. No page code in this file.
   Measures against Cloudflare's public speed test, straight from the visitor's browser. */
(function (root) {
  'use strict';

  var HOST = 'https://speed.cloudflare.com/__down?bytes=';
  var PINGS = 12;                    // delay checks that count (2 more come first, to warm up the connection)
  var PROBE = 600000;                // first small download, to choose a fair size for the real ones
  var RUN_MIN = 400000, RUN_MAX = 4000000, RUN_SECONDS = 4, RUNS = 2;   // at most 0.6 + 2 x 4 = 8.6 MB
  var CEILING = 90;                  // Mbps. Faster lines than this are beyond what so small a download can judge
  var PING_TIMEOUT = 5000, DOWN_TIMEOUT = 25000;

  // ---- plain sums, easy to test ----------------------------------------------------
  function median(list) {
    if (!list.length) return null;
    var a = list.slice().sort(function (x, y) { return x - y; }), m = Math.floor(a.length / 2);
    return a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2;
  }
  function jitter(list) {            // average change from one check to the next
    if (list.length < 2) return 0;
    var s = 0, i;
    for (i = 1; i < list.length; i++) s += Math.abs(list[i] - list[i - 1]);
    return s / (list.length - 1);
  }
  function runSize(mbps) {           // a download that takes about RUN_SECONDS, within the data limit
    var bytes = (mbps || 0) * 1e6 / 8 * RUN_SECONDS;
    return Math.round(Math.max(RUN_MIN, Math.min(RUN_MAX, bytes)));
  }

  /* near, far: {down (Mbps), ms, jitter} or {dead: true} when there was no connection there.
     plan: the speed the visitor pays for, in Mbps, or null.
     Returns one code. The wording for each code lives in the page. */
  function verdict(near, far, plan) {
    if (!near || near.dead) return 'no_internet';
    var expected = plan ? Math.min(plan * 0.6, CEILING) : 10;
    var nearSlow = near.down < expected || near.ms > 250;
    var farSlow = !far || far.dead || far.down < near.down * 0.5 && far.down < CEILING ||
                  far.ms - near.ms > 60 || far.jitter - near.jitter > 60;
    if (far && !far.dead && far.down > near.down * 2 && nearSlow) return 'unclear';   // the far spot beat the near one: something changed in between
    if (nearSlow && farSlow) return 'both';
    if (nearSlow) return plan ? 'provider' : 'provider_or_plan';
    if (farSlow) return far && far.dead ? 'wifi_dead' : 'wifi';
    return 'good';
  }

  // ---- measuring ---------------------------------------------------------------------
  function fail(code) { var e = new Error(code); e.code = code; return e; }

  function request(url, timeout, outer) {
    var ctl = new AbortController();
    var timer = setTimeout(function () { ctl.abort(); }, timeout);
    var stop = function () { ctl.abort(); };
    if (outer) outer.addEventListener('abort', stop);
    var done = function () { clearTimeout(timer); if (outer) outer.removeEventListener('abort', stop); };
    return {
      go: root.fetch(url, { cache: 'no-store', credentials: 'omit', referrerPolicy: 'no-referrer', signal: ctl.signal }).then(function (r) {
        if (r.status === 429) throw fail('busy');
        if (!r.ok) throw fail('failed');
        return r;
      }),
      done: done
    };
  }

  function pingOnce(signal) {
    var t0 = root.performance.now(), q = request(HOST + '0&r=' + Math.random(), PING_TIMEOUT, signal);
    return q.go.then(function (r) { return r.arrayBuffer(); }).then(function () { q.done(); return root.performance.now() - t0; },
      function (e) { q.done(); throw e; });
  }

  function downloadOnce(bytes, signal, onSpeed) {
    var q = request(HOST + bytes + '&r=' + Math.random(), DOWN_TIMEOUT, signal);
    var start = null, got = 0, first = 0;
    var rate = function () { var s = (root.performance.now() - start) / 1000; return s > 0.03 ? (got - first) * 8 / 1e6 / s : null; };
    return q.go.then(function (r) {
      if (!r.body || !r.body.getReader) {                 // very old browsers: time the whole download instead
        start = root.performance.now();
        return r.arrayBuffer().then(function (b) { got = b.byteLength; });
      }
      var reader = r.body.getReader();
      var pump = function () {
        return reader.read().then(function (step) {
          if (step.done) return;
          got += step.value.byteLength;
          if (start === null) { start = root.performance.now(); first = got; }     // the clock starts at the first piece
          else if (onSpeed) { var now = rate(); if (now) onSpeed(now); }
          return pump();
        });
      };
      return pump();
    }).then(function () {
      q.done();
      if (got < bytes * 0.98) throw fail('failed');
      return start === null ? null : rate();
    }, function (e) { q.done(); throw e; });
  }

  /* One full check. onStep(name, fraction done, live speed or null). */
  function measure(opts) {
    var signal = opts && opts.signal, onStep = (opts && opts.onStep) || function () {};
    var times = [], lost = 0, speeds = [];
    function stopped() { return signal && signal.aborted; }
    function pings(i) {
      if (stopped()) throw fail('stopped');
      if (i >= PINGS + 2) return null;
      onStep('delay', 0.3 * i / (PINGS + 2), null);
      return pingOnce(signal).then(function (ms) { if (i >= 2) times.push(ms); }, function (e) {
        if (e.code === 'busy') throw e;
        lost++;
        if (lost >= 4) throw fail('dead');
      }).then(function () { return pings(i + 1); });
    }
    function runs(i, size) {
      if (stopped()) throw fail('stopped');
      if (i >= RUNS) return null;
      var base = 0.4 + 0.6 * i / RUNS;
      onStep('speed', base, null);
      return downloadOnce(size, signal, function (v) { onStep('speed', base + 0.3 / RUNS, v); })
        .then(function (v) { if (v) speeds.push(v); }, function (e) { if (e.code === 'busy' || (i === RUNS - 1 && !speeds.length)) throw e; })
        .then(function () { return runs(i + 1, size); });
    }
    return Promise.resolve().then(function () { return pings(0); }).then(function () {
      onStep('speed', 0.32, null);
      return downloadOnce(PROBE, signal, function (v) { onStep('speed', 0.35, v); });
    }).then(function (v) {
      return runs(0, runSize(v));              // the small first download only sets the size; it is too short to count
    }).then(function () {
      if (!speeds.length) throw fail('failed');
      onStep('done', 1, null);
      return {
        down: Math.round(Math.max.apply(null, speeds) * 10) / 10,     // the best run: short downloads only ever read too low
        ms: Math.round(median(times)), jitter: Math.round(jitter(times)), lost: lost
      };
    }).catch(function (e) {
      if (stopped()) throw fail('stopped');
      throw e.code ? e : fail('dead');           // a network error with no code means the connection went away
    });
  }

  var api = { median: median, jitter: jitter, runSize: runSize, verdict: verdict, measure: measure, CEILING: CEILING };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.WifiCheck = api;
})(typeof globalThis !== 'undefined' ? globalThis : this);
