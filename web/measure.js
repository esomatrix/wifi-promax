/* Wifi ProMax web check: measuring and deciding. No page code in this file.
   Measures against Cloudflare's public speed test, straight from the visitor's browser. */
(function (root) {
  'use strict';

  var HOST = 'https://speed.cloudflare.com/__down?bytes=';
  var PINGS = 12;                    // delay checks that count (2 more come first, to warm up the connection)
  var DOWN_MAX = 40000000;           // bytes. The most one test may download
  var DOWN_SECONDS = 8;              // how long the download runs, if the data limit does not end it first
  var SKIP_SECONDS = 2;              // the start does not count: many lines run faster for the first second or so
  var CEILING = 90;                  // Mbps. Faster lines than this are beyond what so short a download can judge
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
  /* The steady speed in Mbps. pieces: [milliseconds, bytes so far] for each piece that came in, oldest first.
     end: when the download stopped. The start is left out, at most half of a download that ended early. */
  function speedOf(pieces, end) {
    if (pieces.length < 2) return null;
    var t0 = pieces[0][0], from = t0 + Math.min(SKIP_SECONDS * 1000, (end - t0) / 2), i = 0;
    while (i < pieces.length - 1 && pieces[i + 1][0] <= from) i++;
    var last = pieces[pieces.length - 1], s = (end - pieces[i][0]) / 1000;
    return s > 0.03 && last[1] > pieces[i][1] ? (last[1] - pieces[i][1]) * 8 / 1e6 / s : null;
  }

  /* near, far: {down (Mbps), ms, jitter} or {dead: true} when there was no connection there.
     plan: the speed the visitor pays for, in Mbps, or null.
     Returns one code. The wording for each code lives in the page. */
  function verdict(near, far, plan) {
    if (!near || near.dead) return 'no_internet';
    var expected = plan ? Math.min(plan * 0.6, CEILING) : 10;
    var nearSlow = near.down < expected;
    var late = near.ms > 250 && !!far && !far.dead && far.ms > 250;       // in both spots: one late moment is no proof
    var farSlow = !far || far.dead || far.down < near.down * 0.5 && far.down < CEILING ||
                  far.ms - near.ms > 60 || far.jitter - near.jitter > 60;
    if (far && !far.dead && far.down > near.down * 2 && nearSlow) return 'unclear';   // the far spot beat the near one: something changed in between
    if (nearSlow && farSlow) return 'both';
    if (nearSlow) return plan ? 'provider' : 'provider_or_plan';
    if (farSlow) return !far || far.dead ? 'wifi_dead' : late ? 'late_wifi' : 'wifi';
    return late ? 'late' : 'good';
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

  /* One download of at most `bytes`, stopped after DOWN_SECONDS. Gives {mbps, got}. */
  function download(bytes, signal, onSpeed) {
    var q = request(HOST + bytes + '&r=' + Math.random(), DOWN_TIMEOUT, signal);
    var pieces = [], got = 0, stopTimer = null, ended = null, reader = null;
    var finish = function () { clearTimeout(stopTimer); q.done(); };
    return q.go.then(function (r) {
      reader = r.body.getReader();
      var pump = function () {
        return reader.read().then(function (step) {
          if (step.done || ended !== null) return;
          got += step.value.byteLength;
          pieces.push([root.performance.now(), got]);
          if (pieces.length === 1) {                       // the clock starts at the first piece
            stopTimer = setTimeout(function () { ended = root.performance.now(); reader.cancel().catch(function () {}); }, DOWN_SECONDS * 1000);
          } else if (onSpeed) {
            var now = speedOf(pieces, root.performance.now());
            if (now) onSpeed(now, (root.performance.now() - pieces[0][0]) / 1000 / DOWN_SECONDS);
          }
          return pump();
        });
      };
      return pump();
    }).then(function () {
      finish();
      if (ended === null) {
        if (got < bytes * 0.98) throw fail('failed');
        ended = root.performance.now();
      }
      var mbps = speedOf(pieces, ended);
      if (!mbps) throw fail('failed');
      return { mbps: mbps, got: got };
    }, function (e) { finish(); e.got = got; throw e; });
  }

  /* One full check. onStep(name, fraction done, live speed or null). */
  function measure(opts) {
    var signal = opts && opts.signal, onStep = (opts && opts.onStep) || function () {};
    var times = [], lost = 0;
    function stopped() { return signal && signal.aborted; }
    function pings(i) {
      if (stopped()) throw fail('stopped');
      if (i >= PINGS + 2) return null;
      onStep('delay', 0.25 * i / (PINGS + 2), null);
      return pingOnce(signal).then(function (ms) { if (i >= 2) times.push(ms); }, function (e) {
        if (e.code === 'busy') throw e;
        lost++;
        if (lost >= 4) throw fail('dead');
      }).then(function () { return pings(i + 1); });
    }
    function speed(bytes, again) {
      if (stopped()) throw fail('stopped');
      onStep('speed', 0.25, null);
      return download(bytes, signal, function (v, part) { onStep('speed', 0.25 + 0.75 * Math.min(1, part), v); })
        .catch(function (e) {                                  // one more try, inside the same data limit
          if (again || stopped() || e.code === 'busy' || bytes - (e.got || 0) < 1e6) throw e;
          return speed(bytes - (e.got || 0), true);
        });
    }
    return Promise.resolve().then(function () { return pings(0); }).then(function () {
      return speed(DOWN_MAX, false);
    }).then(function (d) {
      onStep('done', 1, null);
      return { down: Math.round(d.mbps * 10) / 10, ms: Math.round(median(times)), jitter: Math.round(jitter(times)), lost: lost };
    }).catch(function (e) {
      if (stopped()) throw fail('stopped');
      throw e.code ? e : fail('dead');           // a network error with no code means the connection went away
    });
  }

  var api = { median: median, jitter: jitter, speedOf: speedOf, verdict: verdict, measure: measure, CEILING: CEILING };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.WifiCheck = api;
})(typeof globalThis !== 'undefined' ? globalThis : this);
