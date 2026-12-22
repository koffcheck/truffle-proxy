import React, { useEffect, useMemo, useRef, useState } from "react";
import { callable, definePlugin } from "@decky/api";
import { DialogButton, PanelSection, PanelSectionRow, ToggleField } from "@decky/ui";
import {
  clearOwnSteamProxy,
  getSteamNetworkBridge,
  isSteamProxyInfoApplied,
  isSteamProxyInfoOff,
  reconcileSteamProxyOnLoad,
  setSteamProxy,
  type SteamProxyInfo,
} from "./steamProxy";

type StatusValue = "Stopped" | "Starting" | "Running" | "Error";
type ConnectionValue = "Off" | "Checking" | "Connected" | "Disconnected";
type UiLanguage = "ru" | "en" | "zh";

type Profile = {
  id: string;
  name: string;
  uri: string;
};

type ListProfilesResult = {
  ok: boolean;
  profiles: Profile[];
  activeProfileId?: string | null;
  status?: StatusValue;
  error?: string | null;
  desktopProxyApplied?: boolean;
  desktopProxyError?: string | null;
  steamProxyApplied?: boolean;
  steamProxyConfigured?: boolean;
  steamProxyObserved?: boolean;
  steamProxySource?: string;
  steamProxyError?: string | null;
  steamProxyCheckedAt?: number | null;
  steamClientAvailable?: boolean;
  steamClientProxyApplied?: boolean;
  steamClientProxyMode?: number | null;
  steamClientProxyAddress?: string;
  steamClientProxyPort?: number | null;
  steamClientProxyError?: string | null;
  systemProxyApplied?: boolean;
  systemProxyError?: string | null;
  pid?: number | null;
  localProxyRunning?: boolean;
  trafficRxBytes?: number;
  trafficTxBytes?: number;
  uptimeSeconds?: number;
  autoDisableAfter60m?: boolean;
  startOffAfterReboot?: boolean;
  autoDisabledReason?: string | null;
  startupNotice?: string | null;
  uiLanguage?: UiLanguage;
  wifiSsid?: string;
  lastApplyAttemptAt?: number | null;
  lastApplyError?: string | null;
  connectionState?: ConnectionValue;
  connectionIp?: string;
  connectionError?: string | null;
  connectionCheckedAt?: number | null;
};

type StateResult = {
  ok: boolean;
  status?: StatusValue;
  error?: string | null;
  desktopProxyApplied?: boolean;
  desktopProxyError?: string | null;
  steamProxyApplied?: boolean;
  steamProxyConfigured?: boolean;
  steamProxyObserved?: boolean;
  steamProxySource?: string;
  steamProxyError?: string | null;
  steamProxyCheckedAt?: number | null;
  steamClientAvailable?: boolean;
  steamClientProxyApplied?: boolean;
  steamClientProxyMode?: number | null;
  steamClientProxyAddress?: string;
  steamClientProxyPort?: number | null;
  steamClientProxyError?: string | null;
  systemProxyApplied?: boolean;
  systemProxyError?: string | null;
  pid?: number | null;
  activeProfileId?: string | null;
  localProxyRunning?: boolean;
  trafficRxBytes?: number;
  trafficTxBytes?: number;
  uptimeSeconds?: number;
  autoDisableAfter60m?: boolean;
  startOffAfterReboot?: boolean;
  autoDisabledReason?: string | null;
  startupNotice?: string | null;
  uiLanguage?: UiLanguage;
  wifiSsid?: string;
  lastApplyAttemptAt?: number | null;
  lastApplyError?: string | null;
  connectionState?: ConnectionValue;
  connectionIp?: string;
  connectionError?: string | null;
  connectionCheckedAt?: number | null;
};

type BackendResult = {
  ok: boolean;
  error?: string;
  warning?: string;
  status?: StatusValue;
  activeProfileId?: string | null;
  restarted?: boolean;
  pid?: number | null;
  desktopProxyApplied?: boolean;
  desktopProxyError?: string | null;
  steamProxyApplied?: boolean;
  steamProxyConfigured?: boolean;
  steamProxyObserved?: boolean;
  steamProxySource?: string;
  steamProxyError?: string | null;
  steamProxyCheckedAt?: number | null;
  steamClientAvailable?: boolean;
  steamClientProxyApplied?: boolean;
  steamClientProxyMode?: number | null;
  steamClientProxyAddress?: string;
  steamClientProxyPort?: number | null;
  steamClientProxyError?: string | null;
  systemProxyApplied?: boolean;
  systemProxyError?: string | null;
  report?: string;
  backup?: string;
  count?: number;
  localProxyRunning?: boolean;
  autoDisableAfter60m?: boolean;
  startOffAfterReboot?: boolean;
  uiLanguage?: UiLanguage;
  wifiSsid?: string;
  lastApplyAttemptAt?: number | null;
  lastApplyError?: string | null;
  connectionState?: ConnectionValue;
  connectionIp?: string;
  connectionError?: string | null;
  connectionCheckedAt?: number | null;
};

type TestProxyResult = {
  ok: boolean;
  ip?: string;
  mode?: "proxy" | "direct";
  error?: string;
  message?: string;
  steamProxyApplied?: boolean;
  steamProxyConfigured?: boolean;
  steamProxyObserved?: boolean;
  steamClientAvailable?: boolean;
  steamClientProxyApplied?: boolean;
  connectionState?: ConnectionValue;
  connectionIp?: string;
  connectionError?: string | null;
  connectionCheckedAt?: number | null;
};

type SteamProxySyncPayload = {
  available: boolean;
  requestedEnabled: boolean;
  applied?: boolean;
  proxyMode?: number | null;
  address?: string;
  port?: number | null;
  excludeLocal?: boolean | null;
  error?: string | null;
  source?: string;
};

type DiagnoseResult = {
  ok: boolean;
  report?: string;
  error?: string;
};

type ClipboardResult = {
  ok: boolean;
  text?: string;
  error?: string;
};

const listProfilesCall = callable<[], ListProfilesResult>("list_profiles");
const getStateCall = callable<[], StateResult>("get_state");
const getProxyStatusCall = callable<[], { enabled?: boolean; status?: string }>("get_proxy_status");
const addProfileCall = callable<[uri: string], BackendResult>("add_profile");
const renameProfileCall = callable<[profileId: string, name: string], BackendResult>("rename_profile");
const deleteProfileCall = callable<[profileId: string], BackendResult>("delete_profile");
const setActiveProfileCall = callable<[profileId: string], BackendResult>("set_active_profile");
const setEnabledCall = callable<[enabled: boolean, profileId?: string], BackendResult>("set_enabled");
const setAutoDisableAfter60mCall = callable<[enabled: boolean], BackendResult>("set_auto_disable_60m");
const setStartOffAfterRebootCall = callable<[enabled: boolean], BackendResult>("set_start_off_after_reboot");
const setUiLanguageCall = callable<[language: UiLanguage], BackendResult>("set_ui_language");
const testProxyCall = callable<[], TestProxyResult>("test_proxy");
const diagnoseNetworkCall = callable<[], DiagnoseResult>("diagnose_network");
const emergencyResetCall = callable<[], BackendResult>("emergency_reset_network");
const refreshSteamNetworkCall = callable<[], BackendResult>("refresh_steam_network");
const readClipboardTextCall = callable<[], ClipboardResult>("read_clipboard_text");
const syncSteamProxyStateCall = callable<[state: SteamProxySyncPayload], BackendResult>("sync_steam_proxy_state");

const LANGUAGE_OPTIONS: Array<{ id: UiLanguage; label: string; flag: string }> = [
  { id: "ru", label: "Русский", flag: "🇷🇺" },
  { id: "en", label: "English", flag: "🇺🇸" },
  { id: "zh", label: "中文", flag: "🇨🇳" },
];

const I18N: Record<
  UiLanguage,
  {
    [key: string]: string;
  }
