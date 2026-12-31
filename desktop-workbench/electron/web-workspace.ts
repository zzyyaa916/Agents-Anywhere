import { app, BrowserWindow, dialog, session, shell } from "electron";
import config from "../config.json";

// The hosted UI has its own browser profile. Never grant it workbench preload or desktop IPC.
export function createWebWorkspace(options: {
  icon: Electron.NativeImage | string;
  local: () => void;
  update: () => void;
  quitting: () => boolean;
}): BrowserWindow {
  const origin = new URL(config.cloud.serverUrl).origin;
  if (!origin.startsWith("https://")) throw new Error("Workspace requires HTTPS");
  const profile = session.fromPartition("persist:fork-web-workspace");
  profile.setPermissionRequestHandler((contents, permission, callback, details) => {
    const allowed = details.isMainFrame && contents.getURL().startsWith(origin + "/") &&
      (permission === "notifications" || permission === "fullscreen" || permission === "clipboard-sanitized-write");
    callback(allowed);
  });
  const window = new BrowserWindow({
    width: 1440, height: 920, minWidth: 360, minHeight: 400, icon: options.icon,
    title: "Agents Anywhere Fork", backgroundColor: "#f7f7f6",
    webPreferences: { session: profile, sandbox: true, contextIsolation: true, nodeIntegration: false },
  });
  if (process.platform !== "darwin") window.setMenu(null);
  const contents = window.webContents;
  contents.setUserAgent(contents.getUserAgent() + " AAFork/" + app.getVersion() + "/" + process.platform);
  const external = (href: string) => {
    if (/^https?:\/\//i.test(href)) void shell.openExternal(href).catch(() => undefined);
  };
  contents.on("will-navigate", (event, href) => {
    // The page can request the built-in check, never pass a URL or installer.
    if (href === origin + "/_aa/check-update") {
      event.preventDefault();
      if (contents.getURL().startsWith(origin + "/")) options.update();
      return;
    }
    if (new URL(href).origin === origin) return;
    event.preventDefault();
    external(href);
  });
  contents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith(origin + "/") || url.startsWith("blob:" + origin + "/")) {
      return { action: "allow", overrideBrowserWindowOptions: {
        autoHideMenuBar: true,
        webPreferences: { session: profile, sandbox: true, contextIsolation: true, nodeIntegration: false },
      } };
    }
    external(url);
    return { action: "deny" };
  });
  contents.on("before-input-event", (event, input) => {
    if (input.type !== "keyDown" || input.isAutoRepeat) return;
    const key = input.key.toLowerCase();
    const command = process.platform === "darwin" ? input.meta : input.control;
    if ((command && key === "r") || key === "f5") contents.reload();
    else if (command && input.shift && key === "u") options.update();
    else if (command && input.shift && key === "l") options.local();
    else return;
    event.preventDefault();
  });
  contents.on("did-fail-load", (_event, code, _description, _url, main) => {
    if (main && code !== -3 && !options.quitting() && !window.isDestroyed()) {
      void dialog.showMessageBox(window, {
        message: "无法连接网页工作台", detail: "请检查网络。也可以打开本机工具管理 Connector。",
        buttons: ["重试", "本机工具", "取消"], cancelId: 2,
      }).then(({ response }) => {
        if (window.isDestroyed()) return;
        if (response === 0) void window.loadURL(origin).catch(() => undefined);
        if (response === 1) options.local();
      });
    }
  });
  window.on("close", event => {
    if (options.quitting()) return;
    event.preventDefault();
    window.hide();
  });
  void window.loadURL(origin).catch(() => undefined);
  return window;
}
