frappe.pages['uqqc-report'].on_page_load = function (wrapper) {
  const version = '20261203a';
  loadFilterScript(version)
    .then(() => initializeUqqcReport(wrapper, version))
    .catch((error) => {
      console.error('UQQC Report failed to load filters', error);
      frappe.msgprint(__('Unable to load UQQC report filters.'));
    });
};

function loadFilterScript(version) {
  if (window.UQQCReportFilters && window.UQQCReportFilters.version === version) {
    return Promise.resolve();
  }
  const base = '/assets/factory_management/js/uqqc_report_filters.js';
  const src = `${base}?v=${version}`;
  document.querySelectorAll(`script[src^="${base}"]`).forEach((el) => {
    if (el.getAttribute('src') !== src) el.remove();
  });
  const existing = document.querySelector(`script[src="${src}"]`);
  if (existing) {
    if (existing.dataset.loading === '1') {
      return new Promise((resolve, reject) => {
        existing.addEventListener('load', () => resolve(), { once: true });
        existing.addEventListener('error', () => reject(new Error('Failed to load UQQC report filters')), { once: true });
      });
    }
    existing.remove();
  }
  return new Promise((resolve, reject) => {
    const script = document.createElement('script');
    script.src = src;
    script.dataset.loading = '1';
    script.onload = () => {
      delete script.dataset.loading;
      resolve();
    };
    script.onerror = () => {
      delete script.dataset.loading;
      script.remove();
      reject(new Error('Failed to load UQQC report filters'));
    };
    document.head.append(script);
  });
}

