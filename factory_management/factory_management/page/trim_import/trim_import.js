frappe.pages['trim-import'].on_page_load = function (wrapper) {
  const page = frappe.ui.make_app_page({parent: wrapper, title: __('Trim Import'), single_column: true});
  const api = 'factory_management.trim.api.';
  const state = {run: null, token: null, page: 1, polling: null, importing: false};
  const escape = frappe.utils.escape_html;

  page.add_inner_button(__('Trim Orders'), () => frappe.set_route('List', 'Trim'));
  page.add_inner_button(__('Import History'), () => frappe.set_route('List', 'Trim Import Run'));

  const root = document.createElement('div');
  root.className = 'fm-import-page';
  page.body.append(root);

  const uploadCard = document.createElement('section');
  uploadCard.className = 'fm-import-card';
  uploadCard.innerHTML = `
    <div class="fm-import-card__header">
      <h3 class="fm-import-card__title">${frappe.utils.icon('file-spreadsheet', 'sm')} ${escape(__('Upload Trim Workbook'))}</h3>
    </div>
    <p class="fm-import-card__desc">${escape(__('Upload a Trim Excel workbook (.xlsx) to preview orders and items before importing.'))}</p>
  `;
  const upload = document.createElement('input');
  upload.type = 'file';
  upload.accept = '.xlsx';
  upload.hidden = true;
  uploadCard.append(upload);

  const dropzone = document.createElement('div');
  dropzone.className = 'fm-dropzone';
  dropzone.setAttribute('role', 'button');
  dropzone.setAttribute('tabindex', '0');
  dropzone.innerHTML = `
    ${frappe.utils.icon('upload', 'md')}
    <div class="fm-dropzone__title">${escape(__('Click or drag & drop a Trim .xlsx file here'))}</div>
    <div class="fm-dropzone__hint">${escape(__('.xlsx · Max 20 MB'))}</div>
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
  root.append(uploadCard);

  const statusBar = document.createElement('div');
  statusBar.className = 'fm-status-bar';
  statusBar.hidden = true;
  const status = document.createElement('div');
  status.className = 'fm-status-bar__text';
  status.setAttribute('role', 'status');
  statusBar.append(status);
  root.append(statusBar);

  const summary = document.createElement('div');
  root.append(summary);

  const previewCard = document.createElement('section');
  previewCard.className = 'fm-import-card';
  previewCard.hidden = true;
  const previewHeader = document.createElement('div');
  previewHeader.className = 'fm-import-card__header';
  const previewTitle = document.createElement('h3');
  previewTitle.className = 'fm-import-card__title';
  previewTitle.textContent = __('Preview');
  previewHeader.append(previewTitle);
  const tableWrap = document.createElement('div');
  tableWrap.className = 'fm-table-wrap';
  const footer = document.createElement('div');
  footer.className = 'fm-import-footer';
  previewCard.append(previewHeader, tableWrap, footer);
  root.append(previewCard);

  async function call(method, args = {}) {
    const result = await frappe.call({method: api + method, args});
    return result.message;
  }

  function showStatus(message) {
    const text = __(message || '');
    status.textContent = text;
    statusBar.hidden = !text;
  }

  function stopPolling() {
    if (state.polling) clearTimeout(state.polling);
    state.polling = null;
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

  async function poll(runName, purpose) {
    try {
      const run = await call('get_run', {run_name: runName});
      showStatus(`${run.status}: ${run.message || ''} ${run.imported_orders || 0}/${run.total_orders || 0} orders, ${run.imported_items || 0}/${run.total_rows || 0} rows`);
      if (run.status === 'Queued' || run.status === 'Running') {
        state.polling = setTimeout(() => poll(runName, purpose), 2500);
      } else if (purpose === 'preview' && run.status === 'Preview Ready') {
        state.run = runName;
        state.token = run.snapshot_token;
        state.page = 1;
        await loadPage();
      } else if (purpose === 'import') {
        state.importing = false;
        footer.replaceChildren();
        if (run.error_detail) {
          const errors = document.createElement('pre');
          errors.className = 'fm-error-log';
          errors.textContent = run.error_detail;
          summary.append(errors);
        }
      }
    } catch (error) {
      showStatus(error.message || 'Could not read import status.');
      state.polling = setTimeout(() => poll(runName, purpose), 5000);
    }
  }

  async function loadPage() {
    try {
      const data = await call('get_preview_page', {
        run_name: state.run, token: state.token, page: state.page,
      });
      const kpis = [
        ['Total Orders', data.total_orders],
        ['Total Rows', data.total_rows],
        ...Object.entries(data.status_counts || {}),
      ];
      renderKpis(kpis);

      const table = document.createElement('table');
      table.className = 'table table-bordered';
      table.style.cssText = 'min-width:1050px;width:100%';
      const head = table.createTHead().insertRow();
      for (const label of ['Row', 'Order No', 'Revision', 'Status', 'Raw Material Code',
        'Supplier Material Code', 'Item Code', 'Color', 'Size', 'Qty']) {
        const cell = document.createElement('th');
        cell.textContent = __(label);
        head.append(cell);
      }
      const body = table.createTBody();
      for (const row of data.rows) {
        const tr = body.insertRow();
        for (const value of [row.row_number, row.order_no, row.revision_no,
          row.document_status, row.raw_material_code, row.supplier_raw_material_code,
          row.item_code, row.color, row.size, row.order_qty]) {
          tr.insertCell().textContent = value ?? '';
        }
      }
      tableWrap.replaceChildren(table);

      footer.replaceChildren();
      const pagination = document.createElement('div');
      pagination.className = 'fm-pagination';
      const totalPages = Math.max(1, Math.ceil(data.total_rows / data.page_size));
      const addPagBtn = (label, handler, disabled = false) => {
        const el = document.createElement('button');
        el.type = 'button';
        el.className = 'btn btn-default btn-sm';
        el.textContent = __(label);
        el.disabled = disabled;
        el.addEventListener('click', handler);
        pagination.append(el);
      };
      addPagBtn('Previous', () => { if (state.page > 1) { state.page--; loadPage(); } }, state.page <= 1);
      pagination.append(document.createTextNode(`${data.page} / ${totalPages}`));
      addPagBtn('Next', () => { if (state.page * data.page_size < data.total_rows) { state.page++; loadPage(); } }, state.page >= totalPages);

      const importButton = document.createElement('button');
      importButton.type = 'button';
      importButton.className = 'btn btn-primary btn-sm';
      importButton.textContent = __('Import All Orders');
      importButton.disabled = state.importing;
      importButton.addEventListener('click', async () => {
        if (state.importing) return;
        state.importing = true;
        importButton.disabled = true;
        try {
          const result = await call('start_import', {run_name: state.run, token: state.token});
          showStatus('Import queued');
          poll(result.run_name, 'import');
        } catch (error) {
          state.importing = false;
          importButton.disabled = false;
          frappe.msgprint(error.message || __('Import failed'));
        }
      });

      footer.append(pagination, importButton);
      previewCard.hidden = false;
    } catch (error) {
      showStatus(error.message || 'Preview has expired. Upload the workbook again.');
    }
  }

  async function handleFileUpload(file) {
    if (!file) return;
    if (file.size > 20 * 1024 * 1024 || !file.name.toLowerCase().endsWith('.xlsx')) {
      frappe.msgprint(__('Choose an .xlsx workbook under 20 MB.'));
      return;
    }
    stopPolling();
    state.run = null;
    state.token = null;
    previewCard.hidden = true;
    tableWrap.replaceChildren();
    footer.replaceChildren();
    summary.replaceChildren();
    const data = new FormData();
    data.append('file', file);
    data.append('is_private', '1');
    dropzone.style.pointerEvents = 'none';
    showStatus('Uploading workbook');
    try {
      const response = await fetch('/api/method/upload_file', {
        method: 'POST', body: data, credentials: 'same-origin',
        headers: {'X-Frappe-CSRF-Token': frappe.csrf_token},
      });
      const payload = await response.json();
      if (!response.ok || !payload.message?.file_url) throw new Error(__('Upload failed'));
      const run = await call('start_preview', {file_url: payload.message.file_url});
      showStatus('Preparing preview');
      poll(run.run_name, 'preview');
    } catch (error) {
      frappe.msgprint(error.message || __('Upload failed'));
      showStatus('Upload failed');
    } finally {
      dropzone.style.pointerEvents = '';
      upload.value = '';
    }
  }
};
