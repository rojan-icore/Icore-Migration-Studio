import fs from 'node:fs';
import path from 'node:path';

const target = (await (await fetch('http://127.0.0.1:9249/json/list')).json()).find(item => item.type === 'page');
if (!target) throw new Error('Electron page not found');
const ws = new WebSocket(target.webSocketDebuggerUrl);
const pending = new Map();
let id = 0;
ws.addEventListener('message', event => {
  const message = JSON.parse(event.data);
  if (!message.id || !pending.has(message.id)) return;
  const { resolve, reject } = pending.get(message.id);
  pending.delete(message.id);
  if (message.error || message.result?.exceptionDetails) reject(new Error(JSON.stringify(message.error || message.result.exceptionDetails)));
  else resolve(message.result);
});
await new Promise((resolve, reject) => {
  ws.addEventListener('open', resolve, { once: true });
  ws.addEventListener('error', reject, { once: true });
});
function evaluate(expression) {
  return new Promise((resolve, reject) => {
    const requestId = ++id;
    pending.set(requestId, { resolve, reject });
    ws.send(JSON.stringify({ id: requestId, method: 'Runtime.evaluate', params: { expression, awaitPromise: true, returnByValue: true } }));
  }).then(result => result.result.value);
}

const source = '/Users/rojanupreti/Downloads/icoreos/Rojan-Testing-Data.zip';
const inspected = await evaluate(`window.migration.inspectSource(${JSON.stringify(source)})`);
if (inspected.tables.length !== 24) throw new Error(`Expected 24 source tables, got ${inspected.tables.length}`);
const recorded = path.resolve('backend/tests/fixtures/llm/eaglesoft_mapping.json');
fs.copyFileSync(recorded, path.join(inspected.runDir, 'mapping.json'));
const result = await evaluate(`(async () => {
  state.sourcePath = ${JSON.stringify(source)};
  document.querySelector('#pms').value = 'eaglesoft';
  document.querySelector('#practice-name').value = 'Rojan Testing Data';
  await inspectSource();
  go('map');
  await new Promise((resolve, reject) => {
    const started = Date.now();
    const timer = setInterval(() => {
      if (state.aiMapping) { clearInterval(timer); resolve(); }
      else if (!state.mappingRunning && Date.now() - started > 1000) { clearInterval(timer); reject(new Error(document.querySelector('#map-status').textContent)); }
      else if (Date.now() - started > 30000) { clearInterval(timer); reject(new Error('AI mapping UI timed out')); }
    }, 100);
  });
  return { view: state.view, progress: document.querySelector('#map-progress').textContent,
    rows: document.querySelectorAll('#mapping-fields tbody tr').length,
    nextEnabled: !document.querySelector('#mapping-next').disabled };
})()`);
if (result.view !== 'map' || result.progress !== '24/24 mapped' || result.rows === 0 || !result.nextEnabled) {
  throw new Error(`Unexpected mapping UI state: ${JSON.stringify(result)}`);
}
const output = path.resolve('backend/run/desktop-ui-smoke');
fs.mkdirSync(output, { recursive: true });
const packageId = `desktop-ui-smoke-${Date.now()}`;
const built = await evaluate(`(async () => {
  state.outputPath = ${JSON.stringify(output)};
  document.querySelector('#output-path').value = ${JSON.stringify(output)};
  document.querySelector('#package-id').value = ${JSON.stringify(packageId)};
  go('transform');
  await buildPackage();
  return { view: state.view, valid: state.result?.valid || false,
    files: state.result?.counts?.length || 0, notice: document.querySelector('#notice').textContent };
})()`);
ws.close();
if (built.view !== 'report' || !built.valid || built.files !== 24) {
  throw new Error(`Build UI failed: ${JSON.stringify(built)}`);
}
process.stdout.write(`UI smoke passed: ${result.progress}, valid package with ${built.files} data files\n`);
