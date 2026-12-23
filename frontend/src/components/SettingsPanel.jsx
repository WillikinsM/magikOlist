import { useState, useEffect } from 'preact/hooks';
import { api } from '../utils/api';
import { getLocalItem, setLocalItem, clearAllLocalData } from '../utils/storage';
import { ConfirmModal } from './ConfirmModal';
import { GeminiKeyModal } from './GeminiKeyModal';

const ROTATION_DAYS = [
  { value: 'daily', label: 'Every day' },
  { value: 'sun', label: 'Sunday' },
  { value: 'mon', label: 'Monday' },
  { value: 'tue', label: 'Tuesday' },
  { value: 'wed', label: 'Wednesday' },
  { value: 'thu', label: 'Thursday' },
  { value: 'fri', label: 'Friday' },
  { value: 'sat', label: 'Saturday' },
];

export function SettingsPanel({ isConnected, activePlaylist, onAuthChanged, onOpenPrivacyModal, onRequestConnect }) {
  const [geminiKey, setGeminiKey] = useState('');
  const [cloudSync, setCloudSync] = useState(false);
  const [rotationDay, setRotationDay] = useState('daily');
  const [rotationTime, setRotationTime] = useState('03:00');
  const [automationMode, setAutomationMode] = useState('in_place_top150');
  const [isSavingCloud, setIsSavingCloud] = useState(false);
  const [statusBanner, setStatusBanner] = useState(null);
  const [showDisconnectConfirm, setShowDisconnectConfirm] = useState(false);
  const [showGeminiGuide, setShowGeminiGuide] = useState(false);

  useEffect(() => {
    loadSettings();
  }, [isConnected]);

  const loadSettings = async () => {
    const key = await getLocalItem('gemini_api_key');
    const cloud = await getLocalItem('cloud_automation_enabled');
    const savedDay = await getLocalItem('rotation_day');
    const savedTime = await getLocalItem('rotation_time');
    const savedMode = await getLocalItem('automation_mode');

    setGeminiKey(key || '');
    setCloudSync(!!cloud);
    if (savedDay) setRotationDay(savedDay);
    if (savedTime) setRotationTime(savedTime);
    if (savedMode) setAutomationMode(savedMode);
  };

  const formatScheduleLabel = (day, timeStr) => {
    const dayObj = ROTATION_DAYS.find((d) => d.value === day);
    return `${dayObj ? dayObj.label : 'Every day'} at ${timeStr || '03:00'}`;
  };

  const persistAutomationSettings = async (
    nextEnabled,
    nextDay,
    nextTime,
    nextMode = automationMode,
    feedbackMode = 'toggle'
  ) => {
    if (isSavingCloud) return;
    setStatusBanner(null);

    const token = await getLocalItem('oauth_token');
    if (nextEnabled && !token) {
      setStatusBanner({
        type: 'error',
        text: 'Connect your YouTube account first before enabling 24/7 server automation.',
      });
      return;
    }

    const previous = cloudSync;
    setCloudSync(nextEnabled);
    setRotationDay(nextDay);
    setRotationTime(nextTime);
    setAutomationMode(nextMode);
    setIsSavingCloud(true);

    try {
      await setLocalItem('cloud_automation_enabled', nextEnabled);
      await setLocalItem('rotation_day', nextDay);
      await setLocalItem('rotation_time', nextTime);
      await setLocalItem('automation_mode', nextMode);
      await api.saveProfile({
        user_id: 'default',
        enable_cloud_automation: nextEnabled,
        gemini_api_key: nextEnabled ? (geminiKey.trim() || null) : null,
        oauth_token: nextEnabled ? token : null,
        target_playlist_id: nextEnabled ? (activePlaylist?.playlist_id || null) : null,
        rotation_day: nextDay,
        rotation_time: nextTime,
        automation_mode: nextMode,
      });
      if (onAuthChanged) onAuthChanged();
      if (feedbackMode === 'schedule') {
        setStatusBanner({
          type: 'success',
          text: `Auto-refresh updated: ${
            nextMode === 'in_place_top150' ? 'Rotate next 150 to top' : 'Create 150-track offline playlist'
          } (${formatScheduleLabel(nextDay, nextTime)}).`,
        });
      } else {
        setStatusBanner({
          type: nextEnabled ? 'success' : 'warning',
          text: nextEnabled
            ? `24/7 automation enabled (${formatScheduleLabel(nextDay, nextTime)}). Session encrypted on server.`
            : '24/7 automation disabled — your encrypted keys and cached playlist have been permanently deleted from the server.',
        });
      }
    } catch (e) {
      setCloudSync(previous);
      await setLocalItem('cloud_automation_enabled', previous);
      setStatusBanner({
        type: 'error',
        text: `Could not update 24/7 automation: ${e.message || 'Server error'}. Reverted to previous setting.`,
      });
    } finally {
      setIsSavingCloud(false);
    }
  };

  const handleToggleCloudSync = (nextEnabled) => {
    persistAutomationSettings(nextEnabled, rotationDay, rotationTime, automationMode, 'toggle');
  };

  const handleScheduleChange = async (nextDay, nextTime, nextMode = automationMode) => {
    setRotationDay(nextDay);
    setRotationTime(nextTime);
    setAutomationMode(nextMode);
    await setLocalItem('rotation_day', nextDay);
    await setLocalItem('rotation_time', nextTime);
    await setLocalItem('automation_mode', nextMode);
    if (cloudSync) {
      persistAutomationSettings(true, nextDay, nextTime, nextMode, 'schedule');
    }
  };

  const handleSaveGeminiKey = async (e) => {
    e?.preventDefault();
    setStatusBanner(null);
    try {
      await setLocalItem('gemini_api_key', geminiKey.trim());
      if (cloudSync) {
        const token = await getLocalItem('oauth_token');
        await api.saveProfile({
          user_id: 'default',
          enable_cloud_automation: true,
          gemini_api_key: geminiKey.trim() || null,
          oauth_token: token,
        });
      }
      setStatusBanner({
        type: 'success',
        text: geminiKey.trim() ? 'Gemini API key saved locally in your browser.' : 'Gemini API key cleared.',
      });
    } catch (e) {
      setStatusBanner({
        type: 'error',
        text: `Could not save Gemini key: ${e.message || 'Storage error'}.`,
      });
    }
  };

  const handleConfirmDisconnect = async () => {
    setShowDisconnectConfirm(false);
    await clearAllLocalData();
    setGeminiKey('');
    setCloudSync(false);
    if (onAuthChanged) onAuthChanged();
    setStatusBanner({ type: 'success', text: 'All local credentials erased from this browser.' });
  };

  return (
    <section class="rounded-2xl bg-obsidian-850 border border-obsidian-700 overflow-hidden">
      {/* Header */}
      <div class="px-5 py-4 sm:px-6 border-b border-obsidian-800 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <div>
          <h3 class="text-base font-bold text-ivory-100">Settings & privacy</h3>
          <p class="text-xs text-ivory-500 mt-0.5 font-sans">
            Credentials and playlists stay in your browser by default. Zero server storage unless you opt in below.
          </p>
        </div>

        <div class="flex flex-wrap items-center gap-x-3 gap-y-1 flex-shrink-0">
          {onOpenPrivacyModal && (
            <button
              type="button"
              onClick={onOpenPrivacyModal}
              class="text-xs text-ivory-300 hover:text-ivory-100 underline font-mono whitespace-nowrap min-h-[36px] sm:min-h-0"
            >
              Inspect architecture
            </button>
          )}
          <span class="text-obsidian-600 hidden sm:inline">|</span>
          <div class={`flex items-center space-x-1.5 text-xs font-mono whitespace-nowrap ${
            cloudSync ? 'text-amber-400' : 'text-phosphor-400'
          }`}>
            <span class={`w-2 h-2 rounded-full flex-shrink-0 ${cloudSync ? 'bg-amber-500' : 'bg-phosphor-500'}`} />
            <span>{cloudSync ? '24/7 vault active (AES-256)' : 'Stored in browser only'}</span>
          </div>
        </div>
      </div>

      {/* Flat Hairline-Divided 3-Column Strip */}
      <div class="grid grid-cols-1 md:grid-cols-3 divide-y md:divide-y-0 md:divide-x divide-obsidian-800 text-xs">
        {/* Column 1: YouTube Account Status */}
        <div class="p-5 sm:p-6 flex flex-col justify-between space-y-3">
          <div>
            <div class="flex items-center justify-between gap-2 mb-1">
              <span class="font-semibold text-ivory-200">YouTube Account</span>
              <span class={`text-xs font-mono px-2 py-0.5 rounded whitespace-nowrap ${
                isConnected ? 'bg-phosphor-950 text-phosphor-400' : 'bg-obsidian-800 text-ivory-400'
              }`}>
                {isConnected ? 'Linked' : 'Not linked'}
              </span>
            </div>
            <p class="text-ivory-500 text-xs leading-relaxed font-sans">
              {isConnected
                ? 'Signed in via Google Device Code. Your session token is stored only in this browser.'
                : 'Connect via Google Device Code in Step 1 above to enable shuffling and offline playlists.'}
            </p>
          </div>

          {isConnected ? (
            <button
              type="button"
              onClick={() => setShowDisconnectConfirm(true)}
              class="tactile-btn w-full py-2.5 sm:py-2 px-3 min-h-[44px] sm:min-h-[36px] rounded-lg bg-obsidian-900 hover:bg-rose-950/60 text-ivory-300 hover:text-rose-300 font-medium text-xs border border-obsidian-700 hover:border-rose-900/60 transition-colors"
            >
              Erase local tokens & disconnect
            </button>
          ) : (
            <button
              type="button"
              onClick={onRequestConnect}
              class="tactile-btn w-full py-2.5 sm:py-2 px-3 min-h-[44px] sm:min-h-[36px] rounded-lg bg-obsidian-800 hover:bg-obsidian-700 text-ivory-200 font-medium text-xs border border-obsidian-700"
            >
              Connect in Step 1 ↑
            </button>
          )}
        </div>

        {/* Column 2: 24/7 Server Automation */}
        <div class="p-5 sm:p-6 flex flex-col justify-between space-y-3">
          <div class="space-y-2.5">
            <div class="flex items-center justify-between gap-2">
              <span class="font-semibold text-ivory-200">24/7 Server Automation</span>
              <label class="relative inline-flex items-center cursor-pointer py-2 sm:py-0">
                <input
                  type="checkbox"
                  aria-label="Enable 24/7 server automation"
                  checked={cloudSync}
                  disabled={isSavingCloud}
                  onChange={(e) => handleToggleCloudSync(e.target.checked)}
                  class="sr-only peer"
                />
                <div class="w-9 h-5 bg-obsidian-700 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[10px] sm:after:top-[2px] after:left-[2px] after:bg-ivory-100 after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-amber-600 peer-disabled:opacity-50"></div>
              </label>
            </div>
            <p class="text-ivory-500 text-xs leading-relaxed font-sans">
              Optional for self-hosted servers. Encrypts your session so offline playlists auto-refresh on your chosen schedule.
            </p>

            {/* Automation Action Selector */}
            <select
              aria-label="Scheduled automation action"
              value={automationMode}
              disabled={isSavingCloud}
              onChange={(e) => handleScheduleChange(rotationDay, rotationTime, e.target.value)}
              class="w-full px-2.5 py-1.5 min-h-[38px] sm:min-h-[34px] text-xs rounded-lg bg-obsidian-950 border border-obsidian-700 text-ivory-200 focus:outline-none focus:border-amber-500"
            >
              <option value="in_place_top150">Rotate next 150 to top (in-place)</option>
              <option value="offline_playlist">Create 150-track offline playlist</option>
            </select>

            {/* User-defined refresh day & time */}
            <div class="flex items-center gap-2 pt-0.5">
              <select
                aria-label="Auto-refresh day"
                value={rotationDay}
                disabled={isSavingCloud}
                onChange={(e) => handleScheduleChange(e.target.value, rotationTime)}
                class="flex-1 min-w-0 px-2.5 py-1.5 min-h-[38px] sm:min-h-[34px] text-xs rounded-lg bg-obsidian-950 border border-obsidian-700 text-ivory-200 focus:outline-none focus:border-amber-500"
              >
                {ROTATION_DAYS.map((d) => (
                  <option key={d.value} value={d.value}>
                    {d.label}
                  </option>
                ))}
              </select>
              <input
                type="time"
                aria-label="Auto-refresh time"
                value={rotationTime}
                disabled={isSavingCloud}
                onChange={(e) => handleScheduleChange(rotationDay, e.target.value)}
                class="w-28 px-2.5 py-1.5 min-h-[38px] sm:min-h-[34px] text-xs rounded-lg bg-obsidian-950 border border-obsidian-700 text-ivory-200 font-mono focus:outline-none focus:border-amber-500"
              />
            </div>
          </div>

          <p class="text-xs text-ivory-400 font-mono">
            {isSavingCloud
              ? 'Saving preference...'
              : cloudSync
                ? `Active · ${formatScheduleLabel(rotationDay, rotationTime)}`
                : 'Status: Off (browser-only mode)'}
          </p>
        </div>

        {/* Column 3: Optional Gemini BYOK Key */}
        <div class="p-5 sm:p-6 flex flex-col justify-between space-y-3">
          <div>
            <div class="flex items-center justify-between gap-2 mb-1">
              <span class="font-semibold text-ivory-200">Gemini AI Key</span>
              <button
                type="button"
                onClick={() => setShowGeminiGuide(true)}
                aria-label="How to get a Gemini API key and safety disclosure"
                class="inline-flex items-center space-x-1 text-xs font-mono px-2 py-0.5 rounded bg-amber-950/60 hover:bg-amber-900/60 text-amber-400 border border-amber-500/40 transition-colors whitespace-nowrap"
              >
                <span>?</span>
                <span>How to get &amp; safety</span>
              </button>
            </div>
            <p class="text-ivory-500 text-xs leading-relaxed font-sans">
              Optional—only needed for AI Vibe Extraction. Shuffling and offline playlists work completely without a key.
            </p>
          </div>

          <form onSubmit={handleSaveGeminiKey} class="flex space-x-1.5">
            <input
              type="password"
              aria-label="Optional Google Gemini API key"
              placeholder="Paste Gemini API key (optional)"
              value={geminiKey}
              onInput={(e) => setGeminiKey(e.target.value)}
              class="flex-1 min-w-0 px-2.5 py-2 sm:py-1.5 min-h-[44px] sm:min-h-[36px] text-sm sm:text-xs rounded-lg bg-obsidian-950 border border-obsidian-700 text-ivory-200 font-mono focus:outline-none focus:border-amber-500"
            />
            <button
              type="submit"
              class="tactile-btn px-3.5 py-2 sm:py-1.5 min-h-[44px] sm:min-h-[36px] rounded-lg bg-obsidian-800 hover:bg-obsidian-700 text-ivory-200 font-medium text-xs border border-obsidian-700 flex-shrink-0"
            >
              Save
            </button>
          </form>
        </div>
      </div>

      {/* Feedback Bar */}
      {statusBanner && (
        <div
          role={statusBanner.type === 'warning' || statusBanner.type === 'error' ? 'alert' : 'status'}
          aria-live="polite"
          class={`px-5 sm:px-6 py-3 border-t text-xs flex items-center justify-between gap-3 cockpit-status-in ${
            statusBanner.type === 'error'
              ? 'bg-rose-950/40 border-rose-900/60 text-rose-300'
              : statusBanner.type === 'warning'
                ? 'bg-amber-950/40 border-amber-500/40 text-amber-300'
                : 'bg-phosphor-950/30 border-obsidian-800 text-phosphor-400'
          }`}
        >
          <span class="font-medium">{statusBanner.text}</span>
          <button
            type="button"
            onClick={() => setStatusBanner(null)}
            aria-label="Dismiss settings message"
            class="text-xs opacity-75 hover:opacity-100 flex-shrink-0"
          >
            ✕
          </button>
        </div>
      )}

      <ConfirmModal
        isOpen={showDisconnectConfirm}
        title="Disconnect & Erase Local Credentials?"
        message="This will remove your YouTube session token, cached playlist ID, and Gemini API key from this browser."
        confirmLabel="Erase & Disconnect"
        cancelLabel="Cancel"
        isDestructive={true}
        onConfirm={handleConfirmDisconnect}
        onCancel={() => setShowDisconnectConfirm(false)}
      />

      <GeminiKeyModal
        isOpen={showGeminiGuide}
        onClose={() => setShowGeminiGuide(false)}
      />
    </section>
  );
}