> = {
  ru: {
    appTitle: "Truffle Proxy",
    networkManager: "Network Manager",
    proxy: "Прокси",
    settings: "⚙ Настройки",
    statusStopped: "Остановлен",
    statusStarting: "Запуск...",
    statusRunning: "Работает",
    statusError: "Ошибка",
    connConnected: "Подключено",
    connChecking: "Проверка...",
    connDisconnected: "Не подключено",
    connLabel: "Соединение",
    uptime: "В сети",
    noProfiles: "Нет профилей",
    profileSwitching: "Переключаю профиль...",
    errLoadProfiles: "Не удалось загрузить профили",
    errLoadStatus: "Не удалось загрузить статус",
    errBackend: "API Decky backend недоступен",
    errProxyCheck: "Проверка прокси не прошла",
    errEnableGlobal: "Не удалось включить глобальный режим",
    errGlobalNotEnabled: "Глобальный режим не включился",
    toastGlobalOn: "Глобальный режим включён",
    errDisconnectBeforeSwitch: "Не удалось отключиться перед сменой профиля",
    errSelectProfile: "Не удалось выбрать профиль",
    errReconnectProfile: "Не удалось переподключить выбранный профиль",
    toastProfileSwitched: "Профиль переключён",
    errToggleProxy: "Не удалось изменить состояние прокси",
    errGlobalOff: "Глобальный режим выключен",
    toastProxyOn: "Прокси включен",
    toastProxyOff: "Прокси выключен",
    errAutoDisable: "Не удалось изменить автовыключение",
    errStartOff: "Не удалось изменить стартовый режим",
    toastSettingSaved: "Настройка сохранена",
    addLoading: "Добавление...",
    addSuccess: "Добавлено ✓",
    addError: "Ошибка",
    addProfile: "Добавить профиль",
    errPasteFirst: "Сначала вставь vless:// ссылку",
    errAddProfile: "Не удалось добавить профиль",
    toastProfileAdded: "Профиль добавлен",
    errEmptyName: "Имя профиля не может быть пустым",
    errRename: "Не удалось переименовать профиль",
    toastRenamed: "Профиль переименован",
    deleteConfirm: "Удалить профиль",
    errDelete: "Не удалось удалить профиль",
    toastDeleted: "Профиль удалён",
    errDiagnostics: "Диагностика сети не выполнена",
    diagEmpty: "Диагностика: данных нет",
    toastDiagnostics: "Диагностика выполнена",
    errRunDiagnosticsFirst: "Сначала запусти диагностику",
    toastCopied: "Отчёт скопирован",
    errCopy: "Не удалось скопировать отчёт",
    errExport: "Не удалось экспортировать профили",
    toastBackupCreated: "Резервная копия создана",
    errBackupEmpty: "Вставь резервную копию профилей",
    errImport: "Не удалось импортировать профили",
    toastImportMerge: "Профили объединены из бэкапа",
    toastImportReplace: "Профили восстановлены из бэкапа",
    errRefreshSteam: "Не удалось обновить сеть Steam",
    toastRefreshSteam: "Сеть Steam обновлена",
    errReset: "Аварийный сброс сети не выполнен",
    toastReset: "Аварийный сброс выполнен",
    errClipboardUnavailable: "Буфер обмена недоступен",
    errClipboardManualPaste: "Не удалось вставить автоматически. Открыл поле для ручной вставки.",
    errClipboardEmpty: "Буфер обмена пуст",
    toastPasted: "Ссылка вставлена из буфера",
    errClipboardRead: "Не удалось прочитать буфер обмена",
    toastManualPasteMenu: "Нажми в поле и выбери «Вставить» в меню.",
    manualPasteTitle: "Вставка из буфера",
    manualPasteHint: "Нажми «Вставить сейчас», затем выбери «Вставить» в меню.",
    manualPasteNow: "Вставить сейчас",
    manualPasteBusy: "Вставляю...",
    manualPasteCancel: "Отмена",
    toastCleared: "Поле очищено",
    warnDownload:
      "Предупреждение: похоже началась активная загрузка в Steam. Если не хочешь тратить трафик прокси, выключи прокси.",
    pasteVless: "Вставь vless:// ссылку",
    pasteClipboard: "Вставить из буфера",
    clear: "Очистить",
    pasteShort: "📋 Буфер",
    clearShort: "✕ Очист.",
    renamePlaceholder: "Переименовать профиль",
    renameBtn: "Переименовать",
    deleteBtn: "Удалить",
    diagnosticsBtn: "Диагностика сети",
    diagnosticsBusy: "Диагностика...",
    refreshBtn: "Перепроверить Steam/Game Mode",
    refreshBusy: "Перепроверка...",
    resetBtn: "Аварийный сброс сети",
    resetBusy: "Сброс...",
    actionDiagnostics: "Выполняется диагностика сети...",
    actionRefresh: "Перепроверяется Steam/Game Mode...",
    actionReset: "Выполняется аварийный сброс сети...",
    copyReport: "Копировать отчёт",
    autoDisableLabel: "Автовыключение через 60 минут",
    autoDisableOn: "Через 60 минут активной сессии прокси выключится автоматически",
    autoDisableOff: "Автовыключение отключено",
    startOffLabel: "Старт всегда OFF после перезагрузки",
    startOffOn: "После перезапуска Steam Deck прокси будет выключен",
    startOffOff: "После перезапуска восстановится прошлое состояние",
    backupTitle: "Резервная копия профилей",
    backupExport: "Экспорт профилей",
    backupPlaceholder: "Здесь будет код бэкапа. Для восстановления вставь код и нажми импорт.",
    backupImportReplace: "Импорт (заменить)",
    backupImportMerge: "Импорт (добавить)",
    modeOn: "Вкл",
    modeOff: "Выкл",
    proxyIp: "IP через прокси",
    profile: "Профиль",
    globalMode: "Глобальный режим",
    restartSteam: "После включения глобального режима перезапусти Steam один раз.",
    globalModeError: "Ошибка глобального режима",
    enableGlobal: "Включить глобальный режим",
    error: "Ошибка",
    checkProxy: "Проверка соединения",
    checkProxyBusy: "Проверка соединения...",
    checkInProgress: "Проверка соединения...",
    trafficViaProxy: "Трафик идет через прокси",
    trafficDirect: "Трафик идет напрямую",
    steamProxyConfiguredOnly: "Локальный proxy работает, но трафик Steam/Game Mode через него пока не наблюдается",
    steamProxyNotApplied: "Локальный proxy работает, но Steam/Game Mode proxy не применён",
    errSteamNetworkApiUnavailable: "SteamClient Network API недоступен в этой версии SteamUI",
    errSteamProxyNotApplied: "Steam/Game Mode proxy не применился",
    errSteamProxyNotDisabled: "Steam/Game Mode proxy не отключился",
    version: "Версия",
    language: "Язык интерфейса",
    languageSaved: "Язык интерфейса обновлён",
    languageSaveError: "Не удалось изменить язык интерфейса",
    trafficIn: "Входящие",
    trafficOut: "Исходящие",
    wifi: "Wi-Fi",
    steamRoute: "Steam/Game Mode",
    steamRouteConfirmed: "Подтверждено",
    steamRoutePending: "Не подтверждено",
    copyReportDone: "Скопировано ✓",
    copyReportFail: "Ошибка копирования",
  },
  en: {
    appTitle: "Truffle Proxy",
    networkManager: "Network Manager",
    proxy: "Proxy",
    settings: "⚙ Settings",
    statusStopped: "Stopped",
    statusStarting: "Starting...",
    statusRunning: "Running",
    statusError: "Error",
    connConnected: "Connected",
    connChecking: "Checking...",
    connDisconnected: "Offline",
    connLabel: "Connection",
    uptime: "Online",
    noProfiles: "No profiles",
    profileSwitching: "Switching profile...",
    errLoadProfiles: "Failed to load profiles",
    errLoadStatus: "Failed to load status",
    errBackend: "Decky backend API unavailable",
    errProxyCheck: "Proxy check failed",
    errEnableGlobal: "Failed to enable global mode",
    errGlobalNotEnabled: "Global mode was not enabled",
    toastGlobalOn: "Global mode enabled",
    errDisconnectBeforeSwitch: "Failed to disconnect before switching profile",
    errSelectProfile: "Failed to select profile",
    errReconnectProfile: "Failed to reconnect selected profile",
    toastProfileSwitched: "Profile switched",
    errToggleProxy: "Failed to change proxy state",
    errGlobalOff: "Global mode is off",
    toastProxyOn: "Proxy enabled",
    toastProxyOff: "Proxy disabled",
    errAutoDisable: "Failed to change auto-disable",
    errStartOff: "Failed to change startup mode",
    toastSettingSaved: "Setting saved",
    addLoading: "Adding...",
    addSuccess: "Added ✓",
    addError: "Error",
    addProfile: "Add Profile",
    errPasteFirst: "Paste a vless:// link first",
    errAddProfile: "Failed to add profile",
    toastProfileAdded: "Profile added",
    errEmptyName: "Profile name cannot be empty",
    errRename: "Failed to rename profile",
    toastRenamed: "Profile renamed",
    deleteConfirm: "Delete profile",
    errDelete: "Failed to delete profile",
    toastDeleted: "Profile deleted",
    errDiagnostics: "Network diagnostics failed",
    diagEmpty: "Diagnostics: no data",
    toastDiagnostics: "Diagnostics completed",
    errRunDiagnosticsFirst: "Run diagnostics first",
    toastCopied: "Report copied",
    errCopy: "Failed to copy report",
    errExport: "Failed to export profiles",
    toastBackupCreated: "Backup created",
    errBackupEmpty: "Paste profile backup",
    errImport: "Failed to import profiles",
    toastImportMerge: "Profiles merged from backup",
    toastImportReplace: "Profiles restored from backup",
    errRefreshSteam: "Failed to refresh Steam network",
    toastRefreshSteam: "Steam network refreshed",
    errReset: "Emergency network reset failed",
    toastReset: "Emergency reset completed",
    errClipboardUnavailable: "Clipboard is unavailable",
    errClipboardManualPaste: "Auto-paste failed. The input field is ready for manual paste.",
    errClipboardEmpty: "Clipboard is empty",
    toastPasted: "Link pasted from clipboard",
    errClipboardRead: "Failed to read clipboard",
    toastManualPasteMenu: "Tap the field and choose Paste from the menu.",
    manualPasteTitle: "Clipboard paste helper",
    manualPasteHint: "Press Paste now, then choose Paste from the menu.",
    manualPasteNow: "Paste now",
    manualPasteBusy: "Pasting...",
    manualPasteCancel: "Cancel",
    toastCleared: "Field cleared",
    warnDownload:
      "Warning: high Steam download traffic detected. Disable proxy if you do not want to spend proxy bandwidth.",
    pasteVless: "Paste vless:// link",
    pasteClipboard: "Paste from clipboard",
    clear: "Clear",
    pasteShort: "📋 Paste",
    clearShort: "✕ Clear",
    renamePlaceholder: "Rename profile",
    renameBtn: "Rename",
    deleteBtn: "Delete",
    diagnosticsBtn: "Network diagnostics",
    diagnosticsBusy: "Running diagnostics...",
    refreshBtn: "Recheck Steam/Game Mode",
    refreshBusy: "Rechecking...",
    resetBtn: "Emergency network reset",
    resetBusy: "Resetting...",
    actionDiagnostics: "Running network diagnostics...",
    actionRefresh: "Rechecking Steam/Game Mode...",
    actionReset: "Running emergency reset...",
    copyReport: "Copy report",
    autoDisableLabel: "Auto-disable after 60 minutes",
    autoDisableOn: "Proxy will turn off after 60 minutes of active session",
    autoDisableOff: "Auto-disable is off",
    startOffLabel: "Always start OFF after reboot",
    startOffOn: "Proxy will stay off after Steam Deck reboot",
    startOffOff: "Previous state will be restored after reboot",
    backupTitle: "Profile backup",
    backupExport: "Export profiles",
    backupPlaceholder: "Backup code appears here. Paste backup and click import.",
    backupImportReplace: "Import (replace)",
    backupImportMerge: "Import (merge)",
    modeOn: "On",
    modeOff: "Off",
    proxyIp: "Proxy IP",
    profile: "Profile",
    globalMode: "Global mode",
    restartSteam: "After enabling global mode restart Steam once.",
    globalModeError: "Global mode error",
    enableGlobal: "Enable global mode",
    error: "Error",
    checkProxy: "Check connection",
    checkProxyBusy: "Checking connection...",
    checkInProgress: "Checking connection...",
    trafficViaProxy: "Traffic goes through proxy",
    trafficDirect: "Traffic goes directly",
    steamProxyConfiguredOnly: "Local proxy works, but Steam/Game Mode traffic through it is not observed yet",
    steamProxyNotApplied: "Local proxy works, but Steam/Game Mode proxy is not applied",
    errSteamNetworkApiUnavailable: "SteamClient Network API is unavailable in this SteamUI version",
    errSteamProxyNotApplied: "Steam/Game Mode proxy was not applied",
    errSteamProxyNotDisabled: "Steam/Game Mode proxy was not disabled",
    version: "Version",
    language: "Interface language",
    languageSaved: "Interface language updated",
    languageSaveError: "Failed to change interface language",
    trafficIn: "Incoming",
    trafficOut: "Outgoing",
    wifi: "Wi-Fi",
    steamRoute: "Steam/Game Mode",
    steamRouteConfirmed: "Confirmed",
    steamRoutePending: "Not confirmed",
    copyReportDone: "Copied ✓",
    copyReportFail: "Copy error",
  },
  zh: {
    appTitle: "Truffle Proxy",
    networkManager: "网络管理器",
    proxy: "代理",
    settings: "⚙ 设置",
    statusStopped: "已停止",
    statusStarting: "正在启动...",
    statusRunning: "运行中",
    statusError: "错误",
    connConnected: "已连接",
    connChecking: "检测中...",
    connDisconnected: "未连接",
    connLabel: "连接状态",
    uptime: "在线时长",
    noProfiles: "无配置",
    profileSwitching: "正在切换配置...",
    errLoadProfiles: "加载配置失败",
    errLoadStatus: "加载状态失败",
    errBackend: "Decky 后端 API 不可用",
    errProxyCheck: "代理检测失败",
    errEnableGlobal: "启用全局模式失败",
    errGlobalNotEnabled: "全局模式未启用",
    toastGlobalOn: "全局模式已启用",
    errDisconnectBeforeSwitch: "切换配置前断开失败",
    errSelectProfile: "选择配置失败",
    errReconnectProfile: "重新连接新配置失败",
    toastProfileSwitched: "配置已切换",
    errToggleProxy: "切换代理状态失败",
    errGlobalOff: "全局模式未开启",
    toastProxyOn: "代理已开启",
    toastProxyOff: "代理已关闭",
    errAutoDisable: "修改自动关闭失败",
    errStartOff: "修改启动模式失败",
    toastSettingSaved: "设置已保存",
    addLoading: "添加中...",
    addSuccess: "已添加 ✓",
    addError: "错误",
    addProfile: "添加配置",
    errPasteFirst: "请先粘贴 vless:// 链接",
    errAddProfile: "添加配置失败",
    toastProfileAdded: "配置已添加",
    errEmptyName: "配置名称不能为空",
    errRename: "重命名失败",
    toastRenamed: "配置已重命名",
    deleteConfirm: "删除配置",
    errDelete: "删除配置失败",
    toastDeleted: "配置已删除",
    errDiagnostics: "网络诊断失败",
    diagEmpty: "诊断：无数据",
    toastDiagnostics: "诊断完成",
    errRunDiagnosticsFirst: "请先运行诊断",
    toastCopied: "报告已复制",
    errCopy: "复制报告失败",
    errExport: "导出配置失败",
    toastBackupCreated: "备份已创建",
    errBackupEmpty: "请粘贴配置备份",
    errImport: "导入配置失败",
    toastImportMerge: "已从备份合并配置",
    toastImportReplace: "已从备份恢复配置",
    errRefreshSteam: "刷新 Steam 网络失败",
    toastRefreshSteam: "Steam 网络已刷新",
    errReset: "紧急网络重置失败",
    toastReset: "紧急重置已完成",
    errClipboardUnavailable: "剪贴板不可用",
    errClipboardManualPaste: "自动粘贴失败，输入框已准备好手动粘贴。",
    errClipboardEmpty: "剪贴板为空",
    toastPasted: "已从剪贴板粘贴链接",
    errClipboardRead: "读取剪贴板失败",
    toastManualPasteMenu: "请点击输入框并在菜单中选择“粘贴”。",
    manualPasteTitle: "剪贴板粘贴助手",
    manualPasteHint: "点击“立即粘贴”，然后在菜单中选择“粘贴”。",
    manualPasteNow: "立即粘贴",
    manualPasteBusy: "粘贴中...",
    manualPasteCancel: "取消",
    toastCleared: "输入已清空",
    warnDownload: "警告：检测到 Steam 高速下载。如不想消耗代理流量，请关闭代理。",
    pasteVless: "粘贴 vless:// 链接",
    pasteClipboard: "从剪贴板粘贴",
    clear: "清空",
    pasteShort: "📋 粘贴",
    clearShort: "✕ 清空",
    renamePlaceholder: "重命名配置",
    renameBtn: "重命名",
    deleteBtn: "删除",
    diagnosticsBtn: "网络诊断",
    diagnosticsBusy: "诊断中...",
    refreshBtn: "重新检查 Steam/Game Mode",
    refreshBusy: "检查中...",
    resetBtn: "紧急网络重置",
    resetBusy: "重置中...",
    actionDiagnostics: "正在执行网络诊断...",
    actionRefresh: "正在重新检查 Steam/Game Mode...",
    actionReset: "正在执行紧急重置...",
    copyReport: "复制报告",
    autoDisableLabel: "60 分钟后自动关闭",
    autoDisableOn: "代理运行 60 分钟后自动关闭",
    autoDisableOff: "自动关闭已关闭",
    startOffLabel: "重启后始终关闭",
    startOffOn: "Steam Deck 重启后代理保持关闭",
    startOffOff: "重启后恢复上次状态",
    backupTitle: "配置备份",
    backupExport: "导出配置",
    backupPlaceholder: "备份代码显示在这里。粘贴备份后点击导入。",
    backupImportReplace: "导入（替换）",
    backupImportMerge: "导入（合并）",
    modeOn: "开",
    modeOff: "关",
    proxyIp: "代理 IP",
    profile: "配置",
    globalMode: "全局模式",
    restartSteam: "开启全局模式后请重启一次 Steam。",
    globalModeError: "全局模式错误",
    enableGlobal: "启用全局模式",
    error: "错误",
    checkProxy: "检测连接",
    checkProxyBusy: "检测连接中...",
    checkInProgress: "正在检测连接...",
    trafficViaProxy: "流量通过代理",
    trafficDirect: "流量直连",
    steamProxyConfiguredOnly: "本地代理已工作，但暂未观察到 Steam/Game Mode 流量经过它",
    steamProxyNotApplied: "本地代理已工作，但 Steam/Game Mode 代理尚未应用",
    errSteamNetworkApiUnavailable: "此 SteamUI 版本中 SteamClient 网络 API 不可用",
    errSteamProxyNotApplied: "Steam/Game Mode 代理未应用",
    errSteamProxyNotDisabled: "Steam/Game Mode 代理未关闭",
    version: "版本",
    language: "界面语言",
    languageSaved: "界面语言已更新",
    languageSaveError: "修改界面语言失败",
    trafficIn: "入站",
    trafficOut: "出站",
    wifi: "Wi-Fi",
    steamRoute: "Steam/Game Mode",
    steamRouteConfirmed: "已确认",
    steamRoutePending: "未确认",
    copyReportDone: "已复制 ✓",
    copyReportFail: "复制失败",
  },
};

