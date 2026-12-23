import { useState, useEffect, useRef } from 'preact/hooks';
import { api } from '../utils/api';
import { Tooltip } from './Tooltip';
import { getLocalItem, setLocalItem, removeLocalItem } from '../utils/storage';

export function MasterDeck({
  playlist,
  onSync,
  isLoading,
  onShuffleSuccess,
  isConnected,
  onAuthChanged,
  onOpenPrivacyModal,
  connectRequestTick,
}) {
  const [inputUrl, setInputUrl] = useState('');
  const [isShuffling, setIsShuffling] = useState(false);
  const [mode, setMode] = useState('in_place');
  const [shuffleScope, setShuffleScope] = useState('top150');
  const [copyName, setCopyName] = useState('');
  const [seenCount, setSeenCount] = useState(0);
  const [statusMessage, setStatusMessage] = useState(null);

  // In-deck Device OAuth state
  const [deviceAuth, setDeviceAuth] = useState(null);
  const [isPolling, setIsPolling] = useState(false);
  const [isStartingLogin, setIsStartingLogin] = useState(false);
  const [copiedCode, setCopiedCode] = useState(false);
  const [accountPlaylists, setAccountPlaylists] = useState([]);
  const [isLoadingAccountPlaylists, setIsLoadingAccountPlaylists] = useState(false);
  const [shuffleProgress, setShuffleProgress] = useState(null);
  const pollTimerRef = useRef(null);
  const progressTimerRef = useRef(null);

  const stopProgressPolling = () => {
    if (progressTimerRef.current) {
      clearInterval(progressTimerRef.current);
      progressTimerRef.current = null;
    }
  };

  const startProgressPolling = (playlistId, totalCount) => {
    stopProgressPolling();
    setShuffleProgress({
      active: true,
      completed: 0,
      total: totalCount || playlist?.track_count || 0,
      percent: 0,
      current_track: 'Starting Fisher-Yates shuffle...',
      eta_seconds: null,
    });
    progressTimerRef.current = setInterval(async () => {
      try {
        const prog = await api.getShuffleProgress(playlistId);
        if (prog && prog.total > 0) {
          setShuffleProgress(prog);
        }
      } catch (e) {
        // Ignore transient poll errors while shuffle continues
      }
    }, 500);
  };

  const stopPolling = () => {
    if (pollTimerRef.current) {
      clearInterval(pollTimerRef.current);
      pollTimerRef.current = null;
    }
    setIsPolling(false);
  };

  useEffect(() => {
    return () => {
      stopPolling();
      stopProgressPolling();
    };
  }, []);

  useEffect(() => {
    if (connectRequestTick > 0 && !isConnected && !deviceAuth && !isStartingLogin) {
      startDeviceLogin();
    }
  }, [connectRequestTick]);

  useEffect(() => {
    if (isConnected) {
      loadAccountPlaylists();
    } else {
      setAccountPlaylists([]);
    }
  }, [isConnected]);

  const loadAccountPlaylists = async () => {
    setIsLoadingAccountPlaylists(true);
    try {
      const [list, savedRecent] = await Promise.all([
        api.listAccountPlaylists(50),
        getLocalItem('recent_playlists'),
      ]);
      const items = (Array.isArray(list) ? list : []).filter(
        (p) => p.playlist_id && p.playlist_id !== 'LM' && p.playlist_id !== 'LL'
      );
      const recent = Array.isArray(savedRecent) ? savedRecent : [];
      const merged = [...items];
      for (const r of recent) {
        if (r?.playlist_id && r.playlist_id !== 'LM' && r.playlist_id !== 'LL' && !merged.some((m) => m.playlist_id === r.playlist_id)) {
          merged.push(r);
        }
      }
      setAccountPlaylists(merged);
      if (!playlist?.playlist_id && merged.length > 0) {
        onSync(merged[0].playlist_id);
      }
    } catch (e) {
      setAccountPlaylists([]);
      setStatusMessage({
        type: 'error',
        text: e.message || 'Could not load playlists from your account.',
      });
    } finally {
      setIsLoadingAccountPlaylists(false);
    }
  };

  useEffect(() => {
    if (playlist?.playlist_id && playlist.playlist_id !== 'LM' && playlist.playlist_id !== 'LL') {
      (async () => {
        const savedRecent = (await getLocalItem('recent_playlists')) || [];
        const entry = {
          playlist_id: playlist.playlist_id,
          title: playlist.title,
          track_count: playlist.track_count,
          privacy: playlist.privacy,
        };
        const updated = [
          entry,
          ...savedRecent.filter((r) => r?.playlist_id && r.playlist_id !== playlist.playlist_id),
        ].slice(0, 20);
        await setLocalItem('recent_playlists', updated);
        setAccountPlaylists((prev) => {
          if (prev.some((p) => p.playlist_id === entry.playlist_id)) {
            return prev.map((p) => (p.playlist_id === entry.playlist_id ? { ...p, ...entry } : p));
          }
          return [...prev, entry];
        });
      })();
    }
  }, [playlist?.playlist_id, playlist?.track_count]);

  const handleSyncSubmit = (e) => {
    e?.preventDefault();
    if (!inputUrl.trim() && !playlist?.playlist_id) return;
    onSync(inputUrl.trim() || playlist.playlist_id);
  };

  const startDeviceLogin = async () => {
    if (isStartingLogin) return;
    stopPolling();
    setIsStartingLogin(true);
    setStatusMessage(null);
    setCopiedCode(false);
    try {
      const data = await api.startDeviceCode();
      setDeviceAuth(data);
      pollForLogin(data.device_code, data.interval || 5);
    } catch (e) {
      setStatusMessage({
        type: 'error',
        text: `Could not start Google sign-in: ${e.message || 'Network error'}. Please try again.`,
      });
    } finally {
      setIsStartingLogin(false);
    }
  };

  const cancelDeviceLogin = () => {
    stopPolling();
    setDeviceAuth(null);
    setCopiedCode(false);
  };

  const handleCopyCode = async () => {
    if (!deviceAuth?.user_code) return;
    try {
      await navigator.clipboard.writeText(deviceAuth.user_code);
      setCopiedCode(true);
      setTimeout(() => setCopiedCode(false), 2000);
    } catch (e) {
      setStatusMessage({
        type: 'error',
        text: `Copy failed — enter code ${deviceAuth.user_code} manually at google.com/device.`,
      });
    }
  };

  const pollForLogin = (code, interval) => {
    stopPolling();
    setIsPolling(true);
    pollTimerRef.current = setInterval(async () => {
      try {
        const res = await api.pollDeviceToken(code);
        if (res.status === 'success') {
          stopPolling();
          setDeviceAuth(null);
          await setLocalItem('oauth_token', res.token);
          if (onAuthChanged) onAuthChanged();
          setStatusMessage({ type: 'success', text: 'Google YouTube Music account linked successfully!' });
        } else if (res.status === 'expired' || res.status === 'denied') {
          stopPolling();
          setDeviceAuth(null);
          setStatusMessage({
            type: 'error',
            text: 'Google authorization expired or was cancelled. Click Connect Account to try again.',
          });
        }
      } catch (e) {
        stopPolling();
        setDeviceAuth(null);
        setStatusMessage({
          type: 'error',
          text: `Google sign-in interrupted: ${e.message || 'Connection lost'}. Click Connect Account to retry.`,
        });
      }
    }, interval * 1000);
  };

  useEffect(() => {
    if (!playlist?.playlist_id) {
      setSeenCount(0);
      return;
    }
    (async () => {
      const seen = await getLocalItem(`shuffle_seen_${playlist.playlist_id}`);
      setSeenCount(Array.isArray(seen) ? seen.length : 0);
    })();
  }, [playlist?.playlist_id]);

  const handleResetCycle = async () => {
    if (!playlist?.playlist_id) return;
    await removeLocalItem(`shuffle_seen_${playlist.playlist_id}`);
    setSeenCount(0);
    setStatusMessage({
      type: 'success',
      text: 'Rotation cycle reset — all tracks are marked fresh again.',
    });
  };

  const isLargePlaylist = (playlist?.track_count || playlist?.tracks?.length || 0) > 180;
  const effectiveMaxMoves = isLargePlaylist && shuffleScope === 'top150' ? 150 : null;

  const handleShuffle = async () => {
    if (!playlist?.playlist_id) return;
    setIsShuffling(true);
    setStatusMessage(null);
    const totalCount = playlist.tracks?.length || playlist.track_count || 0;
    const targetCount = effectiveMaxMoves ? Math.min(effectiveMaxMoves, totalCount) : totalCount;
    startProgressPolling(playlist.playlist_id, targetCount);
    try {
      const seenKey = `shuffle_seen_${playlist.playlist_id}`;
      const seenIds = effectiveMaxMoves ? ((await getLocalItem(seenKey)) || []) : null;
      const res = await api.executeShuffle(
        playlist.playlist_id,
        mode,
        playlist.tracks,
        playlist.title,
        copyName,
        effectiveMaxMoves,
        Array.isArray(seenIds) ? seenIds : null
      );
      if (effectiveMaxMoves && Array.isArray(res.moved_video_ids) && res.moved_video_ids.length > 0) {
        const merged = Array.from(new Set([...(Array.isArray(seenIds) ? seenIds : []), ...res.moved_video_ids]));
        const nextSeen = merged.length >= totalCount ? res.moved_video_ids : merged;
        await setLocalItem(seenKey, nextSeen);
        setSeenCount(nextSeen.length);
      }
      const finalName = copyName.trim() || `${playlist.title} (Shuffled)`;
      setStatusMessage({
        type: 'success',
        text:
          mode === 'mirror'
            ? `Created shuffled copy "${finalName}" with ${res.track_count?.toLocaleString()} tracks.`
            : effectiveMaxMoves
              ? `Pulled ${res.track_count?.toLocaleString()} fresh random tracks (from all ${totalCount.toLocaleString()}) to the top of your playlist.`
              : `True shuffle applied across ${res.track_count?.toLocaleString()} tracks.`,
      });
      if (mode === 'mirror') {
        setCopyName('');
        loadAccountPlaylists();
      }
      if (onShuffleSuccess) onShuffleSuccess();
    } catch (e) {
      setStatusMessage({ type: 'error', text: e.message || 'Shuffle failed' });
    } finally {
      stopProgressPolling();
      setShuffleProgress(null);
      setIsShuffling(false);
    }
  };

  const formatEta = (sec) => {
    if (sec === null || sec === undefined) return 'Calculating ETA...';
    if (sec <= 1) return '< 1s left';
    if (sec < 60) return `~${sec}s left`;
    const mins = Math.floor(sec / 60);
    const rem = sec % 60;
    return `~${mins}m ${rem}s left`;
  };

  // Calculate total playback hours
  const totalHours = playlist?.tracks?.length
    ? (playlist.tracks.reduce((acc, t) => acc + (t.duration_seconds || 0), 0) / 3600).toFixed(1)
    : '0';

  return (
    <section class="rounded-2xl bg-obsidian-850 border border-obsidian-700 overflow-hidden">
      {/* 1. Account Connection Notice if Disconnected */}
      {!isConnected && (
        <div class="px-5 py-4 bg-obsidian-900 border-b border-obsidian-700 space-y-4 text-xs">
          <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div class="flex items-start sm:items-center space-x-2.5 min-w-0">
              <span class="w-2.5 h-2.5 rounded-full bg-amber-500 mt-1 sm:mt-0 flex-shrink-0" />
              <div class="min-w-0">
                <span class="font-bold text-ivory-100">Step 1: Connect your YouTube Music account</span>
                <p class="text-xs text-ivory-400 mt-0.5 font-sans">
                  Required to reorder tracks or publish car playlists. Your token stays in your browser — never on our server.
                  <button
                    type="button"
                    onClick={onOpenPrivacyModal}
                    class="ml-1.5 text-ivory-200 hover:text-ivory-50 underline font-medium inline-block"
                  >
                    Verify zero-data policy
                  </button>
                </p>
              </div>
            </div>

            {!deviceAuth && (
              <div class="flex-shrink-0">
                <button
                  type="button"
                  onClick={startDeviceLogin}
                  disabled={isStartingLogin}
                  class="tactile-btn w-full sm:w-auto justify-center px-4 py-2.5 sm:py-2 min-h-[44px] sm:min-h-[38px] rounded-xl bg-amber-500 hover:bg-amber-400 disabled:opacity-50 text-obsidian-950 font-bold text-xs border border-amber-400/50 shadow-sm flex items-center space-x-1.5 whitespace-nowrap"
                >
                  <span>{isStartingLogin ? 'Starting...' : 'Connect Account'}</span>
                  <svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
                    <path d="M5 12h14M12 5l7 7-7 7" />
                  </svg>
                </button>
              </div>
            )}
          </div>

          {/* Expanded High-Visibility Device Code Readout */}
          {deviceAuth && (
            <div class="cockpit-status-in p-4 sm:p-5 rounded-xl bg-obsidian-950 border border-amber-500/60 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
              <div class="space-y-1.5">
                <p class="text-xs sm:text-sm font-semibold text-ivory-200">
                  1. Open Google Device Sign-In and enter this code:
                </p>
                <div class="flex flex-wrap items-center gap-3 pt-1">
                  <span
                    aria-label="Google device verification code"
                    class="text-2xl sm:text-3xl font-mono font-black tracking-[0.2em] text-ivory-50 bg-obsidian-900 px-4 py-2 rounded-xl border border-amber-500/50 select-all"
                  >
                    {deviceAuth.user_code}
                  </span>
                  <button
                    type="button"
                    onClick={handleCopyCode}
                    class={`tactile-btn px-4 py-2.5 min-h-[44px] rounded-xl font-bold text-xs border transition-colors whitespace-nowrap ${
                      copiedCode
                        ? 'bg-phosphor-950 text-phosphor-400 border-phosphor-500/50'
                        : 'bg-obsidian-800 hover:bg-obsidian-700 text-ivory-100 border-obsidian-600'
                    }`}
                  >
                    {copiedCode ? 'Copied to clipboard' : 'Copy code'}
                  </button>
                </div>
              </div>

              <div class="flex flex-wrap items-center gap-2.5">
                <a
                  href={deviceAuth.verification_url || 'https://www.google.com/device'}
                  target="_blank"
                  rel="noreferrer"
                  class="tactile-btn px-5 py-2.5 min-h-[44px] rounded-xl bg-amber-500 hover:bg-amber-400 text-obsidian-950 font-bold text-sm flex items-center space-x-2 whitespace-nowrap"
                >
                  <span>Open google.com/device</span>
                  <svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
                    <path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6" />
                    <polyline points="15 3 21 3 21 9" />
                    <line x1="10" y1="14" x2="21" y2="3" />
                  </svg>
                </a>

                {isPolling && (
                  <span class="flex items-center space-x-2 px-3 py-2 text-xs text-ivory-300 font-mono">
                    <svg class="animate-spin w-4 h-4 text-amber-500 flex-shrink-0" viewBox="0 0 24 24">
                      <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4" fill="none" />
                      <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8H4z" />
                    </svg>
                    <span>Waiting for approval...</span>
                  </span>
                )}

                <button
                  type="button"
                  onClick={cancelDeviceLogin}
                  class="tactile-btn px-3.5 py-2.5 min-h-[44px] rounded-xl bg-obsidian-900 hover:bg-obsidian-800 text-ivory-400 hover:text-ivory-200 border border-obsidian-700 text-xs font-medium"
                >
                  Cancel
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Upper Deck: Playlist Link & Telemetry */}
      <div class="p-4 sm:p-6 border-b border-obsidian-700/80 bg-gradient-to-b from-obsidian-800 to-obsidian-850">
        <div class="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          {/* Playlist Info */}
          <div class="min-w-0">
            <div class="flex items-center gap-2 text-xs text-amber-500 font-medium tracking-wide min-w-0">
              <span class="whitespace-nowrap flex-shrink-0">● Master Source</span>
              {playlist && (
                <span class="text-ivory-500 font-mono text-xs truncate min-w-0">
                  ({playlist.playlist_id})
                </span>
              )}
            </div>

            <h2 class="text-xl sm:text-2xl font-bold text-ivory-100 tracking-tight mt-1 truncate">
              {playlist ? playlist.title : 'Connect your master playlist'}
            </h2>

            {playlist ? (
              <p class="text-xs text-ivory-400 mt-1 flex flex-wrap items-center gap-x-3 gap-y-1">
                <span class="whitespace-nowrap">
                  <strong class="text-ivory-200 font-mono text-sm">{playlist.track_count?.toLocaleString()}</strong> tracks
                </span>
                <span class="text-obsidian-600 hidden sm:inline">|</span>
                <span class="whitespace-nowrap">
                  <strong class="text-amber-400 font-mono text-sm">{totalHours}</strong> hours runtime
                </span>
              </p>
            ) : (
              <p class="text-xs text-ivory-500 mt-1">
                {isConnected
                  ? 'Select one of your saved YouTube Music playlists or paste a playlist link / ID.'
                  : 'Enter your YouTube Music playlist link or ID below to index tracks for True Shuffle and car offline slicing.'}
              </p>
            )}
          </div>

          {/* Account Playlist Picker + Manual URL/ID Form */}
          <div class="flex flex-col sm:flex-row lg:flex-col xl:flex-row items-stretch sm:items-center gap-2.5 w-full lg:w-auto">
            {isConnected && (
              <div class="flex items-center space-x-1.5 w-full sm:w-auto">
                <select
                  aria-label="Choose a saved playlist from your YouTube Music account"
                  value={playlist?.playlist_id || accountPlaylists[0]?.playlist_id || ''}
                  disabled={isLoading || isLoadingAccountPlaylists}
                  onChange={(e) => {
                    if (e.target.value) {
                      setInputUrl('');
                      onSync(e.target.value);
                    }
                  }}
                  class="flex-1 sm:w-64 px-3.5 py-2.5 sm:py-2 min-h-[44px] sm:min-h-[38px] text-sm sm:text-xs rounded-xl bg-obsidian-950 border border-obsidian-700 text-ivory-200 focus:outline-none focus:border-amber-500 focus:ring-1 focus:ring-amber-500 truncate"
                >
                  {accountPlaylists.length === 0 && (
                    <option value="">
                      {isLoadingAccountPlaylists ? 'Loading your playlists...' : 'No account playlists found'}
                    </option>
                  )}
                  {playlist?.playlist_id &&
                    !accountPlaylists.some((p) => p.playlist_id === playlist.playlist_id) && (
                      <option value={playlist.playlist_id}>
                        {playlist.title} ({playlist.track_count ?? 0} trk)
                        {playlist.privacy === 'PRIVATE' ? ' · Private' : playlist.privacy === 'UNLISTED' ? ' · Unlisted' : ''}
                      </option>
                    )}
                  {accountPlaylists.map((p) => (
                    <option key={p.playlist_id} value={p.playlist_id}>
                      {p.title} ({p.track_count ?? 0} trk)
                      {p.privacy === 'PRIVATE' ? ' · Private' : p.privacy === 'UNLISTED' ? ' · Unlisted' : ''}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  onClick={loadAccountPlaylists}
                  disabled={isLoadingAccountPlaylists || isLoading}
                  aria-label="Refresh your account playlists"
                  title="Refresh your YouTube playlists"
                  class="tactile-btn px-3 py-2.5 sm:py-2 min-h-[44px] sm:min-h-[38px] rounded-xl bg-obsidian-800 hover:bg-obsidian-700 disabled:opacity-40 text-ivory-300 border border-obsidian-700 flex items-center justify-center flex-shrink-0"
                >
                  <svg class={`w-3.5 h-3.5 ${isLoadingAccountPlaylists ? 'animate-spin' : ''}`} fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15"/>
                  </svg>
                </button>
              </div>
            )}

            {/* Quick Connect / Re-sync Form */}
            <form onSubmit={handleSyncSubmit} class="flex items-center space-x-2 w-full sm:w-auto">
              <input
                type="text"
                aria-label="YouTube Music playlist URL or ID"
                placeholder={isConnected ? 'Or paste playlist link / ID...' : 'Paste playlist link or ID...'}
                value={inputUrl}
                onInput={(e) => setInputUrl(e.target.value)}
                class="flex-1 min-w-0 sm:w-56 lg:w-60 px-3.5 py-2.5 sm:py-2 min-h-[44px] sm:min-h-[38px] text-sm sm:text-xs rounded-xl bg-obsidian-950 border border-obsidian-700 text-ivory-200 placeholder-ivory-500 focus:outline-none focus:border-amber-500 focus:ring-1 focus:ring-amber-500 font-mono"
              />
              <button
                type="submit"
                disabled={isLoading || (!inputUrl.trim() && !playlist)}
                class="tactile-btn px-4 py-2.5 sm:py-2 min-h-[44px] sm:min-h-[38px] text-xs font-semibold rounded-xl bg-obsidian-700 hover:bg-obsidian-600 disabled:opacity-40 text-ivory-200 border border-obsidian-600 flex items-center space-x-1.5 flex-shrink-0 whitespace-nowrap"
              >
                {isLoading ? 'Syncing...' : playlist ? 'Re-sync' : 'Load playlist'}
              </button>
            </form>
          </div>
        </div>
      </div>

      {/* Lower Deck: True Shuffle Action Engine */}
      <div class="p-5 sm:p-6 bg-obsidian-900 flex flex-col md:flex-row items-center justify-between gap-5">
        {/* Shuffle Button & Mode */}
        <div class="w-full md:w-auto flex flex-col sm:flex-row items-stretch sm:items-center gap-3">
          <button
            onClick={handleShuffle}
            disabled={isShuffling || !playlist || !isConnected}
            class="tactile-btn px-8 py-4 rounded-xl font-bold text-obsidian-950 bg-amber-500 hover:bg-amber-400 active:scale-[0.99] disabled:opacity-40 shadow-lg shadow-amber-950/40 border border-amber-400/50 flex items-center justify-center space-x-3 text-base tracking-wide"
          >
            {isShuffling ? (
              <>
                <svg class="animate-spin w-5 h-5 text-obsidian-950" viewBox="0 0 24 24">
                  <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4" fill="none" />
                  <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8H4z" />
                </svg>
                <span>{mode === 'mirror' ? 'Creating shuffled copy...' : 'Reordering tracks...'}</span>
              </>
            ) : (
              <>
                <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2.5" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15"/>
                </svg>
                <span>
                  {mode === 'mirror'
                    ? effectiveMaxMoves
                      ? 'Create 150-track shuffled copy'
                      : 'Create shuffled copy'
                    : effectiveMaxMoves
                      ? 'Shuffle top 150 to front'
                      : 'Shuffle playlist in-place'}
                </span>
              </>
            )}
          </button>

          {/* Mode Switcher */}
          <div class="flex flex-wrap items-center gap-3 text-xs text-ivory-400 pl-1">
            <label class="flex items-center space-x-1.5 cursor-pointer">
              <input
                type="radio"
                name="shuffle_mode"
                value="in_place"
                checked={mode === 'in_place'}
                onChange={() => setMode('in_place')}
                class="text-amber-500 focus:ring-amber-500"
              />
              <span>In-place</span>
            </label>
            <label class="flex items-center space-x-1.5 cursor-pointer">
              <input
                type="radio"
                name="shuffle_mode"
                value="mirror"
                checked={mode === 'mirror'}
                onChange={() => setMode('mirror')}
                class="text-amber-500 focus:ring-amber-500"
              />
              <span>Separate copy</span>
            </label>
            {mode === 'mirror' && (
              <input
                type="text"
                aria-label="Custom name for shuffled copy"
                value={copyName}
                onInput={(e) => setCopyName(e.target.value)}
                placeholder={playlist ? `${playlist.title} (Shuffled)` : 'Copy name (optional)'}
                class="w-full sm:w-52 px-3 py-2 sm:py-1.5 min-h-[44px] sm:min-h-[34px] text-xs rounded-lg bg-obsidian-950 border border-obsidian-700 text-ivory-200 placeholder-ivory-500 focus:outline-none focus:border-amber-500 focus:ring-1 focus:ring-amber-500"
              />
            )}
            {isLargePlaylist && (
              <div class="flex items-center space-x-2 pl-2 border-l border-obsidian-700">
                <label class="flex items-center space-x-1.5 cursor-pointer" title="Picks 150 fresh tracks from across your entire playlist (fits Google's 10,000/day free API quota)">
                  <input
                    type="radio"
                    name="shuffle_scope"
                    value="top150"
                    checked={shuffleScope === 'top150'}
                    onChange={() => setShuffleScope('top150')}
                    class="text-amber-500 focus:ring-amber-500"
                  />
                  <span class="text-amber-400 font-medium">Top 150 fresh</span>
                </label>
                <label class="flex items-center space-x-1.5 cursor-pointer" title="Writes every track (requires Google Cloud quota > 10,000 units/day for >200 tracks)">
                  <input
                    type="radio"
                    name="shuffle_scope"
                    value="full"
                    checked={shuffleScope === 'full'}
                    onChange={() => setShuffleScope('full')}
                    class="text-amber-500 focus:ring-amber-500"
                  />
                  <span>Full ({playlist.track_count?.toLocaleString()})</span>
                </label>
              </div>
            )}
            <Tooltip
              title="True Shuffle vs Native Algorithm"
              text="Unlike YouTube's recommendation algorithm which favors recent plays and repeats the same 40 tracks, True Shuffle implements Fisher-Yates randomization across your entire playlist. For large playlists (>180 tracks), Top 150 fresh pulls 150 unplayed random songs straight to the top while staying inside Google's free daily API quota."
            />
          </div>
        </div>

      </div>

      {/* Rotation Cycle Progress Strip for Large Playlists (>180 tracks) */}
      {isLargePlaylist && effectiveMaxMoves && !isShuffling && (
        <div class="px-5 sm:px-6 py-2.5 bg-obsidian-950/70 border-t border-obsidian-800 flex flex-wrap items-center justify-between gap-2 text-xs font-mono">
          <div class="flex flex-wrap items-center gap-x-2 gap-y-1 text-ivory-300">
            <span class="text-amber-400 font-semibold">Rotation cycle:</span>
            <span>
              {Math.min(seenCount, playlist.track_count || 0).toLocaleString()} / {(playlist.track_count || 0).toLocaleString()} rotated
            </span>
            <span class="text-obsidian-600">·</span>
            <span class="text-phosphor-400">
              {Math.max(0, (playlist.track_count || 0) - seenCount).toLocaleString()} fresh left
            </span>
          </div>
          {seenCount > 0 && (
            <button
              type="button"
              onClick={handleResetCycle}
              class="text-xs text-ivory-400 hover:text-amber-400 underline transition-colors"
            >
              Reset cycle
            </button>
          )}
        </div>
      )}

      {/* Live Shuffle Telemetry Progress Bar */}
      {isShuffling && shuffleProgress && (
        <div class="px-5 sm:px-6 py-3.5 bg-obsidian-950/90 border-t border-obsidian-800 space-y-2 cockpit-status-in">
          <div class="flex flex-wrap items-center justify-between gap-2 text-xs font-mono">
            <div class="flex items-center space-x-2 min-w-0">
              <span class="text-amber-400 font-bold whitespace-nowrap">
                {shuffleProgress.percent ?? 0}%
              </span>
              <span class="text-ivory-300 whitespace-nowrap">
                ({(shuffleProgress.completed ?? 0).toLocaleString()} / {(shuffleProgress.total ?? 0).toLocaleString()} tracks)
              </span>
              {shuffleProgress.current_track && (
                <span class="text-ivory-400 truncate max-w-[220px] sm:max-w-md">
                  · {shuffleProgress.current_track}
                </span>
              )}
            </div>
            <span class="text-ivory-400 whitespace-nowrap">
              {formatEta(shuffleProgress.eta_seconds)}
            </span>
          </div>
          <div
            role="progressbar"
            aria-label="Playlist shuffle progress"
            aria-valuenow={shuffleProgress.percent ?? 0}
            aria-valuemin="0"
            aria-valuemax="100"
            class="w-full h-2 rounded-full bg-obsidian-800 overflow-hidden border border-obsidian-700"
          >
            <div
              class="h-full bg-amber-500 transition-all duration-300 ease-out rounded-full"
              style={{ width: `${Math.max(3, shuffleProgress.percent ?? 0)}%` }}
            />
          </div>
        </div>
      )}

      {/* Disabled Reason Cue */}
      {!isConnected && playlist && (
        <div class="px-6 py-2 text-xs text-ivory-400 bg-obsidian-950/60 border-t border-obsidian-800">
          Connect your YouTube Music account in Step 1 above to enable shuffling.
        </div>
      )}

      {/* Status Feedback Banner */}
      {statusMessage && (
        <div
          role="status"
          aria-live="polite"
          class={`px-6 py-2.5 text-xs font-medium border-t flex items-center justify-between gap-3 ${
            statusMessage.type === 'success'
              ? 'bg-phosphor-950/40 border-phosphor-950 text-phosphor-400'
              : 'bg-rose-950/40 border-rose-950 text-rose-300'
          }`}
        >
          <span>{statusMessage.text}</span>
          <button
            type="button"
            onClick={() => setStatusMessage(null)}
            aria-label="Dismiss status message"
            class="text-xs opacity-75 hover:opacity-100 flex-shrink-0"
          >
            ✕
          </button>
        </div>
      )}
    </section>
  );
}
