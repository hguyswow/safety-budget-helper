/**
 * 산업안전보건관리비 작성기 프론트엔드 (SC-4)
 * 사이드패널 + A4 미리보기 양방향 상호 편집
 */

// 1. 카테고리 상수 (core/categories.py 와 100% 동일)
const GAPJI_CATEGORIES = {
  1: "1.안전.보건관리자 임금등",
  2: "2. 안전시설비 등",
  3: "3. 개인보호구 및 안전장구 구입비 등",
  4: "4. 안전진단비 등",
  5: "5. 안전보건교육 및 행사비",
  6: "6. 근로자 건강장해 예방비 등",
  7: "7. 건설재해예방 기술지도비",
  8: "8. 본사사용비",
  9: "9.위험성 평가 등에 따른 소요비용"
};

const EULJI_CATEGORIES = {
  1: "1. 안전관리자등 인건비 및 각종업무수당 등",
  2: "2. 안전시설비 등",
  3: "3. 개인보호구 및 안전장구 구입비 등",
  4: "4. 안전진단비 등",
  5: "5. 안전보건 교육비 및 행사비 등",
  6: "6. 근로자 건강진단비 등",
  7: "7. 건설재해예방기술지도비",
  8: "8. 본사 사용비",
  9: "9. 위험성 평가 등에 따른 소요비용"
};

// 2. 앱 전역 상태
const state = {
  sites: [],
  currentSiteId: null,
  currentSite: null,
  months: [],
  currentMonthId: null,
  currentMonthData: null,
  zoom: 0.85,
  debounceTimers: {},
  debouncePendingFns: {},
  saveStatusTimeout: null
};

// 3. 유틸리티 포맷 함수 (SC-2 PDF 와 100% 동일 규칙)
function formatCurrency(val) {
  if (val === null || val === undefined || val === "") return "-";
  const num = Math.round(Number(val));
  if (isNaN(num) || num === 0) return "-";
  return num.toLocaleString();
}

function formatCurrencyZero(val) {
  if (val === null || val === undefined || val === "") return "0";
  const num = Math.round(Number(val));
  if (isNaN(num)) return "0";
  return num.toLocaleString();
}

function formatQty(val) {
  if (val === null || val === undefined || val === "") return "1";
  const num = parseFloat(val);
  if (isNaN(num)) return "1";
  return num === parseInt(num, 10) ? String(parseInt(num, 10)) : String(num);
}

function formatPercent(val) {
  if (val === null || val === undefined || val === "") return "0.00%";
  const num = parseFloat(val);
  if (isNaN(num)) return "0.00%";
  return (num * 100).toFixed(2) + "%";
}

function formatPercentDash(val) {
  if (val === null || val === undefined || val === "") return "-";
  const num = parseFloat(val);
  if (isNaN(num) || num <= 0) return "-";
  return (num * 100).toFixed(2) + "%";
}

function formatItemDate(dateStr) {
  if (!dateStr) return "";
  const m = String(dateStr).match(/^(\d{4})-(\d{1,2})-(\d{1,2})$/);
  if (m) {
    return `${parseInt(m[2], 10)}월 ${parseInt(m[3], 10)}일`;
  }
  return dateStr;
}

function formatWrittenDateKo(dateStr, year, monthNum) {
  if (dateStr) {
    const m = String(dateStr).match(/^(\d{4})-(\d{1,2})-(\d{1,2})$/);
    if (m) {
      return `${parseInt(m[1], 10)} 년   ${parseInt(m[2], 10)}월   ${parseInt(m[3], 10)}일`;
    }
    return dateStr;
  }
  const y = parseInt(year, 10);
  const m = parseInt(monthNum, 10);
  const lastDay = new Date(y, m, 0).getDate();
  return `${y} 년   ${m}월   ${lastDay}일`;
}

function formatPhotoDate(dateStr) {
  if (!dateStr) return "";
  const m = String(dateStr).trim().match(/^(\d{4})[-./](\d{1,2})[-./](\d{1,2})$/);
  if (m) {
    return `${m[1].padStart(4, "0")}.${String(parseInt(m[2], 10)).padStart(2, "0")}.${String(parseInt(m[3], 10)).padStart(2, "0")}`;
  }
  return String(dateStr).trim();
}

function setSaveStatus(type, msg) {
  const el = document.getElementById("saveStatus");
  if (!el) return;
  el.className = `save-status ${type}`;
  el.textContent = msg;

  if (type === "saved") {
    clearTimeout(state.saveStatusTimeout);
    state.saveStatusTimeout = setTimeout(() => {
      el.textContent = "저장됨 ✓";
    }, 2000);
  }
}

// 4. API 통신 레이어
async function fetchSites() {
  const res = await fetch("/api/sites");
  if (!res.ok) throw new Error("현장 목록을 불러오지 못했습니다.");
  return await res.json();
}

async function fetchSiteMonths(siteId) {
  const res = await fetch(`/api/sites/${siteId}/months`);
  if (!res.ok) throw new Error("월 목록을 불러오지 못했습니다.");
  return await res.json();
}

async function fetchMonthDetail(monthId) {
  const res = await fetch(`/api/months/${monthId}`);
  if (!res.ok) throw new Error("월 상세 정보를 불러오지 못했습니다.");
  return await res.json();
}

async function apiUpdateSite(siteId, data) {
  setSaveStatus("saving", "저장 중…");
  const res = await fetch(`/api/sites/${siteId}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data)
  });
  if (!res.ok) {
    setSaveStatus("error", "저장 실패(재시도)");
    throw new Error("현장 수정 실패");
  }
  setSaveStatus("saved", "저장됨 ✓");
  return await res.json();
}

async function apiUpdateOpening(siteId, openingData) {
  setSaveStatus("saving", "저장 중…");
  const res = await fetch(`/api/sites/${siteId}/opening`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(openingData)
  });
  if (!res.ok) {
    setSaveStatus("error", "저장 실패(재시도)");
    throw new Error("개시누계 수정 실패");
  }
  setSaveStatus("saved", "저장됨 ✓");
  return await res.json();
}

async function apiUpdateMonth(monthId, data) {
  setSaveStatus("saving", "저장 중…");
  const res = await fetch(`/api/months/${monthId}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data)
  });
  if (!res.ok) {
    setSaveStatus("error", "저장 실패(재시도)");
    throw new Error("월 정보 수정 실패");
  }
  setSaveStatus("saved", "저장됨 ✓");
  return await res.json();
}

async function apiCreateItem(monthId, itemData) {
  setSaveStatus("saving", "저장 중…");
  const res = await fetch(`/api/months/${monthId}/items`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(itemData)
  });
  if (!res.ok) {
    setSaveStatus("error", "저장 실패(재시도)");
    throw new Error("항목 생성 실패");
  }
  setSaveStatus("saved", "저장됨 ✓");
  return await res.json();
}

async function apiUpdateItem(monthId, itemId, itemData) {
  setSaveStatus("saving", "저장 중…");
  const res = await fetch(`/api/months/${monthId}/items/${itemId}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(itemData)
  });
  if (!res.ok) {
    setSaveStatus("error", "저장 실패(재시도)");
    throw new Error("항목 수정 실패");
  }
  setSaveStatus("saved", "저장됨 ✓");
  return await res.json();
}

async function apiDeleteItem(monthId, itemId) {
  setSaveStatus("saving", "삭제 중…");
  const res = await fetch(`/api/months/${monthId}/items/${itemId}`, {
    method: "DELETE"
  });
  if (!res.ok) {
    setSaveStatus("error", "삭제 실패");
    throw new Error("항목 삭제 실패");
  }
  setSaveStatus("saved", "저장됨 ✓");
  return await res.json();
}

async function apiDeleteMonth(monthId) {
  const res = await fetch(`/api/months/${monthId}`, {
    method: "DELETE"
  });
  if (!res.ok) throw new Error("월 삭제 실패");
  return await res.json();
}

async function apiUploadPhotos(monthId, kind, files) {
  setSaveStatus("saving", "업로드 중…");
  const fd = new FormData();
  fd.append("kind", kind);
  for (const f of files) {
    fd.append("files", f);
  }
  const res = await fetch(`/api/months/${monthId}/photos`, {
    method: "POST",
    body: fd
  });
  if (!res.ok) {
    setSaveStatus("error", "업로드 실패");
    throw new Error("사진 업로드 실패");
  }
  setSaveStatus("saved", "저장됨 ✓");
  return await res.json();
}

async function apiUpdatePhoto(pid, data) {
  setSaveStatus("saving", "저장 중…");
  const res = await fetch(`/api/photos/${pid}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data)
  });
  if (!res.ok) {
    setSaveStatus("error", "저장 실패(재시도)");
    throw new Error("사진 수정 실패");
  }
  setSaveStatus("saved", "저장됨 ✓");
  return await res.json();
}

async function apiDeletePhoto(pid) {
  setSaveStatus("saving", "삭제 중…");
  const res = await fetch(`/api/photos/${pid}`, { method: "DELETE" });
  if (!res.ok) {
    setSaveStatus("error", "삭제 실패");
    throw new Error("사진 삭제 실패");
  }
  setSaveStatus("saved", "저장됨 ✓");
  return await res.json();
}

async function apiReorderPhotos(monthId, kind, ids) {
  setSaveStatus("saving", "순서 저장 중…");
  const res = await fetch(`/api/months/${monthId}/photos/order`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ kind, ids })
  });
  if (!res.ok) {
    setSaveStatus("error", "순서 저장 실패");
    throw new Error("순서 저장 실패");
  }
  setSaveStatus("saved", "저장됨 ✓");
  return await res.json();
}

// 5. 앱 초기화 및 데이터 로드
async function initApp() {
  setupEventListeners();
  initAiFeatures();

  try {
    state.sites = await fetchSites();
    if (!state.sites || state.sites.length === 0) {
      document.getElementById("previewContainer").innerHTML = "<div class='preview-loading'>등록된 현장이 없습니다. '+ 새 현장 추가'를 클릭하세요.</div>";
      return;
    }

    renderSiteSelect();

    // 저장된 마지막 현장 복원
    const savedSiteId = parseInt(localStorage.getItem("safety_last_site_id"), 10);
    const validSite = state.sites.find(s => s.id === savedSiteId) || state.sites[0];
    await selectSite(validSite.id);
  } catch (err) {
    console.error("초기 로드 에러:", err);
    document.getElementById("previewContainer").innerHTML = `<div class='preview-loading' style='color:red;'>오류 발생: ${err.message}</div>`;
  }
}

function renderSiteSelect() {
  const sel = document.getElementById("siteSelect");
  sel.innerHTML = state.sites.map(s => `<option value="${s.id}">${s.name}</option>`).join("");
}

async function selectSite(siteId) {
  state.currentSiteId = siteId;
  localStorage.setItem("safety_last_site_id", siteId);
  document.getElementById("siteSelect").value = siteId;

  // 사이트 정보 가져오기
  const res = await fetch(`/api/sites/${siteId}`);
  state.currentSite = await res.json();

  // 현장 정보 탭 폼 채우기
  fillSiteForm();
  fillOpeningForm();

  // 해당 현장의 월 목록 가져오기
  state.months = await fetchSiteMonths(siteId);
  renderMonthSelect();

  if (state.months.length === 0) {
    document.getElementById("previewContainer").innerHTML = "<div class='preview-loading'>해당 현장에 월 데이터가 없습니다. '+ 새 달'을 추가하세요.</div>";
    state.currentMonthId = null;
    state.currentMonthData = null;
    return;
  }

  // 저장된 마지막 월 복원
  const savedMonthId = parseInt(localStorage.getItem(`safety_last_month_id_${siteId}`), 10);
  const validMonth = state.months.find(m => m.id === savedMonthId) || state.months[state.months.length - 1];
  await selectMonth(validMonth.id);
}

function renderMonthSelect() {
  const sel = document.getElementById("monthSelect");
  sel.innerHTML = state.months.map(m => {
    const ymParts = m.ym.split("-");
    const label = ymParts.length === 2 ? `${ymParts[0]}년 ${parseInt(ymParts[1], 10)}월` : m.ym;
    return `<option value="${m.id}">${label}</option>`;
  }).join("");
}

async function selectMonth(monthId) {
  state.currentMonthId = monthId;
  localStorage.setItem(`safety_last_month_id_${state.currentSiteId}`, monthId);
  document.getElementById("monthSelect").value = monthId;

  await reloadMonthData();
}

async function reloadMonthData(opts = {}) {
  const run = () => _reloadMonthDataImpl(opts);
  state.reloadChain = (state.reloadChain || Promise.resolve()).then(run, run);
  return state.reloadChain;
}

async function _reloadMonthDataImpl(opts = {}) {
  if (!state.currentMonthId) return;
  state.isReloadingMonthData = true;
  try {
    state.currentMonthData = await fetchMonthDetail(state.currentMonthId);

    const activeEl = document.activeElement;
    const isEditingItems = Boolean(opts.keepEditing && activeEl && activeEl.closest("#categoryAccordions"));
    const isEditingSitePhotos = Boolean(opts.keepEditing && activeEl && activeEl.closest("#photoListSite"));
    const isEditingEvidencePhotos = Boolean(opts.keepEditing && activeEl && activeEl.closest("#photoListEvidence"));
    const isEditingMonthForm = Boolean(opts.keepEditing && activeEl && activeEl.closest("#monthForm"));

    // 1. 사이드패널 업데이트
    if (!isEditingMonthForm) {
      fillMonthForm();
    }
    if (!isEditingItems) {
      renderItemsAccordion();
    } else {
      updateAccordionSubtotals();
    }
    if (!isEditingSitePhotos) {
      renderPhotoTab("site");
    }
    if (!isEditingEvidencePhotos) {
      renderPhotoTab("evidence");
    }

    // 2. 중앙 A4 미리보기 렌더링
    renderPreview();
  } finally {
    state.isReloadingMonthData = false;
  }
}

