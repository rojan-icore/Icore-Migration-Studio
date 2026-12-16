const state = { view: 'source', sourcePath: '', outputPath: '', pms: '', inspection: null, aiMapping: null, mappingRunning: false, selectedEntity: 'patients', result: null };
const $ = selector => document.querySelector(selector);
const $$ = selector => Array.from(document.querySelectorAll(selector));
const labels = { source: 'Source data', detect: 'Schema detection', map: 'Schema mapping', transform: 'Transform', reconcile: 'Reconciliation', report: 'Validation report' };

function element(tag, className = '', content) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (content !== undefined) node.textContent = String(content);
  return node;
}
function clear(node) { node.replaceChildren(); }
function notice(message, success = false) {
  const box = $('#notice');
  box.textContent = message;
  box.classList.toggle('success', success);
  box.classList.remove('hidden');
}
function go(view) {
  state.view = view;
  $('#page-title').textContent = labels[view];
  $$('.view').forEach(node => node.classList.toggle('active', node.id === `${view}-view`));
  $$('.step').forEach(node => node.classList.toggle('active', node.dataset.view === view));
  $('#notice').classList.add('hidden');
  if (view === 'map') {
    renderMapping();
    if (state.inspection && !state.aiMapping && !state.mappingRunning) startMapping();
  }
  if (view === 'transform') renderReadiness();
  window.scrollTo(0, 0);
}

function renderDetected() {
  const tables = state.inspection.tables;
  $('#detect-summary').replaceChildren(element('span', '', `${tables.length} tables`), element('span', '', `${tables.reduce((n, table) => n + table.rows, 0).toLocaleString()} rows`));
  const area = $('#detected-tables'); clear(area);
  tables.forEach(table => {
    const card = element('article', 'table-card');
    const header = element('header');
    header.append(element('h4', '', table.name), element('span', '', `${table.rows.toLocaleString()} rows`));
    card.append(header, element('p', '', `${table.columns.length} columns · profiled locally`));
    const chips = element('div', 'chips');
    table.columns.slice(0, 10).forEach(column => chips.append(element('span', '', column)));
    if (table.columns.length > 10) chips.append(element('span', '', `+${table.columns.length - 10} more`));
    card.append(chips); area.append(card);
  });
}

function expressionText(expr) {
  if (expr === null || expr === undefined) return 'Unmapped';
  if (expr.col && !expr.op) return expr.col;
  if (Object.hasOwn(expr, 'const')) return `Constant: ${expr.const}`;
  if (expr.op === 'value_map') return `Code map: ${expressionText(expr.args?.[0])}`;
  if (expr.op === 'case') return `Conditional mapping (${expr.cases?.length || 0} rules)`;
  if (expr.op === 'row_number') return 'Sequential row number';
  if (expr.op === 'concat') return `Join: ${(expr.args || []).map(expressionText).join(' + ')}`;
  if (expr.op === 'coalesce') return `First present: ${(expr.args || []).map(expressionText).join(', ')}`;
  if (expr.op === 'lookup') return `Lookup: ${expr.col}`;
  return `${expr.op}(${expr.args?.[0] ? expressionText(expr.args[0]) : ''})`;
}

