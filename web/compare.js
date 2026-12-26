/* 살까 말까 영수증 — two-candidate settlement panel */
(function () {
  'use strict';

  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  function fmtScore(n) { return (Math.round(Number(n) * 100) / 100).toFixed(2); }
  function fmtInt(n) { return Number(n).toLocaleString('ko-KR'); }
  function badges(c, local) {
    if (c == null) return '';
    return c;
  }

  function verdict(a, b) {
    var diff = Math.abs(Number(a.score) - Number(b.score));
    var base = Math.max(Number(a.score), Number(b.score), 0.0001);
    var higher = Number(a.score) >= Number(b.score) ? 'A' : 'B';
    if (diff / base <= 0.03) {
      return { main: '사실상 동점', delta: '점수차 ' + fmtScore(diff) + '점 · 오차 범위 안의 차이입니다.' };
    }
    return { main: 'GenRank 점수 우위 · 후보 ' + higher, delta: '점수차 ' + fmtScore(diff) + '점 · 같은 분야·같은 측정 주 안에서만 비교할 수 있습니다.' };
  }

  function resultHtml(data, left, right) {
    var a = data.candidates[left], b = data.candidates[right];
    var v = verdict(a, b);
    function col(c, label) {
      var name = esc(c.name);
      if (c.localEntityPath) name = '<a href="' + esc(c.localEntityPath) + '">' + name + '</a>';
      else if (c.genrankEntityUrl) name = '<a href="' + esc(c.genrankEntityUrl) + '" target="_blank" rel="noopener">' + name + '</a>';
      var mention = c.mentions == null ? '4주 언급 — ' : '4주 언급 ' + fmtInt(c.mentions) + '회';
      var q = c.questions == null ? '' : ' · 질문 ' + c.questions + '개';
      return '' +
        '<div class="cp-col">' +
          '<span class="cp-who">' + label + '</span>' +
          '<span class="cp-name">' + name + '</span>' +
          '<div class="cp-figure">' + fmtInt(c.rank) + '위 <small>/ ' + fmtInt(c.total) + '개 중</small></div>' +
          '<div class="cp-figure">' + fmtScore(c.score) + ' <small>GenRank 점수</small></div>' +
          '<div class="cp-extra">' + mention + q + '</div>' +
        '</div>';
    }
    var note = '';
    if ((a.mentions == null) || (b.mentions == null)) {
      note = '언급 수 ‘—’은 이 페이지에서 상세 응답을 불러오지 않은 후보입니다.';
    }
    return '' +
      '<div class="cp-cols">' + col(a, '후보 A · ' + a.rank + '위') + col(b, '후보 B · ' + b.rank + '위') + '</div>' +
      '<p class="cp-verdict">' + esc(v.main) + '<span class="delta">' + esc(v.delta) + '</span></p>' +
      '<p class="cp-foot">' + (note ? esc(note) + ' ' : '') +
        '점수는 GenRank.com이 공개한 같은 분야·같은 측정 주의 값입니다. ' +
        '<a href="' + esc(data.genrankCategoryUrl) + '" target="_blank" rel="noopener">GenRank.com 원문 순위 보기</a>' +
      '</p>';
  }

  function panelHtml(data, uid, left, right) {
    var head = '' +
      '<div class="cp-head"><span>두 후보 정산</span><span>2-CANDIDATE RECEIPT</span></div>' +
      '<h2 class="cp-title">둘 중 하나만 산다면</h2>' +
      '<p class="cp-note">A·B 칸을 눌러 두 후보를 나란히 놓으세요.</p>' +
      '<p class="cp-cat">' + esc(data.name) + ' · 측정 주 ' + esc(data.weekLabel) + ' · 출처 GenRank.com</p>';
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

  function mountPanel(container, data, uid) {
    if (!data.candidates || data.candidates.length < 2) {
      container.innerHTML = panelHtml(data, uid, 0, 0);
      return;
    }
    var st = { left: 0, right: 1, rows: data.candidates.length };
    container.innerHTML = panelHtml(data, uid, st.left, st.right);

    function sync() {
      container.querySelectorAll('input[name="cpA-' + uid + '"]').forEach(function (el) { el.checked = Number(el.value) === st.left; });
      container.querySelectorAll('input[name="cpB-' + uid + '"]').forEach(function (el) { el.checked = Number(el.value) === st.right; });
      var box = container.querySelector('.cp-result');
      if (box) box.innerHTML = resultHtml(data, st.left, st.right);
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
  if (!app || !dyn) return;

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
  function initialKey() {
    var h = pickFromHash();
    if (h && byKey[h]) return h;
    var pref = app.preferredKey;
    if (pref && byKey[pref]) return pref;
    var first = cats.filter(function (c) { return c.candidates && c.candidates.length >= 2; })[0];
    return first ? first.key : (cats[0] && cats[0].key);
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
      return '' +
        '<li class="cat-result' + (active ? ' is-active' : '') + '" data-key="' + esc(c.key) + '">' +
          '<button type="button" aria-pressed="' + (active ? 'true' : 'false') + '">' +
            '<span class="cr-name">' + esc(c.name) + '</span>' +
            '<span class="cr-count">질문 ' + fmtInt(c.questions) + ' · 상위 ' + (c.candidates || []).length + '</span>' +
            '<span class="cr-parent">' + esc(c.path || '전체 지수') + '</span>' +
          '</button>' +
        '</li>';
    }).join('');
    if (empty) {
      empty.hidden = list.length !== 0;
      empty.textContent = '이 이름으로는 분야를 찾지 못했습니다. 브랜드 이름이나 “커피”, “호텔”처럼 검색해 보세요.';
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

  activeKey = initialKey();
  if (search) {
    search.addEventListener('input', renderResults);
  }
  renderResults();
  setActive(activeKey);
})();