const inputStyle: React.CSSProperties = {
  width: "100%",
  boxSizing: "border-box",
  borderRadius: 8,
  border: "1px solid rgba(75, 86, 102, 0.65)",
  background: "rgba(14, 22, 36, 0.96)",
  color: "#f7fbff",
  padding: "11px 12px",
  minHeight: 42,
  textAlign: "left",
  fontFamily: "monospace",
  boxShadow: "inset 0 1px 0 rgba(255,255,255,0.05), 0 8px 24px rgba(0,0,0,0.26)",
};

const rowWrap: React.CSSProperties = {
  width: "100%",
  display: "grid",
  gap: 9,
  padding: 0,
};

const stackedActionButtons: React.CSSProperties = {
  width: "100%",
  display: "grid",
  gap: 8,
};

const fullButton: React.CSSProperties = {
  width: "100%",
  display: "block",
  boxSizing: "border-box",
  margin: 0,
  minHeight: 42,
  borderRadius: 8,
  border: "1px solid rgba(78, 93, 112, 0.62)",
  background: "rgba(24, 33, 48, 0.96)",
  color: "#eff6ff",
  fontWeight: 700,
  boxShadow: "inset 0 1px 0 rgba(255,255,255,0.06), 0 8px 22px rgba(0,0,0,0.23)",
};

const profilePickerWrap: React.CSSProperties = {
  width: "100%",
  display: "grid",
  gap: 6,
  boxSizing: "border-box",
  margin: "0 auto",
  position: "relative",
};

const profilePickerButton: React.CSSProperties = {
  ...fullButton,
  display: "flex",
  alignItems: "center",
  justifyContent: "space-between",
  gap: 8,
  textAlign: "left",
};

const profilePickerLabel: React.CSSProperties = {
  minWidth: 0,
  flex: 1,
  overflow: "hidden",
  textOverflow: "ellipsis",
  whiteSpace: "nowrap",
};

const profileMenuStyle: React.CSSProperties = {
  width: "100%",
  maxWidth: "100%",
  display: "grid",
  gap: 7,
  padding: 8,
  borderRadius: 8,
  border: "1px solid rgba(93, 110, 132, 0.55)",
  background: "rgba(16, 24, 38, 0.98)",
  boxSizing: "border-box",
  margin: "0 auto",
  marginTop: -2,
  position: "relative",
  zIndex: 5,
  boxShadow: "0 16px 30px rgba(0,0,0,0.38)",
};

const dropdownMenuStyle: React.CSSProperties = {
  ...profileMenuStyle,
  marginTop: 4,
};

const profileMenuItemActive: React.CSSProperties = {
  ...fullButton,
  outline: "1px solid rgba(26, 159, 255, 0.95)",
  background: "rgba(19, 44, 74, 0.9)",
};

const centeredText: React.CSSProperties = {
  width: "100%",
  textAlign: "center",
};

const centeredStrongText: React.CSSProperties = {
  ...centeredText,
  fontWeight: 700,
};

const leftText: React.CSSProperties = {
  width: "100%",
  textAlign: "left",
};

const leftStrongText: React.CSSProperties = {
  ...leftText,
  fontWeight: 700,
};

const singleLineStatusText: React.CSSProperties = {
  ...leftStrongText,
  fontSize: "0.94em",
  fontWeight: 600,
  overflow: "hidden",
  textOverflow: "ellipsis",
  whiteSpace: "nowrap",
};

const addButtonRow: React.CSSProperties = {
  ...rowWrap,
  marginTop: 8,
  marginBottom: 8,
};

const splitButtonRow: React.CSSProperties = {
  width: "100%",
  maxWidth: "100%",
  boxSizing: "border-box",
  display: "grid",
  gridTemplateColumns: "repeat(2, minmax(0, 1fr))",
  gap: 8,
  alignItems: "stretch",
};

const splitActionButton: React.CSSProperties = {
  ...fullButton,
  minWidth: 0,
  textAlign: "center",
  overflow: "hidden",
  textOverflow: "ellipsis",
  whiteSpace: "nowrap",
};

const manualPasteCardStyle: React.CSSProperties = {
  ...rowWrap,
  gap: 8,
  padding: 8,
  borderRadius: 8,
  border: "1px solid rgba(87, 102, 122, 0.55)",
  background: "rgba(18, 28, 44, 0.94)",
  boxSizing: "border-box",
};

const manualPasteHintStyle: React.CSSProperties = {
  ...leftText,
  fontSize: "0.88em",
  opacity: 0.86,
  lineHeight: 1.35,
};

const profileCard: React.CSSProperties = {
  width: "100%",
  display: "grid",
  gap: 10,
  padding: 0,
};

const profileManageStackStyle: React.CSSProperties = {
  width: "100%",
  display: "grid",
  gap: 8,
};

const profileManageRowStyle: React.CSSProperties = {
  width: "100%",
  display: "grid",
  gridTemplateColumns: "minmax(0, 1fr) auto",
  gap: 8,
  alignItems: "center",
  padding: "8px 10px",
  borderRadius: 10,
  border: "1px solid rgba(90, 109, 134, 0.46)",
  background:
    "linear-gradient(180deg, rgba(21, 32, 49, 0.96) 0%, rgba(15, 24, 38, 0.98) 100%)",
  boxShadow: "inset 0 1px 0 rgba(255,255,255,0.05), 0 8px 20px rgba(0,0,0,0.24)",
  boxSizing: "border-box",
};

const profileManageNameStyle: React.CSSProperties = {
  minWidth: 0,
  overflow: "hidden",
  textOverflow: "ellipsis",
  whiteSpace: "nowrap",
  fontWeight: 700,
};

const profileDeleteButtonStyle: React.CSSProperties = {
  ...fullButton,
  minWidth: 92,
  width: "auto",
  padding: "0 12px",
  whiteSpace: "nowrap",
};

const sectionWidthWrap: React.CSSProperties = {
  width: "100%",
  boxSizing: "border-box",
  margin: "0 auto",
};

const renameInputStyle: React.CSSProperties = {
  ...inputStyle,
  margin: 0,
};

const infoCardStyle: React.CSSProperties = {
  width: "100%",
  display: "grid",
  gap: 6,
  padding: "10px 12px",
  borderRadius: 10,
  border: "1px solid rgba(90, 109, 134, 0.46)",
  background:
    "linear-gradient(180deg, rgba(21, 32, 49, 0.96) 0%, rgba(15, 24, 38, 0.98) 100%)",
  boxShadow: "inset 0 1px 0 rgba(255,255,255,0.05), 0 10px 24px rgba(0,0,0,0.26)",
  boxSizing: "border-box",
};

const infoRowStyle: React.CSSProperties = {
  width: "100%",
  display: "flex",
  alignItems: "baseline",
  justifyContent: "space-between",
  gap: 8,
  minWidth: 0,
};

const infoKeyStyle: React.CSSProperties = {
  fontSize: "0.82em",
  fontWeight: 600,
  letterSpacing: "0.01em",
  color: "rgba(193, 210, 230, 0.9)",
  whiteSpace: "nowrap",
  flexShrink: 0,
};

const infoValueStyle: React.CSSProperties = {
  minWidth: 0,
  textAlign: "right",
  overflow: "hidden",
  textOverflow: "ellipsis",
  whiteSpace: "nowrap",
  fontSize: "0.9em",
  fontWeight: 700,
  color: "#f2f7ff",
};

const trafficTilesGridStyle: React.CSSProperties = {
  width: "100%",
  display: "grid",
  gridTemplateColumns: "repeat(2, minmax(0, 1fr))",
  gap: 8,
  boxSizing: "border-box",
};

const trafficTileStyle: React.CSSProperties = {
  minWidth: 0,
  borderRadius: 10,
  border: "1px solid rgba(92, 112, 138, 0.52)",
  background:
    "linear-gradient(180deg, rgba(18, 27, 43, 0.98) 0%, rgba(12, 19, 31, 0.98) 100%)",
  padding: "10px 10px 9px",
  boxShadow: "inset 0 1px 0 rgba(255,255,255,0.05), 0 10px 20px rgba(0,0,0,0.24)",
  boxSizing: "border-box",
  display: "grid",
  gap: 3,
};

const trafficTileLabelStyle: React.CSSProperties = {
  fontSize: "0.64em",
  fontWeight: 700,
  opacity: 0.86,
  letterSpacing: "0.02em",
  textTransform: "none",
  overflow: "hidden",
  textOverflow: "ellipsis",
  whiteSpace: "nowrap",
};

const trafficTileValueStyle: React.CSSProperties = {
  fontSize: "0.96em",
  fontWeight: 800,
  color: "#f6fbff",
  fontVariantNumeric: "tabular-nums",
  overflow: "hidden",
  textOverflow: "ellipsis",
  whiteSpace: "nowrap",
};

const actionButtonStyle: React.CSSProperties = {
  ...fullButton,
  boxSizing: "border-box",
  margin: 0,
};

const settingsReportStyle: React.CSSProperties = {
  ...leftText,
  whiteSpace: "pre-wrap",
  wordBreak: "break-word",
  fontSize: "0.9em",
  lineHeight: 1.35,
  borderRadius: 0,
  border: "none",
  background: "transparent",
  padding: 0,
};

const warningTextStyle: React.CSSProperties = {
  ...leftStrongText,
  color: "#ffd26f",
};

const toastTextStyle: React.CSSProperties = {
  ...leftText,
  color: "#8ec7ff",
};

const warningToastWrapStyle: React.CSSProperties = {
  position: "fixed",
  top: 74,
  left: 12,
  right: 12,
  zIndex: 9999,
  pointerEvents: "none",
  transition: "opacity 220ms ease, transform 220ms ease",
};

const warningToastCardStyle: React.CSSProperties = {
  borderRadius: 10,
  border: "1px solid rgba(35, 147, 240, 0.5)",
  background: "rgba(13, 29, 50, 0.95)",
  color: "#d5ebff",
  boxShadow: "0 12px 30px rgba(0,0,0,0.5)",
  padding: "10px 12px",
  fontSize: "0.9em",
  lineHeight: 1.35,
};

const uptimeRowStyle: React.CSSProperties = {
  width: "100%",
  display: "block",
  boxSizing: "border-box",
};

const uptimeTextStyle: React.CSSProperties = {
  maxWidth: "100%",
  overflow: "hidden",
  textOverflow: "ellipsis",
  whiteSpace: "nowrap",
  fontSize: "0.84em",
  fontWeight: 500,
  opacity: 0.84,
  fontVariantNumeric: "tabular-nums",
};

