/* Checks for the web version's sums and decisions.   node tests/test_web.js */
var W;
if (typeof require === 'function') W = require('../web/measure.js'); else { load('web/measure.js'); W = WifiCheck; }
var say = typeof console !== 'undefined' && console.log ? function (s) { console.log(s); } : print, n = 0;
function eq(got, want, what) { n++; if (JSON.stringify(got) !== JSON.stringify(want)) throw new Error(what + ': got ' + JSON.stringify(got) + ', wanted ' + JSON.stringify(want)); }
var near = function (d, ms, j) { return { down: d, ms: ms || 20, jitter: j || 5 }; };

eq(W.median([3, 1, 2]), 2, 'median odd'); eq(W.median([4, 1, 2, 3]), 2.5, 'median even'); eq(W.median([]), null, 'median none');
eq(W.jitter([10, 20, 10]), 10, 'jitter'); eq(W.jitter([5]), 0, 'jitter one');
eq(W.runSize(1), 500000, 'slow line'); eq(W.runSize(0.1), 400000, 'smallest'); eq(W.runSize(500), 4000000, 'data limit'); eq(W.runSize(null), 400000, 'unknown');

eq(W.verdict(near(24), near(23), 30), 'good', '24 of 30 in both spots');
eq(W.verdict(near(24), near(23), null), 'good', 'no plan given');
eq(W.verdict(near(24), near(13), 30), 'good', 'ordinary swing between runs is not a fault');
eq(W.verdict(near(24), near(8), 30), 'wifi', 'drops away from the router');
eq(W.verdict(near(24), near(22, 120), 30), 'wifi', 'delay jumps away from the router');
eq(W.verdict(near(24), near(22, 25, 90), 30), 'wifi', 'stalls away from the router');
eq(W.verdict(near(24), { dead: true }, 30), 'wifi_dead', 'no connection in the far spot');
eq(W.verdict(near(24), near(23), 100), 'provider', '24 of 100 beside the router');
eq(W.verdict(near(4), near(4), null), 'provider_or_plan', 'slow, plan unknown');
eq(W.verdict(near(50, 400), near(50, 410), 60), 'provider', 'long delay beside the router');
eq(W.verdict(near(20), near(5), 100), 'both', 'two problems');
eq(W.verdict(near(95), near(92), 1000), 'good', 'fast lines are beyond this check');
eq(W.verdict(near(400), near(120), 500), 'good', 'both above what it can judge');
eq(W.verdict(near(4), near(30), 30), 'unclear', 'far spot beat the near one');
eq(W.verdict({ dead: true }, null, 30), 'no_internet', 'nothing beside the router');
say('OK  ' + n + ' web checks');
