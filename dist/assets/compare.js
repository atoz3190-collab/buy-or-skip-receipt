/* 살까 말까 영수증 v2 — two-candidate settlement panel with gap verdict + next action */
(function () {
  'use strict';

  var STORAGE_KEY = 'bosr_saved_v2';
  var VERDICT_KO = { concentration: '독식', advantage: '우세', contest: '경합', close: '박빙' };

  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  function fmtScore(n) { return n == null ? '—' : (Math.round(Number(n) * 100) / 100).toFixed(2); }
  function fmtInt(n) { return n == null ? '—' : Number(n).toLocaleString('ko-KR'); }
  function fmtGapPct(n) {
    if (n == null) return '—';
    return Math.abs(Number(n)) < 1 ? Number(n).toFixed(2) + '%' : Number(n).toFixed(1) + '%';
  }

  /* ---------- interest slips (shared with home.js via localStorage) ---------- */
  function showStorageError() {
    var el = document.getElementById('compareStorageError');
    if (el) el.hidden = false;
  }
  function readSaved() {
    try {
      var raw = window.localStorage.getItem(STORAGE_KEY);
      var arr = raw ? JSON.parse(raw) : [];
      return Array.isArray(arr) ? arr.filter(function (x) { return typeof x === 'string'; }) : [];
    } catch (e) {
      showStorageError();
      return (window.__bosrMemSaved || (window.__bosrMemSaved = [])).slice();
    }
  }
  function writeSaved(arr) {
    window.__bosrMemSaved = arr.slice();
    try { window.localStorage.setItem(STORAGE_KEY, JSON.stringify(arr)); }
    catch (e) { showStorageError(); }
  }
  function syncSaveButtons(root) {
    var keys = readSaved();
    (root || document).querySelectorAll('[data-save-key]').forEach(function (btn) {
      var on = keys.indexOf(btn.getAttribute('data-save-key')) >= 0;
      btn.setAttribute('aria-pressed', on ? 'true' : 'false');
      btn.textContent = on ? '관심 전표에 저장됨' : '관심 전표에 저장';
      if (on) btn.classList.add('is-saved'); else btn.classList.remove('is-saved');
    });
  }
  document.addEventListener('click', function (ev) {
    var t = ev.target;
    if (!t || !t.closest) return;
    var btn = t.closest('[data-save-key]');
    if (!btn) return;
    var key = btn.getAttribute('data-save-key');
    if (!key) return;
    var keys = readSaved();
    var idx = keys.indexOf(key);
    var added = idx < 0;
    if (added) keys.push(key); else keys.splice(idx, 1);
    writeSaved(keys);
    syncSaveButtons(document);
    var st = document.getElementById('compareSaveStatus');
    var nm = btn.getAttribute('data-save-name') || key;
    if (st) {
      st.textContent = added
        ? '‘' + nm + '’ 전표를 저장했습니다. 첫 화면의 ‘내 관심 전표’에서 다시 볼 수 있습니다.'
        : '‘' + nm + '’ 전표를 관심 목록에서 뺐습니다.';
    }
  });

  /* ---------- panel ---------- */
  function auditHtml(data) {
    var a = data.audit || {};
    if (a.gapReady) {
      return '<div class="cp-audit"><span class="verdict-chip v-' + esc(a.verdict) + '">' + esc(a.verdictLabel || VERDICT_KO[a.verdict] || '') + '</span>' +
        '<span class="cp-audit-text">1·2위 격차 ' + fmtScore(a.gapPoints) + '점 (' + fmtGapPct(a.gapPct) + ')' +
        (a.multiple != null ? ' · 1위가 2위의 ' + Number(a.multiple).toFixed(2) + '배' : '') + '</span></div>';
    }
    return '<div class="cp-audit no-gap"><span class="verdict-chip v-none">격차 계산 불가</span>' +
      '<span class="cp-audit-text">1·2위를 모두 공개한 분야가 아니어서 1·2위 격차를 계산하지 않았습니다.</span></div>';
  }

  function pairVerdict(a, b) {
    var diff = Math.abs(Number(a.score) - Number(b.score));
    var base = Math.max(Number(a.score), Number(b.score), 0.0001);
    var higher = Number(a.score) >= Number(b.score) ? 'A' : 'B';
    if (diff / base <= 0.03) {
      return { main: '사실상 동점', delta: '점수차 ' + fmtScore(diff) + '점 · 두 후보 점수차가 큰 쪽의 3% 이내입니다.' };
    }
    return { main: 'GenRank 점수 우위 · 후보 ' + higher, delta: '점수차 ' + fmtScore(diff) + '점 · 같은 분야·같은 측정 주 안에서만 비교할 수 있습니다.' };
  }

  function colHtml(c, label) {
    var name = esc(c.name);
    if (c.localEntityPath) name = '<a href="' + esc(c.localEntityPath) + '">' + name + '</a>';
    else if (c.genrankEntityUrl) name = '<a href="' + esc(c.genrankEntityUrl) + '" target="_blank" rel="noopener">' + name + '</a>';
    var mention = c.mentions == null ? '4주 언급 —' : '4주 언급 ' + fmtInt(c.mentions) + '회';
    var q = c.questions == null ? '' : ' · 질문 ' + c.questions + '개';
    return '' +
      '<div class="cp-col">' +
        '<span class="cp-who">' + esc(label) + ' · ' + c.rank + '위</span>' +
        '<span class="cp-name">' + name + '</span>' +
        '<div class="cp-figure">' + fmtInt(c.rank) + '위 <small>/ ' + fmtInt(c.total) + '개 중</small></div>' +
        '<div class="cp-figure">' + fmtScore(c.score) + ' <small>GenRank 점수</small></div>' +
        '<div class="cp-extra">' + mention + q + '</div>' +
      '</div>';
  }

  function resultHtml(data, left, right) {
    var a = data.candidates[left], b = data.candidates[right];
    var v = pairVerdict(a, b);
    var note = (a.mentions == null || b.mentions == null)
      ? '언급 수 ‘—’은 이 페이지에서 상세 응답을 불러오지 않은 후보입니다. ' : '';
    var next = (data.audit && data.audit.nextAction) || '이 분야는 1·2위 격차를 계산할 수 없습니다. GenRank.com 원문 순위를 직접 확인하세요.';
    var actions = '';
    if (data.categoryPath) actions += '<a class="btn btn-primary" href="' + esc(data.categoryPath) + '">전체 순위·질문 수 보기</a>';
    actions += '<a class="btn btn-blue" href="' + esc(data.genrankCategoryUrl) + '" target="_blank" rel="noopener">GenRank.com 원문 순위</a>';
    if (data.key) actions += '<button type="button" class="btn" data-save-key="' + esc(data.key) + '" data-save-name="' + esc(data.name) + '" aria-pressed="false">관심 전표에 저장</button>';
    return '' +
      '<div class="cp-cols">' + colHtml(a, '후보 A') + colHtml(b, '후보 B') + '</div>' +
      '<p class="cp-verdict">' + esc(v.main) + '<span class="delta">' + esc(v.delta) + '</span></p>' +
      '<div class="cp-next"><b>다음 행동</b><span>' + esc(next) + '</span></div>' +
      '<p class="cp-foot">' + (note ? esc(note) + ' ' : '') +
        '점수는 GenRank.com이 공개한 같은 분야·같은 측정 주의 값입니다. ' +
        '<a href="' + esc(data.genrankCategoryUrl) + '" target="_blank" rel="noopener">GenRank.com 원문 순위 보기</a> · 출처: GenRank.com' +
      '</p>' +
      '<div class="cp-actions">' + actions + '</div>';
  }

  function panelHtml(data, uid, left, right) {
    var head = '' +
      '<div class="cp-head"><span>두 후보 정산</span><span>2-CANDIDATE RECEIPT</span></div>' +
      '<h2 class="cp-title">' + esc(data.name) + ' 두 후보 정산</h2>' +
      '<p class="cp-note">A·B 칸을 눌러 두 후보를 나란히 놓으세요. 1·2위 격차 판정과 다음 행동이 영수증에 찍힙니다.</p>' +
      '<p class="cp-cat">' + esc(data.name) + ' · ' + esc(data.path || '전체 지수') + ' · 측정 주 ' + esc(data.weekLabel || '') +
      ' · 질문 ' + fmtInt(data.questions) + '개 · 브랜드 ' + fmtInt(data.brands) + '개 · 출처 GenRank.com</p>' +
      auditHtml(data);
    if (!data.candidates || data.candidates.length < 2) {
      return head +
        '<p class="empty-note" style="border-top:1px solid var(--ink)">이 분야는 공개된 상위 후보가 2개 미만이라 나란히 정산할 수 없습니다. ' +
        '<a class="ink-link" href="' + esc(data.genrankCategoryUrl) + '" target="_blank" rel="noopener">GenRank.com에서 확인</a></p>';
    }
    var rows = data.candidates.map(function (c, i) {
      return '' +
        '<tr>' +
          '<th scope="row"><span class="pk-rank">' + c.rank + '</span>' + esc(c.name) + '</th>' +
          '<td><label class="opt"><input type="radio" name="cpA-' + uid + '" value="' + i + '"' + (i === left ? ' checked' : '') + ' aria-label="' + esc(c.name) + ' 왼쪽 후보 A"><span class="opt-mark">A</span></label></td>' +
          '<td><label class="opt"><input type="radio" name="cpB-' + uid + '" value="' + i + '"' + (i === right ? ' checked' : '') + ' aria-label="' + esc(c.name) + ' 오른쪽 후보 B"><span class="opt-mark">B</span></label></td>' +
        '</tr>';
    }).join('');
    return head +
      '<table class="pick-table" aria-label="' + esc(data.name) + ' 후보 선택">' +
        '<thead><tr><th scope="col">후보</th><th scope="col">A</th><th scope="col">B</th></tr></thead>' +
        '<tbody>' + rows + '</tbody>' +
      '</table>' +
      '<div class="cp-result" aria-live="polite">' + resultHtml(data, left, right) + '</div>';
  }

  function invalidHtml(raw) {
    return '' +
      '<div class="cp-head"><span>두 후보 정산</span><span>2-CANDIDATE RECEIPT</span></div>' +
      '<h2 class="cp-title">그런 분야는 없습니다.</h2>' +
      '<div class="empty-receipt">' +
        '<div class="er-head"><span>EMPTY · CATEGORY</span><span>두 후보 정산</span></div>' +
        '<p class="er-title">‘' + esc(String(raw || '').slice(0, 40)) + '’ 분야를 찾지 못했습니다.</p>' +
        '<p class="er-body">이번 주 공개 목록에 없는 분야 키입니다. 왼쪽 검색에서 분야를 다시 고르거나, 전체 감사 리포트에서 찾아보세요.</p>' +
        '<p class="er-actions"><a class="ink-link" href="../audit/">전체 격차 리포트</a> <a class="ink-link" href="../index.html">감사 영수증 첫 화면</a> <a class="ink-link" href="../compare/">정산 비교 첫 화면</a></p>' +
      '</div>';
  }

  function mountPanel(container, data, uid) {
    if (!data || data.invalid) {
      container.innerHTML = invalidHtml(data && data.raw);
      return;
    }
    if (!data.candidates || data.candidates.length < 2) {
      container.innerHTML = panelHtml(data, uid, 0, 0);
      return;
    }
    var st = { left: 0, right: 1 };
    container.innerHTML = panelHtml(data, uid, st.left, st.right);
    function sync() {
      container.querySelectorAll('input[name="cpA-' + uid + '"]').forEach(function (el) { el.checked = Number(el.value) === st.left; });
      container.querySelectorAll('input[name="cpB-' + uid + '"]').forEach(function (el) { el.checked = Number(el.value) === st.right; });
      var box = container.querySelector('.cp-result');
      if (box) box.innerHTML = resultHtml(data, st.left, st.right);
      syncSaveButtons(container);
    }
    container.onchange = function (ev) {
      var t = ev.target;
      if (!t || t.type !== 'radio') return;
      var val = Number(t.value);
      var isA = t.name === 'cpA-' + uid;
      var isB = t.name === 'cpB-' + uid;
      if (!isA && !isB) return;
      if (isA) {
        var oldA = st.left;
        st.left = val;
        if (st.left === st.right) st.right = oldA;
      } else if (isB) {
        var oldB = st.right;
        st.right = val;
        if (st.right === st.left) st.left = oldB;
      }
      sync();
    };
    syncSaveButtons(container);
  }

  /* ---------- static category pages ---------- */
  document.querySelectorAll('[data-compare-widget]').forEach(function (el) {
    if (el.getAttribute('data-dynamic') === 'true') return;
    var data = window.COMPARE_CATEGORY;
    if (!data) return;
    mountPanel(el, data, 'static');
  });

  /* ---------- /compare/ index ---------- */
  var app = window.GENRANK_COMPARE;
  var dyn = document.querySelector('[data-compare-widget][data-dynamic="true"]');
  if (!dyn) return;

  if (window.__compareDataFailed || !app) {
    var derr = document.getElementById('compareDataError');
    if (derr) derr.hidden = false;
    return;
  }
  var search = document.getElementById('catSearch');
  var results = document.getElementById('catResults');
  var empty = document.getElementById('catEmpty');
  var countEl = document.getElementById('catCount');
  var cats = app.categories || [];
  var byKey = {};
  cats.forEach(function (c) { byKey[c.key] = c; });

  var activeKey = null;
  function pickFromHash() {
    var m = /(?:^|[#&])cat=([^&]+)/.exec(window.location.hash || '');
    if (m) { try { return decodeURIComponent(m[1]); } catch (e) { return null; } }
    return null;
  }
  function pickFromQuery() {
    try { return new URLSearchParams(window.location.search).get('c'); } catch (e) { return null; }
  }
  function initialSelection() {
    var raw = pickFromHash();
    if (raw === null) raw = pickFromQuery();
    if (raw !== null) {
      if (byKey[raw]) return { key: raw };
      return { invalid: true, raw: raw };
    }
    var pref = app.preferredKey;
    if (pref && byKey[pref]) return { key: pref };
    var first = cats.filter(function (c) { return c.candidates && c.candidates.length >= 2; })[0];
    return { key: first ? first.key : (cats[0] && cats[0].key) };
  }

  function setActive(key) {
    if (!byKey[key]) return;
    activeKey = key;
    var data = Object.assign({ weekLabel: (app.meta && app.meta.weekLabel) || '' }, byKey[key]);
    mountPanel(dyn, data, 'dyn');
    try { window.history.replaceState(null, '', window.location.pathname + '#cat=' + encodeURIComponent(key)); } catch (e) {}
    document.querySelectorAll('.cat-result').forEach(function (li) {
      var on = li.getAttribute('data-key') === key;
      li.classList.toggle('is-active', on);
      var b = li.querySelector('button');
      if (b) b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
    var st = document.getElementById('compareSaveStatus');
    if (st) st.textContent = '';
  }

  function setInvalid(raw) {
    activeKey = null;
    dyn.innerHTML = invalidHtml(raw);
    document.querySelectorAll('.cat-result').forEach(function (li) {
      li.classList.remove('is-active');
      var b = li.querySelector('button');
      if (b) b.setAttribute('aria-pressed', 'false');
    });
  }

  function renderResults() {
    var q = (search && search.value ? search.value : '').trim().toLowerCase();
    var list = cats.filter(function (c) {
      if (!q) return true;
      if ((c.name || '').toLowerCase().indexOf(q) >= 0) return true;
      if ((c.key || '').toLowerCase().indexOf(q) >= 0) return true;
      if ((c.path || '').toLowerCase().indexOf(q) >= 0) return true;
      return (c.candidates || []).some(function (x) { return (x.name || '').toLowerCase().indexOf(q) >= 0; });
    });
    var shown = list.slice(0, q ? 80 : 40);
    results.innerHTML = shown.map(function (c) {
      var active = c.key === activeKey;
      var a = c.audit || {};
      var tag = a.gapReady ? ('<span class="verdict-chip v-' + esc(a.verdict) + '">' + esc(a.verdictLabel || VERDICT_KO[a.verdict] || '') + '</span>') : '';
      return '' +
        '<li class="cat-result' + (active ? ' is-active' : '') + '" data-key="' + esc(c.key) + '">' +
          '<button type="button" aria-pressed="' + (active ? 'true' : 'false') + '">' +
            '<span class="cr-name">' + esc(c.name) + '</span>' +
            '<span class="cr-count">' + tag + ' 질문 ' + fmtInt(c.questions) + ' · 상위 ' + (c.candidates || []).length + '</span>' +
            '<span class="cr-parent">' + esc(c.path || '전체 지수') + '</span>' +
          '</button>' +
        '</li>';
    }).join('');
    if (empty) {
      empty.hidden = list.length !== 0;
      empty.textContent = '이 이름으로는 분야를 찾지 못했습니다. ‘커피’, ‘호텔’, ‘쿠팡’처럼 검색해 보세요.';
    }
    if (countEl) countEl.textContent = q ? ('검색 결과 ' + fmtInt(list.length) + '개 분야') : ('공개 순위가 있는 분야부터 ' + shown.length + '개 표시 · 전체 ' + fmtInt(cats.length) + '개');
    results.querySelectorAll('button').forEach(function (b) {
      b.addEventListener('click', function () {
        var li = b.closest('.cat-result');
        setActive(li.getAttribute('data-key'));
        if (window.matchMedia('(max-width: 980px)').matches) dyn.scrollIntoView({ behavior: 'smooth', block: 'start' });
      });
    });
  }

  var sel = initialSelection();
  if (sel.invalid) {
    setInvalid(sel.raw);
  } else {
    activeKey = sel.key;
  }
  if (search) search.addEventListener('input', renderResults);
  renderResults();
  if (!sel.invalid && sel.key) setActive(sel.key);

  window.addEventListener('hashchange', function () {
    var raw = pickFromHash();
    if (raw === null) return;
    if (byKey[raw]) {
      setActive(raw);
      renderResults();
    } else {
      setInvalid(raw);
    }
  });
})();
