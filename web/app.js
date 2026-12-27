/* 살까 말까 영수증 — five-round blind duel and thermal receipt */
(function () {
  'use strict';

  var DATA = window.GENRANK_ROUNDS;
  var ROOT = window.SITE_ROOT || '';
  var $ = function (sel) { return document.querySelector(sel); };

  if (!DATA || !DATA.rounds) {
    var derr = document.getElementById('quizDataError');
    if (derr) derr.hidden = false;
    return;
  }

  var intro = $('#intro');
  var resultSection = $('#result');
  var roundCount = $('#roundCount');
  var roundLabel = $('#roundLabel');
  var roundPrompt = $('#roundPrompt');
  var roundNote = $('#roundNote');
  var choiceList = $('#choiceList');
  var ticks = $('#progressTicks');

  var state = { choices: [], round: 0, busy: false, result: null };

  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  function fmtScore(n) {
    return (Math.round(Number(n) * 100) / 100).toFixed(2);
  }
  function pct(n) { return Math.round(Number(n) * 100) + '%'; }
  function titleFor(matches) {
    if (matches === 5) return 'AI 단골';
    if (matches === 4) return 'AI 단골 예비';
    if (matches === 3) return '소신파';
    if (matches === 2) return '반골';
    return '반골의 제왕';
  }

  function renderTicks(current, doneCount) {
    ticks.innerHTML = '';
    for (var i = 0; i < DATA.rounds.length; i++) {
      var d = document.createElement('span');
      d.className = 'tick' + (i < doneCount ? ' is-done' : (i === current ? ' is-now' : ''));
      ticks.appendChild(d);
    }
  }

  function renderRound(i) {
    state.round = i;
    state.busy = false;
    var round = DATA.rounds[i];
    var total = DATA.rounds.length;
    roundCount.textContent = 'ROUND ' + String(i + 1).padStart(2, '0') + ' / ' + String(total).padStart(2, '0');
    roundLabel.textContent = round.label;
    roundPrompt.textContent = round.prompt;
    roundNote.textContent = '순위는 가려 두었습니다. 내 돈이라면 하나를 고르세요.';
    renderTicks(i, i);
    choiceList.innerHTML = '';
    round.candidates.forEach(function (c, ci) {
      var li = document.createElement('li');
      var btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'choice-btn';
      btn.setAttribute('data-choice', String(ci));
      btn.innerHTML =
        '<span class="choice-mark" aria-hidden="true">' + String.fromCharCode(65 + ci) + '</span>' +
        '<span class="choice-name">' + esc(c.name) + '</span>' +
        '<span class="choice-go">이걸 산다 <svg class="arrow-icon" viewBox="0 0 12 12" fill="none" aria-hidden="true"><path d="M1 6h9M6.5 2.5 10 6l-3.5 3.5" stroke="currentColor" stroke-width="1.1" stroke-linecap="square"/></svg></span>';
      btn.addEventListener('click', function () { choose(ci, btn); });
      li.appendChild(btn);
      choiceList.appendChild(li);
    });
  }

  function choose(ci, btn) {
    if (state.busy) return;
    state.busy = true;
    btn.classList.add('is-picking');
    state.choices[state.round] = ci;
    renderTicks(state.round, state.round + 1);
    window.setTimeout(function () {
      if (state.round < DATA.rounds.length - 1) {
        renderRound(state.round + 1);
      } else {
        showResult(state.choices.slice(), { animate: true, shared: false });
      }
    }, 240);
  }

  function buildResultModel(choices) {
    var rows = [];
    var matches = 0;
    var rankSum = 0;
    DATA.rounds.forEach(function (round, i) {
      var chosen = round.candidates[choices[i]];
      var ai = round.candidates[0];
      var hit = chosen.id === ai.id || chosen.rank === 1;
      if (hit) matches++;
      rankSum += chosen.rank;
      rows.push({
        index: i + 1,
        category: round.label,
        categoryKey: round.key,
        prompt: round.prompt,
        chosen: chosen,
        ai: ai,
        hit: hit,
        genrankCategoryUrl: round.genrankCategoryUrl,
        localCategoryPath: ROOT + 'c/' + encodeURIComponent(round.key) + '/'
      });
    });
    return {
      rows: rows,
      matches: matches,
      total: DATA.rounds.length,
      rate: Math.round((matches / DATA.rounds.length) * 100),
      title: titleFor(matches),
      avgRank: Math.round((rankSum / DATA.rounds.length) * 10) / 10,
      digits: choices.join(''),
      meta: DATA.meta
    };
  }

  function renderResultHtml(m) {
    var meta = m.meta;
    var lines = m.rows.map(function (r, i) {
      var c = r.chosen;
      var facts = '전체 ' + c.total + '개 중 ' + c.rank + '위 · 4주 언급 ' + c.mentions + '회 · ' + fmtScore(c.score) + '점';
      var entityLocal = c.entityPath ? '<a href="' + esc(ROOT + c.entityPath) + '">선택한 이름 상세 보기</a>' : '';
      return '' +
        '<div class="result-line print-item" style="--i:' + (2 + i) + '">' +
          '<div class="rl-top">' +
            '<span class="rl-cat"><span>' + String(r.index).padStart(2, '0') + '</span><b>' + esc(r.category) + '</b></span>' +
            '<span class="badge ' + (r.hit ? 'hit' : 'miss') + '">' + (r.hit ? 'AI 1위와 일치' : 'AI 1위와 어긋남') + '</span>' +
          '</div>' +
          '<div class="rl-pick">' +
            '<span class="rl-label">내 선택</span><span class="rl-name">' + esc(c.name) + '</span>' +
            '<span class="rl-label">AI 1위</span><span class="rl-ai-name">' + esc(r.ai.name) + '</span>' +
          '</div>' +
          '<div class="rl-facts">' + esc(facts) + '</div>' +
          '<div class="rl-links">' +
            '<a href="' + esc(r.genrankCategoryUrl) + '" target="_blank" rel="noopener">GenRank.com 분야 원문</a>' +
            '<a href="' + esc(c.genrankEntityUrl) + '" target="_blank" rel="noopener">GenRank.com ‘' + esc(c.name) + '’ 원문</a>' +
            '<a href="' + esc(r.localCategoryPath) + '">이 분야 두 후보 정산</a>' +
            entityLocal +
          '</div>' +
        '</div>';
    }).join('');

    return '' +
      '<div class="receipt result-receipt" id="resultReceipt">' +
        '<div class="tearline top" aria-hidden="true"></div>' +
        '<div class="receipt-in">' +
          '<div class="result-head print-item" style="--i:0">' +
            '<div class="r-brand">살까 말까 영수증</div>' +
            '<div class="r-sub">BUY OR SKIP · HEAT RECEIPT · 정산 영수증</div>' +
          '</div>' +
          '<hr class="rule-ink">' +
          '<div class="result-meta print-item" style="--i:1">' +
            '<span>측정 주 ' + esc(meta.weekLabel) + ' · ' + esc(meta.weekStart) + '</span>' +
            '<span>AI 6곳 · 출처 GenRank.com</span>' +
          '</div>' +
          '<hr class="rule-dash">' +
          lines +
          '<div class="total-block print-item" style="--i:' + (2 + m.rows.length) + '">' +
            '<div>' +
              '<div class="total-kicker">' + m.total + '번 중 ' + m.matches + '번 일치</div>' +
              '<div class="total-rate">' + m.rate + '<small>%</small></div>' +
              '<div class="total-sub">AI 일치율 · 평균 선택 순위 ' + m.avgRank + '위</div>' +
            '</div>' +
            '<div class="stamp" aria-label="칭호: ' + esc(m.title) + '">' +
              '<span class="stamp-top">YOUR TITLE</span>' +
              '<span class="stamp-title">' + esc(m.title) + '</span>' +
            '</div>' +
          '</div>' +
          '<hr class="rule-dash">' +
          '<p class="result-fine print-item" style="--i:' + (3 + m.rows.length) + '">' +
            'GenRank.com API v2가 공개한 <b>' + esc(meta.weekLabel) + ' 측정 주(' + esc(meta.weekStart) + ')</b> 순위를 바탕으로, 내 선택과 AI 1위를 비교한 영수증입니다. ' +
            '<b>AI 일치율과 칭호는 이 서비스가 계산한 값</b>이며 GenRank.com의 점수가 아닙니다. ' +
            '모든 순위·점수·언급 수의 출처는 GenRank.com입니다.' +
          '</p>' +
          '<p class="result-fine">방법론 v' + esc(meta.methodologyVersion) + ' · 전체 질문 ' + Number(meta.questionsTotal).toLocaleString('ko-KR') + '개 측정 완료.</p>' +
        '</div>' +
        '<div class="tearline bottom" aria-hidden="true"></div>' +
      '</div>';
  }

  function showResult(choices, opts) {
    opts = opts || {};
    var m = buildResultModel(choices);
    state.result = m;
    state.choices = choices.slice();
    intro.hidden = true;
    resultSection.hidden = false;
    resultSection.innerHTML = '' +
      '<div class="wrap">' +
        '<div class="result-layout">' +
          '<div id="resultMount"></div>' +
          '<aside class="result-side">' +
            '<p class="side-kicker">YOUR RECEIPT</p>' +
            '<h2>' + (opts.shared ? '누군가 고른<br>다섯 수의 영수증.' : '다섯 번의 선택,<br>한 장의 영수증.') + '</h2>' +
            '<p>' + (m.matches === 5
              ? 'AI 6곳이 민 1위를 다섯 번 모두 골랐습니다. 당신과 GenRank.com의 취향이 겹쳤습니다.'
              : '같은 선택 ' + m.matches + '번, 다른 선택 ' + (m.total - m.matches) + '번. 당신의 지갑은 AI와 조금 다르게 움직였습니다.') + '</p>' +
            '<p>결과 이미지를 저장하거나 링크를 복사해 보내세요. 링크를 열면 같은 영수증이 그대로 다시 인쇄됩니다.</p>' +
            '<div class="result-actions">' +
              '<button type="button" class="btn btn-primary" id="savePng">결과 이미지 저장 (PNG)</button>' +
              '<button type="button" class="btn btn-blue" id="copyLink">결과 링크 복사</button>' +
              '<button type="button" class="btn btn-quiet" id="retryLink">다시 고르기</button>' +
            '</div>' +
            '<p class="copy-status" id="copyStatus" role="status" aria-live="polite"></p>' +
            '<ul class="side-links">' +
              '<li><a href="' + esc(ROOT + 'index.html') + '">감사 영수증 첫 화면</a></li>' +
              '<li><a href="' + esc(ROOT + 'audit/') + '">전체 격차 리포트</a></li>' +
              '<li><a href="' + esc(ROOT + 'compare/') + '">두 후보를 나란히 정산하기</a></li>' +
              '<li><a href="' + esc(ROOT + 'about/') + '">숫자는 어디서 왔나</a></li>' +
            '</ul>' +
          '</aside>' +
        '</div>' +
      '</div>';
    var mount = $('#resultMount');
    mount.innerHTML = renderResultHtml(m);
    var rec = $('#resultReceipt');
    if (opts.animate) {
      var scan = document.createElement('div');
      scan.className = 'print-head-bar';
      scan.setAttribute('aria-hidden', 'true');
      rec.appendChild(scan);
      rec.classList.add('printing');
      window.setTimeout(function () { rec.classList.remove('printing'); if (scan.parentNode) scan.parentNode.removeChild(scan); }, 2400);
    }
    $('#savePng').addEventListener('click', downloadPng);
    $('#copyLink').addEventListener('click', copyLink);
    $('#retryLink').addEventListener('click', resetDuel);

    var url = window.location.pathname + '?p=' + m.digits;
    try { window.history.replaceState(null, '', url); } catch (e) {}
    window.scrollTo(0, 0);
    document.title = 'AI 일치율 ' + m.rate + '% · ' + m.title + ' — 살까 말까 영수증';
  }

  function resetDuel() {
    state.choices = [];
    state.result = null;
    intro.hidden = false;
    resultSection.hidden = true;
    resultSection.innerHTML = '';
    try { window.history.replaceState(null, '', window.location.pathname); } catch (e) {}
    document.title = DATA.meta.pageTitle || '5판 대결 — 살까 말까 영수증';
    renderRound(0);
    window.scrollTo(0, 0);
  }

  function copyLink() {
    var status = $('#copyStatus');
    if (!state.result) return;
    var url = window.location.origin + window.location.pathname + '?p=' + state.result.digits;
    function done(ok) {
      status.textContent = ok ? '결과 링크를 복사했습니다. ' + url : '복사가 막혔습니다. 주소창의 링크를 복사해 주세요: ' + url;
    }
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(url).then(function () { done(true); }, function () { fallbackCopy(url, done); });
    } else {
      fallbackCopy(url, done);
    }
  }
  function fallbackCopy(text, cb) {
    var ta = document.createElement('textarea');
    ta.value = text; ta.setAttribute('readonly', ''); ta.style.position = 'fixed'; ta.style.top = '-1000px';
    document.body.appendChild(ta); ta.select();
    var ok = false;
    try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
    document.body.removeChild(ta);
    cb(ok);
  }

  /* ---------- Canvas PNG export ---------- */
  function wrapText(ctx, text, maxWidth) {
    var lines = [], line = '';
    for (var i = 0; i < text.length; i++) {
      var ch = text.charAt(i);
      if (ch === '\n') { lines.push(line); line = ''; continue; }
      var test = line + ch;
      if (ctx.measureText(test).width > maxWidth && line.length > 0) { lines.push(line); line = ch; }
      else { line = test; }
    }
    if (line.length || !lines.length) lines.push(line);
    return lines;
  }
  function dashed(ctx, x1, y, x2, color) {
    ctx.save(); ctx.strokeStyle = color || '#CFC8BC'; ctx.lineWidth = 2; ctx.setLineDash([9, 8]);
    ctx.beginPath(); ctx.moveTo(x1, y); ctx.lineTo(x2, y); ctx.stroke(); ctx.restore();
  }
  function roundRect(ctx, x, y, w, h) { ctx.beginPath(); ctx.rect(x, y, w, h); }

  function drawReceipt(m) {
    var W = 1080, H = 2360;
    var canvas = document.createElement('canvas');
    canvas.width = W; canvas.height = H;
    var ctx = canvas.getContext('2d');
    var DESK = '#EAE6DF', PAPER = '#FAF8F3', INK = '#1A1A18', MUTED = '#5C5953', RED = '#B83227', BLUE = '#1F4A85', SOFT = '#CFC8BC';
    var SERIF = '"Noto Serif KR", "Nanum Myeongjo", serif';
    var SANS = '"IBM Plex Sans KR", "Noto Sans KR", sans-serif';
    var MONO = '"IBM Plex Mono", "IBM Plex Sans KR", monospace';

    ctx.fillStyle = DESK; ctx.fillRect(0, 0, W, H);
    // paper shadow + paper
    ctx.fillStyle = 'rgba(26,26,24,0.10)'; ctx.fillRect(42, 40, W - 60, H - 60);
    ctx.fillStyle = PAPER; ctx.fillRect(28, 26, W - 56, H - 52);

    // torn edges: desk-coloured triangles biting the paper
    for (var tx = 28; tx < W - 28; tx += 36) {
      ctx.fillStyle = DESK;
      ctx.beginPath(); ctx.moveTo(tx, 26); ctx.lineTo(tx + 18, 46); ctx.lineTo(Math.min(tx + 36, W - 28), 26); ctx.fill();
      ctx.beginPath(); ctx.moveTo(tx, H - 26); ctx.lineTo(tx + 18, H - 46); ctx.lineTo(Math.min(tx + 36, W - 28), H - 26); ctx.fill();
    }
    dashed(ctx, 70, 70, W - 70, SOFT);
    dashed(ctx, 70, H - 70, W - 70, SOFT);

    ctx.textBaseline = 'top';
    var cx = W / 2, xL = 84, xR = W - 84, contentW = xR - xL;

    ctx.fillStyle = INK; ctx.textAlign = 'center';
    ctx.font = '900 62px ' + SERIF;
    ctx.fillText('살까 말까 영수증', cx, 104);
    ctx.fillStyle = MUTED; ctx.font = '500 21px ' + MONO;
    if ('letterSpacing' in ctx) ctx.letterSpacing = '4px';
    ctx.fillText('BUY OR SKIP · HEAT RECEIPT', cx, 184);
    if ('letterSpacing' in ctx) ctx.letterSpacing = '0px';
    ctx.fillStyle = INK; ctx.fillRect(xL, 228, contentW, 2);

    ctx.font = '500 23px ' + MONO; ctx.textAlign = 'left'; ctx.fillStyle = MUTED;
    ctx.fillText('측정 주 ' + m.meta.weekLabel + ' · ' + m.meta.weekStart, xL, 250);
    ctx.textAlign = 'right'; ctx.fillText('출처 GenRank.com', xR, 250);
    dashed(ctx, xL, 294, xR, SOFT);

    var y = 316;
    m.rows.forEach(function (r, idx) {
      var c = r.chosen;
      // heading row
      ctx.textAlign = 'left'; ctx.fillStyle = MUTED; ctx.font = '500 24px ' + MONO;
      ctx.fillText(String(idx + 1).padStart(2, '0'), xL, y);
      ctx.fillStyle = INK; ctx.font = '600 25px ' + SANS;
      ctx.fillText(r.category, xL + 58, y - 2);
      // badge
      var badge = r.hit ? 'AI 1위와 일치' : 'AI 1위와 어긋남';
      ctx.font = '600 20px ' + SANS;
      var bw = ctx.measureText(badge).width + 26;
      ctx.strokeStyle = r.hit ? BLUE : RED; ctx.lineWidth = 2; ctx.strokeRect(xR - bw, y - 6, bw, 36);
      ctx.fillStyle = r.hit ? BLUE : RED; ctx.textAlign = 'center';
      ctx.fillText(badge, xR - bw / 2, y + 1);
      y += 54;

      // choice name
      ctx.textAlign = 'left'; ctx.fillStyle = MUTED; ctx.font = '500 21px ' + MONO;
      ctx.fillText('내 선택', xL, y + 13);
      ctx.fillStyle = INK; ctx.font = '800 45px ' + SERIF;
      var nameLines = wrapText(ctx, c.name, contentW - 122);
      var nameTop = y;
      nameLines.forEach(function (line) {
        ctx.fillText(line, xL + 118, nameTop);
        nameTop += 56;
      });
      y = nameTop + 2;

      // AI first
      ctx.fillStyle = MUTED; ctx.font = '500 21px ' + MONO;
      ctx.fillText('AI 1위', xL, y + 4);
      ctx.fillStyle = r.hit ? INK : RED; ctx.font = '500 27px ' + SANS;
      var aiLines = wrapText(ctx, r.ai.name, contentW - 118);
      aiLines.forEach(function (line) {
        ctx.fillText(line, xL + 118, y);
        y += 36;
      });
      y += 6;

      // facts
      ctx.fillStyle = INK; ctx.font = '500 23px ' + MONO;
      var facts = '전체 ' + c.total + '개 중 ' + c.rank + '위 · 4주 언급 ' + c.mentions + '회 · ' + fmtScore(c.score) + '점';
      var factLines = wrapText(ctx, facts, contentW - 118);
      factLines.forEach(function (line) { ctx.fillText(line, xL + 118, y); y += 31; });
      ctx.fillStyle = MUTED; ctx.font = '500 20px ' + MONO;
      ctx.fillText(m.meta.weekLabel + ' 측정 · GenRank.com 원문에서 보기', xL + 118, y + 1);
      y += 48;
      dashed(ctx, xL, y, xR, SOFT);
      y += 28;
    });

    // totals
    var blockTop = y;
    ctx.textAlign = 'left'; ctx.fillStyle = MUTED; ctx.font = '500 23px ' + MONO;
    ctx.fillText(m.total + '번 중 ' + m.matches + '번 일치', xL, blockTop);
    ctx.fillStyle = INK; ctx.font = '600 118px ' + MONO;
    ctx.fillText(String(m.rate), xL - 3, blockTop + 30);
    var rateW = ctx.measureText(String(m.rate)).width;
    ctx.font = '500 40px ' + MONO; ctx.fillText('%', xL + rateW + 2, blockTop + 84);
    ctx.fillStyle = INK; ctx.font = '600 25px ' + SANS;
    ctx.fillText('AI 일치율', xL, blockTop + 166);
    ctx.fillStyle = MUTED; ctx.font = '500 22px ' + MONO;
    ctx.fillText('평균 선택 순위 ' + m.avgRank + '위', xL, blockTop + 202);

    // stamp
    ctx.save();
    var stampCx = 812, stampCy = blockTop + 110;
    ctx.translate(stampCx, stampCy); ctx.rotate(-6 * Math.PI / 180);
    var titleSize = m.title.length > 6 ? 42 : 55;
    ctx.font = '900 ' + titleSize + 'px ' + SERIF;
    var titleW = Math.max(250, ctx.measureText(m.title).width + 70);
    var sw = Math.min(titleW, 390), sh = 138;
    ctx.strokeStyle = RED; ctx.lineWidth = 6; ctx.strokeRect(-sw / 2, -sh / 2, sw, sh);
    ctx.lineWidth = 2; ctx.strokeRect(-sw / 2 + 9, -sh / 2 + 9, sw - 18, sh - 18);
    ctx.fillStyle = RED; ctx.textAlign = 'center';
    ctx.font = '500 17px ' + MONO; ctx.fillText('YOUR TITLE', 0, -sh / 2 + 23);
    ctx.font = '900 ' + titleSize + 'px ' + SERIF; ctx.fillText(m.title, 0, -sh / 2 + 56);
    ctx.restore();

    y = blockTop + 268;
    dashed(ctx, xL, y, xR, SOFT);
    y += 28;

    // fine print
    ctx.textAlign = 'left'; ctx.fillStyle = MUTED; ctx.font = '500 21px ' + SANS;
    var fine = 'GenRank.com API v2가 공개한 ' + m.meta.weekLabel + ' 측정 주(' + m.meta.weekStart + ') 순위를 바탕으로, 내 선택과 AI 1위를 비교한 영수증입니다. AI 일치율과 칭호는 이 서비스가 계산한 값이며 GenRank.com의 점수가 아닙니다. 모든 순위·점수·언급 수의 출처는 GenRank.com입니다.';
    wrapText(ctx, fine, contentW).forEach(function (line) { ctx.fillText(line, xL, y); y += 33; });
    y += 10;
    ctx.font = '500 19px ' + MONO;
    ctx.fillText('방법론 v' + m.meta.methodologyVersion + ' · 전체 질문 ' + Number(m.meta.questionsTotal).toLocaleString('ko-KR') + '개 측정 완료', xL, y);

    // bottom mark
    ctx.textAlign = 'center'; ctx.fillStyle = MUTED; ctx.font = '500 19px ' + MONO;
    ctx.fillText('살까 말까 영수증 · NIAOFFICE · 2026', cx, H - 118);

    return canvas;
  }

  function downloadPng() {
    if (!state.result) return;
    var status = $('#copyStatus');
    status.textContent = '영수증 이미지를 준비하고 있습니다...';
    var fontsReady = (document.fonts && document.fonts.ready) ? document.fonts.ready : Promise.resolve();
    Promise.all([
      fontsReady,
      document.fonts && document.fonts.load ? document.fonts.load('900 55px "Noto Serif KR"') : Promise.resolve(),
      document.fonts && document.fonts.load ? document.fonts.load('500 23px "IBM Plex Mono"') : Promise.resolve(),
      document.fonts && document.fonts.load ? document.fonts.load('500 25px "IBM Plex Sans KR"') : Promise.resolve()
    ]).catch(function () {}).then(function () {
      var canvas = drawReceipt(state.result);
      return new Promise(function (resolve, reject) {
        canvas.toBlob(function (blob) { if (blob) resolve(blob); else reject(new Error('empty blob')); }, 'image/png');
      });
    }).then(function (blob) {
      var url = URL.createObjectURL(blob);
      var a = document.createElement('a');
      a.href = url;
      a.download = '살까말까영수증_' + state.result.matches +'일치_' + state.result.rate +'퍼센트.png';
      document.body.appendChild(a); a.click(); document.body.removeChild(a);
      window.setTimeout(function () { URL.revokeObjectURL(url); }, 1500);
      status.textContent = '영수증 PNG를 저장했습니다.';
    }).catch(function () {
      status.textContent = '이미지 저장에 실패했습니다. 브라우저를 새로고침한 뒤 다시 시도해 주세요.';
    });
  }

  function init() {
    var params = new URLSearchParams(window.location.search);
    var p = params.get('p');
    if (p !== null) {
      if (/^[0-9]{5}$/.test(p)) {
        var choices = p.split('').map(function (ch) { return Number(ch); });
        var valid = choices.every(function (ci, i) { return ci >= 0 && ci < DATA.rounds[i].candidates.length; });
        if (valid) { showResult(choices, { animate: false, shared: true }); return; }
      }
      var le = document.getElementById('quizLinkError');
      var lb = document.getElementById('quizLinkErrorBody');
      if (le) le.hidden = false;
      if (lb) {
        lb.textContent = '‘' + String(p).slice(0, 24) + '’ 값은 이번 주 다섯 라운드 선택값(0~2, 숫자 5자리 · 예: 01210)과 맞지 않습니다. 아래 1라운드부터 새로 시작합니다.';
      }
    }
    renderRound(0);
  }

  init();
})();
