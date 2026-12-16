const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('migration', {
  pickSource: folder => ipcRenderer.invoke('pick-source', folder),
  pickOutput: () => ipcRenderer.invoke('pick-output'),
  inspectSource: sourcePath => ipcRenderer.invoke('inspect-source', sourcePath),
  mapSource: payload => ipcRenderer.invoke('map-source', payload),
  buildPackage: payload => ipcRenderer.invoke('build-package', payload),
  onProgress: callback => ipcRenderer.on('migration-progress', (_event, message) => callback(message)),
  showInFolder: filePath => ipcRenderer.invoke('show-in-folder', filePath),
  openLocalFile: filePath => ipcRenderer.invoke('open-local-file', filePath),
});
