(function () {
  'use strict';
  var $ = function (id) { return document.getElementById(id); };
  var lang = 'en';
  function L(s) { return lang === 'ar' ? '⁦' + s + '⁩' : String(s); }
  var STR = { en: WP_EN(L), ar: WP_AR(L), sv: WP_SV(L) };
  var ICON = { good: 'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M8 12l3 3 5-6', warn: 'M12 3l10 18H2zM12 10v5M12 18v.5', bad: 'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M9 9l6 6M15 9l-6 6' };
  function t(k) { return STR[lang][k]; }

  var S = { view: 'intro', plan: null, near: null, far: null, error: null, live: null, part: 'delay', frac: 0 };
  var ctl = null, lock = null;
  function keep() { try { sessionStorage.setItem('wifipromax-check', JSON.stringify({ plan: S.plan, near: S.near, far: S.far })); } catch (e) {} }
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
  function add(parent) { for (var i = 1; i < arguments.length; i++) if (arguments[i]) parent.appendChild(arguments[i]); return parent; }
  function btn(text, go, quiet) { var b = el('button', quiet ? 'quiet' : '', text); b.type = 'button'; b.addEventListener('click', go); return b; }
  function onMobileData() { var c = navigator.connection; return !!(c && c.type === 'cellular'); }
  function go(view) { S.view = view; draw(); }

  function spot(name, r) {
    var box = add(el('div', 'spot'), el('span', 'small', name));
    if (!r || r.dead) return add(box, el('strong', '', t('none')));
    return add(box, el('strong', '', L(Math.round(r.down) + ' ' + t('mbps'))), el('span', 'small', t('ms')(r.ms)));
  }
  function drawLive() {
    var num = $('num'); if (!num) return;
    num.textContent = S.live == null ? '–' : String(Math.round(S.live));
    $('part').textContent = t(S.part === 'delay' ? 'delay' : 'speed');
    $('fill').style.width = Math.round(S.frac * 100) + '%';
  }
  function draw() {
    var root = document.documentElement, p = $('stage');
    root.lang = lang; root.dir = lang === 'ar' ? 'rtl' : 'ltr';
    document.title = 'Speed ProMax · ' + t('title');
    $('langs').setAttribute('aria-label', t('language'));
    Array.prototype.forEach.call(document.querySelectorAll('#langs button'), function (b) { b.setAttribute('aria-pressed', String(b.getAttribute('data-lang') === lang)); });
    $('foot').textContent = t('foot'); $('credit').textContent = 'Speed ProMax';
    p.textContent = ''; p.className = 'panel';

    if (S.view === 'intro') {
      var inp = document.createElement('input');
      inp.type = 'number'; inp.id = 'plan'; inp.min = '1'; inp.max = '10000'; inp.inputMode = 'numeric'; inp.value = S.plan || '';
      inp.addEventListener('input', function () { var v = Number(inp.value); S.plan = v >= 1 && v <= 10000 ? v : null; });
      var lab = add(el('label', '', null), el('span', '', t('plan')), add(el('span', 'plan'), inp, el('span', '', t('mbps'))));
      add(p, el('h1', '', t('h')), el('p', 'lead', t('lead')), el('p', 'note', onMobileData() ? t('needsCell') : t('needs')), lab,
        add(el('div', 'row'), btn(t('start'), function () { S.near = S.far = null; keep(); go('near'); })), el('p', 'small', t('data')));
    } else if (S.view === 'near' || S.view === 'far') {
      var v = S.view;
      if (v === 'far') add(p, el('p', 'step', t('step')(2)), spot(t('near'), S.near));
      else add(p, el('p', 'step', t('step')(1)));
      add(p, el('h1', '', t(v + 'H')), el('p', 'lead', t(v + 'P')), add(el('div', 'row'), btn(t(v + 'B'), function () { run(v); })));
    } else if (S.view === 'run') {
      var live = el('p', 'live'), num = el('span', '', null); num.id = 'num';
      var pair = el('bdi', '', null); pair.dir = 'ltr';                 // keeps the number before its unit in Arabic too
      add(live, add(pair, num, document.createTextNode(' '), el('small', '', t('mbps'))));
      var part = el('p', 'lead', ''); part.id = 'part';
      var bar = el('div', 'bar'), fill = document.createElement('i'); fill.id = 'fill'; bar.appendChild(fill);
      p.setAttribute('aria-live', 'off');
      add(p, el('p', 'step', t('step')(S.which === 'near' ? 1 : 2)), live, bar, part, el('p', 'small', t('run')), add(el('div', 'row'), btn(t('cancel'), function () { if (ctl) ctl.abort(); }, true)));
      drawLive();
      return;
    } else if (S.view === 'error') {
      var e = t('e_' + S.error) || t('e_failed'), row = add(el('div', 'row'), btn(t('retry'), function () { run(S.which); }));
      if (S.error === 'dead') row.appendChild(btn(t('saveDead'), function () { S[S.which] = { dead: true }; keep(); go('done'); }, true));
      p.classList.add('tone-warn');
      add(p, el('p', 'step', t('step')(S.which === 'near' ? 1 : 2)), el('h1', '', e[0]), el('p', 'lead', e[1]), row);
    } else if (S.view === 'done') {
      var code = WifiCheck.verdict(S.near, S.far, S.plan), d = t(code), ns = 'http://www.w3.org/2000/svg';
      p.className = 'panel verdict tone-' + d[0];
      var icon = document.createElementNS(ns, 'svg'), path = document.createElementNS(ns, 'path');
      icon.setAttribute('viewBox', '0 0 24 24'); icon.setAttribute('aria-hidden', 'true'); path.setAttribute('d', ICON[d[0]]); icon.appendChild(path);
      add(p, add(el('div', 'head'), icon, add(el('div'), el('h1', '', d[1]), el('p', 'lead', d[2]))));
      add(p, add(el('div', 'pair'), spot(t('near'), S.near), code === 'no_internet' ? null : spot(t('far'), S.far)));
      if (S.plan && S.near && !S.near.dead) add(p, el('p', 'small', t('got')(Math.round(S.near.down), S.plan)));
      var ul = el('ul'); d[3].forEach(function (x) { ul.appendChild(el('li', '', x)); });
      add(p, el('p', 'step', t('whatNow')), ul, add(el('div', 'row'), btn(t('again'), function () { S.near = S.far = null; keep(); go('intro'); })));
    }
    p.setAttribute('aria-live', 'polite');
  }

  function run(which) {
    if (ctl) return;
    ctl = new AbortController();
    S.which = which; S.live = null; S.part = 'delay'; S.frac = 0; S.hid = false;
    go('run');
    if (navigator.wakeLock && navigator.wakeLock.request) navigator.wakeLock.request('screen').then(function (l) { if (ctl) lock = l; else l.release(); }, function () {});
    WifiCheck.measure({ signal: ctl.signal, onStep: function (part, frac, speed) {
      S.part = part; S.frac = Math.max(S.frac, frac); if (speed != null) S.live = speed; drawLive();
    } }).then(function (r) { S[which] = r; keep(); return which === 'near' ? 'far' : 'done'; },
      function (e) { if (S.hid) { S.error = 'hidden'; return 'error'; } if (e.code === 'stopped') return which; S.error = e.code; return 'error'; })
      .then(function (view) { ctl = null; if (lock) { lock.release(); lock = null; } go(view); });
  }
  document.addEventListener('visibilitychange', function () { if (document.hidden && ctl) { S.hid = true; ctl.abort(); } });   // a hidden page is slowed down, so its numbers would be wrong

  Array.prototype.forEach.call(document.querySelectorAll('#langs button'), function (b) {
    b.addEventListener('click', function () {
      lang = b.getAttribute('data-lang');
      try { localStorage.setItem('wifipromax-check-lang', lang); } catch (e) {}
      draw();
    });
  });
  (function () {
    var q = (location.hash || '').slice(1), saved = null, nav = (navigator.language || '').toLowerCase();
    try { saved = localStorage.getItem('wifipromax-check-lang'); } catch (e) {}
    lang = STR[q] ? q : STR[saved] ? saved : nav.indexOf('ar') === 0 ? 'ar' : nav.indexOf('sv') === 0 ? 'sv' : 'en';
    try {                                                     // the page may be reloaded while you walk: carry on where you were
      var k = JSON.parse(sessionStorage.getItem('wifipromax-check') || 'null');
      if (k) { S.plan = k.plan; S.near = k.near; S.far = k.far; S.view = k.far || (k.near && k.near.dead) ? 'done' : k.near ? 'far' : 'intro'; }
    } catch (e) {}
    draw();
  })();
})();
