/* Checks for the web version's sums and decisions.   node tests/test_web.js */
var W;
if (typeof require === 'function') W = require('../web/measure.js'); else { load('web/measure.js'); W = WifiCheck; }
var say = typeof console !== 'undefined' && console.log ? function (s) { console.log(s); } : print, n = 0;
function eq(got, want, what) { n++; if (JSON.stringify(got) !== JSON.stringify(want)) throw new Error(what + ': got ' + JSON.stringify(got) + ', wanted ' + JSON.stringify(want)); }
var near = function (d, ms, j) { return { down: d, ms: ms || 20, jitter: j || 5 }; };

eq(W.median([3, 1, 2]), 2, 'median odd'); eq(W.median([4, 1, 2, 3]), 2.5, 'median even'); eq(W.median([]), null, 'median none');
eq(W.jitter([10, 20, 10]), 10, 'jitter'); eq(W.jitter([5]), 0, 'jitter one');
var line = function (parts) {            // parts: [seconds, Mbps]. One piece of data every tenth of a second
  var out = [[1000, 0]], at = 1000, got = 0;
  parts.forEach(function (p) { for (var k = 0; k < p[0] * 10; k++) { at += 100; got += p[1] * 1e6 / 8 / 10; out.push([at, got]); } });
  return out;
};
var speed = function (parts, end) { var l = line(parts), v = W.speedOf(l, end || l[l.length - 1][0]); return v === null ? null : Math.round(v * 10) / 10; };
eq(speed([[8, 28]]), 28, 'steady line');
eq(speed([[1, 34], [7, 28]]), 28, 'a fast start does not count');
eq(speed([[2, 5], [6, 28]]), 28, 'a slow start does not count');
eq(speed([[4, 28], [2, 0], [2, 28]]), 18.7, 'a stall in the middle counts');
eq(speed([[4, 28]], 9000), 9.3, 'a stall at the end counts');
eq(speed([[1, 320]]), 320, 'data limit reached early');
eq(speed([[1, 400], [1, 300]]), 300, 'data limit reached early, fast start');
eq(W.speedOf([[0, 5]], 10), null, 'one piece'); eq(W.speedOf([], 0), null, 'nothing');

eq(W.verdict(near(24), near(23), 30), 'good', '24 of 30 in both spots');
eq(W.verdict(near(24), near(23), null), 'good', 'no plan given');
eq(W.verdict(near(24), near(13), 30), 'good', 'ordinary swing between runs is not a fault');
eq(W.verdict(near(24), near(8), 30), 'wifi', 'drops away from the router');
eq(W.verdict(near(24), near(22, 120), 30), 'wifi', 'delay jumps away from the router');
eq(W.verdict(near(24), near(22, 25, 90), 30), 'wifi', 'stalls away from the router');
eq(W.verdict(near(24), { dead: true }, 30), 'wifi_dead', 'no connection in the far spot');
eq(W.verdict(near(24), near(23), 100), 'provider', '24 of 100 beside the router');
eq(W.verdict(near(4), near(4), null), 'provider_or_plan', 'slow, plan unknown');
eq(W.verdict(near(50, 400), near(50, 410), 60), 'late', 'fast, but late answers in both spots');
eq(W.verdict(near(50, 400), near(50, 410), null), 'late', 'fast, but late answers, plan unknown');
eq(W.verdict(near(50, 300), near(10, 310), 60), 'late_wifi', 'late in both spots and a big drop');
eq(W.verdict(near(389, 426), near(10, 83), null), 'wifi', 'one late moment beside a fast router is not a fault');
eq(W.verdict(near(389, 426), near(380, 83), null), 'good', 'one late moment, fine everywhere else');
eq(W.verdict(near(427, 73), near(52, 78), null), 'wifi', 'fast beside the router, much less where you sit');
eq(W.verdict(near(50, 400), { dead: true }, null), 'wifi_dead', 'late beside the router, nothing far away');
eq(W.verdict(near(20, 400), near(20, 410), 100), 'provider', 'slow and late');
eq(W.verdict(near(20), near(5), 100), 'both', 'two problems');
eq(W.verdict(near(95), near(92), 1000), 'good', 'fast lines are beyond this check');
eq(W.verdict(near(400), near(120), 500), 'good', 'both above what it can judge');
eq(W.verdict(near(4), near(30), 30), 'unclear', 'far spot beat the near one');
eq(W.verdict({ dead: true }, null, 30), 'no_internet', 'nothing beside the router');
say('OK  ' + n + ' web checks');
