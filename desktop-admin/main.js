// Trekker Admin for Windows: a locked-down window around the live admin page.
// No secrets live here: login (password + TOTP) happens on the live page itself.
const { app, BrowserWindow, Menu, shell, session, dialog } = require('electron');
const path = require('path');
const fs = require('fs');

const ADMIN_URL = 'https://gotrekker.app/admin/';
// Pages the window may show. Everything else opens in the normal browser.
const APP_HOSTS = new Set(['trekker-app.github.io', 'gotrekker.app', 'www.gotrekker.app']);
const isAppUrl = (u) => {
  try { const x = new URL(u); return x.protocol === 'https:' && APP_HOSTS.has(x.hostname); } catch { return false; }
};
// An http:// link to our own site is upgraded to https:// (never loaded unencrypted).
const httpsOf = (u) => { try { const x = new URL(u); if (x.protocol === 'http:' && APP_HOSTS.has(x.hostname)) { x.protocol = 'https:'; return x.href; } } catch {} return null; };
const isOffline = (u) => typeof u === 'string' && u.startsWith('file:') && u.includes('offline.html');

if (!app.requestSingleInstanceLock()) { app.quit(); process.exit(0); }

// Any startup error is written to a log file and shown, never a silent exit.
const logFile = () => { try { return path.join(app.getPath('userData'), 'trekker-admin.log'); } catch { return null; } };
const log = (m) => { try { const f = logFile(); if (f) fs.appendFileSync(f, new Date().toISOString() + ' ' + m + '\n'); } catch {} };
const fail = (e) => {
  const msg = String(e && e.stack || e);
  log('ERROR ' + msg);
  try { dialog.showErrorBox('Trekker Admin', msg + '\n\nLog: ' + logFile()); } catch {}
};
process.on('uncaughtException', fail);
process.on('unhandledRejection', fail);
app.setAppUserModelId('app.gotrekker.admin');

const stateFile = () => path.join(app.getPath('userData'), 'window.json');
const readState = () => { try { return JSON.parse(fs.readFileSync(stateFile(), 'utf8')); } catch { return {}; } };
const saveState = (s) => { try { fs.writeFileSync(stateFile(), JSON.stringify(s)); } catch {} };

let win;

function hardenContents(wc) {
  // Never let the page navigate the window away from the admin.
  wc.on('will-navigate', (e, url) => {
    if (isAppUrl(url) || isOffline(url)) return;
    e.preventDefault();
    const up = httpsOf(url); if (up) { wc.loadURL(up); return; }
    if (/^(https?|mailto|tel):/i.test(url)) shell.openExternal(url);
  });
  wc.on('will-redirect', (e, url) => {
    if (isAppUrl(url)) return;
    e.preventDefault();
    const up = httpsOf(url); if (up) setImmediate(() => wc.loadURL(up));
  });
  // New windows: our own pages open in a new app window, the rest in the browser.
  wc.setWindowOpenHandler(({ url }) => {
    if (isAppUrl(url)) return { action: 'allow', overrideBrowserWindowOptions: { autoHideMenuBar: true, icon: iconPath(), webPreferences: secureWebPrefs() } };
    if (/^(https?|mailto|tel|whatsapp):/i.test(url)) shell.openExternal(url);
    return { action: 'deny' };
  });
  wc.on('will-attach-webview', (e) => e.preventDefault());
}

const secureWebPrefs = () => ({
  nodeIntegration: false,
  contextIsolation: true,
  sandbox: true,
  webSecurity: true,
  allowRunningInsecureContent: false,
  webviewTag: false,
  spellcheck: false
});
const iconPath = () => path.join(__dirname, 'build', 'icon.png');

function createWindow() {
  const st = readState();
  win = new BrowserWindow({
    width: st.width || 1400, height: st.height || 900, x: st.x, y: st.y,
    minWidth: 900, minHeight: 600,
    title: 'Trekker Admin', icon: iconPath(), backgroundColor: '#0d172a', show: true,
    webPreferences: secureWebPrefs()
  });
  if (st.max) win.maximize();
  win.on('page-title-updated', (e) => { e.preventDefault(); win.setTitle('Trekker Admin'); });

  const wc = win.webContents;
  wc.on('did-finish-load', () => { if (st.zoom) wc.setZoomLevel(st.zoom); });
  wc.on('did-fail-load', (_e, code, _desc, url, isMain) => {
    if (isMain) log('load failed ' + code + ' ' + url);
    if (isMain && code !== -3 && isAppUrl(url)) win.loadFile(path.join(__dirname, 'offline.html'));
  });

  wc.on('render-process-gone', (_e, d) => { log('renderer gone ' + JSON.stringify(d)); if (!win.isDestroyed()) win.loadFile(path.join(__dirname, 'offline.html')); });

  const remember = () => {
    if (win.isDestroyed()) return;
    const b = win.getNormalBounds();
    saveState({ ...b, max: win.isMaximized(), zoom: wc.getZoomLevel() });
  };
  win.on('close', remember);

  win.loadURL(ADMIN_URL);
}