function updateAccordionSubtotals() {
  if (!state.currentMonthData) return;
  const items = state.currentMonthData.items || [];
  let totalAmount = 0;
  for (let cat = 1; cat <= 9; cat++) {
    const subtotal = items.filter(it => it.category === cat).reduce((sum, it) => sum + parseInt(it.amount || 0, 10), 0);
    totalAmount += subtotal;
    const badge = document.getElementById(`catBadge-${cat}`);
    if (badge) badge.textContent = `₩${subtotal.toLocaleString()}`;
  }
  const totalEl = document.getElementById("sideTotalAmount");
  if (totalEl) totalEl.textContent = `₩${totalAmount.toLocaleString()}`;
}

// 6. 사이드패널 폼 채우기
function fillSiteForm() {
  const s = state.currentSite;
  if (!s) return;
  const activeEl = document.activeElement;
  const siteForm = document.getElementById("siteForm");
  if (activeEl && siteForm && siteForm.contains(activeEl)) return;

  document.getElementById("siteCompany").value = s.company || "";
  document.getElementById("siteName").value = s.name || "";
  document.getElementById("siteAddress").value = s.address || "";
  document.getElementById("siteRepresentative").value = s.ceo || "";
  document.getElementById("siteContractAmount").value = s.contract_amount || "";
  document.getElementById("sitePeriod").value = s.period || "";
  document.getElementById("siteClient").value = s.client || "";
  document.getElementById("siteSafetyBudget").value = s.safety_budget || "";
  document.getElementById("siteSafetyManager").value = s.safety_manager || "";
  document.getElementById("siteSiteRepresentative").value = s.site_manager || "";
}

function fillOpeningForm() {
  const s = state.currentSite;
  const container = document.getElementById("openingFields");
  if (!container || !s) return;

  const activeEl = document.activeElement;
  if (activeEl && container.contains(activeEl)) return;

  const opening = s.opening || {};
  let html = "";
  for (let cat = 1; cat <= 9; cat++) {
    const val = opening[cat] || 0;
    html += `
      <div class="opening-row">
        <label>${GAPJI_CATEGORIES[cat]}</label>
        <input type="number" class="opening-input" data-cat="${cat}" value="${val}" step="1">
      </div>
    `;
  }
  container.innerHTML = html;
}

function fillMonthForm() {
  const m = state.currentMonthData;
  if (!m) return;
  const activeEl = document.activeElement;
  document.getElementById("monthYm").value = m.ym || "";

  if (activeEl !== document.getElementById("monthProgressRate")) {
    const progPercent = m.progress_rate !== undefined ? (m.progress_rate * 100).toFixed(2) : "";
    document.getElementById("monthProgressRate").value = progPercent;
  }
  if (activeEl !== document.getElementById("monthWrittenDate")) {
    document.getElementById("monthWrittenDate").value = m.written_date || "";
  }

  const btnPull = document.getElementById("btnPullPrevious");
  if (btnPull) {
    const prevMonths = (state.months || []).filter(item => item.ym < (m.ym || ""));
    btnPull.disabled = prevMonths.length === 0;
  }
}

// 7. 사이드패널 항목 입력 아코디언 렌더링
function renderItemsAccordion() {
  const container = document.getElementById("categoryAccordions");
  if (!container || !state.currentMonthData) return;

  const items = state.currentMonthData.items || [];
  // 카테고리별 분류
  const itemsByCat = {};
  for (let i = 1; i <= 9; i++) itemsByCat[i] = [];
  items.forEach(it => {
    if (itemsByCat[it.category]) {
      itemsByCat[it.category].push(it);
    }
  });

  let totalAmount = 0;
  let html = "";

  for (let cat = 1; cat <= 9; cat++) {
    const catItems = itemsByCat[cat];
    const subtotal = catItems.reduce((sum, it) => sum + parseInt(it.amount || 0, 10), 0);
    totalAmount += subtotal;

    // 카테고리별 항목 카드 렌더링
    let itemsHtml = "";
    catItems.forEach(it => {
      itemsHtml += `
        <div class="item-card" data-item-id="${it.id}" data-category="${cat}">
          <div class="item-card-row1">
            <input type="date" class="item-input item-date" value="${it.used_date || ''}" title="사용일자">
            <input type="text" class="item-input item-desc" value="${escapeHtml(it.description || '')}" placeholder="사용내역" title="사용내역">
            <button type="button" class="btn-item-del" data-item-id="${it.id}" title="항목 삭제">&times;</button>
          </div>
          <div class="item-card-row2">
            <span style="font-size:11px;color:#64748b;">수량</span>
            <input type="number" step="any" class="item-input item-qty" value="${it.qty || 1}" title="수량">
            <span style="font-size:11px;color:#64748b;">단가</span>
            <input type="number" step="1" class="item-input item-price" value="${it.unit_price || 0}" title="단가">
            <span style="font-size:11px;color:#64748b;">금액</span>
            <input type="number" step="1" class="item-input item-amount" value="${it.amount || 0}" title="금액">
          </div>
        </div>
      `;
    });

    html += `
      <div class="cat-accordion" data-cat="${cat}">
        <div class="cat-header">
          <div class="cat-title">
            <span class="cat-arrow">▶</span>
            <span>${EULJI_CATEGORIES[cat]}</span>
          </div>
          <span class="cat-badge" id="catBadge-${cat}">₩${subtotal.toLocaleString()}</span>
        </div>
        <div class="cat-body">
          <div class="item-list" id="itemList-${cat}">
            ${itemsHtml}
          </div>
          <button type="button" class="btn-add-item" data-cat="${cat}">+ 행 추가</button>
        </div>
      </div>
    `;
  }

  container.innerHTML = html;
  document.getElementById("sideTotalAmount").textContent = `₩${totalAmount.toLocaleString()}`;

  // 첫 번째 카테고리나 항목이 있는 카테고리 열기
  const firstWithItems = Object.keys(itemsByCat).find(c => itemsByCat[c].length > 0) || "1";
  const acc = container.querySelector(`.cat-accordion[data-cat="${firstWithItems}"]`);
  if (acc) acc.classList.add("open");
}

