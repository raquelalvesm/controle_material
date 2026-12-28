(function () {
  'use strict';

  const SITUACOES = [
    'Bom estado — Em uso',
    'Bom estado — Ocioso',
    'Recuperável / Necessita manutenção',
    'Danificado',
    'Antieconômico / Inservível',
    'Não localizado'
  ];

  const TIPOS_PADRAO = [
    'Gabinete',
    'Sala de Audiência',
    'Secretaria',
    'Arquivo',
    'Depósito',
    'Copa',
    'Restaurante',
    'Hall',
    'Sala de Capacitação',
    'Auditório',
    'Recepção'
  ];

  const state = {
    allLocais: [],
    locaisPage: { items: [], total: 0, page: 1, page_size: 25, pages: 1 },
    bensPage: { items: [], total: 0, page: 1, page_size: 25, pages: 1 },
    exportPage: { items: [], total: 0, page: 1, page_size: 25, pages: 1 },
    auditPage: { items: [], total: 0, page: 1, page_size: 25, pages: 1 },
    usersPage: { items: [], total: 0, page: 1, page_size: 25, pages: 1 },
    stats: { total: 0, locais_total: 0, conferidos: 0, pendentes: 0, divergencias: 0, avarias: 0, pct: 0 }
  };

  const currentUserId = Number(document.body.dataset.userId || 0);
  const currentRole = (document.body.dataset.userRole || 'leitor').toLowerCase();
  let currentUserMfa = document.body.dataset.userMfa === 'true';
  let currentView = 'conferencia';
  let selectedAsset = null;
  let notFoundTombo = null;
  let confirmCallback = null;
  let lastPinsCopyText = '';

  const $ = (id) => document.getElementById(id);

  function escapeHtml(str) {
    return String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function getCookie(name) {
    const match = document.cookie.match(new RegExp('(?:^|; )' + name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '=([^;]*)'));
    return match ? decodeURIComponent(match[1]) : '';
  }

  function getCsrfToken() {
    return getCookie('patrimonio_os_csrf') || document.body.dataset.csrfToken || '';
  }

  function canWrite() { return currentRole === 'admin' || currentRole === 'operador'; }
  function canDelete() { return currentRole === 'admin'; }

  function debounce(fn, ms = 260) {
    let timer = null;
    return (...args) => {
      clearTimeout(timer);
      timer = setTimeout(() => fn(...args), ms);
    };
  }

  async function apiFetch(url, options = {}) {
    const method = (options.method || 'GET').toUpperCase();
    const headers = {
      'Accept': 'application/json',
      ...(options.body ? { 'Content-Type': 'application/json' } : {}),
      ...(options.headers || {})
    };
    if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method)) {
      headers['X-CSRF-Token'] = getCsrfToken();
    }

    const resp = await fetch(url, {
      credentials: 'same-origin',
      ...options,
      method,
      headers
    });

    if (resp.status === 401) {
      window.location.href = '/login';
      throw new Error('Sessão expirada.');
    }
    if (resp.status === 204) return null;

    const data = await resp.json().catch(() => null);
    if (!resp.ok) {
      let msg = `Erro HTTP ${resp.status}`;
      if (data && data.detail) {
        if (typeof data.detail === 'string') {
          msg = data.detail;
        } else if (Array.isArray(data.detail)) {
          msg = data.detail.map((e) => e.msg || JSON.stringify(e)).join('; ');
        }
      }
      const err = new Error(msg);
      err.status = resp.status;
      throw err;
    }
    return data;
  }

  function getLocalById(id) {
    return state.allLocais.find((l) => Number(l.id) === Number(id)) || null;
  }

  function formatLocalDisplay(local) {
    if (!local) return '';
    const tipo = (local.tipo || '').trim();
    const nome = (local.nome || '').trim();
    if (!tipo || tipo.toLowerCase() === 'outro') return nome;
    if (!nome) return tipo;
    if (nome.toLowerCase().startsWith(tipo.toLowerCase())) return nome;
    return `${tipo} ${nome}`;
  }

  function parseLocalTipoENome(rawText) {
    const text = rawText.trim();
    const lower = text.toLowerCase();
    const sortedTipos = [...TIPOS_PADRAO].sort((a, b) => b.length - a.length);
    for (const t of sortedTipos) {
      const tl = t.toLowerCase();
      if (lower === tl) return { tipo: t, nome: '' };
      if (lower.startsWith(tl + ' ')) return { tipo: t, nome: text.slice(t.length).trim() };
      if (lower.startsWith(tl + ' - ')) return { tipo: t, nome: text.slice(t.length + 3).trim() };
    }
    return { tipo: 'Outro', nome: text };
  }

  function isDivergent(b) {
    return Boolean(b.conferido && b.local_encontrado_id && Number(b.local_encontrado_id) !== Number(b.local_esperado_id));
  }

  function getAssetCategoryStatus(b) {
    if (!b.conferido) return 'pendente';
    if (['Danificado', 'Antieconômico / Inservível', 'Não localizado'].includes(b.situacao)) return 'danificado';
    if (isDivergent(b)) return 'divergencia';
    return 'conferido';
  }

  function statusBadgeHtml(b) {
    const st = getAssetCategoryStatus(b);
    if (st === 'pendente') return '<span class="badge badge-amber">Pendente</span>';
    if (st === 'divergencia') return '<span class="badge badge-amber">Divergência</span>';
    if (st === 'danificado') return '<span class="badge badge-red">Atenção</span>';
    return '<span class="badge badge-green">Conferido</span>';
  }

  function formatCurrency(val) {
    return (Number(val) || 0).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
  }

  function normalizeTomboQuery(raw) {
    const clean = raw.trim().toUpperCase().replace(/\s+/g, '');
    if (!clean) return '';
    if (/^\d+$/.test(clean)) return 'PAT-' + clean.padStart(5, '0');
    return clean;
  }

  function showToast(msg, type = 'info') {
    const stack = $('toastStack');
    const el = document.createElement('div');
    el.className = `toast ${type}`;
    el.textContent = msg;
    stack.appendChild(el);
    setTimeout(() => {
      el.classList.add('toast-fade-out');
      setTimeout(() => el.remove(), 220);
    }, 3600);
  }

  function openModal(id) {
    const el = $(id);
    if (!el) return;
    el.classList.add('open');
    const firstInput = el.querySelector('input:not([type="hidden"]):not([disabled]), select:not([disabled]), textarea:not([disabled])');
    if (firstInput) setTimeout(() => firstInput.focus(), 40);
  }

  function closeModal(id) {
    const el = $(id);
    if (el) el.classList.remove('open');
  }

  function closeAllModals() {
    document.querySelectorAll('.modal-backdrop.open').forEach((m) => m.classList.remove('open'));
  }

  function askConfirm(title, message, onConfirm) {
    $('confirmTitle').textContent = title;
    $('confirmMessage').textContent = message;
    confirmCallback = onConfirm;
    openModal('confirmModal');
  }

  function showPinModal(entries) {
    if (!entries || !entries.length) return;
    lastPinsCopyText = entries.map((e) => `${e.nome}; ${e.email}; ${e.perfil}; PIN: ${e.codigo_ativacao}`).join('\n');
    let html = '<div class="pin-box">Guarde ou repasse o(s) código(s) abaixo ao(s) servidor(es). Por segurança, o PIN é exibido <strong>apenas uma vez</strong> e expira em 72 horas.</div>';
    html += '<div class="table-wrap"><table class="table-compact"><thead><tr><th>Nome</th><th>E-mail</th><th>Perfil</th><th>Código de Ativação (PIN)</th></tr></thead><tbody>' +
      entries.map((e) => `<tr><td class="fw-600">${escapeHtml(e.nome)}</td><td class="code-mono">${escapeHtml(e.email)}</td><td>${escapeHtml(e.perfil)}</td><td><span class="pin-code">${escapeHtml(e.codigo_ativacao)}</span></td></tr>`).join('') +
      '</tbody></table></div>';
    $('pinResultBody').innerHTML = html;
    openModal('pinResultModal');
  }

  function renderPagination(containerId, pageData, onPageChange) {
    const el = $(containerId);
    if (!el) return;
    if (!pageData || pageData.total === 0) {
      el.innerHTML = '<span>0 registro(s)</span>';
      return;
    }
    el.innerHTML = `
      <span>Total: <strong>${pageData.total}</strong> registro(s) · Página ${pageData.page} de ${pageData.pages}</span>
      <div class="pagination-controls">
        <button type="button" class="btn btn-outline btn-sm" data-pg-prev ${pageData.page <= 1 ? 'disabled' : ''}>Anterior</button>
        <button type="button" class="btn btn-outline btn-sm" data-pg-next ${pageData.page >= pageData.pages ? 'disabled' : ''}>Próxima</button>
      </div>
    `;
    const prev = el.querySelector('[data-pg-prev]');
    const next = el.querySelector('[data-pg-next]');
    if (prev) prev.addEventListener('click', () => onPageChange(pageData.page - 1));
    if (next) next.addEventListener('click', () => onPageChange(pageData.page + 1));
  }

  // Data loaders
  async function loadAllLocaisAndStats() {
    const [locaisAll, stats] = await Promise.all([
      apiFetch('/api/locais?all=true'),
      apiFetch('/api/stats')
    ]);
    state.allLocais = (locaisAll && locaisAll.items) ? locaisAll.items : [];
    state.stats = stats || state.stats;
    syncTypeFilterOptions();
    syncExportLocalDropdown();
    renderKPIs('exportKpiGrid');
  }

  async function loadBensPage(page = state.bensPage.page) {
    const params = new URLSearchParams({
      page: String(page),
      page_size: '25',
      q: ($('assetSearch').value || '').trim(),
      status: $('assetStatusFilter').value || ''
    });
    state.bensPage = await apiFetch(`/api/bens?${params.toString()}`);
    if (selectedAsset) {
      const updated = state.bensPage.items.find((b) => Number(b.id) === Number(selectedAsset.id));
      if (updated) selectedAsset = updated;
    }
    renderAssetsTable();
    renderInspectionArea();
  }

  async function loadLocaisPage(page = state.locaisPage.page) {
    const params = new URLSearchParams({
      page: String(page),
      page_size: '25',
      q: ($('localFullSearch').value || '').trim(),
      tipo: $('localFullTypeFilter').value || ''
    });
    state.locaisPage = await apiFetch(`/api/locais?${params.toString()}`);
    renderLocaisTable();
  }

  async function loadExportPage(page = state.exportPage.page) {
    const scope = $('exportScopeFilter').value;
    const localId = $('exportLocalFilter').value;
    const params = new URLSearchParams({ page: String(page), page_size: '25' });
    if (scope && scope !== 'todos') params.set('status', scope);
    if (localId) params.set('local_id', localId);
    state.exportPage = await apiFetch(`/api/bens?${params.toString()}`);
    renderExportView();
  }

  async function loadAuditPage(page = state.auditPage.page) {
    const params = new URLSearchParams({
      page: String(page),
      page_size: '25',
      q: ($('auditSearch').value || '').trim()
    });
    state.auditPage = await apiFetch(`/api/auditoria?${params.toString()}`);
    renderAuditList();
  }

  async function loadUsersPage(page = state.usersPage.page) {
    if (!canDelete()) return;
    const params = new URLSearchParams({
      page: String(page),
      page_size: '25',
      q: ($('userSearch') ? $('userSearch').value : '').trim()
    });
    state.usersPage = await apiFetch(`/api/usuarios?${params.toString()}`);
    renderUsersTable();
  }

  async function refreshAll() {
    try {
      await loadAllLocaisAndStats();
      await Promise.all([
        loadBensPage(state.bensPage.page),
        loadLocaisPage(state.locaisPage.page),
        loadExportPage(state.exportPage.page),
        ...(currentView === 'auditoria' ? [loadAuditPage(state.auditPage.page)] : []),
        ...(currentView === 'usuarios' && canDelete() ? [loadUsersPage(state.usersPage.page)] : [])
      ]);
      applyRbacUi();
    } catch (err) {
      showToast(err.message || 'Erro ao carregar dados do servidor.', 'error');
    }
  }

  function applyRbacUi() {
    $('btnNewLocalTop').disabled = !canWrite();
    $('btnNewLocalFull').disabled = !canWrite();
    $('btnNewAssetTop').disabled = !canWrite();
    if ($('btnBulkAssets')) $('btnBulkAssets').disabled = !canWrite();
    if (!canDelete()) {
      $('lblImportJson').classList.add('is-hidden');
    }
  }

  function syncComboDatalist() {
    const dl = $('locaisComboList');
    if (!dl) return;
    const opts = new Set();
    state.allLocais.forEach((l) => {
      const disp = formatLocalDisplay(l);
      if (disp) opts.add(disp);
    });
    TIPOS_PADRAO.forEach((t) => opts.add(t));
    dl.innerHTML = Array.from(opts).map((item) => `<option value="${escapeHtml(item)}"></option>`).join('');
  }

  function syncTypeFilterOptions() {
    const tiposSet = new Set(TIPOS_PADRAO);
    state.allLocais.forEach((l) => { if (l.tipo) tiposSet.add(l.tipo); });
    const tipos = Array.from(tiposSet);
    syncComboDatalist();

    const sel = $('localFullTypeFilter');
    if (sel) {
      const prev = sel.value;
      sel.innerHTML = '<option value="">Todos os Tipos</option>' +
        tipos.map((t) => `<option value="${escapeHtml(t)}">${escapeHtml(t)}</option>`).join('');
      if (prev && tipos.includes(prev)) sel.value = prev;
    }
  }

  function syncExportLocalDropdown() {
    const localSel = $('exportLocalFilter');
    if (!localSel) return;
    const prevVal = localSel.value;
    localSel.innerHTML = '<option value="">Todos os Locais Físicos</option>' +
      state.allLocais.map((l) => `<option value="${escapeHtml(l.id)}">${escapeHtml(l.codigo)} — ${escapeHtml(formatLocalDisplay(l))}</option>`).join('');
    if (prevVal && state.allLocais.some((l) => String(l.id) === String(prevVal))) {
      localSel.value = prevVal;
    }
  }

  function switchView(view) {
    currentView = view;
    document.querySelectorAll('.nav-btn').forEach((btn) => {
      btn.classList.toggle('active', btn.dataset.view === view);
    });
    document.querySelectorAll('.view').forEach((sec) => {
      sec.classList.toggle('active', sec.id === `view-${view}`);
    });

    const meta = {
      conferencia: ['Conferência por Tombo', 'Inspeção rápida por tombamento e gestão de bens'],
      locais: ['Locais Físicos', 'Cadastro de salas, gabinetes, arquivos e depósitos'],
      exportar: ['Exportar Excel (.xlsx)', 'Revisão final da vistoria e geração de planilhas'],
      auditoria: ['Trilha de Auditoria', 'Histórico completo de operações registradas no sistema'],
      usuarios: ['Gestão de Usuários', 'Pré-cadastro institucional e perfis de acesso (RBAC)']
    };
    if (meta[view]) {
      $('topbarTitle').textContent = meta[view][0];
      $('topbarSubtitle').textContent = meta[view][1];
    }

    const topBtnLabel = $('btnExportXlsxTopLabel');
    if (topBtnLabel) {
      topBtnLabel.textContent = view === 'exportar' ? 'Exportar Filtrado (.xlsx)' : 'Exportar Tudo (.xlsx)';
    }

    $('sidebar').classList.remove('open');
    $('sidebarOverlay').classList.remove('open');

    if (view === 'auditoria') loadAuditPage(1);
    if (view === 'usuarios' && canDelete()) loadUsersPage(1);
    if (view === 'exportar') loadExportPage(1);
    if (view === 'locais') loadLocaisPage(1);
    if (view === 'conferencia') loadBensPage(state.bensPage.page);
  }

  function renderKPIs(containerId) {
    const target = $(containerId);
    if (!target) return;
    const s = state.stats;
    target.innerHTML = `
      <div class="kpi"><div class="kpi-label">Total de Bens</div><div class="kpi-value">${s.total}</div><div class="kpi-note">${s.locais_total} locais físicos ativos</div></div>
      <div class="kpi ok"><div class="kpi-label">Conferidos</div><div class="kpi-value">${s.conferidos}</div><div class="kpi-note">${s.pct}% da vistoria concluída</div></div>
      <div class="kpi info"><div class="kpi-label">Pendentes</div><div class="kpi-value">${s.pendentes}</div><div class="kpi-note">Aguardando leitura de tombo</div></div>
      <div class="kpi warn"><div class="kpi-label">Divergências</div><div class="kpi-value">${s.divergencias}</div><div class="kpi-note">Encontrados em outro local</div></div>
      <div class="kpi err"><div class="kpi-label">Avarias / Baixa</div><div class="kpi-value">${s.avarias}</div><div class="kpi-note">Danificados ou inservíveis</div></div>
    `;
  }

  function renderInspectionArea() {
    const area = $('inspectionArea');
    if (notFoundTombo) {
      area.innerHTML = `
        <div class="inspection-notfound">
          <div class="notfound-row">
            <div>
              <strong class="notfound-title">Tombo ${escapeHtml(notFoundTombo)} não encontrado na base</strong>
              <p class="notfound-desc">O tombamento consultado não consta no cadastro ativo. Você pode cadastrá-lo agora.</p>
            </div>
            <div class="notfound-actions">
              <button class="btn btn-outline btn-sm" id="btnClearNotFound">Limpar</button>
              <button class="btn btn-primary btn-sm" id="btnRegisterMissing" ${canWrite() ? '' : 'disabled'}>+ Cadastrar ${escapeHtml(notFoundTombo)}</button>
            </div>
          </div>
        </div>
      `;
      $('btnClearNotFound').addEventListener('click', () => {
        notFoundTombo = null;
        selectedAsset = null;
        $('tomboInput').value = '';
        renderInspectionArea();
        $('tomboInput').focus();
      });
      $('btnRegisterMissing').addEventListener('click', () => openNewAssetModal(notFoundTombo));
      return;
    }

    if (!selectedAsset) {
      const hintMsg = state.allLocais.length === 0
        ? 'Nenhum local físico cadastrado ainda. Comece cadastrando os Locais Físicos e os Bens para realizar conferências.'
        : 'Digite ou bipe um número de tombo acima, ou clique em um bem na tabela abaixo para iniciar a conferência.';
      area.innerHTML = `<div class="inspection-empty">${escapeHtml(hintMsg)}</div>`;
      return;
    }

    const asset = selectedAsset;
    const expectedLocal = getLocalById(asset.local_esperado_id);
    const foundLocalId = asset.local_encontrado_id || asset.local_esperado_id;
    const currentSituacao = asset.situacao || 'Bom estado — Em uso';
    const editable = canWrite();

    const badgeHtml = asset.conferido
      ? (isDivergent(asset)
          ? '<span class="badge badge-amber">Encontrado (Divergência de Local)</span>'
          : '<span class="badge badge-green">Encontrado</span>')
      : '<span class="badge badge-blue">Aguardando Conferência</span>';

    area.innerHTML = `
      <div class="inspection-panel">
        <div class="panel-head">
          <div class="panel-head-title">
            <span>Bem Identificado — <span class="code-mono tombo-lg">${escapeHtml(asset.tombo)}</span></span>
            ${badgeHtml}
          </div>
          <div class="text-muted-sm">
            ${asset.conferido ? `Última vistoria: <strong>${escapeHtml(asset.data_conferencia)}</strong> por ${escapeHtml(asset.inspetor)}` : 'Ainda não conferido nesta rodada'}
          </div>
        </div>

        <div class="panel-grid">
          <div class="meta-list">
            <div class="meta-item full"><div class="meta-label">Descrição do Bem</div><div class="meta-value">${escapeHtml(asset.descricao)}</div></div>
            <div class="meta-item"><div class="meta-label">Categoria</div><div class="meta-value">${escapeHtml(asset.categoria)}</div></div>
            <div class="meta-item"><div class="meta-label">Nº de Série</div><div class="meta-value">${escapeHtml(asset.serie || 'Não informado')}</div></div>
            <div class="meta-item"><div class="meta-label">Local Esperado</div><div class="meta-value">${expectedLocal ? escapeHtml(formatLocalDisplay(expectedLocal)) : 'Não vinculado'}</div></div>
            <div class="meta-item"><div class="meta-label">Andar / Bloco Esperado</div><div class="meta-value">${expectedLocal ? escapeHtml(expectedLocal.andar) : '—'}</div></div>
            <div class="meta-item"><div class="meta-label">Responsável</div><div class="meta-value">${escapeHtml(asset.responsavel || 'Não definido')}</div></div>
            <div class="meta-item"><div class="meta-label">Valor Contábil</div><div class="meta-value">${formatCurrency(asset.valor)}</div></div>
          </div>

          <div class="form-grid">
            <div class="field">
              <label for="selSituacao">1. Situação do Bem</label>
              <select id="selSituacao" class="select" ${editable ? '' : 'disabled'}>
                ${SITUACOES.map((s) => `<option value="${escapeHtml(s)}" ${s === currentSituacao ? 'selected' : ''}>${escapeHtml(s)}</option>`).join('')}
              </select>
            </div>
            <div class="field">
              <label for="selLocalEncontrado">2. Local onde o bem foi encontrado</label>
              <select id="selLocalEncontrado" class="select" ${editable ? '' : 'disabled'}>
                ${state.allLocais.map((l) => `<option value="${escapeHtml(l.id)}" ${Number(l.id) === Number(foundLocalId) ? 'selected' : ''}>${escapeHtml(l.codigo)} — ${escapeHtml(formatLocalDisplay(l))}</option>`).join('')}
              </select>
              <div class="hint">Alimentado diretamente pelo Cadastro de Locais Físicos.</div>
            </div>
            <div class="field">
              <label for="txtObservacao">Observação da Vistoria (opcional)</label>
              <textarea id="txtObservacao" rows="2" class="textarea" placeholder="Registre observações relevantes da vistoria..." ${editable ? '' : 'disabled'}>${escapeHtml(asset.observacao || '')}</textarea>
            </div>
          </div>
        </div>

        <div id="liveDivergenceNotice"></div>

        <div class="panel-actions">
          ${!editable ? '<span class="mr-auto-warn">Perfil <strong>Leitor</strong> ativo: alterações bloqueadas.</span>' : ''}
          <button type="button" class="btn btn-outline" id="btnHistoryAsset">Histórico</button>
          ${asset.conferido && editable ? '<button type="button" class="btn btn-outline" id="btnUndoInspection">Desfazer Conferência</button>' : ''}
          <button type="button" class="btn btn-outline" id="btnEditSelectedAsset" ${editable ? '' : 'disabled'}>Editar Bem</button>
          <button type="button" class="btn btn-outline" id="btnClearInspection">Limpar</button>
          <button type="button" class="btn btn-primary" id="btnSaveInspection" ${editable ? '' : 'disabled'}>Salvar Conferência</button>
        </div>
      </div>
    `;

    const updateLiveNotice = () => {
      const selLoc = Number($('selLocalEncontrado').value);
      const notice = $('liveDivergenceNotice');
      if (selLoc && selLoc !== Number(asset.local_esperado_id)) {
        const locObj = getLocalById(selLoc);
        notice.innerHTML = `<div class="divergence-alert">Atenção: local encontrado (<strong>${escapeHtml(locObj ? formatLocalDisplay(locObj) : '')}</strong>) difere do local esperado (<strong>${escapeHtml(expectedLocal ? formatLocalDisplay(expectedLocal) : '')}</strong>). A divergência será destacada no relatório Excel.</div>`;
      } else {
        notice.innerHTML = '';
      }
    };

    $('selLocalEncontrado').addEventListener('change', updateLiveNotice);
    updateLiveNotice();

    $('btnHistoryAsset').addEventListener('click', () => openAssetHistoryModal(asset));
    $('btnEditSelectedAsset').addEventListener('click', () => openEditAssetModal(asset));
    $('btnClearInspection').addEventListener('click', () => {
      selectedAsset = null;
      notFoundTombo = null;
      $('tomboInput').value = '';
      renderInspectionArea();
      renderAssetsTable();
      $('tomboInput').focus();
    });

    if ($('btnUndoInspection')) {
      $('btnUndoInspection').addEventListener('click', () => {
        askConfirm('Desfazer Conferência', `Reverter o bem ${asset.tombo} para o status "Pendente"?`, async () => {
          try {
            const updated = await apiFetch(`/api/bens/${asset.id}/desfazer-conferencia`, { method: 'POST' });
            selectedAsset = updated;
            await refreshAll();
            showToast(`Conferência do bem ${updated.tombo} estornada.`, 'info');
          } catch (err) {
            showToast(err.message || 'Erro ao desfazer conferência.', 'error');
          }
        });
      });
    }

    $('btnSaveInspection').addEventListener('click', async () => {
      if (!canWrite()) return;
      const btn = $('btnSaveInspection');
      btn.disabled = true;
      try {
        const updated = await apiFetch(`/api/bens/${asset.id}/conferencia`, {
          method: 'POST',
          body: JSON.stringify({
            situacao: $('selSituacao').value,
            local_encontrado_id: Number($('selLocalEncontrado').value),
            observacao: $('txtObservacao').value.trim(),
            versao_esperada: asset.versao
          })
        });
        selectedAsset = updated;
        await refreshAll();
        const div = Number(updated.local_encontrado_id) !== Number(updated.local_esperado_id);
        showToast(`Conferência do bem ${updated.tombo} registrada. Pronto para o próximo tombo.`, div ? 'warn' : 'success');
        // Fluxo rápido de leitor de código de barras / QR Code
        const input = $('tomboInput');
        input.focus();
        input.select();
      } catch (err) {
        showToast(err.message || 'Erro ao salvar conferência.', 'error');
        btn.disabled = false;
      }
    });
  }

  async function openAssetHistoryModal(asset) {
    $('historyModalTitle').textContent = `Histórico de Vistorias — ${asset.tombo}`;
    $('historyModalBody').innerHTML = '<p class="text-muted-md">Carregando histórico...</p>';
    openModal('historyModal');
    try {
      const items = await apiFetch(`/api/bens/${asset.id}/historico`);
      if (!items || !items.length) {
        $('historyModalBody').innerHTML = '<p class="text-muted-md">Nenhuma vistoria registrada no histórico deste bem.</p>';
        return;
      }
      $('historyModalBody').innerHTML = '<div class="table-wrap"><table class="table-compact"><thead><tr><th>Exercício</th><th>Data / Hora</th><th>Situação</th><th>Local Encontrado</th><th>Divergência</th><th>Inspetor</th></tr></thead><tbody>' +
        items.map((h) => `
          <tr>
            <td class="code-mono">${escapeHtml(h.exercicio)}</td>
            <td class="nowrap">${escapeHtml(h.data_conferencia)}</td>
            <td>${escapeHtml(h.situacao)}</td>
            <td>${escapeHtml(h.local_encontrado_label)}</td>
            <td>${h.divergente ? '<span class="badge badge-amber">Sim</span>' : '<span class="badge badge-slate">Não</span>'}</td>
            <td>${escapeHtml(h.inspetor)}</td>
          </tr>
        `).join('') +
        '</tbody></table></div>';
    } catch (err) {
      $('historyModalBody').innerHTML = `<p class="text-danger-sm">${escapeHtml(err.message || 'Erro ao carregar histórico.')}</p>`;
    }
  }

  function renderAssetsTable() {
    const tbody = $('assetsTbody');
    if (!tbody) return;
    const list = state.bensPage.items || [];

    if (!list.length) {
      const msg = state.stats.total === 0
        ? 'Nenhum bem cadastrado. Clique em "+ Cadastrar Bem" ou "+ Importar Bens (CSV)".'
        : 'Nenhum bem corresponde aos filtros informados.';
      tbody.innerHTML = `<tr><td colspan="7" class="empty-cell">${escapeHtml(msg)}</td></tr>`;
      renderPagination('assetsPagination', state.bensPage, (p) => loadBensPage(p));
      return;
    }

    tbody.innerHTML = list.map((b) => {
      const exp = getLocalById(b.local_esperado_id);
      const found = b.local_encontrado_id ? getLocalById(b.local_encontrado_id) : null;
      const isSel = selectedAsset && Number(selectedAsset.id) === Number(b.id);
      return `
        <tr class="clickable ${isSel ? 'selected-row' : ''}" data-select-bem="${escapeHtml(b.id)}">
          <td>${statusBadgeHtml(b)}</td>
          <td class="code-mono">${escapeHtml(b.tombo)}</td>
          <td>
            <div class="fw-600">${escapeHtml(b.descricao)}</div>
            <div class="text-muted-xs">${escapeHtml(b.categoria)}</div>
          </td>
          <td>${exp ? escapeHtml(formatLocalDisplay(exp)) : '—'}</td>
          <td>${found ? escapeHtml(formatLocalDisplay(found)) : '<span class="text-muted-light">Não registrado</span>'}</td>
          <td>${b.situacao ? escapeHtml(b.situacao) : '<span class="text-muted-light">—</span>'}</td>
          <td>
            <div class="actions-cell">
              <button type="button" class="btn btn-outline btn-sm" data-edit-bem="${escapeHtml(b.id)}" ${canWrite() ? '' : 'disabled'}>Editar</button>
              <button type="button" class="btn btn-danger btn-sm" data-del-bem="${escapeHtml(b.id)}" ${canDelete() ? '' : 'disabled'}>Baixar</button>
            </div>
          </td>
        </tr>
      `;
    }).join('');

    tbody.querySelectorAll('[data-select-bem]').forEach((row) => {
      row.addEventListener('click', (e) => {
        if (e.target.closest('button')) return;
        const bem = list.find((item) => Number(item.id) === Number(row.dataset.selectBem));
        if (!bem) return;
        notFoundTombo = null;
        selectedAsset = bem;
        $('tomboInput').value = bem.tombo;
        renderInspectionArea();
        renderAssetsTable();
        window.scrollTo({ top: 0, behavior: 'smooth' });
      });
    });

    tbody.querySelectorAll('[data-edit-bem]').forEach((btn) => {
      btn.addEventListener('click', (e) => {
        e.stopPropagation();
        const bem = list.find((item) => Number(item.id) === Number(btn.dataset.editBem));
        if (bem) openEditAssetModal(bem);
      });
    });

    tbody.querySelectorAll('[data-del-bem]').forEach((btn) => {
      btn.addEventListener('click', (e) => {
        e.stopPropagation();
        const bem = list.find((item) => Number(item.id) === Number(btn.dataset.delBem));
        if (bem) handleDeleteAsset(bem);
      });
    });

    renderPagination('assetsPagination', state.bensPage, (p) => loadBensPage(p));
  }

  function renderLocaisTable() {
    const tbody = $('locaisFullTbody');
    if (!tbody) return;
    const list = state.locaisPage.items || [];

    if (!list.length) {
      const msg = state.allLocais.length === 0
        ? 'Nenhum local físico cadastrado. Clique em "+ Cadastrar Local Físico" para começar.'
        : 'Nenhum local físico encontrado com os filtros atuais.';
      tbody.innerHTML = `<tr><td colspan="5" class="empty-cell">${escapeHtml(msg)}</td></tr>`;
      renderPagination('locaisPagination', state.locaisPage, (p) => loadLocaisPage(p));
      return;
    }

    tbody.innerHTML = list.map((l) => `
      <tr>
        <td class="code-mono">${escapeHtml(l.codigo)}</td>
        <td class="text-dark-bold">${escapeHtml(formatLocalDisplay(l))}</td>
        <td>${escapeHtml(l.andar)}</td>
        <td>${escapeHtml(l.responsavel)}</td>
        <td>
          <div class="actions-cell">
            <button class="btn btn-outline btn-sm" data-view-local="${escapeHtml(l.id)}">Bens</button>
            <button class="btn btn-outline btn-sm" data-edit-local="${escapeHtml(l.id)}" ${canWrite() ? '' : 'disabled'}>Editar</button>
            <button class="btn btn-danger btn-sm" data-del-local="${escapeHtml(l.id)}" ${canDelete() ? '' : 'disabled'}>Remover</button>
          </div>
        </td>
      </tr>
    `).join('');

    tbody.querySelectorAll('[data-view-local]').forEach((btn) => {
      btn.addEventListener('click', () => openLocalAssetsModal(Number(btn.dataset.viewLocal)));
    });
    tbody.querySelectorAll('[data-edit-local]').forEach((btn) => {
      btn.addEventListener('click', () => openEditLocalModal(Number(btn.dataset.editLocal)));
    });
    tbody.querySelectorAll('[data-del-local]').forEach((btn) => {
      btn.addEventListener('click', () => handleDeleteLocal(Number(btn.dataset.delLocal)));
    });

    renderPagination('locaisPagination', state.locaisPage, (p) => loadLocaisPage(p));
  }

  function renderExportView() {
    const list = state.exportPage.items || [];
    const s = state.stats;
    $('exportCountLabel').textContent = `${state.exportPage.total} registro(s) no escopo filtrado`;
    $('exportSummaryStrip').innerHTML = `
      <div><strong>Progresso geral:</strong> ${s.conferidos} de ${s.total} bens conferidos (${s.pct}%) — ${s.divergencias} divergência(s) e ${s.avarias} com avaria/inservível.</div>
      <div><strong>Saída:</strong> Arquivo <span class="code-mono">.xlsx</span> protegido contra Formula Injection (UTC-3).</div>
    `;

    const tbody = $('exportPreviewTbody');
    if (!list.length) {
      const msg = s.total === 0 ? 'Nenhum bem patrimonial cadastrado na base.' : 'Nenhum bem corresponde aos filtros selecionados.';
      tbody.innerHTML = `<tr><td colspan="10" class="empty-cell">${escapeHtml(msg)}</td></tr>`;
      renderPagination('exportPagination', state.exportPage, (p) => loadExportPage(p));
      return;
    }

    tbody.innerHTML = list.map((b) => {
      const exp = getLocalById(b.local_esperado_id);
      const found = b.local_encontrado_id ? getLocalById(b.local_encontrado_id) : null;
      const div = isDivergent(b);
      return `
        <tr>
          <td class="code-mono">${escapeHtml(b.tombo)}</td>
          <td>${escapeHtml(b.descricao)}</td>
          <td>${escapeHtml(b.categoria)}</td>
          <td>${exp ? escapeHtml(formatLocalDisplay(exp)) : '—'}</td>
          <td>${found ? escapeHtml(formatLocalDisplay(found)) : '—'}</td>
          <td>${escapeHtml(b.andar_secretaria_inspecionada || '—')}</td>
          <td>${div ? '<span class="badge badge-amber">Sim</span>' : '<span class="badge badge-slate">Não</span>'}</td>
          <td>${escapeHtml(b.situacao || '—')}</td>
          <td>${statusBadgeHtml(b)}</td>
          <td class="nowrap">${escapeHtml(b.data_conferencia || '—')}</td>
        </tr>
      `;
    }).join('');

    renderPagination('exportPagination', state.exportPage, (p) => loadExportPage(p));
  }

  function renderAuditList() {
    const el = $('auditListContainer');
    if (!el) return;
    const list = state.auditPage.items || [];
    if (!list.length) {
      el.innerHTML = '<div class="empty-block">Nenhum evento de auditoria encontrado.</div>';
    } else {
      el.innerHTML = list.map((a) => `
        <div class="audit-item">
          <div>
            <strong>${escapeHtml(a.acao)}</strong> — <span class="text-slate">${escapeHtml(a.detalhe)}</span>
            <div class="audit-author">Autor: ${escapeHtml(a.autor)}${a.ip_origem ? ` · IP: ${escapeHtml(a.ip_origem)}` : ''}${a.hash_curto ? ` · SHA256: <span class="code-mono">${escapeHtml(a.hash_curto)}</span>` : ''}</div>
          </div>
          <div class="audit-time">${escapeHtml(a.timestamp)}</div>
        </div>
      `).join('');
    }
    renderPagination('auditPagination', state.auditPage, (p) => loadAuditPage(p));
  }

  function renderUsersTable() {
    const tbody = $('usersTbody');
    if (!tbody) return;
    const list = state.usersPage.items || [];
    if (!list.length) {
      tbody.innerHTML = '<tr><td colspan="7" class="empty-cell">Nenhum usuário encontrado.</td></tr>';
      renderPagination('usersPagination', state.usersPage, (p) => loadUsersPage(p));
      return;
    }
    const roleMap = { admin: 'badge-purple', operador: 'badge-blue', leitor: 'badge-slate' };
    tbody.innerHTML = list.map((u) => {
      const isSelf = Number(u.id) === currentUserId;
      let accessBadge = '<span class="badge badge-green">Senha definida</span>';
      if (!u.senha_definida) {
        accessBadge = u.pin_ativo
          ? '<span class="badge badge-amber">Aguardando 1º Acesso (PIN ativo)</span>'
          : '<span class="badge badge-red">1º Acesso (PIN expirado/pendente)</span>';
      }
      return `
      <tr>
        <td class="fw-600">${escapeHtml(u.nome)}</td>
        <td class="code-mono">${escapeHtml(u.email || u.login)}</td>
        <td><span class="badge ${roleMap[u.perfil] || 'badge-slate'}">${escapeHtml(u.perfil)}</span></td>
        <td>${accessBadge}</td>
        <td>${u.ativo ? '<span class="badge badge-green">Ativo</span>' : '<span class="badge badge-red">Inativo</span>'}</td>
        <td class="nowrap">${escapeHtml(u.data_criacao)}</td>
        <td>
          <div class="actions-cell">
            <button type="button" class="btn btn-outline btn-sm" data-edit-user="${escapeHtml(u.id)}">Editar</button>
            <button type="button" class="btn btn-danger btn-sm" data-del-user="${escapeHtml(u.id)}" ${isSelf || !u.ativo ? 'disabled' : ''}>Desativar</button>
          </div>
        </td>
      </tr>
    `;
    }).join('');

    tbody.querySelectorAll('[data-edit-user]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const u = list.find((item) => Number(item.id) === Number(btn.dataset.editUser));
        if (u) openEditUserModal(u);
      });
    });

    tbody.querySelectorAll('[data-del-user]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const u = list.find((item) => Number(item.id) === Number(btn.dataset.delUser));
        if (u) handleDeleteUser(u);
      });
    });

    renderPagination('usersPagination', state.usersPage, (p) => loadUsersPage(p));
  }

  // Modals CRUD
  function openNewLocalModal() {
    if (!canWrite()) { showToast('Seu perfil é somente leitura.', 'warn'); return; }
    $('localModalTitle').textContent = 'Cadastrar Local Físico';
    $('localEditId').value = '';
    $('localCodigo').value = 'LOC-' + String(state.allLocais.length + 1).padStart(2, '0');
    syncComboDatalist();
    $('localNomeCombo').value = '';
    $('localAndar').value = '';
    $('localResponsavel').value = '';
    openModal('localModal');
  }

  function openEditLocalModal(id) {
    if (!canWrite()) { showToast('Seu perfil é somente leitura.', 'warn'); return; }
    const l = getLocalById(id);
    if (!l) return;
    $('localModalTitle').textContent = `Editar Local Físico — ${l.codigo}`;
    $('localEditId').value = l.id;
    $('localCodigo').value = l.codigo;
    syncComboDatalist();
    $('localNomeCombo').value = formatLocalDisplay(l);
    $('localAndar').value = l.andar;
    $('localResponsavel').value = l.responsavel;
    openModal('localModal');
  }

  function handleDeleteLocal(id) {
    if (!canDelete()) { showToast('Apenas Administrador pode remover locais físicos.', 'warn'); return; }
    const l = getLocalById(id);
    if (!l) return;
    askConfirm('Remover Local Físico', `Deseja remover permanentemente "${l.codigo} — ${formatLocalDisplay(l)}"?`, async () => {
      try {
        await apiFetch(`/api/locais/${id}`, { method: 'DELETE' });
        await refreshAll();
        showToast(`Local ${l.codigo} removido.`, 'success');
      } catch (err) {
        showToast(err.message || 'Erro ao remover local.', 'error');
      }
    });
  }

  async function openLocalAssetsModal(localId) {
    const l = getLocalById(localId);
    if (!l) return;
    $('localAssetsTitle').textContent = `${l.codigo} — ${formatLocalDisplay(l)}`;
    $('localAssetsBody').innerHTML = '<p class="text-muted-md">Carregando bens vinculados...</p>';
    openModal('localAssetsModal');

    try {
      const data = await apiFetch(`/api/locais/${localId}/bens`);
      const expected = data.esperados || [];
      const foundHere = data.encontrados_de_outros || [];

      let html = `<div class="text-muted-md">${escapeHtml(l.andar)} · Responsável: <strong>${escapeHtml(l.responsavel)}</strong> (clique em um bem para abrir na conferência)</div>`;
      html += `<div class="section-subhead">Bens esperados neste local (${expected.length})</div>`;
      if (!expected.length) {
        html += '<p class="text-muted-md">Nenhum bem esperado cadastrado neste local.</p>';
      } else {
        html += '<div class="table-wrap"><table class="table-compact"><thead><tr><th>Status</th><th>Tombo</th><th>Descrição</th><th>Situação</th></tr></thead><tbody>' +
          expected.map((b) => `<tr class="clickable" data-jump-tombo="${escapeHtml(b.tombo)}"><td>${statusBadgeHtml(b)}</td><td class="code-mono">${escapeHtml(b.tombo)}</td><td>${escapeHtml(b.descricao)}</td><td>${escapeHtml(b.situacao || '—')}</td></tr>`).join('') +
          '</tbody></table></div>';
      }
      if (foundHere.length) {
        html += `<div class="section-subhead-warn">Bens de outros locais encontrados aqui (${foundHere.length})</div>`;
        html += '<div class="table-wrap"><table class="table-compact"><thead><tr><th>Tombo</th><th>Descrição</th><th>Local Esperado</th></tr></thead><tbody>' +
          foundHere.map((b) => {
            const orig = getLocalById(b.local_esperado_id);
            return `<tr class="clickable" data-jump-tombo="${escapeHtml(b.tombo)}"><td class="code-mono">${escapeHtml(b.tombo)}</td><td>${escapeHtml(b.descricao)}</td><td>${orig ? escapeHtml(formatLocalDisplay(orig)) : '—'}</td></tr>`;
          }).join('') +
          '</tbody></table></div>';
      }
      $('localAssetsBody').innerHTML = html;

      $('localAssetsBody').querySelectorAll('[data-jump-tombo]').forEach((row) => {
        row.addEventListener('click', async () => {
          const tombo = row.dataset.jumpTombo;
          closeModal('localAssetsModal');
          switchView('conferencia');
          $('tomboInput').value = tombo;
          await searchByTombo(tombo);
        });
      });
    } catch (err) {
      $('localAssetsBody').innerHTML = `<p class="text-danger-sm">${escapeHtml(err.message || 'Erro ao carregar bens.')}</p>`;
    }
  }

  function populateAssetLocalDropdown(selectedId = null) {
    $('assetLocalEsperado').innerHTML = state.allLocais
      .map((l) => `<option value="${escapeHtml(l.id)}" ${Number(l.id) === Number(selectedId) ? 'selected' : ''}>${escapeHtml(l.codigo)} — ${escapeHtml(formatLocalDisplay(l))}</option>`)
      .join('');
  }

  function openNewAssetModal(prefillTombo = '') {
    if (!canWrite()) { showToast('Seu perfil é somente leitura.', 'warn'); return; }
    if (state.allLocais.length === 0) {
      showToast('Cadastre pelo menos um Local Físico antes de cadastrar um bem.', 'warn');
      openNewLocalModal();
      return;
    }
    $('assetModalTitle').textContent = 'Cadastrar Novo Bem';
    $('assetEditId').value = '';
    $('assetEditVersao').value = '';
    $('assetTombo').value = prefillTombo;
    $('assetDescricao').value = '';
    $('assetCategoria').value = 'Informática';
    $('assetSerie').value = '';
    $('assetValor').value = '';
    $('assetResponsavel').value = '';
    populateAssetLocalDropdown();
    openModal('assetModal');
  }

  function openEditAssetModal(bem) {
    if (!canWrite()) { showToast('Seu perfil é somente leitura.', 'warn'); return; }
    $('assetModalTitle').textContent = `Editar Bem — ${bem.tombo}`;
    $('assetEditId').value = bem.id;
    $('assetEditVersao').value = bem.versao || 1;
    $('assetTombo').value = bem.tombo;
    $('assetDescricao').value = bem.descricao;
    $('assetCategoria').value = bem.categoria;
    $('assetSerie').value = bem.serie || '';
    $('assetValor').value = bem.valor ?? 0;
    $('assetResponsavel').value = bem.responsavel || '';
    populateAssetLocalDropdown(bem.local_esperado_id);
    openModal('assetModal');
  }

  function handleDeleteAsset(bem) {
    if (!canDelete()) { showToast('Apenas Administrador pode baixar bens.', 'warn'); return; }
    askConfirm('Baixar Bem Patrimonial', `Deseja dar baixa lógica no bem "${bem.tombo} — ${bem.descricao}"? O histórico e a auditoria serão preservados.`, async () => {
      try {
        await apiFetch(`/api/bens/${bem.id}`, { method: 'DELETE' });
        if (selectedAsset && Number(selectedAsset.id) === Number(bem.id)) {
          selectedAsset = null;
          $('tomboInput').value = '';
        }
        await refreshAll();
        showToast(`Bem ${bem.tombo} baixado com sucesso.`, 'success');
      } catch (err) {
        showToast(err.message || 'Erro ao baixar bem.', 'error');
      }
    });
  }

  function openNewUserModal() {
    if (!canDelete()) return;
    $('userModalTitle').textContent = 'Pré-cadastrar Usuário';
    $('userEditId').value = '';
    $('userNome').value = '';
    $('userEmail').value = '';
    $('userPerfil').value = 'leitor';
    $('userSenha').value = '';
    $('userSenha').required = false;
    $('userSenhaLabel').textContent = 'Senha (opcional — deixe em branco para gerar PIN de 1º acesso)';
    $('userAtivoRow').classList.add('is-hidden');
    $('userAtivo').checked = true;
    $('userLimparSenhaRow').classList.add('is-hidden');
    $('userLimparSenha').checked = false;
    openModal('userModal');
  }

  function openEditUserModal(u) {
    if (!canDelete()) return;
    $('userModalTitle').textContent = `Editar Usuário — ${u.email || u.login}`;
    $('userEditId').value = u.id;
    $('userNome').value = u.nome;
    $('userEmail').value = u.email || '';
    $('userPerfil').value = u.perfil;
    $('userSenha').value = '';
    $('userSenha').required = false;
    $('userSenhaLabel').textContent = 'Nova Senha (deixe em branco para manter a atual)';
    $('userAtivoRow').classList.remove('is-hidden');
    $('userAtivo').checked = Boolean(u.ativo);
    $('userLimparSenhaRow').classList.remove('is-hidden');
    $('userLimparSenha').checked = false;
    openModal('userModal');
  }

  function handleDeleteUser(u) {
    if (!canDelete()) return;
    if (Number(u.id) === currentUserId) {
      showToast('Você não pode desativar o próprio usuário logado.', 'warn');
      return;
    }
    askConfirm(
      'Desativar Usuário',
      `Deseja desativar o acesso de "${u.nome}" (${u.email || u.login})? Todas as sessões ativas serão revogadas.`,
      async () => {
        try {
          await apiFetch(`/api/usuarios/${u.id}`, { method: 'DELETE' });
          await loadUsersPage(state.usersPage.page);
          showToast(`Usuário "${u.nome}" desativado.`, 'success');
        } catch (err) {
          showToast(err.message || 'Erro ao desativar usuário.', 'error');
        }
      }
    );
  }

  function parseBulkUsersText(rawText) {
    const lines = rawText.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
    const items = [];
    const roleAliases = { admin: 'admin', administrador: 'admin', operador: 'operador', leitor: 'leitor', consulta: 'leitor' };
    for (const line of lines) {
      if (/^nome\s*[;,]/i.test(line)) continue;
      const sep = line.includes(';') ? ';' : ',';
      const parts = line.split(sep).map((p) => p.replace(/^"|"$/g, '').trim());
      if (parts.length < 2) continue;
      const nome = parts[0];
      const email = parts[1];
      const perfil = roleAliases[(parts[2] || 'leitor').toLowerCase()] || 'leitor';
      if (nome && email) items.push({ nome, email, perfil });
    }
    return items;
  }

  function parseBulkAssetsText(rawText) {
    const lines = rawText.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
    const items = [];
    for (const line of lines) {
      if (/^tombo\s*[;,]/i.test(line)) continue;
      const sep = line.includes(';') ? ';' : ',';
      const parts = line.split(sep).map((p) => p.replace(/^"|"$/g, '').trim());
      if (parts.length < 4) continue;
      const valorRaw = (parts[5] || '0').replace(',', '.');
      items.push({
        tombo: parts[0],
        descricao: parts[1],
        categoria: parts[2] || 'Outros',
        local_codigo: parts[3],
        serie: parts[4] || '',
        valor: Number.isFinite(parseFloat(valorRaw)) ? parseFloat(valorRaw) : 0,
        responsavel: parts[6] || ''
      });
    }
    return items;
  }

  async function searchByTombo(raw) {
    try {
      const found = await apiFetch(`/api/bens/buscar?tombo=${encodeURIComponent(raw)}`);
      notFoundTombo = null;
      selectedAsset = found;
      $('tomboInput').value = found.tombo;
      showToast(`Bem ${found.tombo} carregado para conferência.`, 'info');
    } catch (err) {
      if (err.status === 404) {
        selectedAsset = null;
        notFoundTombo = normalizeTomboQuery(raw);
        showToast(`Tombo ${notFoundTombo} não encontrado.`, 'error');
      } else {
        showToast(err.message || 'Erro ao buscar tombo.', 'error');
      }
    }
    renderInspectionArea();
    renderAssetsTable();
  }

  function buildExportQuery(useFilters) {
    const params = new URLSearchParams();
    if (useFilters) {
      const scope = $('exportScopeFilter').value;
      const localId = $('exportLocalFilter').value;
      if (scope) params.set('scope', scope);
      if (localId) params.set('local_id', localId);
    }
    const qs = params.toString();
    return qs ? `?${qs}` : '';
  }

  async function downloadFileSecure(url, fallbackFilename, successMsg) {
    try {
      const resp = await fetch(url, { credentials: 'same-origin' });
      if (resp.status === 401) {
        window.location.href = '/login';
        return;
      }
      if (!resp.ok) {
        const data = await resp.json().catch(() => null);
        throw new Error((data && data.detail) || `Falha no download (HTTP ${resp.status})`);
      }
      const blob = await resp.blob();
      const cd = resp.headers.get('content-disposition') || '';
      const match = cd.match(/filename="([^"]+)"/i);
      const filename = match ? match[1] : fallbackFilename;

      const blobUrl = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = blobUrl;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(blobUrl), 1500);
      showToast(successMsg, 'success');
    } catch (err) {
      showToast(err.message || 'Erro ao baixar arquivo.', 'error');
    }
  }

  // Bindings
  document.querySelectorAll('.nav-btn').forEach((btn) => {
    btn.addEventListener('click', () => switchView(btn.dataset.view));
  });
  document.querySelectorAll('[data-close-modal]').forEach((btn) => {
    btn.addEventListener('click', () => closeModal(btn.dataset.closeModal));
  });
  document.querySelectorAll('.modal-backdrop').forEach((bd) => {
    bd.addEventListener('click', (e) => {
      if (e.target === bd) bd.classList.remove('open');
    });
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') closeAllModals();
  });

  $('confirmOkBtn').addEventListener('click', () => {
    const cb = confirmCallback;
    confirmCallback = null;
    closeModal('confirmModal');
    if (cb) cb();
  });

  $('btnCopyPins').addEventListener('click', async () => {
    if (!lastPinsCopyText) return;
    try {
      await navigator.clipboard.writeText(lastPinsCopyText);
      showToast('Lista de códigos copiada para a área de transferência.', 'success');
    } catch (_err) {
      showToast('Não foi possível copiar automaticamente. Selecione e copie o texto.', 'warn');
    }
  });

  $('mobileMenuBtn').addEventListener('click', () => {
    $('sidebar').classList.toggle('open');
    $('sidebarOverlay').classList.toggle('open');
  });
  $('sidebarOverlay').addEventListener('click', () => {
    $('sidebar').classList.remove('open');
    $('sidebarOverlay').classList.remove('open');
  });

  $('tomboSearchForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    const raw = $('tomboInput').value.trim();
    if (!raw) {
      showToast('Digite um número de tombo para consultar.', 'warn');
      return;
    }
    await searchByTombo(raw);
  });

  $('btnNewLocalTop').addEventListener('click', openNewLocalModal);
  $('btnNewLocalFull').addEventListener('click', openNewLocalModal);
  $('btnNewAssetTop').addEventListener('click', () => openNewAssetModal(''));
  if ($('btnBulkAssets')) {
    $('btnBulkAssets').addEventListener('click', () => {
      if (!canWrite()) return;
      $('bulkAssetsFile').value = '';
      $('bulkAssetsText').value = '';
      openModal('bulkAssetsModal');
    });
  }
  if ($('bulkAssetsFile')) {
    $('bulkAssetsFile').addEventListener('change', (e) => {
      const f = e.target.files[0];
      if (!f) return;
      const reader = new FileReader();
      reader.onload = () => { $('bulkAssetsText').value = String(reader.result || ''); };
      reader.readAsText(f, 'utf-8');
    });
  }

  if ($('btnNewUser')) $('btnNewUser').addEventListener('click', openNewUserModal);
  if ($('btnBulkUsers')) {
    $('btnBulkUsers').addEventListener('click', () => {
      $('bulkUsersFile').value = '';
      $('bulkUsersText').value = '';
      openModal('bulkUsersModal');
    });
  }
  if ($('bulkUsersFile')) {
    $('bulkUsersFile').addEventListener('change', (e) => {
      const f = e.target.files[0];
      if (!f) return;
      const reader = new FileReader();
      reader.onload = () => { $('bulkUsersText').value = String(reader.result || ''); };
      reader.readAsText(f, 'utf-8');
    });
  }

  if ($('btnBackupSqlite')) {
    $('btnBackupSqlite').addEventListener('click', async () => {
      const btn = $('btnBackupSqlite');
      btn.disabled = true;
      try {
        const res = await apiFetch('/api/backup/sqlite', { method: 'POST' });
        showToast(res.mensagem || 'Backup SQLite criado com sucesso.', 'success');
      } catch (err) {
        showToast(err.message || 'Falha ao gerar backup SQLite.', 'error');
      } finally {
        btn.disabled = false;
      }
    });
  }

  async function openMfaModal() {
    const body = $('mfaModalBody');
    if (currentUserMfa) {
      body.innerHTML = `
        <div class="pin-box">A autenticação em dois fatores (2FA TOTP) está <strong>ATIVA</strong> na sua conta.</div>
        <form id="mfaDisableForm" class="form-grid">
          <div class="field">
            <label for="mfaDisPass">Senha Atual *</label>
            <input id="mfaDisPass" type="password" class="input" required />
          </div>
          <div class="field">
            <label for="mfaDisCode">Código 2FA atual (6 dígitos) *</label>
            <input id="mfaDisCode" type="text" class="input" inputmode="numeric" placeholder="000000" required />
          </div>
          <button type="submit" class="btn btn-danger" id="btnMfaDisableSubmit">Desativar 2FA</button>
        </form>
      `;
      openModal('mfaModal');
      $('mfaDisableForm').addEventListener('submit', async (e) => {
        e.preventDefault();
        const btn = $('btnMfaDisableSubmit');
        btn.disabled = true;
        try {
          const res = await apiFetch('/api/auth/mfa/desativar', {
            method: 'POST',
            body: JSON.stringify({ senha_atual: $('mfaDisPass').value, codigo: $('mfaDisCode').value.trim() })
          });
          currentUserMfa = false;
          closeModal('mfaModal');
          showToast(res.mensagem || '2FA desativado.', 'info');
        } catch (err) {
          showToast(err.message || 'Erro ao desativar 2FA.', 'error');
          btn.disabled = false;
        }
      });
      return;
    }

    body.innerHTML = '<p class="text-muted-md">Gerando chave TOTP...</p>';
    openModal('mfaModal');
    try {
      const setup = await apiFetch('/api/auth/mfa/iniciar', { method: 'POST' });
      body.innerHTML = `
        <p class="text-muted-md">Adicione a chave abaixo no <strong>Google Authenticator</strong> ou <strong>Microsoft Authenticator</strong> (tipo: baseada em tempo / 6 dígitos) e informe o código gerado para confirmar:</p>
        <div class="pin-box">Chave secreta (Base32): <span class="pin-code">${escapeHtml(setup.secret)}</span></div>
        <form id="mfaEnableForm" class="form-grid">
          <div class="field">
            <label for="mfaEnableCode">Código de 6 dígitos do aplicativo *</label>
            <input id="mfaEnableCode" type="text" class="input" inputmode="numeric" placeholder="000000" required />
          </div>
          <button type="submit" class="btn btn-primary" id="btnMfaEnableSubmit">Confirmar e Ativar 2FA</button>
        </form>
      `;
      $('mfaEnableForm').addEventListener('submit', async (e) => {
        e.preventDefault();
        const btn = $('btnMfaEnableSubmit');
        btn.disabled = true;
        try {
          const res = await apiFetch('/api/auth/mfa/ativar', {
            method: 'POST',
            body: JSON.stringify({ codigo: $('mfaEnableCode').value.trim() })
          });
          currentUserMfa = true;
          closeModal('mfaModal');
          showToast(res.mensagem || '2FA ativado com sucesso!', 'success');
        } catch (err) {
          showToast(err.message || 'Código inválido.', 'error');
          btn.disabled = false;
        }
      });
    } catch (err) {
      body.innerHTML = `<p class="text-danger-sm">${escapeHtml(err.message || 'Erro ao iniciar 2FA.')}</p>`;
    }
  }

  $('btnMfaConfig').addEventListener('click', openMfaModal);

  if ($('btnVerifyAudit')) {
    $('btnVerifyAudit').addEventListener('click', async () => {
      const btn = $('btnVerifyAudit');
      btn.disabled = true;
      try {
        const res = await apiFetch('/api/auditoria/verificar-integridade');
        showToast(res.mensagem, res.integro ? 'success' : 'error');
      } catch (err) {
        showToast(err.message || 'Erro ao verificar integridade.', 'error');
      } finally {
        btn.disabled = false;
      }
    });
  }

  $('btnChangePass').addEventListener('click', () => {
    $('passAtual').value = '';
    $('passNova').value = '';
    $('passConfirmar').value = '';
    openModal('passwordModal');
  });

  $('btnExportXlsxTop').addEventListener('click', () => {
    const filtered = currentView === 'exportar';
    downloadFileSecure(`/api/exportar/xlsx${buildExportQuery(filtered)}`, 'relatorio_inventario.xlsx', 'Planilha Excel (.xlsx) baixada com sucesso.');
  });
  $('btnExportXlsxMain').addEventListener('click', () => {
    downloadFileSecure(`/api/exportar/xlsx${buildExportQuery(true)}`, 'relatorio_inventario.xlsx', 'Planilha Excel (.xlsx) baixada com sucesso.');
  });
  $('btnExportCsv').addEventListener('click', () => {
    downloadFileSecure(`/api/exportar/csv${buildExportQuery(true)}`, 'relatorio_inventario.csv', 'Arquivo CSV baixado com sucesso.');
  });
  $('btnExportJson').addEventListener('click', () => {
    downloadFileSecure('/api/backup/exportar', 'backup_patrimonio_os.json', 'Backup JSON baixado com sucesso.');
  });

  $('localForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!canWrite()) return;
    const btn = $('btnSubmitLocal');
    btn.disabled = true;
    try {
      const editId = $('localEditId').value;
      const codigo = $('localCodigo').value.trim().toUpperCase();
      const rawCombo = $('localNomeCombo').value.trim();
      if (!rawCombo) {
        showToast('Selecione ou digite o local físico.', 'warn');
        return;
      }
      const parsed = parseLocalTipoENome(rawCombo);
      const payload = {
        codigo,
        tipo: parsed.tipo,
        nome: parsed.nome || rawCombo,
        secretaria: parsed.nome || rawCombo,
        andar: $('localAndar').value.trim(),
        responsavel: $('localResponsavel').value.trim()
      };
      if (editId) {
        await apiFetch(`/api/locais/${editId}`, { method: 'PUT', body: JSON.stringify(payload) });
        showToast(`Local ${codigo} atualizado.`, 'success');
      } else {
        await apiFetch('/api/locais', { method: 'POST', body: JSON.stringify(payload) });
        showToast(`Local ${codigo} cadastrado com sucesso.`, 'success');
      }
      closeModal('localModal');
      await refreshAll();
    } catch (err) {
      showToast(err.message || 'Erro ao salvar local físico.', 'error');
    } finally {
      btn.disabled = false;
    }
  });

  $('assetForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!canWrite()) return;
    const btn = $('btnSubmitAsset');
    btn.disabled = true;
    try {
      const editId = $('assetEditId').value;
      const payload = {
        tombo: $('assetTombo').value.trim(),
        descricao: $('assetDescricao').value.trim(),
        categoria: $('assetCategoria').value,
        serie: $('assetSerie').value.trim(),
        valor: parseFloat($('assetValor').value) || 0,
        local_esperado_id: Number($('assetLocalEsperado').value),
        responsavel: $('assetResponsavel').value.trim()
      };
      let saved;
      if (editId) {
        payload.versao_esperada = Number($('assetEditVersao').value) || null;
        saved = await apiFetch(`/api/bens/${editId}`, { method: 'PUT', body: JSON.stringify(payload) });
        showToast(`Bem ${saved.tombo} atualizado com sucesso.`, 'success');
      } else {
        saved = await apiFetch('/api/bens', { method: 'POST', body: JSON.stringify(payload) });
        showToast(`Bem ${saved.tombo} cadastrado e pronto para conferência.`, 'success');
      }
      notFoundTombo = null;
      selectedAsset = saved;
      $('tomboInput').value = saved.tombo;
      closeModal('assetModal');
      await refreshAll();
    } catch (err) {
      showToast(err.message || 'Erro ao salvar bem.', 'error');
    } finally {
      btn.disabled = false;
    }
  });

  $('bulkAssetsForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!canWrite()) return;
    const items = parseBulkAssetsText($('bulkAssetsText').value);
    if (!items.length) {
      showToast('Nenhuma linha válida. Use: Tombo; Descrição; Categoria; Código Local; Série; Valor; Responsável', 'warn');
      return;
    }
    const btn = $('btnSubmitBulkAssets');
    btn.disabled = true;
    try {
      const res = await apiFetch('/api/bens/lote', { method: 'POST', body: JSON.stringify({ bens: items }) });
      closeModal('bulkAssetsModal');
      await refreshAll();
      const extra = res.erros && res.erros.length ? ` · ${res.erros.length} erro(s)` : '';
      showToast(`Importação concluída: ${res.criados} criado(s), ${res.ignorados} já existente(s)${extra}.`, res.erros && res.erros.length ? 'warn' : 'success');
    } catch (err) {
      showToast(err.message || 'Erro ao importar bens.', 'error');
    } finally {
      btn.disabled = false;
    }
  });

  $('userForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!canDelete()) return;
    const btn = $('btnSubmitUser');
    btn.disabled = true;
    try {
      const editId = $('userEditId').value;
      let saved;
      if (editId) {
        const payload = {
          nome: $('userNome').value.trim(),
          email: $('userEmail').value.trim() || null,
          perfil: $('userPerfil').value,
          ativo: $('userAtivo').checked,
          nova_senha: $('userSenha').value || null,
          limpar_senha: $('userLimparSenha').checked
        };
        saved = await apiFetch(`/api/usuarios/${editId}`, { method: 'PUT', body: JSON.stringify(payload) });
        showToast('Usuário atualizado com sucesso.', 'success');
      } else {
        const emailVal = $('userEmail').value.trim();
        const payload = {
          nome: $('userNome').value.trim(),
          email: emailVal,
          login: emailVal,
          perfil: $('userPerfil').value,
          senha: $('userSenha').value || null
        };
        saved = await apiFetch('/api/usuarios', { method: 'POST', body: JSON.stringify(payload) });
        showToast(payload.senha ? 'Usuário cadastrado com sucesso.' : 'Usuário pré-cadastrado com PIN de 1º acesso.', 'success');
      }
      closeModal('userModal');
      await loadUsersPage(state.usersPage.page);
      if (saved && saved.codigo_ativacao) {
        showPinModal([{
          nome: saved.nome,
          email: saved.email || saved.login,
          perfil: saved.perfil,
          codigo_ativacao: saved.codigo_ativacao
        }]);
      }
    } catch (err) {
      showToast(err.message || 'Erro ao salvar usuário.', 'error');
    } finally {
      btn.disabled = false;
    }
  });

  if ($('bulkUsersForm')) {
    $('bulkUsersForm').addEventListener('submit', async (e) => {
      e.preventDefault();
      if (!canDelete()) return;
      const items = parseBulkUsersText($('bulkUsersText').value);
      if (!items.length) {
        showToast('Nenhuma linha válida encontrada. Use: Nome; email@jfpi.jus.br; perfil', 'warn');
        return;
      }
      const btn = $('btnSubmitBulkUsers');
      btn.disabled = true;
      try {
        const res = await apiFetch('/api/usuarios/lote', {
          method: 'POST',
          body: JSON.stringify({ usuarios: items })
        });
        closeModal('bulkUsersModal');
        await loadUsersPage(1);
        const extra = res.erros && res.erros.length ? ` · ${res.erros.length} erro(s)` : '';
        showToast(`Pré-cadastro: ${res.criados} criado(s), ${res.ignorados} já existente(s)${extra}.`, res.erros && res.erros.length ? 'warn' : 'success');
        if (res.codigos && res.codigos.length) {
          showPinModal(res.codigos);
        }
      } catch (err) {
        showToast(err.message || 'Erro ao importar lista de usuários.', 'error');
      } finally {
        btn.disabled = false;
      }
    });
  }

  $('passwordForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    const nova = $('passNova').value;
    if (nova !== $('passConfirmar').value) {
      showToast('A confirmação da nova senha não confere.', 'warn');
      return;
    }
    const btn = $('btnSubmitPass');
    btn.disabled = true;
    try {
      const res = await apiFetch('/api/auth/alterar-senha', {
        method: 'POST',
        body: JSON.stringify({ senha_atual: $('passAtual').value, nova_senha: nova })
      });
      closeModal('passwordModal');
      showToast(res.mensagem || 'Senha alterada. Redirecionando para o login...', 'success');
      setTimeout(() => { window.location.href = '/login'; }, 1200);
    } catch (err) {
      showToast(err.message || 'Erro ao alterar senha.', 'error');
    } finally {
      btn.disabled = false;
    }
  });

  $('importJsonInput').addEventListener('change', (e) => {
    const file = e.target.files[0];
    if (!file) return;
    if (file.size > 10 * 1024 * 1024) {
      showToast('Arquivo excede o limite de 10 MB.', 'error');
      e.target.value = '';
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      try {
        const parsed = JSON.parse(String(reader.result));
        if (!Array.isArray(parsed.locais) || !Array.isArray(parsed.bens)) {
          throw new Error('Formato inválido');
        }
        askConfirm(
          'Importar Backup JSON',
          `Esta ação substituirá os locais e bens atuais por ${parsed.locais.length} local(is) e ${parsed.bens.length} bem(ns) do arquivo. Deseja continuar?`,
          async () => {
            try {
              const res = await apiFetch('/api/backup/importar', {
                method: 'POST',
                body: JSON.stringify(parsed)
              });
              selectedAsset = null;
              notFoundTombo = null;
              $('tomboInput').value = '';
              await refreshAll();
              const warnText = (res.locais_ignorados || res.bens_ignorados)
                ? ` (${res.locais_ignorados} local(is) e ${res.bens_ignorados} bem(ns) ignorados)`
                : '';
              showToast(`Backup importado: ${res.locais_importados} locais e ${res.bens_importados} bens${warnText}.`, warnText ? 'warn' : 'success');
            } catch (err) {
              showToast(err.message || 'Falha ao importar backup.', 'error');
            }
          }
        );
      } catch (_err) {
        showToast('Arquivo JSON inválido ou incompatível.', 'error');
      }
    };
    reader.readAsText(file, 'utf-8');
    e.target.value = '';
  });

  // Debounced search & filter bindings
  $('assetSearch').addEventListener('input', debounce(() => loadBensPage(1)));
  $('assetStatusFilter').addEventListener('change', () => loadBensPage(1));
  $('localFullSearch').addEventListener('input', debounce(() => loadLocaisPage(1)));
  $('localFullTypeFilter').addEventListener('change', () => loadLocaisPage(1));
  $('exportScopeFilter').addEventListener('change', () => loadExportPage(1));
  $('exportLocalFilter').addEventListener('change', () => loadExportPage(1));
  $('auditSearch').addEventListener('input', debounce(() => loadAuditPage(1)));
  if ($('userSearch')) $('userSearch').addEventListener('input', debounce(() => loadUsersPage(1)));

  // Init
  refreshAll();
})();