function buildMenu() {
  const go = (fn) => () => { const w = BrowserWindow.getFocusedWindow() || win; if (w) fn(w); };
  Menu.setApplicationMenu(Menu.buildFromTemplate([
    { label: 'Trekker', submenu: [
      { label: 'Admin home', accelerator: 'Alt+Home', click: go((w) => w.loadURL(ADMIN_URL)) },
      { label: 'Reload', accelerator: 'F5', click: go((w) => isOffline(w.webContents.getURL()) ? w.loadURL(ADMIN_URL) : w.webContents.reload()) },
      { label: 'Back', accelerator: 'Alt+Left', click: go((w) => w.webContents.navigationHistory.canGoBack() && w.webContents.navigationHistory.goBack()) },
      { type: 'separator' },
      { label: 'Check for updates', click: () => checkUpdates(true) },
      { label: 'About Trekker Admin', click: () => dialog.showMessageBox({ type: 'info', title: 'Trekker Admin', message: 'Trekker Admin ' + app.getVersion(), detail: ADMIN_URL }) },
      { type: 'separator' },
      { role: 'quit', label: 'Exit' }
    ]},
    { label: 'Edit', submenu: [
      { role: 'undo' }, { role: 'redo' }, { type: 'separator' },
      { role: 'cut' }, { role: 'copy' }, { role: 'paste' }, { role: 'selectAll' }
    ]},
    { label: 'View', submenu: [
      { role: 'zoomIn', accelerator: 'CommandOrControl+=' }, { role: 'zoomOut' }, { role: 'resetZoom' },
      { type: 'separator' }, { role: 'togglefullscreen' }
    ]}
  ]));
}

let updater = null;
function checkUpdates(manual) {
  if (!app.isPackaged) { if (manual) dialog.showMessageBox({ message: 'Updates work in the installed app only.' }); return; }
  try {
    if (!updater) {
      updater = require('electron-updater').autoUpdater;
      updater.autoDownload = true;
      updater.on('update-downloaded', async (info) => {
        const r = await dialog.showMessageBox({ type: 'info', buttons: ['Restart now', 'Later'], defaultId: 0,
          title: 'Trekker Admin', message: 'A new version (' + info.version + ') is ready.', detail: 'Restart to finish the update.' });
        if (r.response === 0) updater.quitAndInstall();
      });
      updater.on('update-not-available', () => { if (updater._manual) dialog.showMessageBox({ message: 'You have the latest version.' }); });
      updater.on('error', (e) => { if (updater._manual) dialog.showMessageBox({ type: 'warning', message: 'Could not check for updates.', detail: String(e && e.message || e) }); });
    }
    updater._manual = !!manual;
    updater.checkForUpdates().catch(() => {});
  } catch {}
}

app.on('web-contents-created', (_e, wc) => hardenContents(wc));
app.on('second-instance', () => { if (win && !win.isDestroyed()) { if (win.isMinimized()) win.restore(); win.show(); win.focus(); } else createWindow(); });

app.whenReady().then(() => {
  log('start ' + app.getVersion() + ' ' + process.platform + ' ' + process.arch);
  // Only the permissions an admin page can use; no camera, mic, location etc.
  const ok = new Set(['clipboard-read', 'clipboard-sanitized-write', 'notifications', 'fullscreen']);
  session.defaultSession.setPermissionRequestHandler((wc, perm, cb) => cb(ok.has(perm) && isAppUrl(wc.getURL())));
  buildMenu();
  createWindow();
  setTimeout(() => checkUpdates(false), 5000);
  setInterval(() => checkUpdates(false), 6 * 3600 * 1000);
}).catch(fail);
app.on('window-all-closed', () => app.quit());
