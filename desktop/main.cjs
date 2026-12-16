const { app, BrowserWindow, dialog, ipcMain, shell } = require('electron');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const APP_NAME = 'Icore Migration Studio';
const APP_ICON = path.join(__dirname, 'app-icon.png');

app.setName(APP_NAME);

function createWindow() {
  const window = new BrowserWindow({
    width: 1480,
    height: 940,
    minWidth: 1050,
    minHeight: 720,
    backgroundColor: '#fafafa',
    title: APP_NAME,
    icon: APP_ICON,
    webPreferences: {
      preload: path.join(__dirname, 'preload.cjs'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  });
  window.loadFile(path.join(__dirname, 'index.html'));
}

function runBackend(payload, webContents) {
  return new Promise((resolve, reject) => {
    const python = path.join(__dirname, '..', 'backend', '.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');
    if (!fs.existsSync(python)) {
      reject(new Error('Python backend is not installed. Run the setup steps in backend/README.md.'));
      return;
    }
    const child = spawn(python, [path.join(__dirname, 'bridge.py')], {
      stdio: ['pipe', 'pipe', 'pipe'],
      env: { ...process.env, PYTHONDONTWRITEBYTECODE: '1' },
    });
    let output = '';
    let error = '';
    let pending = '';
    child.stdout.on('data', chunk => { output += chunk; });
    child.stderr.on('data', chunk => {
      pending += chunk.toString();
      const lines = pending.split('\n');
      pending = lines.pop();
      for (const line of lines) {
        if (line.startsWith('PROGRESS\t')) {
          if (!webContents.isDestroyed()) webContents.send('migration-progress', line.slice(9));
        } else if (line.trim()) error += `${line}\n`;
      }
    });
    child.on('error', reject);
    child.on('close', code => {
      try {
        const response = JSON.parse(output);
        if (response.ok) resolve(response.result);
        else reject(new Error(response.error));
      } catch (parseError) {
        reject(new Error(error || `Engine exited with code ${code}: ${parseError.message}`));
      }
    });
    child.stdin.end(JSON.stringify({ ...payload, workspaceRoot: path.join(app.getPath('userData'), 'workspaces') }));
  });
}

app.whenReady().then(() => {
  if (process.platform === 'darwin') app.dock.setIcon(APP_ICON);
  ipcMain.handle('pick-source', async (_event, folder) => {
    const result = await dialog.showOpenDialog({
      title: folder ? 'Choose source export folder' : 'Choose source export',
      properties: folder ? ['openDirectory'] : ['openFile'],
      filters: folder ? undefined : [{ name: 'CSV, TSV, or ZIP', extensions: ['csv', 'tsv', 'txt', 'zip'] }],
    });
    return result.canceled ? null : result.filePaths[0];
  });
  ipcMain.handle('pick-output', async () => {
    const result = await dialog.showOpenDialog({
      title: 'Choose package output folder',
      properties: ['openDirectory', 'createDirectory'],
    });
    return result.canceled ? null : result.filePaths[0];
  });
  ipcMain.handle('inspect-source', (event, sourcePath) => runBackend({ action: 'inspect', sourcePath }, event.sender));
  ipcMain.handle('map-source', (event, payload) => runBackend({ action: 'map', ...payload }, event.sender));
  ipcMain.handle('build-package', (event, payload) => runBackend({ action: 'build', ...payload }, event.sender));
  ipcMain.handle('show-in-folder', (_event, filePath) => shell.showItemInFolder(filePath));
  ipcMain.handle('open-local-file', (_event, filePath) => shell.openPath(filePath));
  createWindow();
  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') app.quit();
});