function escapeHtml(str) {
  return String(str).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

// 8. 중앙 A4 미리보기 렌더링
function renderPreview() {
  const container = document.getElementById("previewContainer");
  if (!container || !state.currentMonthData || !state.currentSite) return;

  const ctxMonth = state.currentMonthData;
  const site = state.currentSite;
  const gapji = ctxMonth.gapji || {};

  const ymParts = ctxMonth.ym.split("-");
  const year = ymParts[0];
  const monthNum = parseInt(ymParts[1], 10);
  const ymKo = `${year}년 ${monthNum}월`;
  const projSingleLine = (site.name || "").replace(/[\r\n\t]+/g, " ").trim();

  let html = `
    <div class="preview-scale-wrapper" style="transform: scale(${state.zoom});">
      <!-- Page 1: 간지 -->
      <section id="page-cover" class="a4-page cover-page" data-page="cover">
        <div class="cover-header-title">${monthNum}월 산업안전관리비 사용내역</div>
        <div class="cover-middle-period">${ymKo}</div>
        <div class="cover-bottom-project editable-cell" data-edit-type="site-name" title="더블클릭하여 공사명 편집">${escapeHtml(projSingleLine)}</div>
      </section>

      <!-- Page 2: 갑지 -->
      <section id="page-gapji" class="a4-page gapji-page" data-page="gapji">
        <div class="gapji-outer-border">
          <div class="gapji-main-title">${ymKo} 산업안전보건관리비 사용내역서</div>

          <!-- 정보표 (2열×5행 + 사용기준금액 3행) -->
          <table class="gapji-table gapji-info-table">
            <colgroup>
              <col style="width: 14.9425%;">
              <col style="width: 28.7356%;">
              <col style="width: 18.3908%;">
              <col style="width: 17.6245%;">
              <col style="width: 20.3066%;">
            </colgroup>
            <tr style="height: 44pt;">
              <th>건설업체명</th>
              <td class="editable-cell text-left" data-edit-type="site-company">${escapeHtml(site.company || '')}</td>
              <th>공    사    명</th>
              <td colspan="2" class="editable-cell text-center whitespace-pre-line" data-edit-type="site-name">${escapeHtml((site.name || '').trim())}</td>
            </tr>
            <tr style="height: 32pt;">
              <th>소  재  지</th>
              <td class="editable-cell text-left" data-edit-type="site-address">${escapeHtml(site.address || '')}</td>
              <th>대    표    자</th>
              <td colspan="2" class="editable-cell text-center" data-edit-type="site-ceo">${escapeHtml(site.ceo || '')}</td>
            </tr>
            <tr style="height: 31pt;">
              <th>공 사 금 액</th>
              <td class="editable-cell text-right" data-edit-type="site-contract_amount">₩${formatCurrencyZero(site.contract_amount)}</td>
              <th>공  사  기  간</th>
              <td colspan="2" class="editable-cell text-center" data-edit-type="site-period">${escapeHtml(site.period || '')}</td>
            </tr>
            <tr style="height: 32pt;">
              <th>발  주  자</th>
              <td class="editable-cell text-left" data-edit-type="site-client">${escapeHtml(site.client || '')}</td>
              <th>누 계 공 정 율</th>
              <td colspan="2" class="editable-cell text-center" data-edit-type="month-progress_rate" title="더블클릭하여 공정율 편집">${formatPercent(ctxMonth.progress_rate)}</td>
            </tr>
            <tr style="height: 23pt;">
              <th rowspan="3">계  상  된<br>안전관리비</th>
              <td rowspan="3" class="editable-cell text-right" data-edit-type="site-safety_budget">₩${formatCurrencyZero(site.safety_budget)}</td>
              <th rowspan="3">공 사 진 척 에<br>따  른  사  용<br>기  준  금  액</th>
              <td class="gapji-sub-label">사용기준금액:</td>
              <td class="computed-cell text-right" title="을지 항목에서 계산됩니다">₩${formatCurrencyZero(gapji.base_amount)}</td>
            </tr>
            <tr style="height: 23pt;">
              <td class="gapji-sub-label">실 사용 금액:</td>
              <td class="computed-cell text-right" title="을지 항목에서 계산됩니다">₩${formatCurrencyZero(gapji.used)}</td>
            </tr>
            <tr style="height: 23pt;">
              <td class="gapji-sub-label">미 사용 금액:</td>
              <td class="computed-cell text-right" title="을지 항목에서 계산됩니다">₩${formatCurrencyZero(gapji.unused)}</td>
            </tr>
          </table>

          <!-- 갑지 9개 항목별 테이블 (5열) -->
          <table class="gapji-table gapji-item-table">
            <colgroup>
              <col style="width: 35.6322%;">
              <col style="width: 16.8582%;">
              <col style="width: 16.4751%;">
              <col style="width: 17.6245%;">
              <col style="width: 13.41%;">
            </colgroup>
            <thead>
              <tr style="height: 32pt;">
                <th>항        목</th>
                <th>전월누계<br>사용금액</th>
                <th>당    월<br>사용금액</th>
                <th>누    계<br>사용금액</th>
                <th>누계사용<br>비율(%)</th>
              </tr>
            </thead>
            <tbody>
              ${renderGapjiCategoryRows(gapji)}
            </tbody>
          </table>

          <!-- 하단 규정 문구 · 작성일 · 서명줄 -->
          <div class="gapji-bottom">
            <div>건설업 산업안전보건관리비 계상 및 사용기준 제10조 제1항의 규정에 의하여</div>
            <div>위와 같이 사용내역서를 작성하였습니다.</div>
            <div class="gapji-written-date editable-cell" data-edit-type="month-written_date" data-raw-date="${ctxMonth.written_date || ''}" title="더블클릭하여 작성일 편집">${formatWrittenDateKo(ctxMonth.written_date, year, monthNum)}</div>
            <div class="gapji-signatures">
              <div>안전관리자   <span class="editable-cell" data-edit-type="site-safety_manager" title="더블클릭하여 안전관리자 편집">${escapeHtml(site.safety_manager || ' ')}</span> (서 명 또는 인)</div>
              <div>현장소장     <span class="editable-cell" data-edit-type="site-site_manager" title="더블클릭하여 현장소장 편집">${escapeHtml(site.site_manager || ' ')}</span> (서 명 또는 인)</div>
            </div>
          </div>
        </div>
      </section>

      <!-- 을지 -->
      ${renderEuljiPages(ctxMonth, ymKo)}

      <!-- 공사사진첩 -->
      ${renderPhotoBoardPages("site", ctxMonth.photos || [], projSingleLine)}

      <!-- 증빙 -->
      ${renderPhotoBoardPages("evidence", ctxMonth.photos || [], projSingleLine)}
    </div>
  `;

  container.innerHTML = html;
}

function renderPhotoTab(kind) {
  const containerId = kind === "site" ? "photoListSite" : "photoListEvidence";
  const container = document.getElementById(containerId);
  if (!container || !state.currentMonthData) return;

  const photos = (state.currentMonthData.photos || []).filter(p => p.kind === kind);
  if (photos.length === 0) {
    container.innerHTML = `<div style="text-align:center;color:#94a3b8;font-size:12px;padding:16px;">등록된 ${kind === "site" ? "공사사진이" : "증빙이"} 없습니다.</div>`;
    return;
  }

  const monthItems = state.currentMonthData.items || [];
  let html = "";

  photos.forEach((p, idx) => {
    const thumbUrl = `/api/photos/${p.id}/image?thumb=1&r=${p.rotation || 0}`;
    if (kind === "site") {
      html += `
        <div class="photo-card" draggable="true" data-photo-id="${p.id}" data-kind="site">
          <div class="photo-card-top">
            <img class="photo-thumb" src="${thumbUrl}" alt="사진 ${idx + 1}">
            <div class="photo-card-meta">
              <div class="photo-card-header-row">
                <div class="photo-card-title-grp">
                  <input type="checkbox" class="photo-sel-chk" data-photo-id="${p.id}" title="선택">
                  <span>#${idx + 1}</span>
                </div>
                <div class="photo-card-actions">
                  <label class="photo-stamp-toggle" title="위치·일자 스탬프"><input type="checkbox" class="photo-stamp-chk" data-photo-id="${p.id}" ${(p.stamp === undefined || p.stamp === null || p.stamp) ? "checked" : ""}> 스탬프</label>
                  <button type="button" class="btn-photo-rotate" data-photo-id="${p.id}" data-rot="${p.rotation || 0}" title="90도 회전">⟳</button>
                  <button type="button" class="btn-photo-del" data-photo-id="${p.id}" title="삭제">🗑 삭제</button>
                </div>
              </div>
              <div class="photo-field-row">
                <label>위치</label>
                <input type="text" class="photo-input photo-location" value="${escapeHtml(p.location || '')}" placeholder="위치">
              </div>
            </div>
          </div>
          <div class="photo-card-fields">
            <div class="photo-field-row">
              <label>촬영일자</label>
              <input type="text" class="photo-input photo-date" value="${escapeHtml(p.taken_date || '')}" placeholder="2026.10.02">
            </div>
            <div class="photo-field-row">
              <label>내용</label>
              <input type="text" class="photo-input photo-content" value="${escapeHtml(p.content || '')}" placeholder="내용 입력">
            </div>
          </div>
        </div>
      `;
    } else {
      const optionsHtml = `<option value="">을지 항목 연결 (선택)</option>` +
        monthItems.map(it => `<option value="${it.id}" ${p.item_id === it.id ? "selected" : ""}>[${it.category}] ${escapeHtml(it.description || '')} (${formatCurrencyZero(it.amount)}원)</option>`).join("");

      html += `
        <div class="photo-card" draggable="true" data-photo-id="${p.id}" data-kind="evidence">
          <div class="photo-card-top">
            <img class="photo-thumb" src="${thumbUrl}" alt="증빙 ${idx + 1}">
            <div class="photo-card-meta">
              <div class="photo-card-header-row">
                <div class="photo-card-title-grp">
                  <input type="checkbox" class="photo-sel-chk" data-photo-id="${p.id}" title="선택">
                  <span>#${idx + 1}</span>
                </div>
                <div class="photo-card-actions">
                  <button type="button" class="btn-photo-rotate" data-photo-id="${p.id}" data-rot="${p.rotation || 0}" title="90도 회전">⟳</button>
                  <button type="button" class="btn-photo-del" data-photo-id="${p.id}" title="삭제">🗑 삭제</button>
                </div>
              </div>
              <div class="photo-field-row">
                <label>항목연결</label>
                <select class="photo-item-link" data-photo-id="${p.id}">${optionsHtml}</select>
              </div>
            </div>
          </div>
          <div class="photo-card-fields">
            <div class="photo-field-row">
              <label>거래일자</label>
              <input type="text" class="photo-input photo-date" value="${escapeHtml(p.taken_date || '')}" placeholder="2026.10.02">
            </div>
            <div class="photo-field-row">
              <label>금액(VAT)</label>
              <input type="number" step="1" class="photo-input photo-amount" value="${p.amount !== null && p.amount !== undefined ? p.amount : ''}" placeholder="부가세 포함 금액">
            </div>
            <div class="photo-field-row">
              <label>내용</label>
              <input type="text" class="photo-input photo-content" value="${escapeHtml(p.content || '')}" placeholder="내용 입력">
            </div>
          </div>
        </div>
      `;
    }
  });

  container.innerHTML = html;
  updatePhotoBatchBar(kind);
}

function updatePhotoBatchBar(kind) {
  const listId = kind === "site" ? "photoListSite" : "photoListEvidence";
  const selAllId = kind === "site" ? "selectAllSite" : "selectAllEvidence";
  const countId = kind === "site" ? "selectedCountSite" : "selectedCountEvidence";
  const btnId = kind === "site" ? "btnBatchDelSite" : "btnBatchDelEvidence";

  const listEl = document.getElementById(listId);
  const selAllEl = document.getElementById(selAllId);
  const countEl = document.getElementById(countId);
  const btnEl = document.getElementById(btnId);
  if (!listEl || !selAllEl || !countEl || !btnEl) return;

  const chks = Array.from(listEl.querySelectorAll(".photo-sel-chk"));
  const checkedCnt = chks.filter(c => c.checked).length;
  countEl.textContent = `${checkedCnt}장 선택됨`;
  btnEl.disabled = checkedCnt === 0;
  selAllEl.checked = chks.length > 0 && checkedCnt === chks.length;
}

function renderPhotoBoardPages(kind, allPhotos, projSingleLine) {
  const photos = allPhotos.filter(p => p.kind === kind);
  if (photos.length === 0) return "";

  const sectionId = kind === "site" ? "page-photos" : "page-evidence";
  let html = "";

  for (let i = 0; i < photos.length; i += 2) {
    const p1 = photos[i];
    const p2 = photos[i + 1] || null;
    const pageIdAttr = i === 0 ? `id="${sectionId}"` : "";

    const renderSlot = (p) => {
      if (!p) return "";
      const imgUrl = `/api/photos/${p.id}/image?thumb=1&r=${p.rotation || 0}`;
      if (kind === "site") {
        const showStamp = (p.stamp === undefined || p.stamp === null || Boolean(p.stamp));
        const stampHtml = showStamp
          ? `<div class="pb-stamp-overlay"><div>위 치 : ${escapeHtml(p.location || '')}</div><div>일 자 : ${escapeHtml(formatPhotoDate(p.taken_date || ''))}</div></div>`
          : "";
        return `
          <div class="pb-slot" data-photo-id="${p.id}" data-kind="site">
            <button type="button" class="btn-pb-slot-del" data-photo-id="${p.id}" title="이 사진 삭제">🗑 삭제</button>
            <div class="pb-img-box"><img src="${imgUrl}" alt="공사사진">${stampHtml}</div>
            <table class="pb-table">
              <tr>
                <th>위    치</th>
                <td class="editable-cell" data-edit-photo-field="location" title="더블클릭하여 위치 수정">${escapeHtml(p.location || '')}</td>
                <th>촬 영 일 자</th>
                <td class="editable-cell" data-edit-photo-field="taken_date" title="더블클릭하여 촬영일자 수정">${escapeHtml(formatPhotoDate(p.taken_date || ''))}</td>
              </tr>
              <tr>
                <th>내       용</th>
                <td colspan="3" class="editable-cell text-left" data-edit-photo-field="content" title="더블클릭하여 내용 수정">${escapeHtml(p.content || '')}</td>
              </tr>
            </table>
          </div>
        `;
      } else {
        const amtText = p.amount !== null && p.amount !== undefined ? `₩${formatCurrencyZero(p.amount)}` : "";
        return `
          <div class="pb-slot" data-photo-id="${p.id}" data-kind="evidence">
            <button type="button" class="btn-pb-slot-del" data-photo-id="${p.id}" title="이 증빙 삭제">🗑 삭제</button>
            <div class="pb-img-box"><img src="${imgUrl}" alt="증빙"></div>
            <table class="pb-table">
              <tr>
                <th>거 래 일 자</th>
                <td class="editable-cell" data-edit-photo-field="taken_date" title="더블클릭하여 거래일자 수정">${escapeHtml(formatPhotoDate(p.taken_date || ''))}</td>
                <th>금    액</th>
                <td class="editable-cell" data-edit-photo-field="amount" title="더블클릭하여 금액 수정">${amtText}</td>
              </tr>
              <tr>
                <th>내       용</th>
                <td colspan="3" class="editable-cell text-left" data-edit-photo-field="content" title="더블클릭하여 내용 수정">${escapeHtml(p.content || '')}</td>
              </tr>
            </table>
          </div>
        `;
      }
    };

    html += `
      <section ${pageIdAttr} class="a4-page photoboard-page" data-page="${kind}">
        <div class="pb-title">사  진  대  지</div>
        <div class="pb-project">공사명 : ${escapeHtml(projSingleLine)}</div>
        <div class="pb-slots">
          ${renderSlot(p1)}
          ${renderSlot(p2)}
        </div>
      </section>
    `;
  }

  return html;
}

function renderGapjiCategoryRows(gapji) {
  const cats = gapji.categories || [];
  const total = gapji.total || { prev: 0, cur: 0, cum: 0, ratio: 0 };
  let html = `
    <tr class="gapji-budget-row" style="height: 25pt;">
      <td colspan="5" class="text-center">예   산   총   액</td>
    </tr>
  `;
  cats.forEach(c => {
    const isCat3 = c.category === 3;
    const rowHeight = isCat3 ? "40pt" : "25.5pt";
    const catName = GAPJI_CATEGORIES[c.category] || c.name || "";
    const catNameHtml = isCat3
      ? "3. 개인보호구 및<br>&nbsp;&nbsp;&nbsp;&nbsp;안전장구 구입비 등"
      : escapeHtml(catName);

    html += `
      <tr style="height: ${rowHeight};">
        <td class="text-left" style="${isCat3 ? 'line-height: 1.25;' : ''}">${catNameHtml}</td>
        <td class="text-right computed-cell" title="을지 항목에서 계산됩니다">${formatCurrency(c.prev)}</td>
        <td class="text-right computed-cell text-red" title="을지 항목에서 계산됩니다">${formatCurrency(c.cur)}</td>
        <td class="text-right computed-cell" title="을지 항목에서 계산됩니다">${formatCurrency(c.cum)}</td>
        <td class="text-right computed-cell" title="을지 항목에서 계산됩니다">${formatPercent(c.ratio)}</td>
      </tr>
    `;
  });

  // 합계 행
  html += `
    <tr class="row-total" style="background-color:#f2f2f2; height: 26pt;">
      <td class="text-center">합       계</td>
      <td class="text-right computed-cell">${formatCurrency(total.prev)}</td>
      <td class="text-right computed-cell text-red">${formatCurrency(total.cur)}</td>
      <td class="text-right computed-cell">${formatCurrency(total.cum || gapji.used)}</td>
      <td class="text-right computed-cell">${formatPercent(total.ratio)}</td>
    </tr>
  `;

  return html;
}

function renderEuljiPages(ctxMonth, ymKo) {
  const items = ctxMonth.items || [];
  const itemsByCat = {};
  for (let i = 1; i <= 9; i++) itemsByCat[i] = [];
  items.forEach(it => {
    if (itemsByCat[it.category]) itemsByCat[it.category].push(it);
  });

  let totalAmount = 0;
  let rowsHtml = "";

  for (let cat = 1; cat <= 9; cat++) {
    const catName = EULJI_CATEGORIES[cat];
    const catItems = itemsByCat[cat];
    const subtotal = catItems.reduce((sum, it) => sum + parseInt(it.amount || 0, 10), 0);
    totalAmount += subtotal;

    if (catItems.length === 0) {
      // 빈 행: B~E 공백, F "-"
      rowsHtml += `
        <tr class="preview-empty-row" data-category="${cat}">
          <td class="col-cat text-left">${catName}</td>
          <td class="col-date"></td>
          <td class="col-desc"></td>
          <td class="col-qty"></td>
          <td class="col-price"></td>
          <td class="col-amount text-center">-</td>
        </tr>
        <tr class="row-subtotal">
          <td class="col-cat"></td>
          <td colspan="5" class="text-right">₩0</td>
        </tr>
      `;
    } else {
      catItems.forEach((it, idx) => {
        const catTd = idx === 0 ? `<td class="col-cat text-left" rowspan="${catItems.length}">${catName}</td>` : "";
        const formattedDate = formatItemDate(it.used_date || "");

        rowsHtml += `
          <tr class="preview-row-interactive" data-item-id="${it.id}" data-category="${cat}">
            ${idx === 0 ? catTd : ""}
            <td class="col-date editable-cell" data-edit-field="used_date" data-raw-date="${it.used_date || ''}" title="더블클릭하여 날짜 수정">${formattedDate}</td>
            <td class="col-desc editable-cell" data-edit-field="description" title="더블클릭하여 내역 수정">${escapeHtml(it.description || '')}</td>
            <td class="col-qty editable-cell" data-edit-field="qty" title="더블클릭하여 수량 수정">${formatQty(it.qty)}</td>
            <td class="col-price editable-cell" data-edit-field="unit_price" title="더블클릭하여 단가 수정">${formatCurrencyZero(it.unit_price)}</td>
            <td class="col-amount editable-cell" data-edit-field="amount" title="더블클릭하여 금액 수정">${formatCurrencyZero(it.amount)}</td>
            <div class="preview-row-actions">
              <button type="button" class="btn-preview-action btn-preview-add" data-cat="${cat}" title="아래에 행 추가">+</button>
              <button type="button" class="btn-preview-action btn-preview-del" data-item-id="${it.id}" title="삭제">&times;</button>
            </div>
          </tr>
        `;
      });

      // 소계 행
      rowsHtml += `
        <tr class="row-subtotal">
          <td class="col-cat"></td>
          <td colspan="5" class="text-right">₩${subtotal.toLocaleString()}</td>
        </tr>
      `;
    }
  }

  // 총 합계 행
  rowsHtml += `
    <tr class="row-total">
      <td class="col-cat text-center">총  합  계</td>
      <td colspan="5" class="text-right">₩${totalAmount.toLocaleString()}</td>
    </tr>
  `;

  return `
    <section id="page-eulji" class="a4-page eulji-page" data-page="eulji">
      <div class="eulji-main-title">${ymKo} 항목별 사용내역</div>
      <table class="eulji-table">
        <thead>
          <tr>
            <th class="col-cat">항        목</th>
            <th class="col-date">사용일자</th>
            <th class="col-desc">사  용  내  역</th>
            <th class="col-qty">수 량</th>
            <th class="col-price">단 가</th>
            <th class="col-amount">금   액</th>
          </tr>
        </thead>
        <tbody>
          ${rowsHtml}
        </tbody>
      </table>
    </section>
  `;
}

// 9. 이벤트 리스너 설정
function setupEventListeners() {
  // 사이드바 토글
  document.getElementById("btnToggleSidebar").addEventListener("click", () => {
    document.getElementById("sidebar").classList.toggle("collapsed");
  });

  // 사이트 변경
  document.getElementById("siteSelect").addEventListener("change", (e) => {
    selectSite(parseInt(e.target.value, 10));
  });

  // 월 변경
  document.getElementById("monthSelect").addEventListener("change", (e) => {
    selectMonth(parseInt(e.target.value, 10));
  });

  // 줌 조절
  document.getElementById("btnZoomIn").addEventListener("click", () => setZoom(state.zoom + 0.1));
  document.getElementById("btnZoomOut").addEventListener("click", () => setZoom(state.zoom - 0.1));
  document.getElementById("btnZoomReset").addEventListener("click", () => setZoom(1.0));

  // 내보내기 및 인쇄 미리보기 버튼
  const btnPrint = document.getElementById("btnPrintPreview") || document.getElementById("btnExportPdf");
  if (btnPrint) {
    btnPrint.addEventListener("click", () => {
      if (!state.currentMonthId) {
        alert("선택된 월이 없습니다.");
        return;
      }
      openPrintPreviewModal();
    });
  }
  const btnDownloadPdf = document.getElementById("btnDownloadPdf");
  if (btnDownloadPdf) {
    btnDownloadPdf.addEventListener("click", () => {
      if (!state.currentMonthId) {
        alert("선택된 월이 없습니다.");
        return;
      }
      window.location.href = `/api/months/${state.currentMonthId}/export?fmt=pdf&download=1`;
    });
  }
  document.getElementById("btnExportXlsx").addEventListener("click", () => {
    if (!state.currentMonthId) return;
    window.location.href = `/api/months/${state.currentMonthId}/export?fmt=xlsx`;
  });

  // 사이드바 탭 전환
  document.querySelectorAll(".tab-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab-btn").forEach(b => b.classList.remove("active"));
      document.querySelectorAll(".tab-pane").forEach(p => p.classList.remove("active"));

      btn.classList.add("active");
      const tabId = `tab-${btn.dataset.tab}`;
      const pane = document.getElementById(tabId);
      if (pane) pane.classList.add("active");
    });
  });

  // 아코디언 헤더 클릭 토글
  document.getElementById("categoryAccordions").addEventListener("click", (e) => {
    const header = e.target.closest(".cat-header");
    if (header) {
      header.closest(".cat-accordion").classList.toggle("open");
    }
  });

  // 미리보기 TOC 버튼 클릭 스크롤 이동
  document.querySelectorAll(".toc-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".toc-btn").forEach(b => b.classList.remove("active"));
      btn.classList.add("active");

      const target = btn.dataset.target;
      if (target === "all") {
        document.getElementById("previewContainer").scrollTo({ top: 0, behavior: "smooth" });
      } else {
        const pageEl = document.getElementById(target);
        if (pageEl) pageEl.scrollIntoView({ behavior: "smooth", block: "start" });
      }
    });
  });

  // --- 사이드패널 입력 이벤트 (300ms 디바운스 자동저장) ---
  // 항목 수정 (날짜, 내역, 수량, 단가, 금액)
  const accordions = document.getElementById("categoryAccordions");
  accordions.addEventListener("input", (e) => {
    const card = e.target.closest(".item-card");
    if (!card) return;

    const itemId = parseInt(card.dataset.itemId, 10);
    const cat = parseInt(card.dataset.category, 10);

    // 수량 * 단가 자동 계산
    if (e.target.classList.contains("item-qty") || e.target.classList.contains("item-price")) {
      const qty = parseFloat(card.querySelector(".item-qty").value) || 0;
      const price = parseInt(card.querySelector(".item-price").value, 10) || 0;
      card.querySelector(".item-amount").value = Math.round(qty * price);
    }

    debounceSave(`item-${itemId}`, 300, async () => {
      const dateVal = card.querySelector(".item-date").value;
      const descVal = card.querySelector(".item-desc").value;
      const qtyVal = parseFloat(card.querySelector(".item-qty").value) || 1.0;
      const priceVal = parseInt(card.querySelector(".item-price").value, 10) || 0;
      const amountVal = parseInt(card.querySelector(".item-amount").value, 10) || 0;

      await apiUpdateItem(state.currentMonthId, itemId, {
        used_date: dateVal,
        description: descVal,
        qty: qtyVal,
        unit_price: priceVal,
        amount: amountVal
      });
      await reloadMonthData({ keepEditing: true });
    });
  });

  // 항목 카드 포커스아웃 시 디바운스 즉시 저장 및 목록 재그림 (정렬/번호 갱신)
  accordions.addEventListener("focusout", async (e) => {
    if (state.isReloadingMonthData) return;
    const card = e.target.closest(".item-card");
    if (!card) return;

    const nextEl = e.relatedTarget || (document.activeElement !== document.body ? document.activeElement : null);
    if (nextEl && card.contains(nextEl)) return;

    const itemId = parseInt(card.dataset.itemId, 10);
    await runPendingDebounce(`item-${itemId}`);

    let targetItemId = null;
    let targetClass = null;
    if (nextEl && accordions.contains(nextEl)) {
      const nextCard = nextEl.closest(".item-card");
      if (nextCard) {
        targetItemId = nextCard.dataset.itemId;
        for (const cls of ["item-date", "item-desc", "item-qty", "item-price", "item-amount"]) {
          if (nextEl.classList.contains(cls)) {
            targetClass = cls;
            break;
          }
        }
      }
    }

    await reloadMonthData();

    if (targetItemId && targetClass) {
      const newCard = accordions.querySelector(`.item-card[data-item-id="${targetItemId}"]`);
      newCard?.querySelector(`.${targetClass}`)?.focus();
    }
  });

  // 항목 포커스 시 미리보기 해당 행 강조 및 스크롤
  accordions.addEventListener("focusin", (e) => {
    const card = e.target.closest(".item-card");
    if (!card) return;
    const itemId = card.dataset.itemId;
    highlightPreviewRow(itemId);
  });

  // 항목 삭제 버튼
  accordions.addEventListener("click", async (e) => {
    const delBtn = e.target.closest(".btn-item-del");
    if (!delBtn) return;
    const itemId = parseInt(delBtn.dataset.itemId, 10);
    if (!confirm("이 항목을 삭제하시겠습니까?")) return;

    await apiDeleteItem(state.currentMonthId, itemId);
    await reloadMonthData();
  });

  // 행 추가 버튼
  accordions.addEventListener("click", async (e) => {
    const addBtn = e.target.closest(".btn-add-item");
    if (!addBtn) return;
    const cat = parseInt(addBtn.dataset.cat, 10);
    await addNewItem(cat);
  });

  // 월 정보 입력
  document.getElementById("monthProgressRate").addEventListener("input", (e) => {
    debounceSave("month-progress", 300, async () => {
      const val = parseFloat(e.target.value);
      const rate = isNaN(val) ? 0 : val / 100.0;
      await apiUpdateMonth(state.currentMonthId, { progress_rate: rate });
      await reloadMonthData({ keepEditing: true });
    });
  });

  document.getElementById("monthWrittenDate").addEventListener("input", (e) => {
    debounceSave("month-date", 300, async () => {
      await apiUpdateMonth(state.currentMonthId, { written_date: e.target.value });
      await reloadMonthData({ keepEditing: true });
    });
  });

  // 직전 달에서 다시 가져오기
  document.getElementById("btnPullPrevious").addEventListener("click", async () => {
    if (!state.currentMonthId) return;
    const chkProgress = document.getElementById("chkPullProgress").checked;
    const chkItems = document.getElementById("chkPullItems").checked;
    if (!chkProgress && !chkItems) {
      alert("가져올 항목(공정율 또는 을지 항목)을 1개 이상 선택해주세요.");
      return;
    }

    const prevMonths = (state.months || []).filter(m => m.ym < (state.currentMonthData?.ym || ""));
    if (prevMonths.length === 0) {
      alert("직전 달이 없습니다.");
      return;
    }
    const prevM = prevMonths[prevMonths.length - 1];

    if (chkItems) {
      const curCount = (state.currentMonthData?.items || []).length;
      let prevCount = 0;
      try {
        const prevData = await (await fetch(`/api/months/${prevM.id}`)).json();
        prevCount = (prevData.items || []).length;
      } catch (e) {}
      const confirmMsg = curCount > 0
        ? `현재 을지 ${curCount}건을 지우고 ${prevM.ym} 항목 ${prevCount}건으로 바꿉니다. 계속하시겠습니까?`
        : `${prevM.ym}의 을지 항목 ${prevCount}건을 가져오시겠습니까?`;
      if (!confirm(confirmMsg)) return;
    }

    const res = await fetch(`/api/months/${state.currentMonthId}/pull-previous`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ progress: chkProgress, items: chkItems })
    });
    if (!res.ok) {
      const err = await res.json();
      alert(`직전 달 가져오기 실패: ${err.detail || "오류"}`);
      return;
    }
    const result = await res.json();
    await reloadMonthData();
    let msg = `${result.from_ym} 직전 달 데이터 반영 완료: `;
    const parts = [];
    if (chkProgress) parts.push("공정율");
    if (chkItems) parts.push(`을지 ${result.copied_items}건`);
    alert(msg + parts.join(", "));
  });

  // 월 삭제
  document.getElementById("btnDeleteMonth").addEventListener("click", async () => {
    if (!confirm("정말 이 달을 삭제하시겠습니까? 되돌릴 수 없습니다.")) return;
    if (!confirm("모든 입력 항목과 계산 데이터가 삭제됩니다. 계속 진행할까요?")) return;

    await apiDeleteMonth(state.currentMonthId);
    state.months = await fetchSiteMonths(state.currentSiteId);
    renderMonthSelect();
    if (state.months.length > 0) {
      await selectMonth(state.months[0].id);
    } else {
      document.getElementById("previewContainer").innerHTML = "<div class='preview-loading'>월 데이터가 없습니다.</div>";
    }
  });

  // 현장 정보 입력
  const siteFields = [
    "siteCompany", "siteName", "siteAddress", "siteRepresentative",
    "siteContractAmount", "sitePeriod", "siteClient", "siteSafetyBudget",
    "siteSafetyManager", "siteSiteRepresentative"
  ];
  siteFields.forEach(fId => {
    const el = document.getElementById(fId);
    if (!el) return;
    el.addEventListener("input", () => {
      debounceSave("site-meta", 300, async () => {
        const payload = {
          company: document.getElementById("siteCompany").value,
          name: document.getElementById("siteName").value,
          address: document.getElementById("siteAddress").value,
          ceo: document.getElementById("siteRepresentative").value,
          contract_amount: parseInt(document.getElementById("siteContractAmount").value, 10) || 0,
          period: document.getElementById("sitePeriod").value,
          client: document.getElementById("siteClient").value,
          safety_budget: parseInt(document.getElementById("siteSafetyBudget").value, 10) || 0,
          safety_manager: document.getElementById("siteSafetyManager").value,
          site_manager: document.getElementById("siteSiteRepresentative").value
        };
        await apiUpdateSite(state.currentSiteId, payload);
        state.currentSite = await (await fetch(`/api/sites/${state.currentSiteId}`)).json();
        await reloadMonthData({ keepEditing: true });
      });
    });
  });

  // 개시 누계 입력
  document.getElementById("openingFields").addEventListener("input", (e) => {
    if (!e.target.classList.contains("opening-input")) return;
    debounceSave("opening-data", 300, async () => {
      const inputs = document.querySelectorAll(".opening-input");
      const opening = {};
      inputs.forEach(inp => {
        const cat = inp.dataset.cat;
        opening[cat] = parseInt(inp.value, 10) || 0;
      });
      await apiUpdateOpening(state.currentSiteId, opening);
      await reloadMonthData({ keepEditing: true });
    });
  });

  // --- 미리보기 인터랙션 ---
  const preview = document.getElementById("previewContainer");

  // 1. 단일 클릭: 사이드패널 연동
  preview.addEventListener("click", (e) => {
    // 미리보기 행 액션 버튼 클릭
    const addBtn = e.target.closest(".btn-preview-add");
    if (addBtn) {
      const cat = parseInt(addBtn.dataset.cat, 10);
      addNewItem(cat);
      return;
    }

    const delBtn = e.target.closest(".btn-preview-del");
    if (delBtn) {
      const itemId = parseInt(delBtn.dataset.itemId, 10);
      if (confirm("이 항목을 삭제하시겠습니까?")) {
        apiDeleteItem(state.currentMonthId, itemId).then(reloadMonthData);
      }
      return;
    }

    // 을지 행 클릭 시 사이드패널 포커스
    const row = e.target.closest(".preview-row-interactive");
    if (row && !e.target.classList.contains("inline-edit-input")) {
      const itemId = row.dataset.itemId;
      const cat = row.dataset.category;

      // 사이드패널 항목 입력 탭 활성화
      document.querySelector('.tab-btn[data-tab="items"]').click();

      // 카테고리 아코디언 열기
      const acc = document.querySelector(`.cat-accordion[data-cat="${cat}"]`);
      if (acc) acc.classList.add("open");

      // 해당 카드 강조 및 포커스
      const card = document.querySelector(`.item-card[data-item-id="${itemId}"]`);
      if (card) {
        document.querySelectorAll(".item-card").forEach(c => c.classList.remove("highlight-row"));
        card.classList.add("highlight-row");
        card.scrollIntoView({ behavior: "smooth", block: "center" });
        const input = card.querySelector(".item-desc") || card.querySelector(".item-date");
        if (input) input.focus();
      }
    }

    // 계산된 셀 클릭 시 툴팁
    const computedCell = e.target.closest(".computed-cell");
    if (computedCell) {
      showTooltip(e.clientX, e.clientY, "을지 항목에서 자동 계산됩니다");
    }

    // 사진대지 슬롯 내 삭제 버튼 클릭 -> 확인 후 삭제
    const pbDelBtn = e.target.closest(".btn-pb-slot-del");
    if (pbDelBtn) {
      e.stopPropagation();
      const pid = parseInt(pbDelBtn.dataset.photoId, 10);
      if (confirm("이 사진을 삭제하시겠습니까?")) {
        apiDeletePhoto(pid).then(reloadMonthData);
      }
      return;
    }

    // 사진대지 슬롯 클릭 -> 사이드패널 사진첩/증빙 탭 및 해당 카드 포커스
    const pbSlot = e.target.closest(".pb-slot");
    if (pbSlot && !e.target.classList.contains("inline-edit-input")) {
      const pid = pbSlot.dataset.photoId;
      const pkind = pbSlot.dataset.kind;
      const tabName = pkind === "site" ? "photos" : "evidence";
      document.querySelector(`.tab-btn[data-tab="${tabName}"]`).click();

      const card = document.querySelector(`.photo-card[data-photo-id="${pid}"]`);
      if (card) {
        document.querySelectorAll(".photo-card").forEach(c => c.classList.remove("highlight-row"));
        card.classList.add("highlight-row");
        card.scrollIntoView({ behavior: "smooth", block: "center" });
        const inp = card.querySelector(".photo-content") || card.querySelector(".photo-input");
        if (inp) inp.focus();
      }
    }
  });

  // --- 사진첩 & 증빙 업로드 / 편집 / 순서 변경 ---
  function bindPhotoUpload(zoneId, inputId, btnId, kind) {
    const zone = document.getElementById(zoneId);
    const fileInput = document.getElementById(inputId);
    const btn = document.getElementById(btnId);
    if (!zone || !fileInput || !btn) return;

    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      fileInput.click();
    });
    zone.addEventListener("click", () => fileInput.click());
    fileInput.addEventListener("change", async () => {
      if (fileInput.files.length > 0 && state.currentMonthId) {
        await apiUploadPhotos(state.currentMonthId, kind, fileInput.files);
        fileInput.value = "";
        await reloadMonthData();
      }
    });
    zone.addEventListener("dragover", (e) => {
      e.preventDefault();
      zone.classList.add("drag-over");
    });
    zone.addEventListener("dragleave", () => zone.classList.remove("drag-over"));
    zone.addEventListener("drop", async (e) => {
      e.preventDefault();
      zone.classList.remove("drag-over");
      if (e.dataTransfer.files.length > 0 && state.currentMonthId) {
        await apiUploadPhotos(state.currentMonthId, kind, e.dataTransfer.files);
        await reloadMonthData();
      }
    });
  }
  bindPhotoUpload("dropZoneSite", "fileInputSite", "btnUploadSite", "site");
  bindPhotoUpload("dropZoneEvidence", "fileInputEvidence", "btnUploadEvidence", "evidence");

  // --- 증빙 클립보드 붙여넣기 (SC-7) ---
  function showEvidencePasteStatus(msg, isWarn = false) {
    const el = document.getElementById("evidencePasteStatus");
    if (!el) return;
    el.textContent = msg;
    el.className = isWarn ? "paste-status warn" : "paste-status";
    clearTimeout(el._hideTimer);
    el._hideTimer = setTimeout(() => el.classList.add("hidden"), 3500);
  }

  function makeClipboardImageFile(blob, idx) {
    const mime = (blob.type || "image/png").toLowerCase();
    const extMap = {
      "image/png": ".png",
      "image/jpeg": ".jpg",
      "image/jpg": ".jpg",
      "image/webp": ".webp",
      "image/bmp": ".bmp",
      "image/gif": ".gif"
    };
    const ext = extMap[mime] || ".png";
    const d = new Date();
    const pad = (n) => String(n).padStart(2, "0");
    const stamp = `${d.getFullYear()}${pad(d.getMonth() + 1)}${pad(d.getDate())}_${pad(d.getHours())}${pad(d.getMinutes())}${pad(d.getSeconds())}`;
    return new File([blob], `clip_${stamp}_${idx}${ext}`, { type: mime });
  }

  async function uploadEvidenceClipboardFiles(files) {
    if (!state.currentMonthId) {
      showEvidencePasteStatus("먼저 월을 선택하세요.", true);
      return;
    }
    const created = await apiUploadPhotos(state.currentMonthId, "evidence", files);
    await reloadMonthData();
    showEvidencePasteStatus(`클립보드 이미지 ${created.length}장을 증빙에 추가했습니다.`);

    if (created.length > 0) {
      const firstId = created[0].id;
      const card = document.querySelector(`#photoListEvidence .photo-card[data-photo-id="${firstId}"]`);
      if (card) {
        document.querySelectorAll("#photoListEvidence .photo-card").forEach(c => c.classList.remove("highlight-row"));
        card.classList.add("highlight-row");
        card.scrollIntoView({ behavior: "smooth", block: "center" });
        const dateInp = card.querySelector(".photo-date");
        if (dateInp) {
          dateInp.classList.add("date-check-highlight");
          dateInp.focus();
        }
      }
    }
  }

  document.addEventListener("paste", async (e) => {
    // 증빙 탭이 활성일 때만 동작
    if (!document.getElementById("tab-evidence")?.classList.contains("active")) return;

    const cd = e.clipboardData;
    if (!cd) return;

    const rawImages = [];
    if (cd.items && cd.items.length > 0) {
      for (const item of cd.items) {
        if (item.kind === "file" && item.type && item.type.startsWith("image/")) {
          const f = item.getAsFile();
          if (f) rawImages.push(f);
        }
      }
    }
    // items 에서 이미지를 못 찾았을 때만 files 확인 (중복 방지)
    if (rawImages.length === 0 && cd.files && cd.files.length > 0) {
      for (const f of cd.files) {
        if (f.type && f.type.startsWith("image/")) {
          rawImages.push(f);
        }
      }
    }

    // 이미지가 없으면 기본 텍스트 붙여넣기 동작 유지
    if (rawImages.length === 0) return;

    e.preventDefault();
    const renamed = rawImages.map((f, i) => makeClipboardImageFile(f, i + 1));
    await uploadEvidenceClipboardFiles(renamed);
  });

  document.getElementById("btnPasteEvidence")?.addEventListener("click", async (e) => {
    e.stopPropagation();
    if (!navigator.clipboard || !navigator.clipboard.read) {
      showEvidencePasteStatus("Ctrl+V 를 눌러 붙여넣으세요.", true);
      return;
    }
    try {
      const clipItems = await navigator.clipboard.read();
      const rawImages = [];
      for (const item of clipItems) {
        const imgType = item.types.find(t => t.startsWith("image/"));
        if (imgType) {
          const blob = await item.getType(imgType);
          rawImages.push(blob);
        }
      }
      if (rawImages.length === 0) {
        showEvidencePasteStatus("클립보드에 이미지가 없습니다. Ctrl+V 를 눌러 붙여넣으세요.", true);
        return;
      }
      const renamed = rawImages.map((b, i) => makeClipboardImageFile(b, i + 1));
      await uploadEvidenceClipboardFiles(renamed);
    } catch (err) {
      showEvidencePasteStatus("Ctrl+V 를 눌러 붙여넣으세요.", true);
    }
  });

  function bindPhotoCardList(listId, kind) {
    const listEl = document.getElementById(listId);
    if (!listEl) return;

    listEl.addEventListener("input", (e) => {
      const card = e.target.closest(".photo-card");
      if (!card || e.target.classList.contains("photo-item-link")) return;
      const pid = parseInt(card.dataset.photoId, 10);
      debounceSave(`photo-${pid}`, 300, async () => {
        const payload = {
          taken_date: card.querySelector(".photo-date")?.value || "",
          content: card.querySelector(".photo-content")?.value || ""
        };
        if (kind === "site") {
          payload.location = card.querySelector(".photo-location")?.value || "";
        } else {
          const amtStr = card.querySelector(".photo-amount")?.value;
          payload.amount = amtStr !== "" && amtStr !== undefined ? parseInt(amtStr, 10) : null;
        }
        await apiUpdatePhoto(pid, payload);
        await reloadMonthData({ keepEditing: true });
      });
    });

    listEl.addEventListener("focusout", async (e) => {
      if (state.isReloadingMonthData) return;
      const card = e.target.closest(".photo-card");
      if (!card) return;

      const nextEl = e.relatedTarget || (document.activeElement !== document.body ? document.activeElement : null);
      if (nextEl && card.contains(nextEl)) return;

      const pid = parseInt(card.dataset.photoId, 10);
      await runPendingDebounce(`photo-${pid}`);

      let targetPid = null;
      let targetClass = null;
      if (nextEl && listEl.contains(nextEl)) {
        const nextCard = nextEl.closest(".photo-card");
        if (nextCard) {
          targetPid = nextCard.dataset.photoId;
          for (const cls of ["photo-date", "photo-location", "photo-content", "photo-amount"]) {
            if (nextEl.classList.contains(cls)) {
              targetClass = cls;
              break;
            }
          }
        }
      }

      await reloadMonthData();

      if (targetPid && targetClass) {
        const newCard = listEl.querySelector(`.photo-card[data-photo-id="${targetPid}"]`);
        newCard?.querySelector(`.${targetClass}`)?.focus();
      }
    });

    listEl.addEventListener("change", async (e) => {
      if (e.target.classList.contains("photo-sel-chk")) {
        updatePhotoBatchBar(kind);
        return;
      }
      if (e.target.classList.contains("photo-stamp-chk")) {
        const pid = parseInt(e.target.dataset.photoId, 10);
        await apiUpdatePhoto(pid, { stamp: e.target.checked ? 1 : 0 });
        await reloadMonthData();
        return;
      }
      if (!e.target.classList.contains("photo-item-link")) return;
      const card = e.target.closest(".photo-card");
      const pid = parseInt(card.dataset.photoId, 10);
      const itemId = e.target.value ? parseInt(e.target.value, 10) : null;
      const payload = { item_id: itemId };

      if (itemId) {
        const itemObj = (state.currentMonthData.items || []).find(it => it.id === itemId);
        if (itemObj) {
          const contentInp = card.querySelector(".photo-content");
          const dateInp = card.querySelector(".photo-date");
          if (contentInp && !contentInp.value.trim()) {
            const newContent = `${itemObj.description || ""} 구입`.trim();
            contentInp.value = newContent;
            payload.content = newContent;
          }
          if (dateInp && !dateInp.value.trim()) {
            const newDate = formatPhotoDate(itemObj.used_date || "");
            dateInp.value = newDate;
            payload.taken_date = newDate;
          }
          // 증빙 금액은 부가세 포함이므로 을지 금액으로 자동 채우지 않음
        }
      }
      await apiUpdatePhoto(pid, payload);
      await reloadMonthData();
    });

    listEl.addEventListener("click", async (e) => {
      const rotBtn = e.target.closest(".btn-photo-rotate");
      if (rotBtn) {
        const pid = parseInt(rotBtn.dataset.photoId, 10);
        const nextRot = (parseInt(rotBtn.dataset.rot || "0", 10) + 90) % 360;
        await apiUpdatePhoto(pid, { rotation: nextRot });
        await reloadMonthData();
        return;
      }
      const delBtn = e.target.closest(".btn-photo-del");
      if (delBtn) {
        const pid = parseInt(delBtn.dataset.photoId, 10);
        if (!confirm("이 사진을 삭제하시겠습니까?")) return;
        await apiDeletePhoto(pid);
        await reloadMonthData();
      }
    });

    listEl.addEventListener("focusin", (e) => {
      const card = e.target.closest(".photo-card");
      if (!card) return;
      const pid = card.dataset.photoId;
      document.querySelectorAll(".pb-slot").forEach(s => s.classList.remove("highlight-row"));
      const slot = document.querySelector(`.pb-slot[data-photo-id="${pid}"]`);
      if (slot) {
        slot.classList.add("highlight-row");
        slot.scrollIntoView({ behavior: "smooth", block: "center" });
      }
    });

    // 드래그 순서 변경
    let draggedCard = null;
    listEl.addEventListener("dragstart", (e) => {
      if (e.target.closest("input, select, button, label")) {
        e.preventDefault();
        return;
      }
      const card = e.target.closest(".photo-card");
      if (!card) return;
      draggedCard = card;
      card.classList.add("dragging");
    });
    listEl.addEventListener("dragend", async () => {
      if (draggedCard) {
        draggedCard.classList.remove("dragging");
        draggedCard = null;
        const orderedIds = Array.from(listEl.querySelectorAll(".photo-card")).map(c => parseInt(c.dataset.photoId, 10));
        if (orderedIds.length > 0 && state.currentMonthId) {
          await apiReorderPhotos(state.currentMonthId, kind, orderedIds);
          await reloadMonthData();
        }
      }
    });
    listEl.addEventListener("dragover", (e) => {
      e.preventDefault();
      if (!draggedCard) return;
      const afterEl = Array.from(listEl.querySelectorAll(".photo-card:not(.dragging)")).find(el => {
        const box = el.getBoundingClientRect();
        return e.clientY < box.top + box.height / 2;
      });
      if (afterEl) listEl.insertBefore(draggedCard, afterEl);
      else listEl.appendChild(draggedCard);
    });
  }
  bindPhotoCardList("photoListSite", "site");
  bindPhotoCardList("photoListEvidence", "evidence");

  function bindPhotoBatchControls(selectAllId, batchDelId, listId, kind) {
    const selectAllEl = document.getElementById(selectAllId);
    const batchDelEl = document.getElementById(batchDelId);
    const listEl = document.getElementById(listId);
    if (!selectAllEl || !batchDelEl || !listEl) return;

    selectAllEl.addEventListener("change", () => {
      const checked = selectAllEl.checked;
      listEl.querySelectorAll(".photo-sel-chk").forEach(chk => {
        chk.checked = checked;
      });
      updatePhotoBatchBar(kind);
    });

    batchDelEl.addEventListener("click", async () => {
      const selected = Array.from(listEl.querySelectorAll(".photo-sel-chk:checked"))
        .map(chk => parseInt(chk.dataset.photoId, 10))
        .filter(id => !Number.isNaN(id));
      if (selected.length === 0) return;
      if (!confirm(`선택한 사진 ${selected.length}장을 삭제하시겠습니까?`)) return;

      batchDelEl.disabled = true;
      selectAllEl.disabled = true;
      let failCount = 0;
      try {
        for (const pid of selected) {
          try {
            await apiDeletePhoto(pid);
          } catch (err) {
            console.error(`사진 삭제 실패 (id=${pid}):`, err);
            failCount++;
          }
        }
        await reloadMonthData();
        if (failCount > 0) {
          alert(`${selected.length - failCount}장 삭제 완료, ${failCount}장 삭제 실패`);
        }
      } finally {
        selectAllEl.disabled = false;
        updatePhotoBatchBar(kind);
      }
    });
  }
  bindPhotoBatchControls("selectAllSite", "btnBatchDelSite", "photoListSite", "site");
  bindPhotoBatchControls("selectAllEvidence", "btnBatchDelEvidence", "photoListEvidence", "evidence");

  // 2. 더블클릭: 인라인 편집
  preview.addEventListener("dblclick", (e) => {
    const cell = e.target.closest(".editable-cell");
    if (!cell || cell.querySelector("input")) return;

    startInlineEdit(cell);
  });

  // 새 달 모달
  document.getElementById("btnNewMonth").addEventListener("click", openNewMonthModal);
  document.getElementById("btnCancelNewMonth").addEventListener("click", closeNewMonthModal);
  document.querySelector("#modalNewMonth .modal-close").addEventListener("click", closeNewMonthModal);
  document.getElementById("btnConfirmNewMonth").addEventListener("click", confirmNewMonth);

  // 월 중복 충돌 모달
  document.getElementById("btnConflictCancel").addEventListener("click", closeMonthConflictModal);
  document.querySelector("#modalMonthConflict .modal-close").addEventListener("click", closeMonthConflictModal);
  document.getElementById("btnConflictGoTo").addEventListener("click", confirmConflictGoTo);
  document.getElementById("btnConflictOverwrite").addEventListener("click", confirmConflictOverwrite);

  // 인쇄 미리보기 모달
  const modalPrint = document.getElementById("modalPrintPreview");
  if (modalPrint) {
    document.getElementById("btnCancelPrintPreview").addEventListener("click", closePrintPreviewModal);
    modalPrint.querySelector(".modal-close").addEventListener("click", closePrintPreviewModal);
    document.getElementById("btnConfirmPrintPreview").addEventListener("click", confirmPrintPreview);
    document.getElementById("btnSelectAllPrintParts").addEventListener("click", () => {
      ["cover", "gapji", "eulji", "photos", "evidence"].forEach(p => {
        const el = document.getElementById(`printPart_${p}`);
        if (el) el.checked = true;
      });
      updatePrintConfirmButton();
    });
    document.getElementById("btnDeselectAllPrintParts").addEventListener("click", () => {
      ["cover", "gapji", "eulji", "photos", "evidence"].forEach(p => {
        const el = document.getElementById(`printPart_${p}`);
        if (el) el.checked = false;
      });
      updatePrintConfirmButton();
    });
    ["cover", "gapji", "eulji", "photos", "evidence"].forEach(p => {
      const el = document.getElementById(`printPart_${p}`);
      if (el) el.addEventListener("change", updatePrintConfirmButton);
    });
  }

  // 새 현장 모달
  document.getElementById("btnNewSite").addEventListener("click", openNewSiteModal);
  document.getElementById("btnCancelNewSite").addEventListener("click", closeNewSiteModal);
  document.querySelector("#modalNewSite .modal-close").addEventListener("click", closeNewSiteModal);
  document.getElementById("btnConfirmNewSite").addEventListener("click", confirmNewSite);
}

