import { useState, useEffect, useRef, useMemo } from 'preact/hooks';
import { api } from '../utils/api';
import { getLocalItem } from '../utils/storage';

export function CarModeView({ playlist, isConnected, onExit, onExitToConnect, onShuffleSuccess }) {
  const [isShuffling, setIsShuffling] = useState(false);
  const [feedback, setFeedback] = useState(null);
  const [nextBlockIndex, setNextBlockIndex] = useState(1);
  const [isPublishingBlock, setIsPublishingBlock] = useState(false);
  const [blockSize, setBlockSize] = useState(150);
  const [namingTemplate, setNamingTemplate] = useState('[Car] {name} - Vol {n} ({start}-{end})');
  const containerRef = useRef(null);

  useEffect(() => {
    containerRef.current?.focus();
    const handleKeyDown = (e) => {
      if (e.key === 'Escape') {
        onExit?.();
      }
    };
    window.addEventListener('keydown', handleKeyDown);

    (async () => {
      const savedSize = await getLocalItem('car_block_size');
      const savedTemplate = await getLocalItem('car_naming_template');
      if (savedSize && Number.isFinite(Number(savedSize))) setBlockSize(Number(savedSize));
      if (savedTemplate) setNamingTemplate(savedTemplate);
    })();

    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [onExit]);

  const nextBlockPreview = useMemo(() => {
    const total = playlist?.track_count || 0;
    const startIdx = (nextBlockIndex - 1) * blockSize + 1;
    const endIdx = total > 0 ? Math.min(nextBlockIndex * blockSize, total) : nextBlockIndex * blockSize;
    const playlistName = playlist?.title || 'Music';
    return namingTemplate
      .replace('{n}', nextBlockIndex.toString().padStart(2, '0'))
      .replace('{start}', startIdx)
      .replace('{end}', endIdx)
      .replace('{name}', playlistName);
  }, [playlist?.title, playlist?.track_count, nextBlockIndex, blockSize, namingTemplate]);

  const handleCarShuffle = async () => {
    if (!playlist?.playlist_id || !isConnected) return;
    setIsShuffling(true);
    setFeedback(null);
    try {
      await api.executeShuffle(playlist.playlist_id, 'in_place', playlist.tracks, playlist.title);
      setFeedback({ type: 'success', text: 'Playlist reordered in-place.' });
      if (onShuffleSuccess) onShuffleSuccess();
    } catch (e) {
      setFeedback({ type: 'error', text: `Shuffle failed: ${e.message || 'Please check connection.'}` });
    } finally {
      setIsShuffling(false);
    }
  };

  const handleNextBlock = async () => {
    if (!playlist?.playlist_id || !isConnected) return;
    setIsPublishingBlock(true);
    setFeedback(null);
    try {
      const blocks = await api.generateBlocks(playlist.playlist_id, blockSize, playlist.tracks, playlist.title);
      const targetBlock = blocks[nextBlockIndex - 1] || blocks[0];
      const formattedBlock = { ...targetBlock, title: nextBlockPreview };
      await api.publishBlock(formattedBlock);
      setFeedback({ type: 'success', text: `Published "${formattedBlock.title}" (${formattedBlock.track_count} tracks) to YouTube.` });
      setNextBlockIndex((prev) => (prev >= blocks.length ? 1 : prev + 1));
    } catch (e) {
      setFeedback({ type: 'error', text: `Block publish failed: ${e.message || 'Please check connection.'}` });
    } finally {
      setIsPublishingBlock(false);
    }
  };

  return (
    <div
      ref={containerRef}
      tabIndex={-1}
      role="dialog"
      aria-modal="true"
      aria-labelledby="car-mode-title"
      class="cockpit-car-in fixed inset-0 z-50 bg-black text-ivory-100 flex flex-col justify-between p-6 sm:p-10 select-none focus:outline-none overflow-y-auto"
    >
      {/* Top Telemetry Header */}
      <div class="flex items-center justify-between gap-4 border-b border-obsidian-700 pb-5">
        <div class="flex items-center space-x-3 min-w-0">
          <span class="w-3.5 h-3.5 rounded-full bg-amber-500 flex-shrink-0" />
          <div class="min-w-0">
            <h2 id="car-mode-title" class="text-xl sm:text-2xl font-black text-ivory-100 tracking-tight">
              In-Car View
            </h2>
            <p class="text-sm font-medium text-ivory-400 truncate">
              {playlist ? playlist.title : 'No playlist loaded'} •{' '}
              <span class="text-amber-400 font-mono font-bold">{playlist?.track_count?.toLocaleString() || 0} tracks</span>
            </p>
          </div>
        </div>

        {/* Exit Button */}
        <button
          type="button"
          onClick={onExit}
          class="tactile-btn px-6 py-3 min-h-[48px] rounded-2xl bg-obsidian-850 hover:bg-obsidian-800 active:bg-obsidian-700 text-ivory-200 font-bold text-sm tracking-wide border border-obsidian-700 flex-shrink-0"
        >
          Exit View
        </button>
      </div>

      {/* Main Touch Buttons Area */}
      <div class="max-w-xl w-full mx-auto my-auto py-6 space-y-5">
        {!isConnected && (
          <div class="p-5 rounded-2xl bg-obsidian-900 border border-amber-500/60 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <p class="text-base font-bold text-amber-400">YouTube account disconnected</p>
              <p class="text-sm text-ivory-300 mt-0.5">
                Connect your YouTube Music account before shuffling or publishing playlists.
              </p>
            </div>
            <button
              type="button"
              onClick={onExitToConnect || onExit}
              class="tactile-btn px-5 py-3 min-h-[48px] rounded-xl bg-amber-500 hover:bg-amber-400 text-obsidian-950 font-bold text-sm flex-shrink-0"
            >
              Exit & Connect
            </button>
          </div>
        )}

        {/* Giant True Shuffle Button */}
        <button
          type="button"
          onClick={handleCarShuffle}
          disabled={isShuffling || !playlist || !isConnected}
          class="tactile-btn w-full min-h-[104px] rounded-3xl bg-amber-500 hover:bg-amber-400 active:scale-[0.98] disabled:opacity-40 disabled:cursor-not-allowed p-6 flex items-center justify-center space-x-4 shadow-lg shadow-amber-950/50 border border-amber-400/50 text-obsidian-950"
        >
          {isShuffling ? (
            <div class="flex items-center space-x-3 text-2xl font-black tracking-tight">
              <svg class="animate-spin w-8 h-8 text-obsidian-950" viewBox="0 0 24 24">
                <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4" fill="none" />
                <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8H4z" />
              </svg>
              <span>SHUFFLING PLAYLIST...</span>
            </div>
          ) : (
            <div class="flex items-center space-x-4 text-2xl sm:text-3xl font-black tracking-tight">
              <svg class="w-9 h-9 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="3" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15"/>
              </svg>
              <span>TRUE SHUFFLE NOW</span>
            </div>
          )}
        </button>

        {/* Push Next Car Block Button (synced with user blockSize & naming template) */}
        <button
          type="button"
          onClick={handleNextBlock}
          disabled={isPublishingBlock || !playlist || !isConnected}
          class="tactile-btn w-full min-h-[96px] rounded-3xl bg-obsidian-900 hover:bg-obsidian-850 active:scale-[0.98] disabled:opacity-40 disabled:cursor-not-allowed p-6 flex items-center justify-between gap-4 border-2 border-obsidian-700 text-left"
        >
          <div class="flex items-center space-x-4 min-w-0">
            <div class="w-14 h-14 rounded-2xl bg-obsidian-800 border border-obsidian-600 flex items-center justify-center text-amber-500 font-mono font-bold text-2xl flex-shrink-0">
              #{nextBlockIndex}
            </div>
            <div class="min-w-0">
              <h3 class="text-lg sm:text-xl font-bold text-ivory-100">Push Next Car Playlist ({blockSize} trk)</h3>
              <p class="text-xs sm:text-sm font-mono text-ivory-400 truncate mt-0.5">
                {nextBlockPreview}
              </p>
            </div>
          </div>
          <span class="text-2xl font-bold text-amber-500 pr-2 flex-shrink-0">
            {isPublishingBlock ? '...' : '→'}
          </span>
        </button>

        {/* Live Feedback */}
        {feedback && (
          <div
            role="status"
            aria-live="polite"
            class={`p-4 rounded-2xl bg-obsidian-900 border text-center font-bold text-base ${
              feedback.type === 'error'
                ? 'border-rose-700 text-rose-300'
                : 'border-phosphor-500/60 text-phosphor-400'
            }`}
          >
            {feedback.text}
          </div>
        )}
      </div>

      {/* Bottom Driver Safety Notice */}
      <div class="text-center text-xs text-ivory-500 font-medium border-t border-obsidian-800 pt-4">
        Night-gauge amber illumination. Designed for arm's length in-dash legibility.
      </div>
    </div>
  );
}
