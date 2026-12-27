/* 살까 말까 영수증 v2 — home audit receipts: search, saved slips, PNG export */
(function () {
  'use strict';

  var DATA = window.AUDIT_DATA;
  var $ = function (sel, root) { return (root || document).querySelector(sel); };
  var $$ = function (sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); };
  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  function normalize(s) { return String(s == null ? '' : s).toLowerCase().replace(/\s+/g, ' ').trim(); }
  function pct(n) { return n == null ? '—' : (Math.abs(Number(n)) < 1 ? Number(n).toFixed(2) : Number(n).toFixed(1)) + '%'; }
  function score(n) { return n == null ? '—' : Number(n).toFixed(2); }
  function fmtInt(n) { return n == null ? '—' : Number(n).toLocaleString('ko-KR'); }
  var VERDICT_KO = { concentration: '독식', advantage: '우세', contest: '경합', close: '박빙' };

  var params = new URLSearchParams(window.location.search);
  var linkError = $('#linkError');
  function showLinkError(title, body) {
    if (!linkError) return;
    var t = $('#linkErrorTitle'), b = $('#linkErrorBody');
    if (t) t.textContent = title;
    if (b) b.textContent = body;
    linkError.hidden = false;
  }

  /* 1) Backwards compatibility: /?p=01210 -> /quiz/?p=01210 */
  var pParam = params.get('p');
  if (pParam !== null) {
    if (/^[0-9]{5}$/.test(pParam)) {
      window.location.replace('quiz/?p=' + encodeURIComponent(pParam));
      return;
    }
    showLinkError('공유 링크의 선택값을 읽지 못했습니다.',
      '‘' + pParam.slice(0, 24) + '’은 5판 대결의 5자리 선택값(예: 01210)이 아닙니다. 아래 ‘5판 대결’에서 새로 시작하거나 감사 영수증을 찾아보세요.');
  }

  /* 2) Data file missing (script onerror / blocked) */
  if (!DATA || !DATA.categories) {
    var de = $('#dataError');
    if (de) de.hidden = false;
    var form0 = $('#auditSearchForm');
    if (form0) $$('input, button', form0).forEach(function (el) { el.disabled = true; });
    return;
  }

  var cats = DATA.categories || [];
  var brands = DATA.brands || [];
  var catByKey = {};
  cats.forEach(function (c) {
    c._name = normalize(c.name);
    c._hay = normalize([c.name, c.path, (c.leaders || []).map(function (l) { return l.name; }).join(' ')].join(' '));
    catByKey[c.key] = c;
  });
  brands.forEach(function (b) { b._name = normalize(b.name); b._hay = normalize([b.name, b.homeName].join(' ')); });

  /* 3) Home ?c= deep link -> /compare/#cat= */
  var cParam = params.get('c');
  if (cParam !== null) {
    if (catByKey[cParam]) {
      window.location.replace('compare/#cat=' + encodeURIComponent(cParam));
      return;
    }
    showLinkError('‘' + cParam.slice(0, 40) + '’ 분야를 찾지 못했습니다.',
      '이번 주 공개 목록(' + cats.length + '개 분야)에 없는 이름입니다. 검색창에서 다시 찾거나 전체 감사 리포트를 봐 주세요.');
  }

  /* 4) Instant search */
  var form = $('#auditSearchForm');
  var input = $('#auditSearch');
  var suggest = $('#auditSuggest');
  var msg = $('#auditSearchMsg');
  var empty = $('#searchEmpty');

  function searchAll(q) {
    q = normalize(q);
    if (!q) return [];
    var out = [];
    cats.forEach(function (c) {
      if (c._hay.indexOf(q) < 0) return;
      var s = c._name === q ? 0 : (c._name.indexOf(q) === 0 ? 1 : (c._name.indexOf(q) >= 0 ? 2 : 3));
      if (s === 3) {
        var leadMatch = (c.leaders || []).some(function (l) { return normalize(l.name).indexOf(q) >= 0; });
        if (!leadMatch) return;
      }
      out.push({ type: 'cat', score: s, item: c });
    });
    brands.forEach(function (b) {
      if (b._hay.indexOf(q) < 0) return;
      var s = b._name === q ? 0 : (b._name.indexOf(q) === 0 ? 1 : (b._name.indexOf(q) >= 0 ? 2 : 4));
      out.push({ type: 'brand', score: s, item: b });
    });
    out.sort(function (a, b) {
      return a.score - b.score || String(a.item.name || '').localeCompare(String(b.item.name || ''), 'ko');
    });
    return out;
  }

  function urlFor(r) {
    return r.type === 'cat'
      ? 'compare/#cat=' + encodeURIComponent(r.item.key)
      : 'e/' + encodeURIComponent(r.item.slug) + '/';
  }

  function renderSuggest(list) {
    if (!list.length) { suggest.hidden = true; suggest.innerHTML = ''; return; }
    suggest.innerHTML = list.map(function (r) {
      if (r.type === 'cat') {
        var c = r.item;
        var meta = c.ranking
          ? (c.gapReady ? (VERDICT_KO[c.verdict] || '') + ' · 격차 ' + pct(c.gapPct) : '격차 미계산')
          : '순위 없음';
        return '<li class="suggest-item" role="option"><a href="' + esc(urlFor(r)) + '">' +
          '<span class="sg-kind">분야</span><span class="sg-name">' + esc(c.name) + '</span>' +
          '<span class="sg-meta">' + esc(meta) + '</span></a></li>';
      }
      var b = r.item;
      return '<li class="suggest-item" role="option"><a href="' + esc(urlFor(r)) + '">' +
        '<span class="sg-kind">브랜드</span><span class="sg-name">' + esc(b.name) + '</span>' +
        '<span class="sg-meta">' + esc((b.homeName || '') + ' ' + (b.homeRank || '') + '위') + '</span></a></li>';
    }).join('');
    suggest.hidden = false;
  }

  function showEmpty(q) {
    if (!empty) return;
    var t = $('#searchEmptyTitle'), b = $('#searchEmptyBody');
    if (t) t.textContent = '‘' + q.slice(0, 30) + '’라는 이름의 영수증은 없습니다.';
    if (b) b.textContent = '‘커피’, ‘호텔’, ‘쿠팡’처럼 짧은 이름으로 검색하거나, 전체 분야 감사 리포트에서 찾아보세요.';
    empty.hidden = false;
  }
  function hideEmpty() { if (empty) empty.hidden = true; }

  function runSearch(q) {
    q = String(q || '').trim();
    if (!q) {
      renderSuggest([]); hideEmpty();
      if (msg) msg.textContent = '';
      return [];
    }
    var list = searchAll(q);
    if (!list.length) {
      renderSuggest([]); showEmpty(q);
      if (msg) msg.textContent = '검색 결과 0건';
      return list;
    }
    hideEmpty(); renderSuggest(list);
    if (msg) msg.textContent = list.length + '개를 찾았습니다. Enter를 누르거나 목록에서 고르세요.';
    return list;
  }

  if (input) {
    input.addEventListener('input', function () { runSearch(input.value); });
    input.addEventListener('keydown', function (ev) {
      if (ev.key === 'Escape') { renderSuggest([]); hideEmpty(); if (msg) msg.textContent = ''; }
    });
  }
  if (form) {
    form.addEventListener('submit', function (ev) {
      ev.preventDefault();
      var q = input ? input.value.trim() : '';
      if (!q) {
        if (msg) msg.textContent = '분야나 브랜드 이름을 한 글자 이상 입력해 주세요.';
        if (input) input.focus();
        return;
      }
      var list = runSearch(q);
      if (list.length) window.location.href = urlFor(list[0]);
    });
  }
  var qParam = params.get('q');
  if (qParam && input) {
    input.value = qParam;
    runSearch(qParam);
  }
  if (linkError && !linkError.hidden) {
    if (msg && !msg.textContent) msg.textContent = '주소의 링크 값을 읽지 못했습니다. 아래 안내를 확인해 주세요.';
  }

  /* 5) Quick example buttons */
  $$('.quick-chip').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var kind = btn.getAttribute('data-quick');
      if (kind === 'sources') { window.location.href = 'sources/'; return; }
      var rid = kind === 'concentration' ? 'r1' : 'r2';
      var el = document.getElementById('receipt-' + rid);
      if (!el) return;
      el.scrollIntoView({ behavior: 'smooth', block: 'center' });
      el.classList.remove('is-flash');
      void el.offsetWidth;
      el.classList.add('is-flash');
      if (msg) msg.textContent = kind === 'concentration' ? '가장 독식 심한 분야 영수증으로 이동했습니다.' : '가장 박빙인 분야 영수증으로 이동했습니다.';
    });
  });

  /* 6) Interest slips (localStorage, with blocked-storage fallback) */
  var STORAGE_KEY = DATA.savedKey || 'bosr_saved_v2';
  var memorySaved = [];
  var storageBlocked = false;
  var statusEl = $('#saveStatus');
  var savedList = $('#savedList');
  var savedCount = $('#savedCount');
  var storageError = $('#storageError');

  function readSaved() {
    try {
      var raw = window.localStorage.getItem(STORAGE_KEY);
      var arr = raw ? JSON.parse(raw) : [];
      return Array.isArray(arr) ? arr.filter(function (x) { return typeof x === 'string'; }) : [];
    } catch (e) {
      storageBlocked = true;
      if (storageError) storageError.hidden = false;
      return memorySaved.slice();
    }
  }
  function writeSaved(arr) {
    memorySaved = arr.slice();
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(arr));
    } catch (e) {
      storageBlocked = true;
      if (storageError) storageError.hidden = false;
    }
  }
  function currentKeys() {
    var keys = readSaved();
    var clean = keys.filter(function (k) { return !!catByKey[k]; });
    if (clean.length !== keys.length) writeSaved(clean);
    return clean;
  }

  function renderSaved() {
    if (!savedList) return;
    var keys = readSaved();
    var clean = keys.filter(function (k) { return !!catByKey[k]; });
    var missing = keys.filter(function (k) { return !catByKey[k]; });
    if (clean.length !== keys.length) writeSaved(clean);
    var html = '';
    if (missing.length) {
      html += '<p class="empty-note">저장한 ‘' + esc(missing.join(', ').slice(0, 48)) + '’ 전표는 이번 주 공개 목록에 없어 자동으로 뺐습니다.</p>';
    }
    clean.forEach(function (k) {
      var c = catByKey[k];
      var ls = (c.leaders || []).slice().sort(function (a, b) { return a.rank - b.rank; });
      var l1 = ls[0] || null, l2 = ls[1] || null;
      var gap = c.gapReady
        ? '<span class="saved-verdict verdict-chip v-' + esc(c.verdict) + '">' + esc(VERDICT_KO[c.verdict] || '') + '</span>' +
          '<span class="saved-gap">1·2위 격차 <b>' + pct(c.gapPct) + '</b> (' + score(c.gapPoints) + '점 · ' + Number(c.multiple || 0).toFixed(2) + '배)</span>' +
          '<span class="saved-vs">1위 ' + esc(l1 ? l1.name : '—') + ' ' + score(l1 ? l1.score : null) + ' vs 2위 ' + esc(l2 ? l2.name : '—') + ' ' + score(l2 ? l2.score : null) + '</span>'
        : '<span class="saved-verdict verdict-chip v-none">' + (c.ranking ? '격차 미계산' : '순위 없음') + '</span>';
      html += '<article class="saved-card" data-key="' + esc(k) + '">' +
        '<div class="saved-head"><a class="saved-name" href="compare/#cat=' + encodeURIComponent(k) + '">' + esc(c.name) + '</a>' +
        '<span class="saved-path">' + esc(c.path) + ' · 질문 ' + c.questions + '개 · 브랜드 ' + fmtInt(c.brands) + '개</span></div>' +
        '<p class="saved-meta">' + gap + '</p>' +
        '<p class="saved-actions"><a class="ink-link" href="compare/#cat=' + encodeURIComponent(k) + '">1·2위 정산하기</a> ' +
        '<a class="ink-link" href="' + esc(c.genrankUrl) + '" target="_blank" rel="noopener">GenRank.com 원문</a> ' +
        '<button type="button" class="btn-quiet saved-remove" data-remove-key="' + esc(k) + '">관심 전표에서 빼기</button></p>' +
        '</article>';
    });
    if (!clean.length) {
      html += '<p class="empty-note" id="savedEmpty">아직 저장한 전표가 없습니다. 위 감사 영수증의 ‘관심 전표에 저장’을 누르거나, 다른 분야를 찾아 저장해 보세요.</p>';
    }
    savedList.innerHTML = html;
    if (savedCount) savedCount.textContent = '저장한 전표 ' + clean.length + '장';
  }

  function syncSaveButtons() {
    var keys = currentKeys();
    $$('[data-save-key]').forEach(function (btn) {
      var on = keys.indexOf(btn.getAttribute('data-save-key')) >= 0;
      btn.setAttribute('aria-pressed', on ? 'true' : 'false');
      btn.textContent = on ? '관심 전표에 저장됨' : '관심 전표에 저장';
      if (on) btn.classList.add('is-saved'); else btn.classList.remove('is-saved');
    });
  }

  document.addEventListener('click', function (ev) {
    var t = ev.target;
    if (!t || !t.closest) return;
    var saveBtn = t.closest('[data-save-key]');
    if (saveBtn) {
      var key = saveBtn.getAttribute('data-save-key');
      if (!catByKey[key]) return;
      var keys = currentKeys();
      var idx = keys.indexOf(key);
      var added = idx < 0;
      if (added) keys.push(key); else keys.splice(idx, 1);
      writeSaved(keys);
      renderSaved(); syncSaveButtons();
      var nm = saveBtn.getAttribute('data-save-name') || catByKey[key].name;
      if (statusEl) {
        statusEl.textContent = added
          ? '‘' + nm + '’ 전표를 저장했습니다. 아래 ‘내 관심 전표’에서 확인하세요.'
          : '‘' + nm + '’ 전표를 관심 목록에서 뺐습니다.';
        if (storageBlocked) statusEl.textContent += ' 저장소가 막혀 있어 이 화면에서만 기억합니다.';
      }
      return;
    }
    var removeBtn = t.closest('[data-remove-key]');
    if (removeBtn) {
      var rk = removeBtn.getAttribute('data-remove-key');
      var rkeys = currentKeys().filter(function (k) { return k !== rk; });
      writeSaved(rkeys);
      renderSaved(); syncSaveButtons();
      if (statusEl) statusEl.textContent = '‘' + (catByKey[rk] ? catByKey[rk].name : rk) + '’ 전표를 관심 목록에서 뺐습니다.';
    }
  });

  renderSaved();
  syncSaveButtons();

  /* 7) Canvas PNG export for the three hero receipts */
  function wrapText(ctx, text, maxWidth) {
    var out = [];
    String(text == null ? '' : text).split('\n').forEach(function (para) {
      var tokens = para.match(/\S+\s*/g) || [''];
      var line = '';
      function pushLong(tok) {
        var piece = '';
        for (var k = 0; k < tok.length; k++) {
          var ch = tok.charAt(k);
          if (piece && ctx.measureText(piece + ch).width > maxWidth) { out.push(piece); piece = ch; }
          else piece += ch;
        }
        return piece;
      }
      tokens.forEach(function (tok) {
        var trial = line + tok;
        if (!line || ctx.measureText(trial.replace(/\s+$/, '')).width <= maxWidth) {
          if (!line && ctx.measureText(tok).width > maxWidth) line = pushLong(tok);
          else line = trial;
        } else {
          out.push(line.replace(/\s+$/, ''));
          line = (ctx.measureText(tok).width > maxWidth) ? pushLong(tok) : tok;
        }
      });
      if (line.trim()) out.push(line.replace(/\s+$/, ''));
    });
    return out.length ? out : [''];
  }
  function dashLine(ctx, x1, y, x2, color) {
    ctx.save(); ctx.strokeStyle = color || '#CFC8BC'; ctx.lineWidth = 2; ctx.setLineDash([9, 8]);
    ctx.beginPath(); ctx.moveTo(x1, y); ctx.lineTo(x2, y); ctx.stroke(); ctx.restore();
  }

  function drawAuditReceipt(r) {
    var W = 1080, H = 1320;
    var canvas = document.createElement('canvas');
    canvas.width = W; canvas.height = H;
    var ctx = canvas.getContext('2d');
    var DESK = '#EAE6DF', PAPER = '#FAF8F3', INK = '#1A1A18', MUTED = '#5C5953', RED = '#B83227', BLUE = '#1F4A85', SOFT = '#CFC8BC';
    var SERIF = '"Noto Serif KR", "Nanum Myeongjo", serif';
    var SANS = '"IBM Plex Sans KR", "Noto Sans KR", sans-serif';
    var MONO = '"IBM Plex Mono", "IBM Plex Sans KR", monospace';

    ctx.fillStyle = DESK; ctx.fillRect(0, 0, W, H);
    ctx.fillStyle = 'rgba(26,26,24,0.10)'; ctx.fillRect(42, 40, W - 60, H - 60);
    ctx.fillStyle = PAPER; ctx.fillRect(28, 26, W - 56, H - 52);
    for (var tx = 28; tx < W - 28; tx += 36) {
      ctx.fillStyle = DESK;
      ctx.beginPath(); ctx.moveTo(tx, 26); ctx.lineTo(tx + 18, 46); ctx.lineTo(Math.min(tx + 36, W - 28), 26); ctx.fill();
      ctx.beginPath(); ctx.moveTo(tx, H - 26); ctx.lineTo(tx + 18, H - 46); ctx.lineTo(Math.min(tx + 36, W - 28), H - 26); ctx.fill();
    }
    dashLine(ctx, 70, 70, W - 70, SOFT);
    dashLine(ctx, 70, H - 70, W - 70, SOFT);

    ctx.textBaseline = 'top';
    var cx = W / 2, xL = 84, xR = W - 84, contentW = xR - xL;

    ctx.fillStyle = INK; ctx.textAlign = 'center'; ctx.font = '900 62px ' + SERIF;
    ctx.fillText('살까 말까 영수증', cx, 100);
    ctx.fillStyle = MUTED; ctx.font = '500 20px ' + MONO;
    if ('letterSpacing' in ctx) ctx.letterSpacing = '3px';
    ctx.fillText(r.kicker + ' · 2026-53', cx, 180);
    if ('letterSpacing' in ctx) ctx.letterSpacing = '0px';
    ctx.fillStyle = INK; ctx.fillRect(xL, 224, contentW, 2);

    ctx.font = '500 21px ' + MONO; ctx.textAlign = 'left'; ctx.fillStyle = MUTED;
    ctx.fillText(r.label + ' NO.' + r.no, xL, 244);
    ctx.textAlign = 'right'; ctx.fillText('측정 주 2026-53 · 출처 GenRank.com', xR, 244);
    dashLine(ctx, xL, 286, xR, SOFT);

    var y = 312;
    ctx.textAlign = 'left'; ctx.fillStyle = INK;
    var titleSize = r.title.length > 14 ? 48 : 58;
    ctx.font = '900 ' + titleSize + 'px ' + SERIF;
    var tl = wrapText(ctx, r.title, contentW);
    tl.forEach(function (line) { ctx.fillText(line, xL, y); y += Math.round(titleSize * 1.16); });
    ctx.fillStyle = MUTED; ctx.font = '500 22px ' + SANS;
    wrapText(ctx, r.path, contentW).forEach(function (line) { ctx.fillText(line, xL, y); y += 32; });
    y += 14;
    dashLine(ctx, xL, y, xR, SOFT); y += 26;

    r.lines.forEach(function (pair) {
      ctx.fillStyle = MUTED; ctx.font = '500 21px ' + MONO;
      ctx.fillText(pair[0], xL, y + 6);
      ctx.fillStyle = INK; ctx.font = '600 27px ' + SANS;
      var vl = wrapText(ctx, pair[1], contentW - 190);
      vl.forEach(function (line, i) { ctx.fillText(line, xL + 185, y + (i ? 32 : 0)); });
      y += Math.max(44, vl.length * 34 + 14);
    });
    y += 6;
    dashLine(ctx, xL, y, xR, SOFT); y += 30;

    ctx.fillStyle = INK; ctx.font = '600 104px ' + MONO;
    ctx.fillText(r.big, xL - 2, y);
    y += 124;
    ctx.fillStyle = MUTED; ctx.font = '500 23px ' + SANS;
    wrapText(ctx, r.bigLabel, contentW).forEach(function (line) { ctx.fillText(line, xL, y); y += 33; });
    y += 16;
    dashLine(ctx, xL, y, xR, SOFT); y += 28;

    ctx.fillStyle = INK; ctx.font = '500 25px ' + SANS;
    wrapText(ctx, r.note, contentW - 10).forEach(function (line) { ctx.fillText(line, xL, y); y += 37; });
    y += 28;

    // seal
    ctx.save();
    var sw = 150, sh = 92, sx = xR - sw / 2 - 10, sy = y + sh / 2 + 10;
    ctx.translate(sx, sy); ctx.rotate(-5 * Math.PI / 180);
    ctx.strokeStyle = (r.verdict === 'close' || r.verdict === 'contest') ? BLUE : RED;
    ctx.lineWidth = 5; ctx.strokeRect(-sw / 2, -sh / 2, sw, sh);
    ctx.lineWidth = 2; ctx.strokeRect(-sw / 2 + 8, -sh / 2 + 8, sw - 16, sh - 16);
    ctx.fillStyle = (r.verdict === 'close' || r.verdict === 'contest') ? BLUE : RED;
    ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.font = '900 42px ' + SERIF; ctx.fillText(r.stamp, 0, 2);
    ctx.restore();
    ctx.textBaseline = 'top';

    // footer
    var fy = H - 200;
    dashLine(ctx, xL, fy, xR, SOFT); fy += 22;
    ctx.textAlign = 'left'; ctx.fillStyle = MUTED; ctx.font = '500 19px ' + MONO;
    ctx.fillText('출처 GenRank.com · 측정 주 2026-53 (2026-12-27) · 방법론 v7.2', xL, fy);
    ctx.fillText('격차·비율·판정은 공개 수치로 이 서비스가 계산한 값입니다. GenRank.com의 점수가 아닙니다.', xL, fy + 30);
    ctx.textAlign = 'center'; ctx.fillStyle = MUTED; ctx.font = '500 19px ' + MONO;
    ctx.fillText('살까 말까 영수증 · NIAOFFICE · genrank.com', cx, H - 118);
    return canvas;
  }

  function downloadAuditPng(rid) {
    var r = DATA.hero && DATA.hero[rid];
    if (!r) {
      if (statusEl) statusEl.textContent = '영수증 데이터를 찾지 못해 이미지를 만들지 못했습니다.';
      return;
    }
    if (statusEl) statusEl.textContent = '영수증 이미지를 준비하고 있습니다...';
    var fontsReady = (document.fonts && document.fonts.ready) ? document.fonts.ready : Promise.resolve();
    Promise.all([
      fontsReady,
      document.fonts && document.fonts.load ? document.fonts.load('900 56px "Noto Serif KR"') : Promise.resolve(),
      document.fonts && document.fonts.load ? document.fonts.load('500 22px "IBM Plex Mono"') : Promise.resolve(),
      document.fonts && document.fonts.load ? document.fonts.load('500 25px "IBM Plex Sans KR"') : Promise.resolve()
    ]).catch(function () {}).then(function () {
      var canvas = drawAuditReceipt(r);
      return new Promise(function (resolve, reject) {
        canvas.toBlob(function (blob) { if (blob) resolve(blob); else reject(new Error('empty blob')); }, 'image/png');
      });
    }).then(function (blob) {
      var url = URL.createObjectURL(blob);
      var a = document.createElement('a');
      a.href = url;
      a.download = '살까말까영수증_감사_' + r.no + '_' + r.stamp + '.png';
      document.body.appendChild(a); a.click(); document.body.removeChild(a);
      window.setTimeout(function () { URL.revokeObjectURL(url); }, 1500);
      if (statusEl) statusEl.textContent = '영수증 PNG를 저장했습니다.';
    }).catch(function () {
      if (statusEl) statusEl.textContent = '이미지 저장에 실패했습니다. 브라우저를 새로고침한 뒤 다시 시도해 주세요.';
    });
  }

  $$('[data-png-receipt]').forEach(function (btn) {
    btn.addEventListener('click', function () { downloadAuditPng(btn.getAttribute('data-png-receipt')); });
  });
})();
