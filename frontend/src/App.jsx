import { useState, useEffect } from 'preact/hooks';
import { Navbar } from './components/Navbar';
import { MasterDeck } from './components/MasterDeck';
import { CarBlocks } from './components/CarBlocks';
import { LibraryExplorer } from './components/LibraryExplorer';
import { SettingsPanel } from './components/SettingsPanel';
import { CarModeView } from './components/CarModeView';
import { PrivacyModal } from './components/PrivacyModal';
import { FaqModal } from './components/FaqModal';
import { api } from './utils/api';
import { getLocalItem, setLocalItem } from './utils/storage';

export function App() {
  const [playlist, setPlaylist] = useState(null);
  const [isLoading, setIsLoading] = useState(false);
  const [isCarMode, setIsCarMode] = useState(false);
  const [isConnected, setIsConnected] = useState(false);
  const [cloudSyncEnabled, setCloudSyncEnabled] = useState(false);
  const [notification, setNotification] = useState(null);
  const [isPrivacyModalOpen, setIsPrivacyModalOpen] = useState(false);
  const [isFaqModalOpen, setIsFaqModalOpen] = useState(false);
  const [connectRequestTick, setConnectRequestTick] = useState(0);

  const requestConnect = () => {
    setIsCarMode(false);
    window.scrollTo({ top: 0, behavior: 'smooth' });
    setConnectRequestTick((n) => n + 1);
  };

  useEffect(() => {
    initApp();
  }, []);

  const initApp = async () => {
    const token = await getLocalItem('oauth_token');
    const cloud = Boolean(await getLocalItem('cloud_automation_enabled'));
    const cachedPlaylist = await getLocalItem('active_playlist');
    const savedPlaylistId = await getLocalItem('active_playlist_id');

    setIsConnected(!!token);
    setCloudSyncEnabled(cloud);

    if (cachedPlaylist && cachedPlaylist.playlist_id) {
      setPlaylist(cachedPlaylist);
    } else if (cloud && savedPlaylistId) {
      try {
        const remote = await api.getPlaylist(savedPlaylistId);
        setPlaylist(remote);
      } catch (e) {
        loadInitialList();
      }
    } else if (cloud) {
      loadInitialList();
    } else {
      setPlaylist(null);
    }
  };

  const loadInitialList = async () => {
    try {
      const list = await api.listPlaylists();
      if (list && list.length > 0) {
        const full = await api.getPlaylist(list[0].playlist_id);
        setPlaylist(full);
        await setLocalItem('active_playlist_id', full.playlist_id);
        await setLocalItem('active_playlist', full);
      } else {
        setPlaylist(null);
      }
    } catch (e) {
      setPlaylist(null);
    }
  };

  const handleSync = async (playlistId) => {
    setIsLoading(true);
    setNotification(null);
    try {
      const detail = await api.syncPlaylist(playlistId);
      setPlaylist(detail);
      await setLocalItem('active_playlist_id', detail.playlist_id);
      await setLocalItem('active_playlist', detail);
      setNotification({
        type: 'success',
        text: `Indexed ${detail.track_count?.toLocaleString()} tracks from '${detail.title}' in your browser.`,
      });
    } catch (e) {
      setNotification({
        type: 'error',
        text: e.message || 'Failed to sync playlist',
      });
    } finally {
      setIsLoading(false);
    }
  };

  // Dedicated In-Car Fullscreen View
  if (isCarMode) {
    return (
      <CarModeView
        playlist={playlist}
        isConnected={isConnected}
        onExit={() => setIsCarMode(false)}
        onExitToConnect={requestConnect}
        onShuffleSuccess={() => {
          if (playlist?.playlist_id) handleSync(playlist.playlist_id);
        }}
      />
    );
  }

  return (
    <div class="min-h-screen bg-obsidian-950 text-ivory-100 flex flex-col font-sans selection:bg-amber-600 selection:text-white">
      <Navbar
        onToggleCarMode={() => setIsCarMode(true)}
        isConnected={isConnected}
        cloudSyncEnabled={cloudSyncEnabled}
        onOpenPrivacyModal={() => setIsPrivacyModalOpen(true)}
        onOpenFaqModal={() => setIsFaqModalOpen(true)}
        onConnectClick={requestConnect}
      />

      <main class="flex-1 max-w-6xl w-full mx-auto p-4 sm:p-6 space-y-6">
        {/* Global Toast */}
        {notification && (
          <div
            role="status"
            aria-live="polite"
            class={`p-3.5 rounded-xl text-xs font-medium border flex items-center justify-between ${
              notification.type === 'success'
                ? 'bg-phosphor-950/70 border-phosphor-950 text-phosphor-400'
                : 'bg-rose-950/70 border-rose-950 text-rose-300'
            }`}
          >
            <span>{notification.text}</span>
            <button onClick={() => setNotification(null)} aria-label="Dismiss notification" class="text-xs opacity-75 hover:opacity-100 ml-4">
              ✕
            </button>
          </div>
        )}

        {/* 1. Hero Element: The Master Deck */}
        <MasterDeck
          playlist={playlist}
          onSync={handleSync}
          isLoading={isLoading}
          isConnected={isConnected}
          connectRequestTick={connectRequestTick}
          onAuthChanged={() => initApp()}
          onOpenPrivacyModal={() => setIsPrivacyModalOpen(true)}
          onShuffleSuccess={() => {
            if (playlist?.playlist_id) handleSync(playlist.playlist_id);
          }}
        />

        {/* 2. Workspaces: Car Slicer & Library Explorer */}
        <div class="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div class="lg:col-span-6">
            <CarBlocks
              playlist={playlist}
              isConnected={isConnected}
              onRequestConnect={requestConnect}
            />
          </div>
          <div class="lg:col-span-6">
            <LibraryExplorer playlist={playlist} isConnected={isConnected} />
          </div>
        </div>

        {/* 3. System & Privacy Console */}
        <SettingsPanel
          isConnected={isConnected}
          activePlaylist={playlist}
          onAuthChanged={() => initApp()}
          onOpenPrivacyModal={() => setIsPrivacyModalOpen(true)}
          onRequestConnect={requestConnect}
        />
      </main>

      {/* Zero-Knowledge Privacy Architecture Modal */}
      <PrivacyModal
        isOpen={isPrivacyModalOpen}
        onClose={() => setIsPrivacyModalOpen(false)}
        onDataCleared={() => initApp()}
      />

      {/* Feature Guide & FAQ Modal */}
      <FaqModal
        isOpen={isFaqModalOpen}
        onClose={() => setIsFaqModalOpen(false)}
      />

      {/* Clean Footer */}
      <footer class="border-t border-obsidian-700/80 py-4 px-6 text-xs text-ivory-500 font-sans">
        <div class="max-w-6xl mx-auto flex flex-col sm:flex-row items-center justify-between gap-2 sm:gap-4">
          <div class="flex flex-wrap items-center justify-center sm:justify-start gap-x-2 gap-y-1 text-center sm:text-left">
            <span>© 2026 Willikins Gonçalves</span>
            <span class="text-obsidian-600">•</span>
            <a
              href="https://github.com/WillikinsM/magikOlist/blob/main/LICENSE"
              target="_blank"
              rel="noreferrer"
              class="text-ivory-400 hover:text-ivory-200 transition-colors"
            >
              PolyForm Noncommercial 1.0.0
            </a>
          </div>

          <div class="flex items-center gap-3">
            <span class="hidden md:inline text-ivory-500">Zero-knowledge local architecture</span>
            <span class="hidden md:inline text-obsidian-600">•</span>
            <a
              href="https://github.com/WillikinsM/magikOlist"
              target="_blank"
              rel="noreferrer"
              class="inline-flex items-center space-x-1.5 text-ivory-300 hover:text-amber-400 transition-colors font-mono"
            >
              <svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
                <path
                  fill-rule="evenodd"
                  clip-rule="evenodd"
                  d="M12 2C6.477 2 2 6.484 2 12.017c0 4.425 2.865 8.18 6.839 9.504.5.092.682-.217.682-.483 0-.237-.008-.868-.013-1.703-2.782.605-3.369-1.343-3.369-1.343-.454-1.158-1.11-1.466-1.11-1.466-.908-.62.069-.608.069-.608 1.003.07 1.53 1.032 1.53 1.032.892 1.53 2.341 1.088 2.91.832.092-.647.35-1.088.636-1.338-2.22-.253-4.555-1.113-4.555-4.951 0-1.093.39-1.988 1.029-2.688-.103-.253-.446-1.272.098-2.65 0 0 .84-.27 2.75 1.026A9.564 9.564 0 0112 6.844c.85.004 1.705.115 2.504.337 1.909-1.296 2.747-1.027 2.747-1.027.546 1.379.202 2.398.1 2.651.64.7 1.028 1.595 1.028 2.688 0 3.848-2.339 4.695-4.566 4.943.359.309.678.92.678 1.855 0 1.338-.012 2.419-.012 2.747 0 .268.18.58.688.482A10.019 10.019 0 0022 12.017C22 6.484 17.522 2 12 2z"
                />
              </svg>
              <span>GitHub</span>
            </a>
          </div>
        </div>
      </footer>
    </div>
  );
}