// 10. 미리보기 셀 인라인 편집 로직
function startInlineEdit(cell) {
  const currentText = cell.textContent.trim();
  const editType = cell.dataset.editType;
  const editField = cell.dataset.editField;
  const editPhotoField = cell.dataset.editPhotoField;
  const initialVal = (editField === "used_date" || editType === "month-written_date") && cell.dataset.rawDate
    ? cell.dataset.rawDate
    : currentText;

  const input = document.createElement("input");
  input.type = "text";
  input.className = "inline-edit-input";
  input.value = initialVal;

  cell.innerHTML = "";
  cell.appendChild(input);
  input.focus();
  input.select();

  let committed = false;

  const commit = async () => {
    if (committed) return;
    committed = true;
    const newVal = input.value.trim();

    try {
      if (editPhotoField) {
        const slot = cell.closest(".pb-slot");
        const pid = parseInt(slot.dataset.photoId, 10);
        const payload = {};
        if (editPhotoField === "amount") {
          const cleaned = newVal.replace(/[₩,\s]/g, "");
          payload.amount = cleaned === "" ? null : (parseInt(cleaned, 10) || 0);
        } else {
          payload[editPhotoField] = newVal;
        }
        await apiUpdatePhoto(pid, payload);
      } else if (editField) {
        // 을지 항목 필드 수정
        const row = cell.closest(".preview-row-interactive");
        const itemId = parseInt(row.dataset.itemId, 10);
        const itemObj = (state.currentMonthData.items || []).find(it => it.id === itemId);
        if (itemObj) {
          const updatePayload = {};
          if (editField === "used_date") updatePayload.used_date = newVal;
          else if (editField === "description") updatePayload.description = newVal;
          else if (editField === "qty") {
            const qty = parseFloat(newVal) || 1.0;
            updatePayload.qty = qty;
            updatePayload.amount = Math.round(qty * (parseInt(itemObj.unit_price, 10) || 0));
          } else if (editField === "unit_price") {
            const price = parseInt(newVal.replace(/,/g, ''), 10) || 0;
            updatePayload.unit_price = price;
            updatePayload.amount = Math.round((parseFloat(itemObj.qty) || 1.0) * price);
          } else if (editField === "amount") {
            updatePayload.amount = parseInt(newVal.replace(/,/g, ''), 10) || 0;
          }

          await apiUpdateItem(state.currentMonthId, itemId, updatePayload);
        }
      } else if (editType) {
        // 갑지/표지 메타정보 수정
        const [targetType, fieldName] = editType.split("-");
        if (targetType === "site") {
          const updatePayload = {};
          if (fieldName === "contract_amount" || fieldName === "safety_budget") {
            updatePayload[fieldName] = parseInt(newVal.replace(/[₩,\s]/g, ''), 10) || 0;
          } else {
            updatePayload[fieldName] = newVal;
          }
          await apiUpdateSite(state.currentSiteId, updatePayload);
          state.currentSite = await (await fetch(`/api/sites/${state.currentSiteId}`)).json();
        } else if (targetType === "month") {
          const updatePayload = {};
          if (fieldName === "progress_rate") {
            const parsed = parseFloat(newVal.replace(/%/g, ''));
            updatePayload.progress_rate = isNaN(parsed) ? 0 : parsed / 100.0;
          } else if (fieldName === "written_date") {
            updatePayload.written_date = newVal;
          }
          await apiUpdateMonth(state.currentMonthId, updatePayload);
        }
      }
      await reloadMonthData();
    } catch (err) {
      console.error("인라인 저장 실패:", err);
      cell.textContent = currentText;
    }
  };

  const cancel = () => {
    if (committed) return;
    committed = true;
    cell.textContent = currentText;
  };

  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      commit();
    } else if (e.key === "Escape") {
      e.preventDefault();
      cancel();
    }
  });

  input.addEventListener("blur", commit);
}