function renderMapping() {
  const buttons = $('#entity-buttons'); clear(buttons);
  const header = $('#mapping-header'); clear(header);
  const fields = $('#mapping-fields'); clear(fields);
  if (!state.inspection) {
    fields.append(element('p', 'mapping-empty', 'Inspect source data first.'));
    $('#map-progress').textContent = '0/24';
    return;
  }
  const summaries = state.aiMapping?.files || [];
  $('#map-progress').textContent = state.mappingRunning ? 'AI working…' : `${summaries.length}/${state.inspection.spec.length} mapped`;
  state.inspection.spec.forEach(entity => {
    const summary = summaries.find(item => item.target === entity.file);
    const button = element('button', `entity-button ${state.selectedEntity === entity.name ? 'active' : ''}`);
    button.type = 'button';
    button.append(element('span', '', entity.name.replaceAll('_', ' ')));
    button.append(summary ? element('small', summary.lowConfidence || summary.unmappedRequired.length ? 'mapping-badge needs-review' : 'mapping-badge',
      summary.lowConfidence || summary.unmappedRequired.length ? 'REVIEW' : 'MAPPED') : element('small', '', entity.required ? 'REQUIRED' : 'OPTIONAL'));
    button.addEventListener('click', () => { state.selectedEntity = entity.name; renderMapping(); });
    buttons.append(button);
  });
  const entity = state.inspection.spec.find(item => item.name === state.selectedEntity) || state.inspection.spec[0];
  const summary = summaries.find(item => item.target === entity.file);
  header.className = 'mapping-header';
  const copy = element('div');
  copy.append(element('h4', '', entity.file), element('p', '', entity.about));
  if (summary) copy.append(element('p', 'mapping-sources', summary.sources.length ? `Source tables: ${[...new Set(summary.sources)].join(', ')}` : 'No source table identified'));
  header.append(copy);
  if (!summary) {
    fields.append(element('p', 'mapping-empty', state.mappingRunning ? 'OpenAI is building mapping rules for all 24 files. Patient rows remain on this Mac.' : 'AI mapping starts automatically when you open this step.'));
    return;
  }
  if (summary.unmappedRequired.length) fields.append(element('div', 'mapping-alert', `${summary.unmappedRequired.length} required columns need review in this file.`));
  const table = element('table', 'data-table mapping-table');
  const head = element('thead'); const headRow = element('tr');
  ['Target column', 'Source expression', 'Confidence', 'Reason'].forEach(label => headRow.append(element('th', '', label)));
  head.append(headRow); table.append(head);
  const body = element('tbody');
  summary.rows.forEach(item => {
    const row = element('tr', item.confidence < .8 || (item.required && !item.expression) ? 'needs-review' : '');
    const name = element('td', '', item.column);
    if (item.required) name.append(element('b', 'required-dot'));
    const expression = element('td', 'mapping-expression', expressionText(item.expression));
    expression.title = JSON.stringify(item.expression);
    expression.append(element('small', '', item.source));
    row.append(name, expression, element('td', '', item.confidence.toFixed(2)), element('td', 'mapping-reason', item.reason));
    body.append(row);
  });
  table.append(body); fields.append(table);
}

async function startMapping() {
  if (!state.inspection || state.mappingRunning) return;
  state.mappingRunning = true;
  $('#map-status').textContent = 'Identifying source tables and mapping all 24 iCoreOS files with OpenAI…';
  $('#retry-mapping').classList.add('hidden');
  renderMapping();
  try {
    state.aiMapping = await window.migration.mapSource({ sourcePath: state.sourcePath, pms: state.pms });
    const origin = { ai: 'AI mapping complete.', saved: 'Saved mapping for this export loaded.', approved: 'Approved mapping cache loaded.' }[state.aiMapping.origin];
    $('#map-status').textContent = `${origin} ${state.aiMapping.lowConfidence} low-confidence fields and ${state.aiMapping.unmappedRequired} unmapped required fields need review.`;
    $('#open-mapping').disabled = false;
    $('#open-review').disabled = false;
    $('#mapping-next').disabled = false;
  } catch (error) {
    $('#map-status').textContent = error.message;
    $('#retry-mapping').classList.remove('hidden');
    notice(error.message);
  } finally {
    state.mappingRunning = false;
    renderMapping();
  }
}

