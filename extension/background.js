importScripts("lib.js");
chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.create({id: "altron-sel", title: "Спросить Альтрона про выделенное", contexts: ["selection"]});
  chrome.contextMenus.create({id: "altron-page", title: "Отправить страницу Альтрону", contexts: ["page"]});
  chrome.sidePanel.setPanelBehavior && chrome.sidePanel.setPanelBehavior({openPanelOnActionClick: false});
});
async function note(msg) {   // результат — уведомлением на значке (без лишних разрешений)
  await chrome.action.setBadgeText({text: "✓"}); await chrome.storage.local.set({last: msg});
  setTimeout(() => chrome.action.setBadgeText({text: ""}), 4000);
}
async function run(tab, selOnly) {
  const [res] = await chrome.scripting.executeScript({target: {tabId: tab.id}, func: pageGrab});
  try { await note(await sendToAltron(buildPrompt(res.result, "", selOnly))); } catch (e) { await note("ошибка: " + e.message); }
}
chrome.contextMenus.onClicked.addListener((info, tab) => run(tab, info.menuItemId === "altron-sel"));
chrome.commands.onCommand.addListener(async cmd => { if (cmd === "send-page") { const [t] = await chrome.tabs.query({active: true, currentWindow: true}); if (t) run(t, false); } });