// 11. 헬퍼 함수
async function addNewItem(cat) {
  if (!state.currentMonthId) return;
  const defaultDate = state.currentMonthData.written_date || `${state.currentMonthData.ym}-01`;
  const newItem = await apiCreateItem(state.currentMonthId, {
    category: cat,
    used_date: defaultDate,
    description: "새 사용내역",
    qty: 1.0,
    unit_price: 0,
    amount: 0
  });

  await reloadMonthData();

  // 새로 추가된 행으로 포커스
  setTimeout(() => {
    const card = document.querySelector(`.item-card[data-item-id="${newItem.id}"]`);
    if (card) {
      const descInput = card.querySelector(".item-desc");
      if (descInput) {
        descInput.focus();
        descInput.select();
      }
    }
  }, 100);
}

function highlightPreviewRow(itemId) {
  document.querySelectorAll(".preview-row-interactive").forEach(r => r.classList.remove("highlight-row"));
  const row = document.querySelector(`.preview-row-interactive[data-item-id="${itemId}"]`);
  if (row) {
    row.classList.add("highlight-row");
    row.scrollIntoView({ behavior: "smooth", block: "center" });
  }
}

function setZoom(val) {
  state.zoom = Math.max(0.5, Math.min(1.5, Math.round(val * 100) / 100));
  document.getElementById("zoomLevelText").textContent = `${Math.round(state.zoom * 100)}%`;
  const wrapper = document.querySelector(".preview-scale-wrapper");
  if (wrapper) wrapper.style.transform = `scale(${state.zoom})`;
}

