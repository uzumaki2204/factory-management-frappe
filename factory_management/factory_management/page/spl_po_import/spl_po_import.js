frappe.pages['spl-po-import'].on_page_load = function (wrapper) {
  const page = frappe.ui.make_app_page({parent: wrapper, title: __('SPL PO Import'), single_column: true});
  const api = 'factory_management.spl_po.api.';
  const state = {
    previewRun: null, token: null, page: 1, pageSize: 100,
    excluded: new Set(), timer: null, importing: false, pollFailures: 0,
  };
  const escape = frappe.utils.escape_html;

  page.add_inner_button(__('SPL Import Settings'), () => frappe.set_route('Form', 'SPL Import Settings'));
  page.add_inner_button(__('SPL Import Runs'), () => frappe.set_route('List', 'SPL Import Run'));

  const root = document.createElement('div');
  root.className = 'fm-import-page';
  page.body.append(root);

  const sourceGrid = document.createElement('div');
  sourceGrid.className = 'fm-import-grid';
  root.append(sourceGrid);

  // Card 1: Direct SPL Fetch
  const fetchCard = document.createElement('section');
  fetchCard.className = 'fm-import-card';
  fetchCard.innerHTML = `
    <div class="fm-import-card__header">
      <h3 class="fm-import-card__title">${frappe.utils.icon('refresh-cw', 'sm')} ${escape(__('Fetch from SPL'))}</h3>
    </div>
    <p class="fm-import-card__desc">${escape(__('Connect directly to SPL using configured settings to preview purchase orders before importing.'))}</p>
  `;
  const fetchActions = document.createElement('div');
  fetchActions.className = 'fm-import-card__actions';
  const testBtn = document.createElement('button');
  testBtn.type = 'button';
  testBtn.className = 'btn btn-default btn-sm';
  testBtn.textContent = __('Test SPL Connection');
  testBtn.addEventListener('click', () => start('test_connection'));
  const previewBtn = document.createElement('button');
  previewBtn.type = 'button';
  previewBtn.className = 'btn btn-primary btn-sm';
  previewBtn.textContent = __('Preview SPL Report');
  previewBtn.addEventListener('click', () => start('start_preview'));
  fetchActions.append(previewBtn, testBtn);
  fetchCard.append(fetchActions);
  sourceGrid.append(fetchCard);

  // Card 2: Excel Upload Dropzone
  const uploadCard = document.createElement('section');
  uploadCard.className = 'fm-import-card';
  uploadCard.innerHTML = `
    <div class="fm-import-card__header">
      <h3 class="fm-import-card__title">${frappe.utils.icon('upload', 'sm')} ${escape(__('Upload Workbook'))}</h3>
    </div>
  `;
  const upload = document.createElement('input');
  upload.type = 'file';
  upload.accept = '.xls,.xlsx';
  upload.hidden = true;
  uploadCard.append(upload);

  const dropzone = document.createElement('div');
  dropzone.className = 'fm-dropzone';
  dropzone.setAttribute('role', 'button');
  dropzone.setAttribute('tabindex', '0');
  dropzone.innerHTML = `
    ${frappe.utils.icon('file-spreadsheet', 'md')}
    <div class="fm-dropzone__title">${escape(__('Click or drag & drop an SPL Excel file here'))}</div>
    <div class="fm-dropzone__hint">${escape(__('.xls or .xlsx · Max 20 MB'))}</div>
  `;
  dropzone.addEventListener('click', () => upload.click());
  dropzone.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); upload.click(); }
  });
  dropzone.addEventListener('dragover', (e) => { e.preventDefault(); dropzone.classList.add('is-dragover'); });
  dropzone.addEventListener('dragleave', () => dropzone.classList.remove('is-dragover'));
  dropzone.addEventListener('drop', (e) => {
    e.preventDefault();
    dropzone.classList.remove('is-dragover');
    if (e.dataTransfer?.files?.length) handleFileUpload(e.dataTransfer.files[0]);
  });
  upload.addEventListener('change', () => {
    if (upload.files?.length) handleFileUpload(upload.files[0]);
  });
  uploadCard.append(dropzone);
  sourceGrid.append(uploadCard);

  // Status & Summary Section
  const statusBar = document.createElement('div');
  statusBar.className = 'fm-status-bar';
  statusBar.hidden = true;
  const status = document.createElement('div');
  status.className = 'fm-status-bar__text';
  status.setAttribute('role', 'status');
  status.setAttribute('aria-live', 'polite');
  statusBar.append(status);
  root.append(statusBar);

  const setStatus = (key, raw = false) => {
    const text = raw ? String(key || '') : __(key);
    status.textContent = text;
    statusBar.hidden = !text;
  };

  const summary = document.createElement('div');
  root.append(summary);

  const importFeedback = document.createElement('div');
  importFeedback.hidden = true;
  importFeedback.setAttribute('role', 'status');
  importFeedback.setAttribute('aria-live', 'polite');
  root.append(importFeedback);
  const setImportFeedback = (text, tone = 'info') => {
    importFeedback.hidden = !text;
    importFeedback.className = `alert alert-${tone}`;
    importFeedback.textContent = text;
  };

  // Preview Card
  const previewCard = document.createElement('section');
  previewCard.className = 'fm-import-card';
  previewCard.hidden = true;
  const previewHeader = document.createElement('div');
  previewHeader.className = 'fm-import-card__header';
  const previewTitle = document.createElement('h3');
  previewTitle.className = 'fm-import-card__title';
  previewTitle.textContent = __('Preview');
  const bulkActions = document.createElement('div');
  bulkActions.className = 'fm-import-card__actions';
  previewHeader.append(previewTitle, bulkActions);
  const tableWrap = document.createElement('div');
  tableWrap.className = 'fm-table-wrap';
  const footer = document.createElement('div');
  footer.className = 'fm-import-footer';
  previewCard.append(previewHeader, tableWrap, footer);
  root.append(previewCard);

  async function handleFileUpload(file) {
    if (!file) return;
    if (file.size > 20 * 1024 * 1024) {
      frappe.msgprint(__('SPL_FILE_SIZE_INVALID'));
      return;
    }
    const body = new FormData();
    body.append('file', file);
    body.append('is_private', '1');
    try {
      dropzone.style.pointerEvents = 'none';
      setStatus('Uploading workbook');
      const response = await fetch('/api/method/upload_file', {
        method: 'POST', body, credentials: 'same-origin',
        headers: {'X-Frappe-CSRF-Token': frappe.csrf_token},
      });
      const result = await response.json();
      if (!response.ok || !result.message?.file_url) throw new Error(__('SPL_UPLOAD_FAILED'));
      await start('start_preview', {file_url: result.message.file_url});
    } catch (error) {
      frappe.msgprint(error.message);
    } finally {
      dropzone.style.pointerEvents = '';
      upload.value = '';
    }
  }

  async function call(method, args = {}) {
    const result = await frappe.call({method: api + method, args});
    return result.message;
  }

  async function start(method, args = {}) {
    try {
      state.excluded.clear();
      state.previewRun = null;
      state.token = null;
      state.importing = false;
      state.pollFailures = 0;
      previewCard.hidden = true;
      tableWrap.replaceChildren();
      footer.replaceChildren();
      bulkActions.replaceChildren();
      summary.replaceChildren();
      setImportFeedback('');
      setStatus('SPL_JOB_QUEUED');
      const result = await call(method, args);
      poll(result.run_name);
    } catch (error) { setStatus('SPL_IMPORT_FAILED'); }
  }

  function renderKpis(items) {
    const row = document.createElement('div');
    row.className = 'fm-kpi-row';
    for (const [label, value] of items) {
      const box = document.createElement('div');
      box.className = 'fm-kpi-box';
      box.innerHTML = `<div class="fm-kpi-box__label">${escape(__(label))}</div><div class="fm-kpi-box__value">${escape(String(value ?? 0))}</div>`;
      row.append(box);
    }
    summary.replaceChildren(row);
  }

  async function poll(runName, purpose = 'preview') {
    clearTimeout(state.timer);
    try {
      const run = await call('get_run', {run_name: runName});
      state.pollFailures = 0;
      setStatus(run.message || __(run.status), true);
      if (run.status === 'Queued' || run.status === 'Running') {
        if (purpose === 'import') {
          setImportFeedback(run.message || __(run.status === 'Queued' ? 'SPL_JOB_QUEUED' : 'SPL_IMPORT_RUNNING'));
        }
        state.timer = setTimeout(() => poll(runName, purpose), 1500);
      } else if (purpose === 'import') {
        state.importing = false;
        const counts = __('SPL_IMPORT_RESULT_SUMMARY', [
          run.imported_orders || 0, run.imported_items || 0, run.failed_orders || 0,
        ]);
        const notice = `${run.message || __(run.status)} · ${counts}`;
        const tone = run.status === 'Success' ? 'success' : run.status === 'Partial Success' ? 'warning' : 'danger';
        const indicator = run.status === 'Success' ? 'green' : run.status === 'Partial Success' ? 'orange' : 'red';
        setStatus(notice, true);
        setImportFeedback(notice, tone);
        renderKpis([
          ['Imported Orders', run.imported_orders || 0],
          ['Imported Items', run.imported_items || 0],
          ['Failed Orders', run.failed_orders || 0],
        ]);
        if (run.error_detail) {
          const lines = document.createElement('pre');
          lines.className = 'fm-error-log';
          lines.textContent = run.error_detail;
          summary.append(lines);
        }
        previewCard.hidden = true;
        tableWrap.replaceChildren();
        footer.replaceChildren();
        frappe.show_alert({message: escape(notice), indicator}, 10);
      } else if (run.status === 'Preview Ready') {
        state.previewRun = runName;
        state.token = run.snapshot_token;
        state.page = 1;
        await loadPage();
      } else if (run.error_detail) {
        const lines = document.createElement('pre');
        lines.className = 'fm-error-log';
        lines.textContent = run.error_detail;
        summary.replaceChildren(lines);
      }
    } catch (error) {
      if (purpose === 'import') {
        state.pollFailures++;
        if (state.pollFailures < 3) {
          setImportFeedback(__('SPL_IMPORT_CHECKING_STATUS'), 'warning');
          state.timer = setTimeout(() => poll(runName, purpose), 3000);
        } else {
          state.importing = false;
          setImportFeedback(__('SPL_IMPORT_STATUS_UNAVAILABLE'), 'warning');
          setStatus('SPL_IMPORT_STATUS_UNAVAILABLE');
        }
      } else setStatus('SPL_IMPORT_FAILED');
    }
  }

  async function loadPage() {
    try {
      const data = await call('get_preview_page', {
        run_name: state.previewRun, token: state.token, page: state.page, page_size: state.pageSize,
      });
      renderKpis([
        ['Total Rows', data.total_rows],
        ['Total Orders', data.total_orders],
        ['Errors', data.errors],
        ['Missing Masters', data.missing_masters],
      ]);

      const table = document.createElement('table');
      table.className = 'table table-bordered';
      table.style.cssText = 'width:100%;min-width:1100px;';
      const header = document.createElement('thead');
      header.innerHTML = '<tr>' + ['Select PO', 'Row', 'PO Number', 'Revision No', 'Sample Code', 'Market',
        'Product Color', 'Size', 'Order Qty', 'Status'].map(key => `<th>${escape(__(key))}</th>`).join('') + '</tr>';
      table.append(header);
      const body = document.createElement('tbody');
      for (const row of data.rows) {
        const tr = document.createElement('tr');
        const checkCell = tr.insertCell();
        const checkbox = document.createElement('input');
        checkbox.type = 'checkbox';
        checkbox.checked = !state.excluded.has(row.row_number);
        checkbox.dataset.group = row.group_key;
        checkbox.setAttribute('aria-label', __('Select row {0}', [row.row_number]));
        checkbox.addEventListener('change', () => {
          for (const number of data.group_rows[row.group_key]) {
            if (checkbox.checked) state.excluded.delete(number);
            else state.excluded.add(number);
          }
          for (const other of body.querySelectorAll('input[type="checkbox"]')) {
            if (other.dataset.group === row.group_key) other.checked = checkbox.checked;
          }
        });
        checkCell.append(checkbox);
        for (const value of [row.row_number, row.po_number, row.revision_no, row.sample_code,
          row.market_code, row.color_code, row.size_code, row.order_qty,
          row.error || row.warnings?.join('; ') || __('Valid')]) {
          tr.insertCell().textContent = value ?? '';
        }
        body.append(tr);
      }
      table.append(body);
      tableWrap.replaceChildren(table);

      bulkActions.replaceChildren();
      const makeBulkBtn = (label, selectAll) => {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'btn btn-default btn-xs';
        btn.textContent = __(label);
        btn.addEventListener('click', () => {
          for (const cb of body.querySelectorAll('input[type="checkbox"]')) {
            if (cb.checked !== selectAll) {
              cb.checked = selectAll;
              cb.dispatchEvent(new Event('change'));
            }
          }
        });
        bulkActions.append(btn);
      };
      makeBulkBtn('Select Page', true);
      makeBulkBtn('Clear Page', false);

      footer.replaceChildren();
      const pagination = document.createElement('div');
      pagination.className = 'fm-pagination';
      const addPagBtn = (label, handler, disabled = false) => {
        const el = document.createElement('button');
        el.type = 'button';
        el.className = 'btn btn-default btn-sm';
        el.textContent = __(label);
        el.disabled = disabled;
        el.addEventListener('click', handler);
        pagination.append(el);
      };
      const totalPages = Math.max(1, Math.ceil(data.total_rows / data.page_size));
      addPagBtn('Previous', () => { if (state.page > 1) { state.page--; loadPage(); } }, state.page <= 1);
      const pageLabel = document.createElement('span');
      pageLabel.textContent = __('Page {0} of {1}', [data.page, totalPages]);
      pagination.append(pageLabel);
      addPagBtn('Next', () => { if (state.page * data.page_size < data.total_rows) { state.page++; loadPage(); } }, state.page >= totalPages);

      const importButton = document.createElement('button');
      importButton.type = 'button';
      importButton.className = 'btn btn-primary btn-sm';
      importButton.textContent = __('Import Selected Rows');
      importButton.disabled = state.importing;
      importButton.addEventListener('click', async () => {
        if (state.importing) return;
        state.importing = true;
        importButton.disabled = true;
        setImportFeedback(__('SPL_JOB_QUEUED'));
        try {
          const result = await call('start_import', {
            run_name: state.previewRun, token: state.token, selected_rows: 'all',
            excluded_rows: JSON.stringify([...state.excluded]),
          });
          setStatus('SPL_JOB_QUEUED');
          poll(result.run_name, 'import');
        } catch (error) {
          state.importing = false;
          importButton.disabled = false;
          setImportFeedback(__('SPL_IMPORT_FAILED'), 'danger');
          frappe.msgprint(error.message || __('SPL_IMPORT_FAILED'));
        }
      });

      footer.append(pagination, importButton);
      previewCard.hidden = false;
    } catch (error) { setStatus('SPL_PREVIEW_EXPIRED'); }
  }
};