async function initializeUqqcReport(wrapper, version) {
  const page = frappe.ui.make_app_page({
    parent: wrapper,
    title: __('UQQC Report'),
    single_column: true,
  });

  // Inject versioned CSS — xoá link cũ (kể cả link app_include_css không có ?v=)
  (function injectCss(v) {
    const base = '/assets/factory_management/css/uqqc_report.css';
    const href = `${base}?v=${v}`;
    document.querySelectorAll(`link[href*="${base}"]`).forEach((el) => {
      if (el.getAttribute('href') !== href) el.remove();
    });
    if (!document.querySelector(`link[href="${href}"]`)) {
      const link = document.createElement('link');
      link.rel = 'stylesheet';
      link.href = href;
      document.head.append(link);
    }
  })(version);

  const today = frappe.datetime.get_today();
  const state = {
    active: 'summary',
    ready: false,
    request: 0,
    sync: 0,
    priority: null,
    cursors: [null],
    page: 0,
    nextCursor: null,
  };
  let dateRefreshTimer = null;
  let filterRunTimer = null;

  const root = document.createElement('section');
  root.className = 'uqqc-report';

  // ── Filters Panel ──────────────────────────────────────────────────────────
  const filtersPanel = document.createElement('section');
  filtersPanel.className = 'uqqc-report__panel uqqc-report__filters';
  const filterRow = document.createElement('div');
  filterRow.className = 'uqqc-report__filter-row';

  const onFilterChange = (fieldname) => () => {
    state.priority = fieldname;
    ++state.request;
    ++state.sync;
    previousButton.disabled = true;
    nextButton.disabled = true;
    for (const spec of UQQCReportFilters.fieldsForTab(state.active)) controls[spec.fieldname].reloadOptions();
    scheduleFilterRun();
  };
  const controls = {
    from_date: makeDateControl('From Date', 'from_date', today, scheduleDateRefresh),
    to_date: makeDateControl('To Date', 'to_date', today, scheduleDateRefresh),
    qc: UQQCReportFilters.makeMultiControl('QC', 'qc', onFilterChange('qc')),
    company: UQQCReportFilters.makeMultiControl('Company', 'company', onFilterChange('company')),
    product: UQQCReportFilters.makeMultiControl('Product', 'product', onFilterChange('product')),
    device: UQQCReportFilters.makeMultiControl('Device', 'device', onFilterChange('device')),
    market: UQQCReportFilters.makeMultiControl('Market', 'market', onFilterChange('market')),
    color: UQQCReportFilters.makeMultiControl('Color', 'color', onFilterChange('color')),
    size: UQQCReportFilters.makeMultiControl('Size', 'size', onFilterChange('size')),
  };

  for (const spec of UQQCReportFilters.FIELD_SPECS) {
    controls[spec.fieldname].setRemoteLoader(async (search, after) => {
      const { fromDate, toDate } = getDateRange();
      const response = await frappe.call({
        method: 'factory_management.uqqc.report_filters.get_filter_options', type: 'POST',
        args: { report_type: state.active, from_date: fromDate, to_date: toDate,
          field: spec.fieldname, filters: JSON.stringify(getFilterValues()), search, after },
      });
      return response.message;
    });
  }

  for (const key of ['from_date', 'to_date', 'qc', 'company', 'product']) {
    filterRow.append(controls[key].wrapper);
  }

  const detailFilters = document.createElement('div');
  detailFilters.className = 'uqqc-report__filter-row uqqc-report__filter-row--detail';
  for (const key of ['device', 'market', 'color', 'size']) {
    detailFilters.append(controls[key].wrapper);
  }

  filtersPanel.append(filterRow, detailFilters);
  root.append(filtersPanel);

  // ── Tabs ───────────────────────────────────────────────────────────────────
  const tabs = document.createElement('div');
  tabs.className = 'uqqc-report__tabs';
  tabs.setAttribute('role', 'tablist');
  tabs.setAttribute('aria-label', __('UQQC report type'));
  const summaryTab = makeTab('summary', 'Item Summary');
  const deviceTab = makeTab('device', 'Device Details');
  tabs.append(summaryTab, deviceTab);
  root.append(tabs);

  // ── Metrics ────────────────────────────────────────────────────────────────
  const metrics = document.createElement('section');
  metrics.className = 'uqqc-report__metrics';
  metrics.setAttribute('aria-label', __('Selected period metrics'));
  metrics.setAttribute('aria-live', 'polite');
  root.append(metrics);

  // ── Results Panel ──────────────────────────────────────────────────────────
  const resultsPanel = document.createElement('section');
  resultsPanel.className = 'uqqc-report__panel uqqc-report__results';
  const resultsHeader = document.createElement('div');
  resultsHeader.className = 'uqqc-report__results-header';
  const resultsMeta = document.createElement('div');
  resultsMeta.className = 'uqqc-report__results-meta';
  resultsHeader.append(resultsMeta);

  const status = document.createElement('div');
  status.className = 'uqqc-report__status';
  status.setAttribute('role', 'status');
  status.setAttribute('aria-live', 'polite');

  const tableWrap = document.createElement('div');
  tableWrap.className = 'uqqc-report__table-wrap';
  resultsPanel.append(resultsHeader, status, tableWrap);
  root.append(resultsPanel);
  page.body.append(root);

  const pagination = document.createElement('div');
  pagination.className = 'uqqc-report__pagination';
  const previousButton = makeAction('Previous', () => {
    if (state.page === 0) return;
    state.page -= 1;
    runReport(state.cursors[state.page]);
  });
  const nextButton = makeAction('Next', () => {
    if (!state.nextCursor) return;
    state.cursors[++state.page] = state.nextCursor;
    runReport(state.nextCursor);
  });
  const exportButton = makeAction('Export CSV', exportReport);
  const exportStatus = document.createElement('span');
  exportStatus.setAttribute('role', 'status');
  pagination.append(previousButton, nextButton, exportButton, exportStatus);
  resultsPanel.append(pagination);

  function makeAction(label, action) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'btn btn-default btn-sm';
    button.textContent = __(label);
    button.addEventListener('click', action);
    return button;
  }

  async function exportReport() {
    const { fromDate, toDate, valid } = getDateRange();
    if (!valid) return;
    exportButton.disabled = true;
    exportStatus.textContent = __('Preparing CSV…');
    try {
      const started = await frappe.call({
        method: 'factory_management.uqqc.report_export.start_export', type: 'POST',
        args: { from_date: fromDate, to_date: toDate, report_type: state.active,
          filters: JSON.stringify(getFilterValues()) },
      });
      const name = started.message.name;
      // Stop polling after leaving the page. The background job still finishes.
      while (document.body.contains(root) && frappe.get_route().includes('uqqc-report')) {
        await new Promise((resolve) => window.setTimeout(resolve, 2000));
        const response = await frappe.call({
          method: 'factory_management.uqqc.report_export.get_export', type: 'GET', args: { name },
        });
        const job = response.message;
        if (job.status === 'Complete') {
          const link = document.createElement('a');
          link.href = job.file_url;
          link.download = '';
          link.textContent = __('Download CSV');
          exportStatus.replaceChildren(link);
          return;
        }
        if (job.status === 'Failed') throw new Error(job.error);
      }
    } catch (error) {
      exportStatus.textContent = errorMessageFrom(error);
    } finally {
      exportButton.disabled = false;
    }
  }

  function errorMessageFrom(error) {
    try {
      const messages = JSON.parse(error.responseJSON._server_messages);
      return JSON.parse(messages[0]).message;
    } catch {
      return error.message || __('Unable to load the UQQC report.');
    }
  }

  summaryTab.addEventListener('click', () => selectTab('summary'));
  deviceTab.addEventListener('click', () => selectTab('device'));
  await Promise.all([controls.from_date.ready, controls.to_date.ready]);
  state.ready = true;
  page.set_primary_action(__('Refresh'), () => syncTabData(state.active));
  selectTab('summary');

  function getDateRange() {
    const fromDate = controls.from_date.control.get_value();
    const toDate = controls.to_date.control.get_value();
    if (!fromDate || !toDate) {
      return { fromDate, toDate, valid: false, key: '', errorMessage: __('Choose both report dates.') };
    }
    if (fromDate > toDate) {
      return { fromDate, toDate, valid: false, key: '', errorMessage: __('The start date must be on or before the end date.') };
    }
    return { fromDate, toDate, valid: true, key: `${fromDate}|${toDate}`, errorMessage: '' };
  }

  function getFilterValues() {
    return Object.fromEntries(UQQCReportFilters.fieldsForTab(state.active)
      .map((spec) => [spec.fieldname, controls[spec.fieldname].getValues()])
      .filter(([, values]) => values.length));
  }

  function scheduleDateRefresh() {
    if (!state.ready) return;
    ++state.request;
    ++state.sync;
    previousButton.disabled = true;
    nextButton.disabled = true;
    window.clearTimeout(filterRunTimer);
    window.clearTimeout(dateRefreshTimer);
    dateRefreshTimer = window.setTimeout(() => syncTabData(state.active), 250);
  }

  function scheduleFilterRun() {
    if (!state.ready) return;
    window.clearTimeout(filterRunTimer);
    filterRunTimer = window.setTimeout(() => syncTabData(state.active), 300);
  }

  function makeControl(label, fieldname, fieldtype, options = '', defaultValue = '', onChange = null) {
    const wrapper = document.createElement('div');
    wrapper.className = 'uqqc-report__date-control';
    const df = {
      fieldtype,
      fieldname,
      label: __(label),
      options,
      reqd: fieldtype === 'Date' ? 1 : 0,
      default: defaultValue,
    };
    if (typeof onChange === 'function') df.onchange = onChange;
    const control = frappe.ui.form.make_control({
      parent: wrapper,
      df,
      render_input: true,
    });
    control.refresh();
    return { wrapper, control };
  }

  // Date control đặc biệt: icon lịch, bấm mở datepicker (không bàn phím), default = hôm nay
  function makeDateControl(label, fieldname, defaultValue, onChange = null) {
    const { wrapper, control } = makeControl(label, fieldname, 'Date', '', defaultValue, onChange);
    wrapper.classList.add('uqqc-report__control--date');

    const ready = Promise.resolve(control.set_value(defaultValue)).then(() => {
      if (control.$input && !control.$input.val()) {
        const formatted = frappe.datetime && frappe.datetime.str_to_user
          ? frappe.datetime.str_to_user(defaultValue)
          : defaultValue;
        control.$input.val(formatted);
      }
    }).catch(() => {});

    const $input = control.$input;
    const input = $input && $input[0];
    if ($input && $input.length) {
      $input.prop('readonly', true);
      $input.attr('inputmode', 'none');
      $input.attr('autocomplete', 'off');
      $input.attr('tabindex', '-1');
      if (typeof onChange === 'function') $input.on('change', onChange);
    }

    const inputContainer = wrapper.querySelector('.control-input')
      || wrapper.querySelector('.control-input-wrapper')
      || (input && input.parentElement)
      || wrapper;

    if (!inputContainer.querySelector('.uqqc-rpt-cal-btn')) {
      inputContainer.style.position = 'relative';

      const calBtn = document.createElement('button');
      calBtn.type = 'button';
      calBtn.className = 'uqqc-rpt-cal-btn';
      calBtn.tabIndex = -1;
      calBtn.setAttribute('aria-label', __('Open calendar'));
      calBtn.innerHTML =
        '<svg xmlns="http://www.w3.org/2000/svg" width="15" height="15" viewBox="0 0 24 24"' +
        ' fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"' +
        ' stroke-linejoin="round" aria-hidden="true">' +
        '<rect x="3" y="4" width="18" height="18" rx="2" ry="2"></rect>' +
        '<line x1="16" y1="2" x2="16" y2="6"></line>' +
        '<line x1="8" y1="2" x2="8" y2="6"></line>' +
        '<line x1="3" y1="10" x2="21" y2="10"></line>' +
        '</svg>';

      let wasOpenOnPress = false;
      let touched = false;

      inputContainer.addEventListener('touchstart', () => {
        touched = true;
        const dp = getDatepicker(control);
        wasOpenOnPress = Boolean(dp && dp.visible);
      }, { passive: true });

      inputContainer.addEventListener('mousedown', (e) => {
        e.preventDefault();
        if (!touched) {
          const dp = getDatepicker(control);
          wasOpenOnPress = Boolean(dp && dp.visible);
        }
        touched = false;
      });

      inputContainer.addEventListener('click', (e) => {
        e.preventDefault();
        e.stopPropagation();
        document.dispatchEvent(new CustomEvent('uqqc-filter-open', { detail: { owner: null } }));
        const shouldClose = wasOpenOnPress;
        wasOpenOnPress = false;
        if (input && document.activeElement === input) input.blur();
        const dp = getDatepicker(control);
        if (!dp) return;
        if (shouldClose || dp.visible) {
          dp.hide();
        } else {
          setTimeout(() => dp.show(), 0);
        }
      });

      inputContainer.append(calBtn);
    }

    return { wrapper, control, ready };
  }

  // Lazy-get Air Datepicker instance từ Frappe Date control
  function getDatepicker(control) {
    if (control.datepicker) return control.datepicker;
    if (control.$input) {
      const dp = control.$input.data('datepicker');
      if (dp) return dp;
      // Khởi tạo datepicker nếu chưa có
      if (typeof control.set_datepicker === 'function') {
        control.set_datepicker();
        return control.$input.data('datepicker') || control.datepicker || null;
      }
    }
    return null;
  }

  function makeTab(key, label) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'uqqc-report__tab';
    button.dataset.tab = key;
    button.setAttribute('role', 'tab');
    button.setAttribute('aria-controls', 'uqqc-report-results');
    button.textContent = __(label);
    return button;
  }

  async function syncTabData(tab) {
    const sync = ++state.sync;
    ++state.request;
    state.page = 0;
    state.cursors = [null];
    state.nextCursor = null;
    previousButton.disabled = true;
    nextButton.disabled = true;
    const { fromDate, toDate, valid, errorMessage } = getDateRange();
    if (!valid) {
      clearResults();
      showStatus(errorMessage, 'error');
      return;
    }
    const filters = getFilterValues();
    try {
      if (Object.keys(filters).length) {
        const response = await frappe.call({
          method: 'factory_management.uqqc.report_filters.resolve_filters', type: 'POST',
          args: { from_date: fromDate, to_date: toDate, report_type: tab,
            filters: JSON.stringify(filters), changed_field: state.priority },
        });
        if (sync !== state.sync || tab !== state.active) return;
        const resolved = response.message.filters;
        for (const spec of UQQCReportFilters.fieldsForTab(tab)) {
          controls[spec.fieldname].setValues(resolved[spec.fieldname] || []);
        }
      }
      state.priority = null;
      for (const spec of UQQCReportFilters.fieldsForTab(tab)) controls[spec.fieldname].reloadOptions();
      await runReport();
    } catch (error) {
      if (sync !== state.sync) return;
      clearResults();
      showStatus(errorMessageFrom(error), 'error');
    }
  }

  function selectTab(tab) {
    window.clearTimeout(filterRunTimer);
    window.clearTimeout(dateRefreshTimer);
    state.active = tab;
    for (const button of tabs.querySelectorAll('[role="tab"]')) {
      const active = button.dataset.tab === tab;
      button.classList.toggle('is-active', active);
      button.setAttribute('aria-selected', String(active));
      button.tabIndex = active ? 0 : -1;
    }
    detailFilters.hidden = tab !== 'device';
    resultsPanel.id = 'uqqc-report-results';
    syncTabData(tab);
  }

  async function runReport(cursor = null) {
    window.clearTimeout(filterRunTimer);
    const request = ++state.request;
    const { fromDate, toDate, valid, errorMessage } = getDateRange();
    if (!valid) {
      clearResults();
      showStatus(errorMessage, 'error');
      return;
    }

    clearResults();
    showSkeleton();
    previousButton.disabled = true;
    nextButton.disabled = true;
    try {
      const activeSpecs = UQQCReportFilters.fieldsForTab(state.active);
      const filterValues = {};
      for (const spec of activeSpecs) {
        const values = controls[spec.fieldname].getValues();
        if (values.length) filterValues[spec.fieldname] = values;
      }
      const response = await frappe.call({
        method: 'factory_management.uqqc.report_filters.run_report',
        type: 'POST',
        args: {
          from_date: fromDate,
          to_date: toDate,
          report_type: state.active,
          cursor,
          filters: JSON.stringify(filterValues),
        },
      });
      if (request !== state.request) return;
      const result = response.message || {};
      const columns = result.columns || [];
      const rows = result.result || [];
      state.nextCursor = result.next_cursor;
      previousButton.disabled = state.page === 0;
      nextButton.disabled = !state.nextCursor;
      renderMetrics(result.metrics || {});
      renderTable(columns, rows, result.metrics || {});
      resultsMeta.textContent = __('Page {0} · Rows: {1}', [state.page + 1, rows.length]);
      showStatus('', '');
    } catch (error) {
      if (request !== state.request) return;
      clearResults();
      showStatus(errorMessageFrom(error), 'error');
      frappe.show_alert({ message: __('Report request failed.'), indicator: 'red' });
    }
  }

  // renderMetrics uses fieldnames from new backend (pass, rework, defect — same in both report types).
  function renderMetrics(metrics) {
    const passed = Number(metrics.pass) || 0;
    const rework = Number(metrics.rework) || 0;
    const defect = Number(metrics.defect) || 0;
    const inspected = passed + defect;
    const rate = inspected ? (defect * 100) / inspected : 0;
    const rateTone = rate > 5 ? 'danger' : rate > 2 ? 'warning' : 'neutral';
    const cards = [
      { label: 'Passed', value: passed, tone: 'success' },
      { label: 'Rework', value: rework, tone: 'warning' },
      { label: 'Defects', value: defect, tone: 'danger' },
      { label: 'Inspected', value: inspected, tone: 'primary' },
      { label: 'Defect Rate', value: rate, tone: rateTone, percent: true },
    ];
    metrics.replaceChildren();
    for (const item of cards) {
      const card = document.createElement('article');
      card.className = `uqqc-report__metric uqqc-report__metric--${item.tone}`;

      const label = document.createElement('div');
      label.className = 'uqqc-report__metric-label';
      label.textContent = __(item.label);

      const value = document.createElement('div');
      value.className = 'uqqc-report__metric-value';
      value.textContent = item.percent ? formatPercent(rate) : formatNumber(item.value);

      card.append(label, value);
      metrics.append(card);
    }
  }

  function renderTable(columns, rows, metrics) {
    if (!rows.length) {
      const empty = document.createElement('div');
      empty.className = 'uqqc-report__empty';
      const title = document.createElement('strong');
      title.textContent = __('No records found for this period.');
      const hint = document.createElement('span');
      hint.textContent = __('Try another date range.');
      empty.append(title, hint);
      tableWrap.replaceChildren(empty);
      return;
    }

    const table = document.createElement('table');
    table.className = 'uqqc-report__table';
    table.setAttribute('aria-label', __(state.active === 'summary' ? 'Item Summary' : 'Device Details'));
    const head = table.createTHead().insertRow();
    for (const column of columns) {
      const cell = document.createElement('th');
      cell.scope = 'col';
      cell.textContent = column.label || column.fieldname || '';
      if (isNumericColumn(column)) cell.classList.add('is-numeric');
      head.append(cell);
    }
    const body = table.createTBody();
    for (const row of rows) {
      const tr = body.insertRow();
      for (const column of columns) {
        const cell = tr.insertCell();
        const value = row[column.fieldname];
        cell.textContent = formatValue(column, value);
        if (isNumericColumn(column)) cell.classList.add('is-numeric');
        if (isDefectColumn(column) && Number(value) > 0) cell.classList.add('is-defect');
        if (isRateColumn(column)) cell.classList.add('is-rate');
      }
    }

    // ── Grand Total Row ──────────────────────────────────────────────────────
    const numericColumns = columns.filter(isNumericColumn);
    if (numericColumns.length > 0) {
      const totals = metrics;
      const tfoot = table.createTFoot();
      const totalRow = tfoot.insertRow();
      totalRow.className = 'uqqc-report__total-row';
      for (let i = 0; i < columns.length; i++) {
        const col = columns[i];
        const cell = totalRow.insertCell();
        if (i === 0) {
          cell.textContent = __('Total for all matching rows');
          cell.className = 'uqqc-report__total-label';
        } else if (isNumericColumn(col)) {
          // Skip rate/percent columns — summing % values is meaningless
          if (!isRateColumn(col)) {
            cell.textContent = formatNumber(totals[col.fieldname] || 0);
          }
          cell.classList.add('is-numeric');
        }
      }
    }

    tableWrap.replaceChildren(table);
  }

  function isNumericColumn(column) {
    return ['Int', 'Float', 'Currency', 'Percent'].includes(column.fieldtype);
  }

  function isDefectColumn(column) {
    return (column.label || '').toLowerCase().includes('lỗi') ||
      (column.label || '').toLowerCase().includes('defect');
  }

  function isRateColumn(column) {
    return column.fieldtype === 'Percent' ||
      (column.label || '').toLowerCase().includes('tỷ lệ') ||
      (column.label || '').toLowerCase().includes('rate');
  }

  function formatValue(column, value) {
    if (value === null || value === undefined) return '';
    if (isRateColumn(column)) return formatPercent(value);
    if (typeof value === 'number') return formatNumber(value);
    return String(value);
  }

  function formatNumber(value) {
    return new Intl.NumberFormat(frappe.boot.lang || undefined, {
      maximumFractionDigits: 2,
    }).format(value);
  }

  function formatPercent(value) {
    return `${new Intl.NumberFormat(frappe.boot.lang || undefined, {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }).format(value)}%`;
  }

  function clearResults() {
    metrics.replaceChildren();
    resultsMeta.textContent = '';
    tableWrap.replaceChildren();
  }

  function showSkeleton() {
    status.textContent = '';
    status.className = 'uqqc-report__status';
    const skeleton = document.createElement('div');
    skeleton.className = 'uqqc-report__skeleton';
    // Render a placeholder metrics strip
    const metricsSkel = document.createElement('div');
    metricsSkel.className = 'uqqc-report__skeleton-metrics';
    for (let i = 0; i < 5; i++) {
      const card = document.createElement('div');
      card.className = 'uqqc-report__skeleton-metric';
      metricsSkel.append(card);
    }
    metrics.replaceChildren(metricsSkel);
    // Render table rows skeleton
    for (let i = 0; i < 7; i++) {
      const row = document.createElement('div');
      row.className = 'uqqc-report__skeleton-row';
      skeleton.append(row);
    }
    tableWrap.replaceChildren(skeleton);
  }

  function showStatus(message, type) {
    status.textContent = message || '';
    status.className = `uqqc-report__status${type ? ` is-${type}` : ''}`;
  }
};