function renderReadiness() {
  const items = [
    ['Source inspected', !!state.inspection], ['AI mapping generated', !!state.aiMapping],
    ['Practice named', !!$('#practice-name').value.trim()], ['Output folder selected', !!state.outputPath],
  ];
  const list = $('#readiness-list'); clear(list);
  items.forEach(([label, ready]) => {
    const line = element('div', `check-item ${ready ? '' : 'pending'}`);
    line.append(element('span', 'check-symbol', ready ? '✓' : '·'), element('span', '', label)); list.append(line);
  });
}
function stat(label, value) { const card = element('div', 'stat-card'); card.append(element('strong', '', value), element('span', '', label)); return card; }
function banner(valid, title, detail) {
  const node = element('div', `result-banner ${valid ? '' : 'invalid'}`);
  const copy = element('div'); copy.append(element('h4', '', title), element('p', '', detail));
  node.append(copy, element('span', '', valid ? '✓' : '!')); return node;
}
function renderResults() {
  const result = state.result;
  const reconciliation = $('#reconcile-content'); clear(reconciliation); reconciliation.className = '';
  const ready = result.valid && !(result.reviewRequired || []).length;
  reconciliation.append(banner(ready, ready ? 'Package passes format and code checks' : result.valid ? 'Format is valid, but codes need review' : 'Package needs corrections',
    ready ? 'Compare output counts and review the mapping before import. A valid format does not confirm clinical accuracy.'
      : result.valid ? 'Some source codes were not in their value maps and received a default value. Fix the mapping before import.'
      : 'Resolve every validation error before import.'));
  const stats = element('div', 'stats-grid');
  stats.append(stat('Source tables', result.sourceTables), stat('Mapped files', result.mappedTables),
    stat('Output rows', result.counts.reduce((n, item) => n + item.outputRows, 0).toLocaleString()), stat('Warnings', result.warnings));
  reconciliation.append(stats);
  if (result.unmappedSourceTables.length) reconciliation.append(element('p', 'package-path', `Unused source tables: ${result.unmappedSourceTables.join(', ')}`));
  const table = element('table', 'data-table');
  const head = element('thead'); const headRow = element('tr');
  ['Target file', 'Source tables', 'Source rows', 'Output rows'].forEach(label => headRow.append(element('th', '', label)));
  head.append(headRow); table.append(head);
  const body = element('tbody');
  result.counts.forEach(item => {
    const row = element('tr');
    [item.name, item.sourceTables.join(', ') || '—', item.sourceRows.toLocaleString(), item.outputRows.toLocaleString()].forEach(value => row.append(element('td', '', value)));
    body.append(row);
  });
  table.append(body); reconciliation.append(table);
  reconciliation.append(element('p', 'package-path', result.packagePath));

  const report = $('#report-content'); clear(report); report.className = '';
  const codeIssues = result.reviewRequired || [];
  report.append(banner(result.valid && !codeIssues.length, !result.valid ? `${result.errors.reduce((n, item) => n + item.count, 0)} validation errors`
    : codeIssues.length ? `VALID FORMAT · ${codeIssues.length} code maps need review` : 'VALID · 0 errors', result.summary));
  const reportStats = element('div', 'stats-grid');
  reportStats.append(stat('Error groups', result.errors.length), stat('Warnings', result.warnings),
    stat('Data files', result.counts.length), stat('Missing files', result.filesNotFound.length));
  report.append(reportStats);
  const list = element('div', 'issue-list');
  list.append(element('h4', '', result.errors.length || result.warnings || codeIssues.length ? 'Exceptions and warnings' : 'No exceptions found'));
  codeIssues.forEach(item => list.append(element('div', 'issue', `${item.columns.join(', ') || item.map} · unmapped source codes (${item.rows} rows, ${item.distinct_codes} codes)`)));
  result.errors.forEach(item => list.append(element('div', 'issue', `${item.file} · ${item.field} · ${item.category} (${item.count})`)));
  result.warningGroups.forEach(item => list.append(element('div', 'issue warn', `${item.file} · ${item.category.replaceAll('_', ' ')} (${item.count})`)));
  result.filesNotFound.forEach(item => list.append(element('div', 'issue warn', item)));
  report.append(list);
  if (result.fileStage) {
    const media = element('div', 'issue-list');
    media.append(element('h4', '', 'X-rays, photos and documents'));
    Object.entries(result.fileStage.counts).forEach(([name, count]) => {
      const warn = /missing|unreadable|not_linked/.test(name) && count > 0;
      media.append(element('div', warn ? 'issue warn' : 'issue', `${name.replaceAll('_', ' ')} · ${count}`));
    });
    Object.entries(result.fileStage.unreadable).forEach(([problem, count]) =>
      media.append(element('div', 'issue warn', `Not migrated (${count} files): ${problem}`)));
    report.append(media);
  }
  const actions = element('div', 'report-actions');
  const show = element('button', 'secondary', 'Show package in Finder');
  show.addEventListener('click', () => window.migration.showInFolder(result.packagePath));
  const review = element('button', 'secondary', 'Open mapping review');
  review.addEventListener('click', () => window.migration.openLocalFile(result.reviewPath));
  actions.append(show, review); report.append(actions);
  report.append(element('p', 'package-path', result.packagePath));
}

