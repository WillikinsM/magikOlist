import { useState, useEffect } from 'preact/hooks';
import { Navbar } from './components/Navbar';
import { MasterDeck } from './components/MasterDeck';
import { CarBlocks } from './components/CarBlocks';
import { LibraryExplorer } from './components/LibraryExplorer';
import { SettingsPanel } from './components/SettingsPanel';
import { CarModeView } from './components/CarModeView';
import { PrivacyModal } from './components/PrivacyModal';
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

      {/* Clean Footer */}
      <footer class="border-t border-obsidian-700/80 py-4 px-6 text-center text-xs text-ivory-500 font-sans">
        magikOlist • Zero-knowledge local architecture • Audio-grade playlist manager
      </footer>
    </div>
  );
}