function debounceSave(key, delayMs, fn) {
  clearTimeout(state.debounceTimers[key]);
  if (!state.debouncePendingFns) state.debouncePendingFns = {};
  state.debouncePendingFns[key] = fn;
  setSaveStatus("saving", "저장 중…");
  state.debounceTimers[key] = setTimeout(async () => {
    await runPendingDebounce(key);
  }, delayMs);
}

async function runPendingDebounce(key) {
  if (!state.debouncePendingFns || !state.debouncePendingFns[key]) return;
  clearTimeout(state.debounceTimers[key]);
  delete state.debounceTimers[key];
  const fn = state.debouncePendingFns[key];
  delete state.debouncePendingFns[key];
  try {
    await fn();
    setSaveStatus("saved", "저장됨 ✓");
  } catch (err) {
    setSaveStatus("error", "저장 실패(재시도)");
  }
}

function showTooltip(x, y, text) {
  const tip = document.getElementById("appTooltip");
  tip.textContent = text;
  tip.style.left = `${x + 10}px`;
  tip.style.top = `${y + 10}px`;
  tip.classList.remove("hidden");
  setTimeout(() => tip.classList.add("hidden"), 1800);
}

// 12. 모달 관련
let pendingConflict = null;

function openMonthConflictModal(existingMonthId, ym, copyFrom, copyItems) {
  pendingConflict = { existingMonthId, ym, copyFrom, copyItems };
  const desc = document.getElementById("conflictDesc");
  if (desc) {
    desc.textContent = `'${ym}' 월이 이미 등록되어 있습니다. 어떻게 진행하시겠습니까?`;
  }
  document.getElementById("modalMonthConflict").classList.remove("hidden");
}

function closeMonthConflictModal() {
  document.getElementById("modalMonthConflict").classList.add("hidden");
  pendingConflict = null;
}

async function confirmConflictGoTo() {
  if (!pendingConflict) return;
  const targetId = pendingConflict.existingMonthId;
  closeMonthConflictModal();
  closeNewMonthModal();
  if (targetId) {
    await selectMonth(targetId);
  }
}

async function confirmConflictOverwrite() {
  if (!pendingConflict) return;
  const { existingMonthId, ym, copyFrom, copyItems } = pendingConflict;

  let nItems = 0;
  let nPhotos = 0;
  if (existingMonthId) {
    try {
      const mData = await (await fetch(`/api/months/${existingMonthId}`)).json();
      nItems = (mData.items || []).length;
      nPhotos = (mData.photos || []).length;
    } catch (e) {}
  }

  const confirmMsg = `'${ym}' 의 을지 ${nItems}건, 사진·증빙 ${nPhotos}장이 삭제됩니다. 되돌릴 수 없습니다. 계속하시겠습니까?`;
  if (!confirm(confirmMsg)) return;

  const payload = { ym, overwrite: true, copy_items: !!copyItems };
  if (copyFrom) payload.copy_from = copyFrom;

  const res = await fetch(`/api/sites/${state.currentSiteId}/months`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });
  if (!res.ok) {
    const err = await res.json();
    alert(`월 재생성 실패: ${typeof err.detail === "string" ? err.detail : (err.detail?.msg || "오류")}`);
    return;
  }

  const newM = await res.json();
  closeMonthConflictModal();
  closeNewMonthModal();

  state.months = await fetchSiteMonths(state.currentSiteId);
  renderMonthSelect();
  await selectMonth(newM.id);
}