const versionTextStyle: React.CSSProperties = {
  ...leftText,
  fontSize: "0.82em",
  opacity: 0.76,
};

const proxyLabelWrapStyle: React.CSSProperties = {
  display: "inline-flex",
  alignItems: "center",
  gap: 8,
};

const proxyDotStyle: React.CSSProperties = {
  width: 9,
  height: 9,
  borderRadius: "50%",
  display: "inline-block",
  flexShrink: 0,
};

const proxyDescriptionWrapStyle: React.CSSProperties = {
  width: "100%",
  maxWidth: "100%",
  display: "grid",
  gap: 2,
  boxSizing: "border-box",
};

const proxyDescriptionLineStyle: React.CSSProperties = {
  maxWidth: "100%",
  overflow: "hidden",
  textOverflow: "ellipsis",
  whiteSpace: "nowrap",
  fontSize: "0.84em",
  fontWeight: 500,
  opacity: 0.9,
  fontVariantNumeric: "tabular-nums",
};

const pageRootStyle: React.CSSProperties = {
  width: "100%",
  boxSizing: "border-box",
  padding: "4px 0 10px",
  borderRadius: 12,
  background:
    "radial-gradient(120% 90% at 8% -15%, rgba(35, 106, 196, 0.28) 0%, rgba(20, 32, 52, 0) 58%), linear-gradient(180deg, rgba(15, 24, 38, 0.98) 0%, rgba(9, 15, 26, 0.99) 100%)",
  boxShadow: "inset 0 0 0 1px rgba(255,255,255,0.04), 0 12px 32px rgba(0,0,0,0.4)",
};

const appHeaderStyle: React.CSSProperties = {
  width: "100%",
  boxSizing: "border-box",
  display: "flex",
  alignItems: "center",
  gap: 10,
  padding: "9px 12px 11px",
};

const appHeaderIconBoxStyle: React.CSSProperties = {
  width: 38,
  height: 38,
  borderRadius: 10,
  display: "flex",
  alignItems: "center",
  justifyContent: "center",
  border: "1px solid rgba(26, 159, 255, 0.34)",
  background: "rgba(26, 159, 255, 0.12)",
  boxShadow: "0 0 20px rgba(26, 159, 255, 0.24)",
};

const appHeaderTextWrapStyle: React.CSSProperties = {
  minWidth: 0,
  display: "grid",
  gap: 1,
};

const appHeaderTitleStyle: React.CSSProperties = {
  fontSize: "1.03em",
  fontWeight: 800,
  color: "#ffffff",
  letterSpacing: "0.01em",
  lineHeight: 1.1,
};

const appHeaderSubtitleStyle: React.CSSProperties = {
  fontSize: "0.68em",
  fontWeight: 700,
  color: "#1a9fff",
  opacity: 0.84,
  letterSpacing: "0.11em",
  textTransform: "uppercase",
  whiteSpace: "nowrap",
};

const PLUGIN_VERSION = "v97";

const delay = (ms: number) =>
  new Promise<void>((resolve) => {
    window.setTimeout(resolve, ms);
  });

const TRUFFLE_ICON_DATA_URI = "data:image/webp;base64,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";

function TruffleIcon() {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      width="24"
      height="24"
      viewBox="0 0 256 256"
      fill="none"
      aria-hidden="true"
      style={{ display: "block" }}
    >
      <path d="M78 58l24 18 10-26 16 10 16-10 10 26 24-18 18 18c10 10 16 24 16 39v26c0 43-35 78-78 78h-12c-43 0-78-35-78-78v-26c0-15 6-29 16-39l18-18z" fill="#F8B6CF" />
      <path d="M128 214c-38 0-70-31-70-70v-20c0-11 4-22 12-30l8-8 20 15 12-16 18 0 12 16 20-15 8 8c8 8 12 19 12 30v20c0 39-32 70-70 70z" fill="#FFDCE8" opacity=".55" />
      <ellipse cx="96" cy="126" rx="20" ry="16" fill="#FFE8CF" />
      <ellipse cx="160" cy="126" rx="20" ry="16" fill="#FFE8CF" />
      <circle cx="96" cy="126" r="11" fill="#191919" />
      <circle cx="160" cy="126" r="11" fill="#191919" />
      <circle cx="92" cy="121" r="3" fill="#fff" />
      <circle cx="156" cy="121" r="3" fill="#fff" />
      <ellipse cx="128" cy="166" rx="36" ry="25" fill="#FFF5EC" />
      <path d="M119 161l9-8 9 8-9 8-9-8z" fill="#F39DBA" />
      <path d="M111 176c5 4 11 6 17 6s12-2 17-6" stroke="#8B5A67" strokeWidth="3" strokeLinecap="round" />
      <path d="M95 166l-24 10" stroke="#fff" strokeWidth="3" strokeLinecap="round" />
      <path d="M95 174l-26 2" stroke="#fff" strokeWidth="3" strokeLinecap="round" />
      <path d="M161 166l24 10" stroke="#fff" strokeWidth="3" strokeLinecap="round" />
      <path d="M161 174l26 2" stroke="#fff" strokeWidth="3" strokeLinecap="round" />
    </svg>
  );
}

function errorText(err: unknown, fallback: string): string {
  if (err && typeof err === "object") {
    const withMessage = err as { message?: string };
    if (withMessage.message) {
      return withMessage.message;
    }
  }
  return fallback;
}

