/* 살까 말까 영수증 v2 — /audit/ full-table filter & sort (progressive enhancement) */
(function () {
  'use strict';
  var table = document.getElementById('auditAll');
  if (!table || !table.tBodies || !table.tBodies[0]) return;
  var tbody = table.tBodies[0];
  var rows = Array.prototype.slice.call(tbody.rows);
  var search = document.getElementById('auditSearch');
  var countEl = document.getElementById('auditCount');
  var emptyEl = document.getElementById('auditEmpty');
  var filterBtns = Array.prototype.slice.call(document.querySelectorAll('[data-audit-filter]'));
  var sortBtns = Array.prototype.slice.call(document.querySelectorAll('[data-audit-sort]'));
  var state = { filter: 'all', sort: 'gap-desc', q: '' };

  function gapOf(tr) { return Number(tr.getAttribute('data-gap') || -1); }
  function qOf(tr) { return Number(tr.getAttribute('data-questions') || 0); }
  function nameOf(tr) { return tr.getAttribute('data-name') || ''; }
  function textOf(tr) { return tr.getAttribute('data-text') || ''; }

  function applySort() {
    var arr = rows.slice();
    if (state.sort === 'gap-desc') {
      arr.sort(function (a, b) { return gapOf(b) - gapOf(a) || qOf(b) - qOf(a); });
    } else if (state.sort === 'gap-asc') {
      arr.sort(function (a, b) {
        var ga = gapOf(a), gb = gapOf(b);
        if (ga < 0 && gb < 0) return qOf(b) - qOf(a);
        if (ga < 0) return 1;
        if (gb < 0) return -1;
        return ga - gb || qOf(b) - qOf(a);
      });
    } else if (state.sort === 'questions-desc') {
      arr.sort(function (a, b) { return qOf(b) - qOf(a) || gapOf(b) - gapOf(a); });
    } else if (state.sort === 'name') {
      arr.sort(function (a, b) { return nameOf(a).localeCompare(nameOf(b), 'ko'); });
    }
    var frag = document.createDocumentFragment();
    arr.forEach(function (tr) { frag.appendChild(tr); });
    tbody.appendChild(frag);
    arr.forEach(function (tr, i) {
      var no = tr.querySelector('.row-no');
      if (no) no.textContent = String(i + 1);
    });
  }

  function applyFilter() {
    var q = state.q.trim().toLowerCase();
    var visible = 0;
    rows.forEach(function (tr) {
      var v = tr.getAttribute('data-verdict') || 'none';
      var okFilter = state.filter === 'all' || v === state.filter;
      var okQ = !q || textOf(tr).indexOf(q) >= 0;
      var show = okFilter && okQ;
      if (show) visible++;
      tr.hidden = !show;
    });
    if (countEl) countEl.textContent = '조건에 맞는 ' + visible.toLocaleString('ko-KR') + '개 분야 · 전체 ' + rows.length.toLocaleString('ko-KR') + '개';
    if (emptyEl) emptyEl.hidden = visible !== 0;
  }

  filterBtns.forEach(function (btn) {
    btn.addEventListener('click', function () {
      state.filter = btn.getAttribute('data-audit-filter') || 'all';
      filterBtns.forEach(function (x) { x.classList.toggle('is-active', x === btn); });
      applyFilter();
    });
  });
  sortBtns.forEach(function (btn) {
    btn.addEventListener('click', function () {
      state.sort = btn.getAttribute('data-audit-sort') || 'gap-desc';
      sortBtns.forEach(function (x) { x.classList.toggle('is-active', x === btn); });
      applySort();
      applyFilter();
    });
  });
  if (search) {
    search.addEventListener('input', function () {
      state.q = search.value || '';
      applyFilter();
    });
  }

  applySort();
  applyFilter();
})();