function openNewMonthModal() {
  const modal = document.getElementById("modalNewMonth");
  modal.classList.remove("hidden");
  const copyItemsChk = document.getElementById("newMonthCopyItems");
  if (copyItemsChk) copyItemsChk.checked = false;

  // 마지막 달 다음 달 추천
  let nextYm = "2026-11";
  if (state.months.length > 0) {
    const lastYm = state.months[state.months.length - 1].ym;
    const parts = lastYm.split("-");
    if (parts.length === 2) {
      let y = parseInt(parts[0], 10);
      let m = parseInt(parts[1], 10) + 1;
      if (m > 12) { y += 1; m = 1; }
      nextYm = `${y}-${String(m).padStart(2, '0')}`;
    }
  }
  document.getElementById("newMonthYm").value = nextYm;

  // 복사 대상 셀렉트 채우기
  const copySel = document.getElementById("newMonthCopyFrom");
  copySel.innerHTML = '<option value="">복사 안 함 (0% 시작)</option>' +
    state.months.map(m => `<option value="${m.ym}">${m.ym} 정보 복사</option>`).join("");

  if (state.months.length > 0) {
    copySel.value = state.months[state.months.length - 1].ym;
  }
}

function closeNewMonthModal() {
  document.getElementById("modalNewMonth").classList.add("hidden");
}

async function confirmNewMonth() {
  const ym = document.getElementById("newMonthYm").value.trim();
  const copyFrom = document.getElementById("newMonthCopyFrom").value;
  const copyItems = document.getElementById("newMonthCopyItems")?.checked || false;
  if (!/^\d{4}-\d{2}$/.test(ym)) {
    alert("연월 형식이 올바르지 않습니다. (예: 2026-11)");
    return;
  }

  const existing = (state.months || []).find(m => m.ym === ym);
  if (existing) {
    openMonthConflictModal(existing.id, ym, copyFrom, copyItems);
    return;
  }

  const payload = { ym, copy_items: copyItems };
  if (copyFrom) payload.copy_from = copyFrom;

  const res = await fetch(`/api/sites/${state.currentSiteId}/months`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });
  if (!res.ok) {
    const err = await res.json();
    if (res.status === 409) {
      const existingId = err.detail && typeof err.detail === "object" ? err.detail.existing_month_id : null;
      openMonthConflictModal(existingId, ym, copyFrom, copyItems);
      return;
    }
    alert(`월 생성 실패: ${typeof err.detail === "string" ? err.detail : (err.detail?.msg || "오류")}`);
    return;
  }

  const newM = await res.json();
  closeNewMonthModal();

  state.months = await fetchSiteMonths(state.currentSiteId);
  renderMonthSelect();
  await selectMonth(newM.id);
}

// 13. 인쇄 미리보기 / 부분 인쇄 모달
function openPrintPreviewModal() {
  const modal = document.getElementById("modalPrintPreview");
  if (!modal) return;
  modal.classList.remove("hidden");

  let parts = ["cover", "gapji", "photos", "eulji", "evidence"];
  try {
    const saved = localStorage.getItem("safety_print_parts");
    if (saved) {
      const parsed = JSON.parse(saved);
      if (Array.isArray(parsed) && parsed.length > 0) parts = parsed;
    }
  } catch (e) {}

  ["cover", "gapji", "eulji", "photos", "evidence"].forEach(p => {
    const chk = document.getElementById(`printPart_${p}`);
    if (chk) chk.checked = parts.includes(p);
  });
  updatePrintConfirmButton();
}

function updatePrintConfirmButton() {
  const parts = getSelectedPrintParts();
  const btn = document.getElementById("btnConfirmPrintPreview");
  if (btn) btn.disabled = parts.length === 0;
}

function getSelectedPrintParts() {
  const ORDERED = ["cover", "gapji", "eulji", "photos", "evidence"];
  return ORDERED.filter(p => document.getElementById(`printPart_${p}`)?.checked);
}

function closePrintPreviewModal() {
  const modal = document.getElementById("modalPrintPreview");
  if (modal) modal.classList.add("hidden");
}

function confirmPrintPreview() {
  if (!state.currentMonthId) return;
  const parts = getSelectedPrintParts();
  if (parts.length === 0) return;

  try {
    localStorage.setItem("safety_print_parts", JSON.stringify(parts));
  } catch (e) {}
  closePrintPreviewModal();

  setSaveStatus("saving", "PDF 생성 중…");
  const url = `/api/months/${state.currentMonthId}/export?fmt=pdf&parts=${parts.join(",")}`;

  const win = window.open("", "_blank");
  if (win) {
    win.location.href = url;
  } else {
    window.open(url, "_blank");
  }

  setTimeout(() => {
    setSaveStatus("saved", "저장됨 ✓");
  }, 2500);
}

function openNewSiteModal() {
  document.getElementById("modalNewSite").classList.remove("hidden");
  document.getElementById("newSiteName").value = "";
  document.getElementById("newSiteCompany").value = "";
  document.getElementById("newSiteBudget").value = "";
}

function closeNewSiteModal() {
  document.getElementById("modalNewSite").classList.add("hidden");
}

async function confirmNewSite() {
  const name = document.getElementById("newSiteName").value.trim();
  const company = document.getElementById("newSiteCompany").value.trim();
  const budget = parseInt(document.getElementById("newSiteBudget").value, 10) || 0;

  if (!name) {
    alert("공사명을 입력하세요.");
    return;
  }

  const res = await fetch("/api/sites", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, company, safety_budget: budget })
  });
  if (!res.ok) {
    alert("현장 생성 실패");
    return;
  }

  const newSite = await res.json();
  closeNewSiteModal();

  state.sites = await fetchSites();
  renderSiteSelect();
  await selectSite(newSite.id);
}

// --------------------------------------------------------------------------
// 13. AI 인식 & AI 설정 (SC-5)
// --------------------------------------------------------------------------
const aiState = {
  settings: null,
  lanes: {
    site: { files: [] },
    receipt: { files: [] }
  },
  results: []
};

async function initAiFeatures() {
  await loadAiSettings();

  function setupLane(lane, isSite) {
    const dropZone = document.getElementById(lane === "site" ? "aiDropZoneSite" : "aiDropZoneReceipt");
    const fileInp = document.getElementById(lane === "site" ? "aiFileInputSite" : "aiFileInputReceipt");
    const btnSel = document.getElementById(lane === "site" ? "btnAiSelectFilesSite" : "btnAiSelectFilesReceipt");
    const btnAnalyze = document.getElementById(lane === "site" ? "btnAiAnalyzeSite" : "btnAiAnalyzeReceipt");

    function handleFiles(incomingFiles) {
      const files = Array.from(incomingFiles);
      if (isSite) {
        const valid = [];
        let hasNonImage = false;
        for (const f of files) {
          if (f.type.startsWith("image/") || /\.(jpe?g|png|webp|bmp)$/i.test(f.name)) {
            valid.push(f);
          } else {
            hasNonImage = true;
          }
        }
        if (hasNonImage) {
          alert("이미지 파일만 넣을 수 있습니다.");
        }
        setAiSelectedFiles(lane, valid);
      } else {
        setAiSelectedFiles(lane, files);
      }
    }

    if (btnSel && fileInp) {
      btnSel.addEventListener("click", (e) => {
        e.stopPropagation();
        fileInp.click();
      });
    }
    if (dropZone && fileInp) {
      dropZone.addEventListener("click", () => fileInp.click());
      fileInp.addEventListener("change", () => {
        handleFiles(fileInp.files);
      });
      dropZone.addEventListener("dragover", (e) => {
        e.preventDefault();
        dropZone.classList.add("drag-over");
      });
      dropZone.addEventListener("dragleave", () => dropZone.classList.remove("drag-over"));
      dropZone.addEventListener("drop", (e) => {
        e.preventDefault();
        dropZone.classList.remove("drag-over");
        handleFiles(e.dataTransfer.files);
      });
    }
    if (btnAnalyze) {
      btnAnalyze.addEventListener("click", () => runAiAnalyze(lane));
    }
  }

  setupLane("site", true);
  setupLane("receipt", false);

  const provSel = document.getElementById("aiProviderSelect");
  if (provSel) {
    provSel.addEventListener("change", () => {
      updateAiAnalyzeButtonState("site");
      updateAiAnalyzeButtonState("receipt");
    });
  }

  document.getElementById("btnAiApply")?.addEventListener("click", applyAiCandidates);

  // 설정 모달
  document.getElementById("btnAiSettings")?.addEventListener("click", openAiSettingsModal);
  document.getElementById("btnShutdown")?.addEventListener("click", async () => {
    if (!confirm("프로그램(로컬 서버)을 종료하시겠습니까?")) return;
    try {
      await fetch("/api/shutdown", { method: "POST" });
    } catch (e) { }
    document.body.innerHTML = "<div style='display:flex;align-items:center;justify-content:center;height:100vh;font-family:sans-serif;'><h2>프로그램이 종료되었습니다. 이 브라우저 창을 닫으셔도 됩니다.</h2></div>";
  });
  document.getElementById("btnCancelAiSettings")?.addEventListener("click", closeAiSettingsModal);
  document.querySelector("#modalAiSettings .modal-close")?.addEventListener("click", closeAiSettingsModal);
  document.getElementById("aiSettingProviderList")?.addEventListener("change", fillAiSettingFields);
  document.getElementById("btnAiSave")?.addEventListener("click", saveAiSettingsFromModal);
  document.getElementById("btnSaveAiSettings")?.addEventListener("click", saveAiSettingsFromModal);
  document.getElementById("btnAiTestConn")?.addEventListener("click", testAiConnectionFromModal);
  document.getElementById("btnAiAddCustom")?.addEventListener("click", addCustomAiProvider);
  document.getElementById("btnAiDelCustom")?.addEventListener("click", deleteCustomAiProvider);
}

function setAiSelectedFiles(lane, files) {
  if (!aiState.lanes[lane]) return;
  aiState.lanes[lane].files = files;
  const infoEl = document.getElementById(lane === "site" ? "aiSelectedFilesInfoSite" : "aiSelectedFilesInfoReceipt");
  if (infoEl) {
    infoEl.textContent = files.length > 0 ? `${files.length}개 파일 선택됨: ${files.map(f => f.name).join(", ")}` : "선택된 파일 없음";
  }
  updateAiAnalyzeButtonState(lane);
}

async function loadAiSettings() {
  try {
    const res = await fetch("/api/ai/settings");
    aiState.settings = await res.json();
    const sel = document.getElementById("aiProviderSelect");
    if (sel && aiState.settings) {
      sel.innerHTML = (aiState.settings.providers || []).map(p => `<option value="${p.id}">${escapeHtml(p.name)}</option>`).join("");
      sel.value = aiState.settings.default_provider || "gemini";
    }
    updateAiAnalyzeButtonState("site");
    updateAiAnalyzeButtonState("receipt");
  } catch (e) {
    console.error("AI 설정 로드 실패:", e);
  }
}

function updateAiAnalyzeButtonState(targetLane) {
  if (!aiState.settings) return;
  const lanes = targetLane ? [targetLane] : ["site", "receipt"];

  const fakeMode = Boolean(aiState.settings.fake_mode);
  const provSel = document.getElementById("aiProviderSelect");
  const pid = provSel ? provSel.value : aiState.settings.default_provider;
  const prov = (aiState.settings.providers || []).find(p => p.id === pid);

  lanes.forEach(lane => {
    const btn = document.getElementById(lane === "site" ? "btnAiAnalyzeSite" : "btnAiAnalyzeReceipt");
    const reasonEl = document.getElementById(lane === "site" ? "aiDisabledReasonSite" : "aiDisabledReasonReceipt");
    if (!btn || !reasonEl) return;

    let reason = "";
    if (!prov) {
      reason = "공급자를 선택하세요.";
    } else if (!fakeMode) {
      const base = (prov.base_url || "").trim();
      const isLocal = base.includes("localhost") || base.includes("127.0.0.1");
      if (!prov.has_key && !isLocal) {
        reason = `상단 ⚙ AI 설정에서 '${prov.name}' API 키를 입력하세요.`;
      }
    }
    const files = aiState.lanes[lane]?.files || [];
    if (!reason && files.length === 0) {
      reason = "분석할 자료 파일을 먼저 선택하세요.";
    }

    if (reason) {
      btn.disabled = true;
      reasonEl.textContent = reason;
      reasonEl.classList.remove("hidden");
    } else {
      btn.disabled = false;
      reasonEl.classList.add("hidden");
    }
  });
}