function PluginContent() {
  const rootRef = useRef<HTMLDivElement | null>(null);
  const uriInputRef = useRef<HTMLInputElement | null>(null);
  const profilePickerRef = useRef<HTMLDivElement | null>(null);
  const languagePickerRef = useRef<HTMLDivElement | null>(null);
  const settingsReportRef = useRef<HTMLDivElement | null>(null);
  const [status, setStatus] = useState<StatusValue>("Stopped");
  const [statusError, setStatusError] = useState("");
  const [desktopProxyApplied, setDesktopProxyApplied] = useState(false);
  const [desktopProxyError, setDesktopProxyError] = useState("");
  const [steamProxyConfigured, setSteamProxyConfigured] = useState(false);
  const [steamProxyObserved, setSteamProxyObserved] = useState(false);
  const [steamProxyError, setSteamProxyError] = useState("");
  const [steamProxySource, setSteamProxySource] = useState("");
  const [steamClientAvailable, setSteamClientAvailable] = useState(false);
  const [steamClientProxyApplied, setSteamClientProxyApplied] = useState(false);
  const [steamClientProxyError, setSteamClientProxyError] = useState("");
  const [localProxyRunning, setLocalProxyRunning] = useState(false);
  const [connection, setConnection] = useState<ConnectionValue>("Off");
  const [connectionIp, setConnectionIp] = useState("");
  const [wifiSsid, setWifiSsid] = useState("");
  const [profiles, setProfiles] = useState<Profile[]>([]);
  const [activeProfileId, setActiveProfileId] = useState("");
  const [showProfileMenu, setShowProfileMenu] = useState(false);
  const [showLanguageMenu, setShowLanguageMenu] = useState(false);
  const [switchingProfile, setSwitchingProfile] = useState(false);
  const [showSettings, setShowSettings] = useState(false);
  const [uriInput, setUriInput] = useState("");
  const [errorMessage, setErrorMessage] = useState("");
  const [toastMessage, setToastMessage] = useState("");
  const [settingsReport, setSettingsReport] = useState("");
  const [settingsAction, setSettingsAction] = useState<"idle" | "diagnostics" | "refresh" | "reset">("idle");
  const [copyReportState, setCopyReportState] = useState<"idle" | "done" | "error">("idle");
  const [proxyCheckBusy, setProxyCheckBusy] = useState(false);
  const [proxyCheck, setProxyCheck] = useState("");
  const [trafficRxBytes, setTrafficRxBytes] = useState(0);
  const [trafficTxBytes, setTrafficTxBytes] = useState(0);
  const [uptimeSeconds, setUptimeSeconds] = useState(0);
  const [autoDisableAfter60m, setAutoDisableAfter60m] = useState(false);
  const [startOffAfterReboot, setStartOffAfterReboot] = useState(false);
  const [uiLanguage, setUiLanguage] = useState<UiLanguage>("ru");
  const [lastApplyError, setLastApplyError] = useState("");
  const [downloadWarning, setDownloadWarning] = useState("");
  const [warningToastText, setWarningToastText] = useState("");
  const [warningToastVisible, setWarningToastVisible] = useState(false);
  const [renameMap, setRenameMap] = useState<Record<string, string>>({});
  const [addProfileState, setAddProfileState] = useState<"idle" | "loading" | "success" | "error">("idle");
  const [showManualPasteAssist, setShowManualPasteAssist] = useState(false);
  const [manualPasteBusy, setManualPasteBusy] = useState(false);
  const renameInputRefs = useRef<Record<string, HTMLInputElement | null>>({});
  const addProfileResetTimerRef = useRef<number | null>(null);
  const lastTrafficSampleRef = useRef<{ ts: number; rx: number } | null>(null);
  const heavyDownloadSinceRef = useRef<number | null>(null);
  const warningToastShownRef = useRef(false);
  const warningToastTimerRef = useRef<number | null>(null);
  const toastMessageTimerRef = useRef<number | null>(null);
  const copyReportTimerRef = useRef<number | null>(null);
  const steamProxyReconcileRef = useRef(false);
  const previousStatusRef = useRef<StatusValue>("Stopped");
  const [stateLoaded, setStateLoaded] = useState(false);

  const t = (key: string): string => {
    const langDict = I18N[uiLanguage] || I18N.ru;
    return langDict[key] ?? I18N.ru[key] ?? key;
  };

  const normalizeLanguage = (value: string | null | undefined): UiLanguage => {
    const candidate = String(value || "").trim().toLowerCase();
    if (candidate === "en" || candidate === "zh") {
      return candidate;
    }
    return "ru";
  };

  const normalizeConnection = (value: string | null | undefined): ConnectionValue => {
    const candidate = String(value || "").trim();
    if (candidate === "Checking" || candidate === "Connected" || candidate === "Disconnected") {
      return candidate;
    }
    return "Off";
  };

  const statusLabel = (value: StatusValue): string => {
    if (value === "Starting") return t("statusStarting");
    if (value === "Running") return t("statusRunning");
    if (value === "Error") return t("statusError");
    return t("statusStopped");
  };

  const activeProfile = useMemo(
    () => profiles.find((profile) => profile.id === activeProfileId),
    [profiles, activeProfileId],
  );

  const activeLanguage = useMemo(
    () => LANGUAGE_OPTIONS.find((option) => option.id === uiLanguage) ?? LANGUAGE_OPTIONS[0],
    [uiLanguage],
  );

  const clearAddProfileStateTimer = () => {
    if (addProfileResetTimerRef.current !== null) {
      window.clearTimeout(addProfileResetTimerRef.current);
      addProfileResetTimerRef.current = null;
    }
  };

  const scheduleAddProfileStateReset = (ms = 1500) => {
    clearAddProfileStateTimer();
    addProfileResetTimerRef.current = window.setTimeout(() => {
      setAddProfileState("idle");
      addProfileResetTimerRef.current = null;
    }, ms);
  };

  const clearWarningToastTimer = () => {
    if (warningToastTimerRef.current !== null) {
      window.clearTimeout(warningToastTimerRef.current);
      warningToastTimerRef.current = null;
    }
  };

  const showWarningToast = (text: string) => {
    clearWarningToastTimer();
    setWarningToastText(text);
    setWarningToastVisible(true);
    warningToastTimerRef.current = window.setTimeout(() => {
      setWarningToastVisible(false);
      warningToastTimerRef.current = window.setTimeout(() => {
        setWarningToastText("");
        warningToastTimerRef.current = null;
      }, 260);
    }, 5200);
  };

  const addProfileButtonText =
    addProfileState === "loading"
      ? t("addLoading")
      : addProfileState === "success"
        ? t("addSuccess")
        : addProfileState === "error"
          ? t("addError")
          : t("addProfile");

  const settingsBusy = settingsAction !== "idle";
  const diagnosticsButtonText = settingsAction === "diagnostics" ? t("diagnosticsBusy") : t("diagnosticsBtn");
  const refreshSteamButtonText = settingsAction === "refresh" ? t("refreshBusy") : t("refreshBtn");
  const emergencyResetButtonText = settingsAction === "reset" ? t("resetBusy") : t("resetBtn");
  const settingsActionText =
    settingsAction === "diagnostics"
      ? t("actionDiagnostics")
      : settingsAction === "refresh"
        ? t("actionRefresh")
        : settingsAction === "reset"
          ? t("actionReset")
          : "";

  const copyReportButtonText =
    copyReportState === "done"
      ? t("copyReportDone")
      : copyReportState === "error"
        ? t("copyReportFail")
        : t("copyReport");
  const checkProxyButtonText = proxyCheckBusy ? t("checkProxyBusy") : t("checkProxy");
  const manualPasteNowButtonText = manualPasteBusy ? t("manualPasteBusy") : t("manualPasteNow");

  const clearToastMessageTimer = () => {
    if (toastMessageTimerRef.current !== null) {
      window.clearTimeout(toastMessageTimerRef.current);
      toastMessageTimerRef.current = null;
    }
  };

  const clearCopyReportTimer = () => {
    if (copyReportTimerRef.current !== null) {
      window.clearTimeout(copyReportTimerRef.current);
      copyReportTimerRef.current = null;
    }
  };

  const pulseCopyReportState = (state: "done" | "error", ms = 1800) => {
    clearCopyReportTimer();
    setCopyReportState(state);
    copyReportTimerRef.current = window.setTimeout(() => {
      setCopyReportState("idle");
      copyReportTimerRef.current = null;
    }, ms);
  };

  const showToastMessage = (text: string, ms = 3600) => {
    clearToastMessageTimer();
    setToastMessage(text);
    toastMessageTimerRef.current = window.setTimeout(() => {
      setToastMessage("");
      toastMessageTimerRef.current = null;
    }, ms);
  };

  const updateLargeDownloadWarning = (nextStatus: StatusValue, nextRxBytes: number) => {
    const now = Date.now();
    if (nextStatus !== "Running") {
      lastTrafficSampleRef.current = { ts: now, rx: nextRxBytes };
      heavyDownloadSinceRef.current = null;
      warningToastShownRef.current = false;
      if (downloadWarning) {
        setDownloadWarning("");
      }
      return;
    }

    const previous = lastTrafficSampleRef.current;
    lastTrafficSampleRef.current = { ts: now, rx: nextRxBytes };
    if (!previous) {
      return;
    }

    const elapsedSec = Math.max(0.001, (now - previous.ts) / 1000);
    const deltaRx = Math.max(0, nextRxBytes - previous.rx);
    const speedBytesSec = deltaRx / elapsedSec;
    const HIGH_SPEED = 3 * 1024 * 1024;
    const LOW_SPEED = 1 * 1024 * 1024;

    if (speedBytesSec >= HIGH_SPEED) {
      if (heavyDownloadSinceRef.current === null) {
        heavyDownloadSinceRef.current = now;
      }
      const activeMs = now - heavyDownloadSinceRef.current;
      if (activeMs >= 60_000) {
        const warning = t("warnDownload");
        if (downloadWarning !== warning) {
          setDownloadWarning(warning);
        }
        if (!warningToastShownRef.current) {
          warningToastShownRef.current = true;
          showWarningToast(warning);
        }
      }
      return;
    }

    if (speedBytesSec <= LOW_SPEED) {
      heavyDownloadSinceRef.current = null;
      warningToastShownRef.current = false;
      if (downloadWarning) {
        setDownloadWarning("");
      }
    }
  };

  const applyStateResult = (stateRes: StateResult, listRes?: ListProfilesResult) => {
    const nextProfiles = listRes?.profiles || profiles;
    if (listRes) {
      setProfiles(nextProfiles);
      if (nextProfiles.length === 0) {
        setShowProfileMenu(false);
      }
    }

    const currentStatus = stateRes.status || listRes?.status || "Stopped";
    setStatus(currentStatus);
    setStatusError(stateRes.error || listRes?.error || "");
    setDesktopProxyApplied(
      Boolean(stateRes.desktopProxyApplied ?? listRes?.desktopProxyApplied ?? stateRes.systemProxyApplied ?? listRes?.systemProxyApplied),
    );
    setDesktopProxyError(
      String(stateRes.desktopProxyError || listRes?.desktopProxyError || stateRes.systemProxyError || listRes?.systemProxyError || ""),
    );
    const nextSteamClientAvailable = Boolean(
      stateRes.steamClientAvailable ?? listRes?.steamClientAvailable ?? false,
    );
    const nextSteamClientProxyApplied = Boolean(
      stateRes.steamClientProxyApplied ?? listRes?.steamClientProxyApplied ?? false,
    );
    const nextSteamClientProxyError = String(
      stateRes.steamClientProxyError || listRes?.steamClientProxyError || "",
    );
    setSteamClientAvailable(nextSteamClientAvailable);
    setSteamClientProxyApplied(nextSteamClientProxyApplied);
    setSteamClientProxyError(nextSteamClientProxyError);
    setSteamProxyConfigured(
      Boolean(stateRes.steamProxyConfigured ?? listRes?.steamProxyConfigured ?? false) ||
        nextSteamClientProxyApplied,
    );
    setSteamProxyObserved(Boolean(stateRes.steamProxyObserved ?? listRes?.steamProxyObserved ?? false));
    setSteamProxyError(
      String(stateRes.steamProxyError || listRes?.steamProxyError || nextSteamClientProxyError || ""),
    );
    setSteamProxySource(String(stateRes.steamProxySource || listRes?.steamProxySource || ""));
    setLocalProxyRunning(Boolean(stateRes.localProxyRunning ?? listRes?.localProxyRunning ?? false));
    const nextTrafficRx = Number(stateRes.trafficRxBytes ?? listRes?.trafficRxBytes ?? 0);
    const nextTrafficTx = Number(stateRes.trafficTxBytes ?? listRes?.trafficTxBytes ?? 0);
    const nextUptime = Number(stateRes.uptimeSeconds ?? listRes?.uptimeSeconds ?? 0);
    const nextAutoDisable = Boolean(
      stateRes.autoDisableAfter60m ?? listRes?.autoDisableAfter60m ?? false,
    );
    const nextStartOff = Boolean(
      stateRes.startOffAfterReboot ?? listRes?.startOffAfterReboot ?? false,
    );
    const nextLanguage = normalizeLanguage(stateRes.uiLanguage ?? listRes?.uiLanguage ?? uiLanguage);
    const nextWifiSsid = String(stateRes.wifiSsid ?? listRes?.wifiSsid ?? "");
    const nextConnectionState = normalizeConnection(
      stateRes.connectionState ?? listRes?.connectionState ?? (currentStatus === "Running" ? "Checking" : "Off"),
    );
    const nextConnectionIp = String(stateRes.connectionIp ?? listRes?.connectionIp ?? "");
    const nextConnectionError = String(stateRes.connectionError ?? listRes?.connectionError ?? "");
    const nextLastApplyError = String(stateRes.lastApplyError ?? listRes?.lastApplyError ?? "");

    setAutoDisableAfter60m(nextAutoDisable);
    setStartOffAfterReboot(nextStartOff);
    if (nextLanguage !== uiLanguage) {
      setUiLanguage(nextLanguage);
    }
    setWifiSsid(nextWifiSsid);
    setLastApplyError(nextLastApplyError);
    setTrafficRxBytes(nextTrafficRx);
    setTrafficTxBytes(nextTrafficTx);
    setUptimeSeconds(nextUptime);
    setConnection(currentStatus === "Running" ? nextConnectionState : "Off");
    setConnectionIp(currentStatus === "Running" ? nextConnectionIp : "");
    updateLargeDownloadWarning(currentStatus, nextTrafficRx);
    if (currentStatus !== "Running") {
      setProxyCheckBusy(false);
      setTrafficRxBytes(0);
      setTrafficTxBytes(0);
      setUptimeSeconds(0);
      setDownloadWarning("");
      heavyDownloadSinceRef.current = null;
      warningToastShownRef.current = false;
      setProxyCheck("");
    } else if (!proxyCheckBusy && nextConnectionState === "Disconnected" && nextConnectionError) {
      setProxyCheck(nextConnectionError);
    }
    const autoDisabledReason = String(stateRes.autoDisabledReason || listRes?.autoDisabledReason || "");
    if (autoDisabledReason) {
      setErrorMessage(autoDisabledReason);
    }
    const startupNotice = String(stateRes.startupNotice || listRes?.startupNotice || "");
    if (startupNotice) {
      showToastMessage(startupNotice, 7000);
    }

    if (listRes?.activeProfileId) {
      setActiveProfileId(listRes.activeProfileId);
    } else if (stateRes.activeProfileId) {
      setActiveProfileId(stateRes.activeProfileId);
    } else if (listRes && nextProfiles.length > 0) {
      setActiveProfileId(nextProfiles[0].id);
    } else if (listRes && nextProfiles.length === 0) {
      setActiveProfileId("");
    }
    setStateLoaded(true);
  };

  const refresh = async () => {
    try {
      const [listRes, stateRes] = await Promise.all([listProfilesCall(), getStateCall()]);

      if (!listRes?.ok) {
        setErrorMessage(listRes?.error || t("errLoadProfiles"));
        return;
      }

      if (!stateRes?.ok) {
        setErrorMessage(stateRes?.error || t("errLoadStatus"));
        return;
      }
      applyStateResult(stateRes, listRes);
      setErrorMessage("");
    } catch (err) {
      setErrorMessage(errorText(err, t("errBackend")));
    }
  };

  const refreshStateOnly = async () => {
    try {
      const stateRes = await getStateCall();
      if (!stateRes?.ok) {
        setErrorMessage(stateRes?.error || t("errLoadStatus"));
        return;
      }
      applyStateResult(stateRes);
    } catch (err) {
      setErrorMessage(errorText(err, t("errBackend")));
    }
  };

  const syncSteamClientProxyState = async (payload: SteamProxySyncPayload): Promise<BackendResult> => {
    try {
      const res = await syncSteamProxyStateCall(payload);
      if (res?.ok || res?.status) {
        applyStateResult(res as StateResult);
      }
      return res;
    } catch (err) {
      return { ok: false, error: errorText(err, t("errBackend")) };
    }
  };

  const applySteamNativeProxy = async (enabled: boolean): Promise<BackendResult> => {
    const bridge = getSteamNetworkBridge();
    if (!bridge?.SetProxyInfo || !bridge.GetProxyInfo) {
      const error = t("errSteamNetworkApiUnavailable");
      const syncRes = await syncSteamClientProxyState({
        available: false,
        requestedEnabled: enabled,
        applied: false,
        proxyMode: null,
        address: "",
        port: null,
        excludeLocal: null,
        error,
        source: "SteamClient.System.Network",
      });
      return {
        ...syncRes,
        ok: false,
        error: syncRes?.error || error,
        steamClientAvailable: false,
        steamClientProxyApplied: false,
      };
    }

    let info: SteamProxyInfo | null = null;
    let applyError = "";
    try {
      setSteamProxy(bridge, enabled);
      try {
        await bridge.ForceRefresh?.();
      } catch {
        // SetProxyInfo is the source of truth; refresh is best-effort.
      }
      try {
        bridge.ForceTestConnectivity?.();
      } catch {
        // Connectivity UI refresh is best-effort.
      }

      for (let attempt = 0; attempt < 4; attempt += 1) {
        await delay(attempt === 0 ? 250 : 400);
        info = await bridge.GetProxyInfo();
        const matches = enabled ? isSteamProxyInfoApplied(info) : isSteamProxyInfoOff(info);
        if (matches) break;
      }
    } catch (err) {
      applyError = errorText(
        err,
        enabled ? t("errSteamProxyNotApplied") : t("errSteamProxyNotDisabled"),
      );
    }

    const stateMatches = enabled ? isSteamProxyInfoApplied(info) : isSteamProxyInfoOff(info);
    const finalError =
      applyError ||
      (stateMatches ? "" : enabled ? t("errSteamProxyNotApplied") : t("errSteamProxyNotDisabled"));
    const syncRes = await syncSteamClientProxyState({
      available: true,
      requestedEnabled: enabled,
      applied: enabled && stateMatches,
      proxyMode: info?.proxy_mode ?? null,
      address: info?.address || "",
      port: info?.port ?? null,
      excludeLocal: info?.exclude_local ?? null,
      error: stateMatches ? null : finalError,
      source: "SteamClient.System.Network",
    });

    return {
      ...syncRes,
      ok: stateMatches,
      error: stateMatches ? syncRes?.error : finalError,
      steamClientAvailable: true,
      steamClientProxyApplied: enabled && stateMatches,
      steamProxyApplied: enabled && stateMatches,
      steamProxyConfigured: enabled && stateMatches,
    };
  };

  const runProxyCheck = async (manual = false) => {
    try {
      if (manual) {
        setProxyCheckBusy(true);
        setProxyCheck(t("checkInProgress"));
      }
      const res = await testProxyCall();
      if (!res?.ok) {
        setProxyCheck(res?.message || res?.error || t("errProxyCheck"));
        await refreshStateOnly();
        return;
      }
      if (res.message) {
        setProxyCheck(res.message);
        await refreshStateOnly();
        return;
      }
      const mode = res.mode === "proxy" ? "proxy" : "direct";
      if (mode === "proxy") {
        if (res.steamClientProxyApplied || res.steamProxyObserved) {
          setProxyCheck(res.ip ? `${t("trafficViaProxy")}: ${res.ip}` : t("trafficViaProxy"));
        } else if (res.steamProxyConfigured) {
          setProxyCheck(t("steamProxyConfiguredOnly"));
        } else {
          setProxyCheck(t("steamProxyNotApplied"));
        }
      } else {
        setProxyCheck(res.ip ? `${t("trafficDirect")}: ${res.ip}` : t("trafficDirect"));
      }
      await refreshStateOnly();
    } catch (err) {
      setProxyCheck(errorText(err, t("errProxyCheck")));
      await refreshStateOnly();
    } finally {
      if (manual) {
        setProxyCheckBusy(false);
      }
    }
  };

  useEffect(() => {
    void refresh();
    if (showSettings || showProfileMenu || showLanguageMenu) {
      return;
    }

    const interval = window.setInterval(() => {
      void refreshStateOnly();
    }, 10000);

    return () => window.clearInterval(interval);
  }, [showSettings, showProfileMenu, showLanguageMenu]);

  useEffect(() => {
    if (!stateLoaded || status === "Starting" || steamProxyReconcileRef.current) {
      return;
    }
    steamProxyReconcileRef.current = true;
    void (async () => {
      const shouldEnable = status === "Running";
      const res = await applySteamNativeProxy(shouldEnable);
      if (!res?.ok) {
        setErrorMessage(
          res?.error || (shouldEnable ? t("errSteamProxyNotApplied") : t("errSteamProxyNotDisabled")),
        );
      }
      await refreshStateOnly();
    })();
  }, [stateLoaded, status]);

  useEffect(() => {
    const previous = previousStatusRef.current;
    previousStatusRef.current = status;
    if (!stateLoaded || previous !== "Running" || status === "Running" || status === "Starting") {
      return;
    }
    void applySteamNativeProxy(false);
  }, [stateLoaded, status]);

  useEffect(() => {
    if (showSettings) {
      return;
    }
    setShowManualPasteAssist(false);
    setManualPasteBusy(false);
  }, [showSettings]);

  useEffect(() => {
    if (status !== "Running") {
      setUptimeSeconds(0);
      return;
    }

    const interval = window.setInterval(() => {
      setUptimeSeconds((prev) => prev + 1);
    }, 1000);

    return () => window.clearInterval(interval);
  }, [status, activeProfileId]);

  const resetScrollToTop = () => {
    const root = rootRef.current;
    if (!root) return;

    let node: HTMLElement | null = root;
    for (let i = 0; i < 10 && node; i += 1) {
      if (node.scrollHeight > node.clientHeight + 4) {
        node.scrollTop = 0;
      }
      node = node.parentElement;
    }
  };

  useEffect(() => {
    const timer = window.setTimeout(() => {
      resetScrollToTop();
    }, 0);
    return () => window.clearTimeout(timer);
  }, [showSettings, showProfileMenu]);

  useEffect(() => {
    if (!showSettings) {
      return;
    }
    const timers = [0, 100, 300].map((ms) =>
      window.setTimeout(() => {
        resetScrollToTop();
      }, ms),
    );
    return () => {
      timers.forEach((timer) => window.clearTimeout(timer));
    };
  }, [showSettings]);

  useEffect(() => {
    setCopyReportState("idle");
  }, [settingsReport]);

  useEffect(() => {
    if (!showProfileMenu) {
      return;
    }

    const onPointerDown = (event: PointerEvent) => {
      const target = event.target as Node | null;
      if (target && profilePickerRef.current?.contains(target)) {
        return;
      }
      setShowProfileMenu(false);
    };

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setShowProfileMenu(false);
      }
    };

    window.addEventListener("pointerdown", onPointerDown);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("pointerdown", onPointerDown);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [showProfileMenu]);

  useEffect(() => {
    if (!showLanguageMenu) {
      return;
    }

    const onPointerDown = (event: PointerEvent) => {
      const target = event.target as Node | null;
      if (target && languagePickerRef.current?.contains(target)) {
        return;
      }
      setShowLanguageMenu(false);
    };

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setShowLanguageMenu(false);
      }
    };

    window.addEventListener("pointerdown", onPointerDown);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("pointerdown", onPointerDown);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [showLanguageMenu]);

  useEffect(
    () => () => {
      clearAddProfileStateTimer();
      clearWarningToastTimer();
      clearToastMessageTimer();
      clearCopyReportTimer();
    },
    [],
  );

  const setActiveProfile = async (id: string) => {
    if (switchingProfile) {
      return;
    }

    if (id === activeProfileId) {
      setShowProfileMenu(false);
      return;
    }

    try {
      setSwitchingProfile(true);
      setShowProfileMenu(false);
      const previousProfileId = activeProfileId;
      const wasRunning = status === "Running" || status === "Starting";

      if (wasRunning) {
        setStatus("Starting");
        setConnection("Checking");
        setProxyCheck(t("profileSwitching"));

        await applySteamNativeProxy(false);
        const stopRes = await setEnabledCall(false);
        if (!stopRes?.ok) {
          setErrorMessage(stopRes?.error || t("errDisconnectBeforeSwitch"));
          await refresh();
          return;
        }
      }

      setActiveProfileId(id);
      const res = await setActiveProfileCall(id);
      if (!res?.ok) {
        setErrorMessage(res?.error || t("errSelectProfile"));
        if (wasRunning) {
          const restoreRes = await setEnabledCall(true, previousProfileId || undefined);
          if (restoreRes?.ok) {
            await applySteamNativeProxy(true);
          }
        }
        await refresh();
        return;
      }

      if (wasRunning) {
        const startRes = await setEnabledCall(true, id);
        if (!startRes?.ok) {
          setErrorMessage(startRes?.error || t("errReconnectProfile"));
          await refresh();
          return;
        }
        const steamRes = await applySteamNativeProxy(true);
        if (!steamRes?.ok) {
          setErrorMessage(steamRes?.error || t("errSteamProxyNotApplied"));
          await refresh();
          return;
        }
      }

      setErrorMessage("");
      showToastMessage(t("toastProfileSwitched"));
      await refresh();
    } catch (err) {
      setErrorMessage(errorText(err, t("errBackend")));
      await refresh();
    } finally {
      setSwitchingProfile(false);
    }
  };

  const toggleProxy = async (enabled: boolean) => {
    try {
      if (enabled) {
        setStatus("Starting");
        setConnection("Checking");
      } else {
        setConnection("Off");
        setConnectionIp("");
        setUptimeSeconds(0);
      }

      if (!enabled) {
        await applySteamNativeProxy(false);
      }

      const res = enabled
        ? await setEnabledCall(true, activeProfileId || undefined)
        : await setEnabledCall(false);

      if (!res?.ok) {
        setErrorMessage(res?.error || t("errToggleProxy"));
        await refresh();
        return;
      }

      if (enabled) {
        const steamRes = await applySteamNativeProxy(true);
        if (!steamRes?.ok) {
          setErrorMessage(steamRes?.error || t("errSteamProxyNotApplied"));
          await refresh();
          return;
        }
      } else {
        const steamRes = await applySteamNativeProxy(false);
        if (!steamRes?.ok) {
          setErrorMessage(steamRes?.error || t("errSteamProxyNotDisabled"));
          await refresh();
          return;
        }
      }

      if (enabled && (res.warning || res.lastApplyError)) {
        setErrorMessage(res.warning || res.lastApplyError || t("errToggleProxy"));
      } else {
        setErrorMessage("");
      }
      await refresh();
    } catch (err) {
      setErrorMessage(errorText(err, t("errBackend")));
      await refresh();
    }
  };

  const toggleAutoDisableAfter60m = async (enabled: boolean) => {
    try {
      const res = await setAutoDisableAfter60mCall(Boolean(enabled));
      if (!res?.ok) {
        setErrorMessage(res?.error || t("errAutoDisable"));
        await refresh();
        return;
      }
      setAutoDisableAfter60m(Boolean(res.autoDisableAfter60m ?? enabled));
      setErrorMessage("");
      showToastMessage(t("toastSettingSaved"));
      await refresh();
    } catch (err) {
      setErrorMessage(errorText(err, t("errBackend")));
      await refresh();
    }
  };

  const toggleStartOffAfterReboot = async (enabled: boolean) => {
    try {
      const res = await setStartOffAfterRebootCall(Boolean(enabled));
      if (!res?.ok) {
        setErrorMessage(res?.error || t("errStartOff"));
        await refresh();
        return;
      }
      setStartOffAfterReboot(Boolean(res.startOffAfterReboot ?? enabled));
      setErrorMessage("");
      showToastMessage(t("toastSettingSaved"));
      await refresh();
    } catch (err) {
      setErrorMessage(errorText(err, t("errBackend")));
      await refresh();
    }
  };

  const formatBytes = (value: number): string => {
    const bytes = Number.isFinite(value) ? Math.max(0, value) : 0;
    if (bytes < 1024) return `${bytes} B`;
    const kb = bytes / 1024;
    if (kb < 1024) return `${kb.toFixed(1)} KB`;
    const mb = kb / 1024;
    if (mb < 1024) return `${mb.toFixed(1)} MB`;
    const gb = mb / 1024;
    return `${gb.toFixed(2)} GB`;
  };

  const formatDuration = (seconds: number): string => {
    const safe = Number.isFinite(seconds) ? Math.max(0, Math.floor(seconds)) : 0;
    const hours = Math.floor(safe / 3600);
    const minutes = Math.floor((safe % 3600) / 60);
    const secs = safe % 60;
    return `${String(hours).padStart(2, "0")}:${String(minutes).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
  };

  const connectionColor =
    connection === "Connected"
      ? "#4ad66d"
      : connection === "Checking"
        ? "#f6c453"
        : connection === "Disconnected"
          ? "#ff6b6b"
          : "#bfc7d5";

  const connectionText =
    connection === "Connected"
      ? t("connConnected")
      : connection === "Checking"
        ? t("connChecking")
        : t("connDisconnected");

  const proxyStatusPrimary =
    status === "Running"
      ? connection === "Connected"
        ? t("connConnected")
        : connection === "Checking"
          ? t("connChecking")
          : connection === "Disconnected"
            ? t("connDisconnected")
            : t("statusRunning")
      : statusLabel(status);

  const showProxyUptime = status === "Running";
  const proxyStatusSecondary = `${t("uptime")}: ${formatDuration(uptimeSeconds)}`;

  const proxyToggleDescription = (
    <div style={proxyDescriptionWrapStyle}>
      <div style={{ ...proxyDescriptionLineStyle, color: connectionColor }}>{proxyStatusPrimary}</div>
      {showProxyUptime ? <div style={proxyDescriptionLineStyle}>{proxyStatusSecondary}</div> : null}
    </div>
  );

  const extractVlessFromText = (raw: string): string => {
    const source = (raw || "").trim();
    if (!source) return "";
    const match = source.match(/vless:\/\/[^\s<>'"`]+/i);
    if (!match?.[0]) return source;
    return match[0].replace(/[.,;!?)\]}>\"'`»“”‘’]+$/g, "");
  };

  const focusRenameInput = (profileId: string): boolean => {
    const input = renameInputRefs.current[profileId];
    if (!input) {
      return false;
    }
    try {
      input.scrollIntoView({ block: "center", inline: "nearest" });
    } catch {
      // no-op
    }
    try {
      input.dispatchEvent(new PointerEvent("pointerdown", { bubbles: true }));
      input.dispatchEvent(new PointerEvent("pointerup", { bubbles: true }));
      input.dispatchEvent(new MouseEvent("mousedown", { bubbles: true }));
      input.dispatchEvent(new MouseEvent("mouseup", { bubbles: true }));
      input.dispatchEvent(new MouseEvent("click", { bubbles: true }));
    } catch {
      // no-op
    }
    input.focus();
    input.select();
    window.setTimeout(() => {
      input.focus();
      input.select();
    }, 0);
    return true;
  };

  const tryOpenSteamKeyboard = (initialValue: string) => {
    const steam = (window as unknown as {
      SteamClient?: {
        Input?: {
          ShowGamepadTextInput?: (...args: unknown[]) => unknown;
          ShowFloatingGamepadTextInput?: (...args: unknown[]) => unknown;
        };
        UI?: {
          ShowGamepadTextInput?: (...args: unknown[]) => unknown;
          ShowVirtualKeyboard?: (...args: unknown[]) => unknown;
        };
        GamepadTextInput?: {
          ShowGamepadTextInput?: (...args: unknown[]) => unknown;
        };
      };
    }).SteamClient;

    if (!steam) return;

    const calls: Array<() => unknown> = [
      () => steam.Input?.ShowGamepadTextInput?.(0, 0, t("renamePlaceholder"), 128, initialValue || ""),
      () => steam.GamepadTextInput?.ShowGamepadTextInput?.(0, 0, t("renamePlaceholder"), 128, initialValue || ""),
      () => steam.UI?.ShowGamepadTextInput?.(0, 0, t("renamePlaceholder"), 128, initialValue || ""),
      () => (steam.Input as unknown as { ShowTextInput?: (...args: unknown[]) => unknown })?.ShowTextInput?.(0, 0, t("renamePlaceholder"), 128, initialValue || ""),
      () => (steam.Input as unknown as { StartTextInput?: (...args: unknown[]) => unknown })?.StartTextInput?.(),
      () => (steam.GamepadTextInput as unknown as { StartTextInput?: (...args: unknown[]) => unknown })?.StartTextInput?.(),
      () => (steam.UI as unknown as { ShowTextInput?: (...args: unknown[]) => unknown })?.ShowTextInput?.(t("renamePlaceholder"), initialValue || ""),
      () => (steam as unknown as { System?: { ShowVirtualKeyboard?: (...args: unknown[]) => unknown } }).System?.ShowVirtualKeyboard?.(),
      () => steam.Input?.ShowFloatingGamepadTextInput?.(0, 0, 0, 0),
      () => steam.UI?.ShowVirtualKeyboard?.(),
    ];

    for (const call of calls) {
      try {
        const result = call();
        if (result !== false) {
          return;
        }
      } catch {
        // Try next known signature.
      }
    }
  };

  const tryPasteViaInputFallback = async (): Promise<string> => {
    const input = uriInputRef.current;
    if (!input) {
      return "";
    }
    const before = (input.value || uriInput || "").trim();
    try {
      input.scrollIntoView({ block: "center", inline: "nearest" });
    } catch {
      // no-op
    }
    input.focus();
    input.select();
    tryOpenSteamKeyboard(before);
    window.setTimeout(() => {
      try {
        const rect = input.getBoundingClientRect();
        const x = rect.left + Math.max(14, rect.width / 2);
        const y = rect.top + Math.max(12, rect.height / 2);
        input.dispatchEvent(new MouseEvent("mousedown", { bubbles: true, cancelable: true, clientX: x, clientY: y }));
        input.dispatchEvent(new MouseEvent("mouseup", { bubbles: true, cancelable: true, clientX: x, clientY: y }));
        input.dispatchEvent(new MouseEvent("contextmenu", { bubbles: true, cancelable: true, clientX: x, clientY: y, button: 2 }));
      } catch {
        // no-op
      }
    }, 40);
    try {
      document.execCommand("paste");
    } catch {
      // no-op
    }
    await new Promise<void>((resolve) => {
      window.setTimeout(() => resolve(), 160);
    });
    const after = (input.value || "").trim();
    if (after && after !== before) {
      return after;
    }
    return "";
  };

  const openManualPasteAssist = () => {
    setShowManualPasteAssist(true);
    window.setTimeout(() => {
      const input = uriInputRef.current;
      if (!input) return;
      try {
        input.scrollIntoView({ block: "center", inline: "nearest" });
      } catch {
        // no-op
      }
      input.focus();
      input.select();
      tryOpenSteamKeyboard(input.value || uriInput || "");
    }, 0);
  };

  const pasteNowFromAssist = async () => {
    if (settingsBusy || manualPasteBusy) return;
    setManualPasteBusy(true);
    try {
      const text = await tryPasteViaInputFallback();
      if (!text?.trim()) {
        setErrorMessage(t("errClipboardManualPaste"));
        showToastMessage(t("toastManualPasteMenu"));
        openManualPasteAssist();
        return;
      }
      setUriInput(extractVlessFromText(text));
      setShowManualPasteAssist(false);
      setErrorMessage("");
      showToastMessage(t("toastPasted"));
    } catch (err) {
      setErrorMessage(errorText(err, t("errClipboardRead")));
    } finally {
      setManualPasteBusy(false);
    }
  };

  const addProfile = async () => {
    const rawInput = uriInput.trim();
    if (!rawInput) {
      setAddProfileState("error");
      setErrorMessage(t("errPasteFirst"));
      scheduleAddProfileStateReset();
      return;
    }

    clearAddProfileStateTimer();
    setAddProfileState("loading");

    try {
      const res = await addProfileCall(rawInput);
      if (!res?.ok) {
        setAddProfileState("error");
        setErrorMessage(res?.error || t("errAddProfile"));
        scheduleAddProfileStateReset();
        return;
      }

      setUriInput("");
      setShowManualPasteAssist(false);
      await refresh();
      setErrorMessage("");
      showToastMessage(t("toastProfileAdded"));
      setAddProfileState("success");
      scheduleAddProfileStateReset();
    } catch (err) {
      setAddProfileState("error");
      setErrorMessage(errorText(err, t("errBackend")));
      scheduleAddProfileStateReset();
    }
  };

  const renameProfile = async (id: string) => {
    const current = profiles.find((profile) => profile.id === id);
    const rawName = renameMap[id] ?? current?.name ?? "";
    const name = rawName.trim();
    const currentName = (current?.name ?? "").trim();

    focusRenameInput(id);
    window.setTimeout(() => {
      tryOpenSteamKeyboard(rawName);
    }, 10);

    if (!name) {
      setErrorMessage(t("errEmptyName"));
      return;
    }
    if (name === currentName) {
      return;
    }

    try {
      const res = await renameProfileCall(id, name);
      if (!res?.ok) {
        setErrorMessage(res?.error || t("errRename"));
        return;
      }

      setErrorMessage("");
      showToastMessage(t("toastRenamed"));
      await refresh();
    } catch (err) {
      setErrorMessage(errorText(err, t("errBackend")));
    }
  };

  const deleteProfile = async (id: string) => {
    try {
      const res = await deleteProfileCall(id);
      if (!res?.ok) {
        setErrorMessage(res?.error || t("errDelete"));
        return;
      }

      setErrorMessage("");
      showToastMessage(t("toastDeleted"));
      await refresh();
    } catch (err) {
      setErrorMessage(errorText(err, t("errBackend")));
    }
  };

  const runDiagnostics = async () => {
    if (settingsBusy) return;
    setSettingsAction("diagnostics");
    try {
      const res = await diagnoseNetworkCall();
      if (!res?.ok) {
        setErrorMessage(res?.error || t("errDiagnostics"));
        return;
      }
      setErrorMessage("");
      setSettingsReport(res.report || t("diagEmpty"));
      showToastMessage(t("toastDiagnostics"));
      window.setTimeout(() => {
        settingsReportRef.current?.scrollIntoView({ block: "nearest" });
      }, 0);
    } catch (err) {
      setErrorMessage(errorText(err, t("errBackend")));
    } finally {
      setSettingsAction("idle");
    }
  };

  const copySettingsReport = async () => {
    const text = settingsReport.trim();
    if (!text) {
      setErrorMessage(t("errRunDiagnosticsFirst"));
      pulseCopyReportState("error");
      return;
    }

    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(text);
        setErrorMessage("");
        showToastMessage(t("toastCopied"));
        pulseCopyReportState("done");
        return;
      }
    } catch {
      // Fallback below.
    }

    try {
      const area = document.createElement("textarea");
      area.value = text;
      area.style.position = "fixed";
      area.style.opacity = "0";
      document.body.appendChild(area);
      area.focus();
      area.select();
      const ok = document.execCommand("copy");
      document.body.removeChild(area);
      if (ok) {
        setErrorMessage("");
        showToastMessage(t("toastCopied"));
        pulseCopyReportState("done");
      } else {
        setErrorMessage(t("errCopy"));
        showToastMessage(t("errCopy"));
        pulseCopyReportState("error");
      }
    } catch {
      setErrorMessage(t("errCopy"));
      showToastMessage(t("errCopy"));
      pulseCopyReportState("error");
    }
  };

  const refreshSteamNetwork = async () => {
    if (settingsBusy) return;
    setSettingsAction("refresh");
    try {
      const shouldEnableSteamProxy = status === "Running" || status === "Starting";
      const steamRes = await applySteamNativeProxy(shouldEnableSteamProxy);
      if (!steamRes?.ok) {
        setErrorMessage(
          steamRes?.error ||
            (shouldEnableSteamProxy ? t("errSteamProxyNotApplied") : t("errSteamProxyNotDisabled")),
        );
        return;
      }
      const res = await refreshSteamNetworkCall();
      if (!res?.ok) {
        setErrorMessage(res?.error || t("errRefreshSteam"));
        return;
      }
      setErrorMessage("");
      setSettingsReport(res.report || t("toastRefreshSteam"));
      showToastMessage(t("toastRefreshSteam"));
      window.setTimeout(() => {
        settingsReportRef.current?.scrollIntoView({ block: "nearest" });
      }, 0);
      await refresh();
    } catch (err) {
      setErrorMessage(errorText(err, t("errBackend")));
    } finally {
      setSettingsAction("idle");
    }
  };

  const emergencyResetNetwork = async () => {
    if (settingsBusy) return;
    setSettingsAction("reset");
    try {
      await applySteamNativeProxy(false);
      const res = await emergencyResetCall();
      if (!res?.ok) {
        setErrorMessage(res?.error || t("errReset"));
        return;
      }
      const steamRes = await applySteamNativeProxy(false);
      if (!steamRes?.ok) {
        setErrorMessage(steamRes?.error || t("errSteamProxyNotDisabled"));
        return;
      }
      setErrorMessage("");
      setSettingsReport(res.report || t("toastReset"));
      showToastMessage(t("toastReset"));
      window.setTimeout(() => {
        settingsReportRef.current?.scrollIntoView({ block: "nearest" });
      }, 0);
      setProxyCheck("");
      setConnection("Off");
      setConnectionIp("");
      setUptimeSeconds(0);
      await refresh();
    } catch (err) {
      setErrorMessage(errorText(err, t("errBackend")));
    } finally {
      setSettingsAction("idle");
    }
  };

  const pasteFromClipboard = async () => {
    try {
      let text = "";
      if (navigator.clipboard?.readText) {
        try {
          text = await navigator.clipboard.readText();
        } catch {
          text = "";
        }
      }

      if (!text?.trim()) {
        const backend = await readClipboardTextCall();
        if (backend?.ok && backend.text?.trim()) {
          text = backend.text;
        }
      }

      if (!text?.trim()) {
        const loaderClipboard = (window as unknown as {
          DeckyPluginLoader?: { clipboard?: { readText?: () => Promise<string> } };
        }).DeckyPluginLoader?.clipboard;
        if (loaderClipboard?.readText) {
          try {
            text = await loaderClipboard.readText();
          } catch {
            text = "";
          }
        }
      }

      if (!text?.trim()) {
        text = await tryPasteViaInputFallback();
      }

      if (!text?.trim()) {
        setErrorMessage(t("errClipboardManualPaste"));
        showToastMessage(t("toastManualPasteMenu"));
        openManualPasteAssist();
        return;
      }
      setUriInput(extractVlessFromText(text));
      setShowManualPasteAssist(false);
      setErrorMessage("");
      showToastMessage(t("toastPasted"));
    } catch (err) {
      setErrorMessage(errorText(err, t("errClipboardRead")));
    }
  };

  const clearUriInput = () => {
    setUriInput("");
    setShowManualPasteAssist(false);
    setErrorMessage("");
    showToastMessage(t("toastCleared"));
  };

  const changeUiLanguage = async (language: UiLanguage) => {
    try {
      if (language === uiLanguage) {
        return;
      }
      const res = await setUiLanguageCall(language);
      if (!res?.ok) {
        setErrorMessage(res?.error || t("languageSaveError"));
        return;
      }
      const nextLanguage = normalizeLanguage(res.uiLanguage ?? language);
      setUiLanguage(nextLanguage);
      setErrorMessage("");
      const nextDict = I18N[nextLanguage] || I18N.ru;
      showToastMessage(nextDict.languageSaved || I18N.ru.languageSaved);
    } catch (err) {
      setErrorMessage(errorText(err, t("languageSaveError")));
    }
  };

  const warningToastOverlay = warningToastText ? (
    <div
      style={{
        ...warningToastWrapStyle,
        opacity: warningToastVisible ? 1 : 0,
        transform: warningToastVisible ? "translateY(0)" : "translateY(-22px)",
      }}
    >
      <div style={warningToastCardStyle}>{warningToastText}</div>
    </div>
  ) : null;

  if (showSettings) {
    return (
      <div ref={rootRef} style={pageRootStyle}>
        {warningToastOverlay}
        <div style={appHeaderStyle}>
          <div style={appHeaderIconBoxStyle}>
            <TruffleIcon />
          </div>
          <div style={appHeaderTextWrapStyle}>
            <div style={appHeaderTitleStyle}>Truffle Proxy</div>
            <div style={appHeaderSubtitleStyle}>{t("networkManager")}</div>
          </div>
        </div>
        <PanelSection title={t("settings")}>
          <PanelSectionRow>
            <div style={sectionWidthWrap}>
              <input
                type="text"
                ref={uriInputRef}
                style={inputStyle}
                placeholder={t("pasteVless")}
                value={uriInput}
                onChange={(e) => {
                  setUriInput(e.currentTarget.value);
                  if (e.currentTarget.value.trim()) {
                    setShowManualPasteAssist(false);
                  }
                  if (addProfileState !== "loading") {
                    setAddProfileState("idle");
                  }
                }}
              />
            </div>
          </PanelSectionRow>

          <PanelSectionRow>
            <div style={sectionWidthWrap}>
              <div style={addButtonRow}>
                <DialogButton style={fullButton} disabled={addProfileState === "loading" || settingsBusy} onClick={addProfile}>
                  {addProfileButtonText}
                </DialogButton>
              </div>
            </div>
          </PanelSectionRow>

          <PanelSectionRow>
            <div style={sectionWidthWrap}>
              {profiles.length === 0 ? (
                <div style={leftText}>{t("noProfiles")}</div>
              ) : (
                <div style={profileManageStackStyle}>
                  {profiles.map((profile, index) => (
                    <div key={profile.id} style={profileManageRowStyle}>
                      <div style={profileManageNameStyle}>
                        {index + 1}. {profile.name}
                      </div>
                      <DialogButton
                        style={profileDeleteButtonStyle}
                        onClick={() => deleteProfile(profile.id)}
                        disabled={settingsBusy}
                      >
                        {t("deleteBtn")}
                      </DialogButton>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </PanelSectionRow>

          <PanelSectionRow>
            <ToggleField
              label={t("autoDisableLabel")}
              description={
                autoDisableAfter60m
                  ? t("autoDisableOn")
                  : t("autoDisableOff")
              }
              checked={autoDisableAfter60m}
              disabled={settingsBusy}
              onChange={(value: boolean) => {
                void toggleAutoDisableAfter60m(Boolean(value));
              }}
            />
          </PanelSectionRow>

          <PanelSectionRow>
            <ToggleField
              label={t("startOffLabel")}
              description={
                startOffAfterReboot
                  ? t("startOffOn")
                  : t("startOffOff")
              }
              checked={startOffAfterReboot}
              disabled={settingsBusy}
              onChange={(value: boolean) => {
                void toggleStartOffAfterReboot(Boolean(value));
              }}
            />
          </PanelSectionRow>

          <PanelSectionRow>
            <div
              style={{
                ...rowWrap,
                marginTop: 6,
                paddingTop: 10,
                borderTop: "1px solid rgba(255,255,255,0.12)",
              }}
            >
              <DialogButton style={fullButton} onClick={emergencyResetNetwork} disabled={settingsBusy}>
                {emergencyResetButtonText}
              </DialogButton>
              <DialogButton style={fullButton} onClick={refreshSteamNetwork} disabled={settingsBusy}>
                {refreshSteamButtonText}
              </DialogButton>
              <DialogButton style={fullButton} onClick={runDiagnostics} disabled={settingsBusy}>
                {diagnosticsButtonText}
              </DialogButton>
            </div>
          </PanelSectionRow>

          {settingsBusy ? (
            <PanelSectionRow>
              <div style={leftText}>{settingsActionText}</div>
            </PanelSectionRow>
          ) : null}

          {settingsReport ? (
            <PanelSectionRow>
              <div ref={settingsReportRef} style={rowWrap}>
                <div style={settingsReportStyle}>{settingsReport}</div>
                <DialogButton style={fullButton} onClick={copySettingsReport}>
                  {copyReportButtonText}
                </DialogButton>
              </div>
            </PanelSectionRow>
          ) : null}

          <PanelSectionRow>
            <div style={{ ...rowWrap, marginTop: 8, paddingTop: 10, borderTop: "1px solid rgba(255,255,255,0.12)" }}>
              <div style={leftStrongText}>{t("language")}</div>
              <div style={profilePickerWrap} ref={languagePickerRef}>
                <DialogButton
                  style={profilePickerButton}
                  disabled={settingsBusy}
                  onClick={() => setShowLanguageMenu((v) => !v)}
                >
                  <span style={profilePickerLabel}>{activeLanguage.flag} {activeLanguage.label}</span>
                  <span>{showLanguageMenu ? "▲" : "▼"}</span>
                </DialogButton>
                {showLanguageMenu ? (
                  <div style={dropdownMenuStyle}>
                    {LANGUAGE_OPTIONS.map((option) => (
                      <DialogButton
                        key={option.id}
                        style={option.id === uiLanguage ? profileMenuItemActive : fullButton}
                        disabled={settingsBusy}
                        onClick={() => {
                          setShowLanguageMenu(false);
                          void changeUiLanguage(option.id);
                        }}
                      >
                        {option.flag} {option.label}
                      </DialogButton>
                    ))}
                  </div>
                ) : null}
              </div>
            </div>
          </PanelSectionRow>

          {errorMessage ? (
            <PanelSectionRow>
              <div style={leftText}>{errorMessage}</div>
            </PanelSectionRow>
          ) : null}
          {toastMessage ? (
            <PanelSectionRow>
              <div style={toastTextStyle}>{toastMessage}</div>
            </PanelSectionRow>
          ) : null}
        </PanelSection>
      </div>
    );
  }

  return (
    <div ref={rootRef} style={pageRootStyle}>
      {warningToastOverlay}
      <div style={appHeaderStyle}>
        <div style={appHeaderIconBoxStyle}>
          <TruffleIcon />
        </div>
        <div style={appHeaderTextWrapStyle}>
          <div style={appHeaderTitleStyle}>Truffle Proxy</div>
          <div style={appHeaderSubtitleStyle}>{t("networkManager")}</div>
        </div>
      </div>
      <PanelSection>
        <PanelSectionRow>
          <ToggleField
            label={t("proxy")}
            description={proxyToggleDescription}
            checked={status === "Running" || status === "Starting"}
            disabled={!profiles.length || status === "Starting" || switchingProfile || settingsBusy}
            onChange={(value: boolean) => {
              void toggleProxy(Boolean(value));
            }}
          />
        </PanelSectionRow>

        <PanelSectionRow>
          <div style={sectionWidthWrap}>
            <div style={profilePickerWrap} ref={profilePickerRef}>
              <DialogButton
                style={profilePickerButton}
                disabled={!profiles.length || status === "Starting" || switchingProfile || settingsBusy}
                onClick={() => setShowProfileMenu((v) => !v)}
              >
                <span style={profilePickerLabel} title={activeProfile?.name || t("noProfiles")}>
                  {activeProfile?.name || t("noProfiles")}
                </span>
                <span>{showProfileMenu ? "▲" : "▼"}</span>
              </DialogButton>
              {showProfileMenu ? (
                <div style={profileMenuStyle}>
                  {profiles.map((profile) => (
                    <DialogButton
                      key={profile.id}
                      style={profile.id === activeProfileId ? profileMenuItemActive : fullButton}
                      disabled={switchingProfile}
                      onClick={() => {
                        void setActiveProfile(profile.id);
                      }}
                    >
                      {profile.name}
                    </DialogButton>
                  ))}
                </div>
              ) : null}
            </div>
          </div>
        </PanelSectionRow>

        {downloadWarning ? (
          <PanelSectionRow>
            <div style={sectionWidthWrap}>
              <div style={warningTextStyle}>{downloadWarning}</div>
            </div>
          </PanelSectionRow>
        ) : null}
        <PanelSectionRow>
          <div style={sectionWidthWrap}>
            <div style={infoCardStyle}>
              {connectionIp ? (
                <div style={infoRowStyle}>
                  <div style={infoKeyStyle}>{t("proxyIp")}</div>
                  <div style={infoValueStyle}>{connectionIp}</div>
                </div>
              ) : null}
              {activeProfile ? (
                <div style={infoRowStyle}>
                  <div style={infoKeyStyle}>{t("profile")}</div>
                  <div style={infoValueStyle}>{activeProfile.name}</div>
                </div>
              ) : null}
              <div style={infoRowStyle}>
                <div style={infoKeyStyle}>{t("steamRoute")}</div>
                <div style={infoValueStyle}>
                  {steamClientProxyApplied || steamProxyObserved
                    ? t("steamRouteConfirmed")
                    : t("steamRoutePending")}
                </div>
              </div>
              <div style={infoRowStyle}>
                <div style={infoKeyStyle}>{t("wifi")}</div>
                <div style={infoValueStyle}>{wifiSsid || "-"}</div>
              </div>
            </div>
          </div>
        </PanelSectionRow>
        <PanelSectionRow>
          <div style={sectionWidthWrap}>
            <div style={trafficTilesGridStyle}>
              <div style={trafficTileStyle}>
                <div style={trafficTileLabelStyle}>{t("trafficIn")}</div>
                <div style={trafficTileValueStyle}>{formatBytes(trafficRxBytes)}</div>
              </div>
              <div style={trafficTileStyle}>
                <div style={trafficTileLabelStyle}>{t("trafficOut")}</div>
                <div style={trafficTileValueStyle}>{formatBytes(trafficTxBytes)}</div>
              </div>
            </div>
          </div>
        </PanelSectionRow>
      {statusError ? (
        <PanelSectionRow>
          <div style={sectionWidthWrap}>
            <div style={leftText}>{t("error")}: {statusError}</div>
          </div>
        </PanelSectionRow>
      ) : null}
      {proxyCheck ? (
        <PanelSectionRow>
          <div style={sectionWidthWrap}>
            <div style={leftText}>{proxyCheck}</div>
          </div>
        </PanelSectionRow>
      ) : null}
      <PanelSectionRow>
        <div style={sectionWidthWrap}>
          <DialogButton
            style={actionButtonStyle}
            onClick={() => {
              void runProxyCheck(true);
            }}
            disabled={settingsBusy || proxyCheckBusy}
          >
            {checkProxyButtonText}
          </DialogButton>
        </div>
      </PanelSectionRow>
        <PanelSectionRow>
          <div style={sectionWidthWrap}>
            <DialogButton
              style={actionButtonStyle}
              disabled={settingsBusy}
              onClick={() => {
                setShowProfileMenu(false);
                setShowLanguageMenu(false);
                setShowSettings(true);
              }}
            >
              {t("settings")}
            </DialogButton>
          </div>
        </PanelSectionRow>
        <PanelSectionRow>
          <div style={versionTextStyle}>{t("version")}: {PLUGIN_VERSION}</div>
        </PanelSectionRow>
        
        {errorMessage ? (
          <PanelSectionRow>
            <div style={leftText}>{errorMessage}</div>
          </PanelSectionRow>
        ) : null}
        {toastMessage ? (
          <PanelSectionRow>
            <div style={toastTextStyle}>{toastMessage}</div>
          </PanelSectionRow>
        ) : null}
      </PanelSection>
    </div>
  );
}

async function restoreSteamProxy(): Promise<void> {
  const bridge = getSteamNetworkBridge();
  if (!bridge?.SetProxyInfo || !bridge.GetProxyInfo) return;
  setSteamProxy(bridge, true);
  await delay(500);
  const info = await bridge.GetProxyInfo();
  const applied = isSteamProxyInfoApplied(info);
  await syncSteamProxyStateCall({
    available: true,
    requestedEnabled: true,
    applied,
    proxyMode: info?.proxy_mode ?? null,
    address: info?.address || "",
    port: info?.port ?? null,
    excludeLocal: info?.exclude_local ?? null,
    error: null,
    source: "SteamClient.System.Network",
  });
}

export default definePlugin(() => {
  let unloaded = false;
  void reconcileSteamProxyOnLoad({
    bridge: getSteamNetworkBridge(),
    getState: getProxyStatusCall,
    apply: restoreSteamProxy,
    wait: () => delay(2000),
    isCancelled: () => unloaded,
  });

  return {
    name: "Truffle Proxy",
    icon: <TruffleIcon />,
    content: <PluginContent />,
    titleView: <div className="Title">Truffle Proxy</div>,
    onDismount() {
      unloaded = true;
      // Otherwise Steam keeps using a local port that nobody serves after removal.
      void clearOwnSteamProxy(getSteamNetworkBridge());
    },
  };
});