async function chooseSource(folder) {
  try {
    const path = await window.migration.pickSource(folder);
    if (!path) return;
    state.sourcePath = path; state.inspection = null; state.aiMapping = null; state.result = null;
    $('#source-selection').textContent = path;
    $('#source-selection').classList.remove('hidden');
    $('#open-mapping').disabled = true; $('#open-review').disabled = true; $('#mapping-next').disabled = true;
    $('#notice').classList.add('hidden');
  } catch (error) { notice(error.message); }
}
async function inspectSource() {
  if (!$('#pms').value) return notice('Select Eaglesoft or Dentrix first.');
  if (!state.sourcePath) return notice('Choose a source export first.');
  if (!$('#practice-name').value.trim()) return notice('Enter the practice name first.');
  const button = $('#inspect-button'); button.disabled = true; button.textContent = 'Inspecting…';
  try {
    state.pms = $('#pms').value;
    state.inspection = await window.migration.inspectSource(state.sourcePath);
    state.aiMapping = null; renderDetected(); go('detect');
  } catch (error) { notice(error.message); }
  finally { button.disabled = false; button.innerHTML = 'Inspect source <span>→</span>'; }
}
async function buildPackage() {
  if (!state.inspection) return notice('Inspect source data first.');
  if (!state.aiMapping) return notice('Wait for AI mapping to complete.');
  if (!state.outputPath) return notice('Choose an output folder first.');
  const button = $('#build-button'); button.disabled = true; button.textContent = 'Building & validating…';
  $('#build-state').textContent = 'Converting rows locally and running the official validator…';
  try {
    state.result = await window.migration.buildPackage({
      sourcePath: state.sourcePath, mappingPath: state.aiMapping.mappingPath,
      outputPath: state.outputPath, pms: state.pms,
      practiceName: $('#practice-name').value.trim(), packageId: $('#package-id').value.trim(),
      cutoverDate: $('#cutover').value, ledgerMode: $('#ledger-mode').value,
    });
    renderResults(); go('report');
    const ready = state.result.valid && !(state.result.reviewRequired || []).length;
    notice(ready ? 'Package format validated. Review mapping confidence and warnings before import.' :
      state.result.valid ? 'Format is valid, but some source codes fell back to defaults. Fix the value maps in the mapping JSON.' :
      'Validation found errors. Review the report and mapping JSON.', ready);
  } catch (error) { notice(error.message); }
  finally { button.disabled = false; button.innerHTML = 'Build & validate <span>→</span>'; $('#build-state').textContent = 'Ready to build another package.'; }
}

$$('.step').forEach(button => button.addEventListener('click', () => go(button.dataset.view)));
$$('[data-go]').forEach(button => button.addEventListener('click', () => go(button.dataset.go)));
$('#choose-file').addEventListener('click', () => chooseSource(false));
$('#choose-folder').addEventListener('click', () => chooseSource(true));
$('#inspect-button').addEventListener('click', inspectSource);
$('#mapping-next').addEventListener('click', () => go('transform'));
$('#retry-mapping').addEventListener('click', startMapping);
$('#open-mapping').addEventListener('click', () => state.aiMapping && window.migration.openLocalFile(state.aiMapping.mappingPath));
$('#open-review').addEventListener('click', () => state.aiMapping && window.migration.openLocalFile(state.aiMapping.reviewPath));
$('#choose-output').addEventListener('click', async () => {
  const path = await window.migration.pickOutput();
  if (path) { state.outputPath = path; $('#output-path').value = path; renderReadiness(); }
});
$('#build-button').addEventListener('click', buildPackage);
$('#practice-name').addEventListener('input', () => {
  const slug = $('#practice-name').value.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
  if (!$('#package-id').dataset.edited) $('#package-id').value = `${slug}-${new Date().toISOString().slice(0, 10)}`;
});
$('#package-id').addEventListener('input', () => { $('#package-id').dataset.edited = 'true'; });
window.migration.onProgress(message => {
  if (state.mappingRunning) $('#map-status').textContent = message;
  if (state.view === 'transform') $('#build-state').textContent = message;
});