async function runAiAnalyze(lane) {
  if (!state.currentMonthId) return;
  const laneState = aiState.lanes[lane];
  if (!laneState || laneState.files.length === 0) return;

  const btn = document.getElementById(lane === "site" ? "btnAiAnalyzeSite" : "btnAiAnalyzeReceipt");
  const prog = document.getElementById(lane === "site" ? "aiProgressTextSite" : "aiProgressTextReceipt");
  const pid = document.getElementById("aiProviderSelect")?.value || "";
  const hint = lane === "site" ? "site_photo" : "receipt";

  if (btn) btn.disabled = true;
  if (prog) {
    prog.textContent = `총 ${laneState.files.length}개 자료 분석 중…`;
    prog.classList.remove("hidden");
  }

  const fd = new FormData();
  fd.append("hint_kind", hint);
  if (pid) fd.append("provider_id", pid);
  for (const f of laneState.files) {
    fd.append("files", f);
  }

  try {
    const res = await fetch(`/api/months/${state.currentMonthId}/ai/analyze`, { method: "POST", body: fd });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "분석 실패");

    const newResults = data.results || [];
    aiState.results.push(...newResults);
    const okCnt = newResults.filter(r => r.ok).length;
    if (prog) {
      prog.textContent = `분석 완료: 성공 ${okCnt} / 전체 ${newResults.length}건`;
    }
    renderAiCandidates();
  } catch (err) {
    if (prog) prog.textContent = `오류: ${err.message}`;
  } finally {
    updateAiAnalyzeButtonState(lane);
  }
}

function renderAiCandidates() {
  const container = document.getElementById("aiCandidatesContainer");
  const footer = document.getElementById("aiApplyFooter");
  if (!container || !footer) return;

  if (aiState.results.length === 0) {
    container.innerHTML = "";
    footer.classList.add("hidden");
    return;
  }

  const catOptions = (selectedCat) => {
    let opts = "";
    for (let c = 1; c <= 9; c++) {
      opts += `<option value="${c}" ${Number(selectedCat) === c ? "selected" : ""}>${GAPJI_CATEGORIES[c]}</option>`;
    }
    return opts;
  };

  let html = "";
  let hasOk = false;

  aiState.results.forEach((item, rIdx) => {
    const thumbHtml = item.is_image && item.inbox_file
      ? `<img class="ai-file-thumb" src="/api/ai/inbox/${state.currentMonthId}/${encodeURIComponent(item.inbox_file)}" alt="미리보기">`
      : `<div class="ai-file-thumb" style="display:flex;align-items:center;justify-content:center;font-size:11px;background:#e2e8f0;">문서</div>`;

    if (!item.ok) {
      html += `
        <div class="ai-file-card">
          <div class="ai-file-header">${thumbHtml}<strong style="font-size:12px;">${escapeHtml(item.filename)}</strong></div>
          <div class="ai-error-badge">분석 실패: ${escapeHtml(item.error || "오류")}</div>
        </div>
      `;
      return;
    }

    hasOk = true;
    const res = item.result;
    const warnsHtml = (item.warnings || []).map(w => `<div class="ai-warn-badge">⚠ ${escapeHtml(w)}</div>`).join("");

    if (res.kind === "site_photo") {
      html += `
        <div class="ai-file-card" data-ridx="${rIdx}" data-kind="site_photo">
          <div class="ai-file-header">
            <input type="checkbox" class="ai-cand-chk" checked>
            ${thumbHtml}
            <div style="flex:1;min-width:0;">
              <div style="font-size:12px;font-weight:700;overflow:hidden;text-overflow:ellipsis;"><span class="ai-badge ai-badge-site">[사진대지]</span>${escapeHtml(item.filename)}</div>
            </div>
          </div>
          ${warnsHtml}
          <div class="ai-line-box">
            <div class="ai-line-row"><label style="font-size:11px;width:45px;">촬영일</label><input type="text" class="ai-input ai-sp-date" style="flex:1;" value="${escapeHtml(res.taken_date || '')}" placeholder="YYYY.MM.DD"></div>
            <div class="ai-line-row"><label style="font-size:11px;width:45px;">위치</label><input type="text" class="ai-input ai-sp-loc" style="flex:1;" value="${escapeHtml(res.location || '')}"></div>
            <div class="ai-line-row"><label style="font-size:11px;width:45px;">내용</label><input type="text" class="ai-input ai-sp-content" style="flex:1;" value="${escapeHtml(res.content || '')}"></div>
          </div>
        </div>
      `;
    } else {
      let linesHtml = "";
      (res.lines || []).forEach((ln, lIdx) => {
        const lWarns = (ln.warnings || []).map(w => `<div class="ai-warn-badge">⚠ ${escapeHtml(w)}</div>`).join("");
        linesHtml += `
          <div class="ai-line-box" data-lidx="${lIdx}">
            <div class="ai-line-row">
              <input type="checkbox" class="ai-line-chk" checked>
              <select class="ai-input ai-ln-cat" style="flex:1;">${catOptions(ln.category)}</select>
              <input type="text" class="ai-input ai-ln-date" style="width:82px;" value="${escapeHtml(res.date || '')}" placeholder="YYYY-MM-DD">
            </div>
            <div class="ai-line-row">
              <input type="text" class="ai-input ai-ln-desc" style="flex:1;" value="${escapeHtml(ln.description || '')}" placeholder="사용내역">
            </div>
            <div class="ai-line-row">
              <span style="font-size:10.5px;">수량</span><input type="number" step="any" class="ai-input ai-ln-qty" style="width:42px;text-align:right;" value="${ln.qty || 1}">
              <span style="font-size:10.5px;">단가</span><input type="number" class="ai-input ai-ln-price" style="width:65px;text-align:right;" value="${ln.unit_price || 0}">
              <span style="font-size:10.5px;">공급가</span><input type="number" class="ai-input ai-ln-supply" style="flex:1;text-align:right;font-weight:600;" value="${ln.supply_amount || 0}">
            </div>
            ${lWarns}
          </div>
        `;
      });

      const attachChecked = item.is_image ? "checked" : "";
      html += `
        <div class="ai-file-card" data-ridx="${rIdx}" data-kind="receipt">
          <div class="ai-file-header">
            <input type="checkbox" class="ai-cand-chk" checked>
            ${thumbHtml}
            <div style="flex:1;min-width:0;">
              <div style="font-size:12px;font-weight:700;overflow:hidden;text-overflow:ellipsis;"><span class="ai-badge ai-badge-receipt">[증빙]</span>${escapeHtml(res.vendor || item.filename)}</div>
              <div style="font-size:11px;color:#475569;">부가세포함: <input type="number" class="ai-input ai-rc-vat" style="width:80px;text-align:right;" value="${res.total_with_vat || 0}"> 원</div>
            </div>
          </div>
          ${warnsHtml}
          ${linesHtml}
          ${item.is_image ? `<label style="font-size:11.5px;display:flex;align-items:center;gap:5px;cursor:pointer;"><input type="checkbox" class="ai-rc-attach" ${attachChecked}> 영수증을 증빙으로 첨부</label>` : ""}
        </div>
      `;
    }
  });

  container.innerHTML = html;
  if (hasOk) footer.classList.remove("hidden");
  else footer.classList.add("hidden");
}

async function applyAiCandidates() {
  if (!state.currentMonthId) return;
  const cards = document.querySelectorAll("#aiCandidatesContainer .ai-file-card[data-ridx]");
  const candidates = [];

  cards.forEach(card => {
    const chk = card.querySelector(".ai-cand-chk");
    if (!chk || !chk.checked) return;

    const rIdx = parseInt(card.dataset.ridx, 10);
    const origItem = aiState.results[rIdx];
    const kind = card.dataset.kind;

    if (kind === "site_photo") {
      candidates.push({
        kind: "site_photo",
        inbox_file: origItem.inbox_file,
        location: card.querySelector(".ai-sp-loc")?.value || "",
        taken_date: card.querySelector(".ai-sp-date")?.value.trim() || "",
        content: card.querySelector(".ai-sp-content")?.value || "",
        stamp: 1
      });
    } else {
      const lines = [];
      card.querySelectorAll(".ai-line-box").forEach(lb => {
        if (!lb.querySelector(".ai-line-chk")?.checked) return;
        lines.push({
          category: parseInt(lb.querySelector(".ai-ln-cat").value, 10) || 2,
          used_date: lb.querySelector(".ai-ln-date").value.trim(),
          description: lb.querySelector(".ai-ln-desc").value.trim(),
          qty: parseFloat(lb.querySelector(".ai-ln-qty").value) || 1.0,
          unit_price: parseInt(lb.querySelector(".ai-ln-price").value, 10) || 0,
          amount: parseInt(lb.querySelector(".ai-ln-supply").value, 10) || 0
        });
      });

      const attachEv = Boolean(card.querySelector(".ai-rc-attach")?.checked);
      const vatTot = parseInt(card.querySelector(".ai-rc-vat")?.value, 10) || 0;
      const firstDate = lines[0]?.used_date || origItem.result?.date || "";

      if (lines.length > 0 || attachEv) {
        candidates.push({
          kind: "receipt",
          inbox_file: origItem.inbox_file,
          lines,
          attach_evidence: attachEv,
          evidence_date: firstDate,
          evidence_amount: vatTot,
          evidence_content: lines[0] ? `${lines[0].description} 구입` : ""
        });
      }
    }
  });

  if (candidates.length === 0) {
    alert("반영할 항목을 선택하세요.");
    return;
  }

  setSaveStatus("saving", "반영 중…");
  const res = await fetch(`/api/months/${state.currentMonthId}/ai/apply`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ candidates })
  });
  if (!res.ok) {
    setSaveStatus("error", "반영 실패");
    alert("반영 중 오류가 발생했습니다.");
    return;
  }
  setSaveStatus("saved", "반영 완료 ✓");
  aiState.results = [];
  setAiSelectedFiles("site", []);
  setAiSelectedFiles("receipt", []);
  document.getElementById("aiProgressTextSite")?.classList.add("hidden");
  document.getElementById("aiProgressTextReceipt")?.classList.add("hidden");
  renderAiCandidates();
  await reloadMonthData();
}

// --- AI 설정 모달 ---
function openAiSettingsModal() {
  const modal = document.getElementById("modalAiSettings");
  modal.classList.remove("hidden");
  document.getElementById("aiTestResult").textContent = "";

  const sel = document.getElementById("aiSettingProviderList");
  const providers = aiState.settings?.providers || [];
  sel.innerHTML = providers.map(p => `<option value="${p.id}">${escapeHtml(p.name)}</option>`).join("");
  sel.value = aiState.settings?.default_provider || (providers[0]?.id || "gemini");
  fillAiSettingFields();
}

function closeAiSettingsModal() {
  document.getElementById("modalAiSettings").classList.add("hidden");
}

function fillAiSettingFields() {
  const pid = document.getElementById("aiSettingProviderList").value;
  const prov = (aiState.settings?.providers || []).find(p => p.id === pid);
  if (!prov) return;

  document.getElementById("aiSetName").value = prov.name || "";
  document.getElementById("aiSetType").value = prov.type || "openai";
  document.getElementById("aiSetBaseUrl").value = prov.base_url || "";
  document.getElementById("aiSetModel").value = prov.model || "";
  document.getElementById("aiSetApiKey").value = prov.api_key || "";
  document.getElementById("aiSetVision").checked = Boolean(prov.supports_vision);
  document.getElementById("aiSetDefault").checked = (aiState.settings?.default_provider === pid);
}

function addCustomAiProvider() {
  const id = "custom_" + Date.now();
  aiState.settings.providers.push({
    id, name: "새 공급자", type: "openai", base_url: "", model: "", api_key: "", supports_vision: true
  });
  const sel = document.getElementById("aiSettingProviderList");
  sel.innerHTML = aiState.settings.providers.map(p => `<option value="${p.id}">${escapeHtml(p.name)}</option>`).join("");
  sel.value = id;
  fillAiSettingFields();
}

function deleteCustomAiProvider() {
  const sel = document.getElementById("aiSettingProviderList");
  const pid = sel.value;
  if (aiState.settings.providers.length <= 1) return;
  aiState.settings.providers = aiState.settings.providers.filter(p => p.id !== pid);
  sel.innerHTML = aiState.settings.providers.map(p => `<option value="${p.id}">${escapeHtml(p.name)}</option>`).join("");
  fillAiSettingFields();
}

function _collectCurrentModalProvider() {
  const pid = document.getElementById("aiSettingProviderList").value;
  const idx = aiState.settings.providers.findIndex(p => p.id === pid);
  if (idx >= 0) {
    aiState.settings.providers[idx] = {
      id: pid,
      name: document.getElementById("aiSetName").value.trim() || pid,
      type: document.getElementById("aiSetType").value,
      base_url: document.getElementById("aiSetBaseUrl").value.trim(),
      model: document.getElementById("aiSetModel").value.trim(),
      api_key: document.getElementById("aiSetApiKey").value.trim(),
      supports_vision: document.getElementById("aiSetVision").checked
    };
  }
  if (document.getElementById("aiSetDefault").checked) {
    aiState.settings.default_provider = pid;
  }
}

async function saveAiSettingsFromModal() {
  _collectCurrentModalProvider();
  const res = await fetch("/api/ai/settings", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(aiState.settings)
  });
  if (res.ok) {
    await loadAiSettings();
    closeAiSettingsModal();
  } else {
    alert("AI 설정 저장 실패");
  }
}

async function testAiConnectionFromModal() {
  _collectCurrentModalProvider();
  const pid = document.getElementById("aiSettingProviderList").value;
  const prov = aiState.settings.providers.find(p => p.id === pid);
  const resEl = document.getElementById("aiTestResult");
  resEl.textContent = "연결 시험 중…";
  resEl.style.color = "#0369a1";

  const res = await fetch("/api/ai/test", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      provider_id: pid,
      type: prov.type,
      model: prov.model,
      base_url: prov.base_url,
      api_key: prov.api_key,
      supports_vision: prov.supports_vision
    })
  });
  const data = await res.json();
  if (data.ok) {
    resEl.textContent = `연결 성공 (${data.reply})`;
    resEl.style.color = "#15803d";
  } else {
    resEl.textContent = `실패: ${data.error}`;
    resEl.style.color = "#b91c1c";
  }
}

// 진입점 실행
window.addEventListener("DOMContentLoaded", initApp);
