import { useState, useEffect, useRef } from 'preact/hooks';
import { getLocalItem, clearAllLocalData } from '../utils/storage';

export function PrivacyModal({ isOpen, onClose, onDataCleared }) {
  const [stats, setStats] = useState({ hasToken: false, hasKey: false, cloudEnabled: false, cachedTracks: 0 });
  const [confirmingClear, setConfirmingClear] = useState(false);
  const [shouldRender, setShouldRender] = useState(isOpen);
  const [isClosing, setIsClosing] = useState(false);
  const dialogRef = useRef(null);

  useEffect(() => {
    if (isOpen) {
      setShouldRender(true);
      setIsClosing(false);
      setConfirmingClear(false);
      checkStorage();
      setTimeout(() => dialogRef.current?.focus(), 0);
    } else if (shouldRender) {
      setIsClosing(true);
      const timer = setTimeout(() => {
        setShouldRender(false);
        setIsClosing(false);
      }, 150);
      return () => clearTimeout(timer);
    }
  }, [isOpen]);

  useEffect(() => {
    if (!isOpen) return;
    const handleKeyDown = (e) => {
      if (e.key === 'Escape') {
        onClose?.();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, onClose]);

  const checkStorage = async () => {
    const token = await getLocalItem('oauth_token');
    const key = await getLocalItem('gemini_api_key');
    const cloud = await getLocalItem('cloud_automation_enabled');
    const cachedPlaylist = await getLocalItem('active_playlist');
    setStats({
      hasToken: !!token,
      hasKey: !!key,
      cloudEnabled: !!cloud,
      cachedTracks: cachedPlaylist?.track_count || cachedPlaylist?.tracks?.length || 0,
    });
  };

  const handleConfirmClear = async () => {
    await clearAllLocalData();
    await checkStorage();
    setConfirmingClear(false);
    if (onDataCleared) onDataCleared();
    onClose();
  };

  if (!shouldRender) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="privacy-modal-title"
      class={`fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-sm ${
        isClosing ? 'cockpit-backdrop-out' : 'cockpit-backdrop-in'
      }`}
    >
      <div
        ref={dialogRef}
        tabIndex={-1}
        class={`bg-obsidian-900 border border-obsidian-700 rounded-2xl max-w-xl w-full p-6 shadow-2xl space-y-5 text-ivory-100 focus:outline-none ${
          isClosing ? 'cockpit-modal-out' : 'cockpit-modal-in'
        }`}
      >
        {/* Header */}
        <div class="flex items-center justify-between border-b border-obsidian-700/80 pb-4">
          <div class="flex items-center space-x-2.5">
            <div class="w-8 h-8 rounded-lg bg-phosphor-950 border border-phosphor-900/60 flex items-center justify-center text-phosphor-400">
              <svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
                <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
              </svg>
            </div>
            <div>
              <h3 id="privacy-modal-title" class="text-lg font-bold text-ivory-100">Zero-Knowledge Architecture</h3>
              <p class="text-xs text-ivory-400 font-sans">How your privacy and YouTube credentials are protected</p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close privacy architecture modal"
            class="text-ivory-400 hover:text-ivory-100 p-2 rounded-lg hover:bg-obsidian-800 transition-colors"
          >
            ✕
          </button>
        </div>

        {/* 3-Tier Storage Breakdown */}
        <div class="space-y-3">
          {/* Client side box */}
          <div class="p-3.5 rounded-xl bg-obsidian-950 border border-obsidian-700/80 space-y-1.5">
            <div class="flex items-center justify-between text-xs">
              <span class="font-bold text-phosphor-400 flex items-center space-x-1.5">
                <span class="w-2 h-2 rounded-full bg-phosphor-500" />
                <span>On Your Device (Browser IndexedDB)</span>
              </span>
              <span class="font-mono text-xs text-ivory-400">100% Local</span>
            </div>
            <p class="text-xs text-ivory-300 leading-relaxed font-sans">
              Your YouTube OAuth tokens, playlist cache, and optional Gemini key are stored exclusively inside your browser's private storage. They never leave your device unless performing a direct YouTube Music API request.
            </p>
          </div>

          {/* Backend server box */}
          <div class="p-3.5 rounded-xl bg-obsidian-950 border border-obsidian-700/80 space-y-1.5">
            <div class="flex items-center justify-between text-xs">
              <span class="font-bold text-amber-400 flex items-center space-x-1.5">
                <span class="w-2 h-2 rounded-full bg-amber-500" />
                <span>
                  {stats.cloudEnabled
                    ? 'Server (24/7 Automation Active)'
                    : 'Server (Stateless In-Memory Proxy)'}
                </span>
              </span>
              <span class={`font-mono text-xs ${stats.cloudEnabled ? 'text-amber-400' : 'text-ivory-400'}`}>
                {stats.cloudEnabled ? 'Encrypted Vault Active' : '0 Bytes Persisted'}
              </span>
            </div>
            <p class="text-xs text-ivory-300 leading-relaxed font-sans">
              {stats.cloudEnabled
                ? 'Because 24/7 Server Automation is enabled, your AES-256 encrypted OAuth token, optional Gemini key, and synced playlist are stored in this server’s local database so scheduled rotations can run while your browser is closed. Turning 24/7 Automation off purges them from the server.'
                : 'The backend simply proxies shuffle and partition requests between your browser and YouTube Music. It does not store your credentials or playlist catalog on disk and drops tokens from memory once each operation completes.'}
            </p>
          </div>

          {/* Cloud sync opt-in box */}
          <div class="p-3.5 rounded-xl bg-obsidian-950 border border-obsidian-700/80 space-y-1.5">
            <div class="flex items-center justify-between text-xs">
              <span class="font-bold text-ivory-200 flex items-center space-x-1.5">
                <span class={`w-2 h-2 rounded-full ${stats.cloudEnabled ? 'bg-amber-500' : 'bg-obsidian-600'}`} />
                <span>24/7 Server Automation (Opt-In Only)</span>
              </span>
              <span class="font-mono text-xs text-ivory-400">
                {stats.cloudEnabled ? 'Active (AES-256)' : 'Disabled by Default'}
              </span>
            </div>
            <p class="text-xs text-ivory-300 leading-relaxed font-sans">
              Only when you explicitly enable 24/7 background rotation are encrypted credentials persisted on the server. Disable it anytime in Settings to immediately wipe server-side tokens and playlist cache.
            </p>
          </div>
        </div>

        {/* Local Storage Telemetry */}
        <div class="p-3 bg-obsidian-850 rounded-xl border border-obsidian-700 text-xs space-y-2.5">
          <div class="flex flex-wrap items-center justify-between gap-3">
            <div class="flex flex-wrap items-center gap-x-4 gap-y-1 font-mono text-xs">
              <span>OAuth: <strong class={stats.hasToken ? 'text-phosphor-400' : 'text-ivory-400'}>{stats.hasToken ? 'Stored locally' : 'None'}</strong></span>
              <span>Playlist: <strong class={stats.cachedTracks ? 'text-phosphor-400' : 'text-ivory-400'}>{stats.cachedTracks ? `${stats.cachedTracks.toLocaleString()} trk` : 'None'}</strong></span>
              <span>Gemini Key: <strong class={stats.hasKey ? 'text-phosphor-400' : 'text-ivory-400'}>{stats.hasKey ? 'Present' : 'None'}</strong></span>
            </div>

            {!confirmingClear && (
              <button
                type="button"
                onClick={() => setConfirmingClear(true)}
                class="tactile-btn text-xs font-semibold px-3 py-1.5 rounded-lg bg-rose-950/80 hover:bg-rose-900 text-rose-200 border border-rose-900/60 transition-colors"
              >
                Clear All Local Data
              </button>
            )}
          </div>

          {confirmingClear && (
            <div class="pt-2.5 border-t border-obsidian-700 flex flex-wrap items-center justify-between gap-2">
              <span class="text-xs text-rose-300">
                Erase all local tokens, playlist caches, and keys from this browser?
                {stats.cloudEnabled ? ' (Does not erase encrypted server tokens unless 24/7 sync is turned off.)' : ''}
              </span>
              <div class="flex items-center space-x-2">
                <button
                  type="button"
                  onClick={() => setConfirmingClear(false)}
                  class="tactile-btn px-3 py-1.5 rounded-lg bg-obsidian-800 hover:bg-obsidian-700 text-ivory-200 border border-obsidian-700 text-xs font-medium"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  onClick={handleConfirmClear}
                  class="tactile-btn px-3 py-1.5 rounded-lg bg-rose-950 hover:bg-rose-900 text-rose-200 border border-rose-800 text-xs font-bold"
                >
                  Confirm Erase
                </button>
              </div>
            </div>
          )}
        </div>

        {/* Footer */}
        <div class="flex justify-end pt-2">
          <button
            onClick={onClose}
            class="tactile-btn px-5 py-2 text-xs font-bold rounded-xl bg-obsidian-700 hover:bg-obsidian-600 text-ivory-100 border border-obsidian-600"
          >
            Got it, close
          </button>
        </div>
      </div>
    </div>
  );
}
