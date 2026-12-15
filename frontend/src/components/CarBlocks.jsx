import { useState, useEffect, useMemo } from 'preact/hooks';
import { api } from '../utils/api';
import { getLocalItem, setLocalItem } from '../utils/storage';
import { Tooltip } from './Tooltip';

const NAMING_PRESETS = [
  { label: 'Vol {n}', template: '[Car] {name} - Vol {n}' },
  { label: 'Range ({start}-{end})', template: '{name} - Part {n} ({start}-{end})' },
  { label: 'Roadtrip #{n}', template: 'Roadtrip Mix #{n}' },
];

export function CarBlocks({ playlist, isConnected, onRequestConnect }) {
  const [blockSize, setBlockSize] = useState(150);
  const [namingTemplate, setNamingTemplate] = useState('[Car] {name} - Vol {n} ({start}-{end})');
  const [blocks, setBlocks] = useState([]);
  const [isGenerating, setIsGenerating] = useState(false);
  const [publishingIndex, setPublishingIndex] = useState(null);
  const [rotationResult, setRotationResult] = useState(null);
  const [isRotating, setIsRotating] = useState(false);
  const [activeTab, setActiveTab] = useState('blocks');
  const [actionError, setActionError] = useState(null);

  useEffect(() => {
    (async () => {
      const savedSize = await getLocalItem('car_block_size');
      const savedTemplate = await getLocalItem('car_naming_template');
      if (savedSize && Number.isFinite(Number(savedSize))) setBlockSize(Number(savedSize));
      if (savedTemplate) setNamingTemplate(savedTemplate);
    })();
  }, []);

  const updateBlockSize = (nextSize) => {
    setBlockSize(nextSize);
    setLocalItem('car_block_size', nextSize);
  };

  const updateNamingTemplate = (nextTemplate) => {
    setNamingTemplate(nextTemplate);
    setLocalItem('car_naming_template', nextTemplate);
  };

  useEffect(() => {
    if (playlist?.tracks?.length > 0) {
      loadBlocks();
    } else {
      setBlocks([]);
      setRotationResult(null);
    }
  }, [playlist?.playlist_id, blockSize, namingTemplate]);

  const loadBlocks = async () => {
    if (!playlist?.playlist_id) return;
    setIsGenerating(true);
    try {
      const data = await api.generateBlocks(
        playlist.playlist_id,
        blockSize,
        playlist.tracks,
        playlist.title
      );
      const playlistName = playlist.title || 'Music';
      const formatted = data.map((b, idx) => {
        const startIdx = idx * blockSize + 1;
        const endIdx = Math.min((idx + 1) * blockSize, playlist.track_count || 0);
        const title = namingTemplate
          .replace('{n}', (idx + 1).toString().padStart(2, '0'))
          .replace('{start}', startIdx)
          .replace('{end}', endIdx)
          .replace('{name}', playlistName);
        return { ...b, title };
      });
      setBlocks(formatted);
    } catch (e) {
      console.error(e);
    } finally {
      setIsGenerating(false);
    }
  };

  const livePreview = useMemo(() => {
    const playlistName = playlist?.title || 'My Playlist';
    return namingTemplate
      .replace('{n}', '01')
      .replace('{start}', '1')
      .replace('{end}', blockSize.toString())
      .replace('{name}', playlistName);
  }, [namingTemplate, blockSize, playlist?.title]);

  const handlePublishBlock = async (block, index) => {
    if (!isConnected) {
      setActionError('Connect your YouTube Music account first to create playlists in your library.');
      return;
    }
    setPublishingIndex(index);
    setActionError(null);
    try {
      const res = await api.publishBlock(block);
      const updated = [...blocks];
      updated[index].playlist_id = res.playlist_id;
      setBlocks(updated);
    } catch (e) {
      setActionError(`Could not create "${block.title}" on YouTube: ${e.message || 'Request failed'}.`);
    } finally {
      setPublishingIndex(null);
    }
  };

  const handleRefreshRotation = async () => {
    if (!playlist?.playlist_id) return;
    if (!isConnected) {
      setActionError('Connect your YouTube Music account first to update your rotating offline playlist.');
      return;
    }
    setIsRotating(true);
    setActionError(null);
    try {
      const historyKey = `rotation_history_${playlist.playlist_id}`;
      const seen = (await getLocalItem(historyKey)) || [];
      const res = await api.refreshRotation(
        playlist.playlist_id,
        blockSize,
        playlist.tracks,
        playlist.title,
        Array.isArray(seen) ? seen : []
      );
      if (Array.isArray(res.included_video_ids) && res.included_video_ids.length > 0) {
        const merged = Array.from(new Set([...(Array.isArray(seen) ? seen : []), ...res.included_video_ids]));
        const nextHistory = merged.length >= (playlist.tracks?.length || 0) ? res.included_video_ids : merged;
        await setLocalItem(historyKey, nextHistory);
      }
      setRotationResult(res);
    } catch (e) {
      setActionError(`Could not cycle offline rotation: ${e.message || 'Request failed'}.`);
    } finally {
      setIsRotating(false);
    }
  };

  return (
    <section class="rounded-2xl bg-obsidian-850 border border-obsidian-700 overflow-hidden">
      {/* Header & Tabs */}
      <div class="p-5 sm:p-6 border-b border-obsidian-800 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h3 class="text-base font-bold text-ivory-100">
            Offline playlist chunks
          </h3>
          <p class="text-xs text-ivory-500 mt-0.5 font-sans">
            Split large playlists into lightweight chunks so simple devices and low-memory players download YouTube Music offline without freezing.
          </p>
        </div>

        {/* View Switcher with sliding cockpit indicator thumb */}
        <div
          role="tablist"
          aria-label="Car playlist mode"
          class="relative grid grid-cols-2 rounded-lg bg-obsidian-950 p-1 border border-obsidian-800 text-xs flex-shrink-0 self-start sm:self-auto"
        >
          <span
            aria-hidden="true"
            class={`cockpit-tab-thumb absolute top-1 bottom-1 left-1 w-[calc(50%-4px)] rounded-md bg-obsidian-700 pointer-events-none ${
              activeTab === 'rotation' ? 'translate-x-full' : 'translate-x-0'
            }`}
          />
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'blocks'}
            onClick={() => setActiveTab('blocks')}
            class={`cockpit-tab-btn relative z-10 px-3 py-2 sm:py-1.5 min-h-[40px] sm:min-h-[32px] rounded-md font-medium transition-colors duration-150 whitespace-nowrap text-center ${
              activeTab === 'blocks'
                ? 'text-ivory-100'
                : 'text-ivory-400 hover:text-ivory-200'
            }`}
          >
            Split playlists
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'rotation'}
            onClick={() => setActiveTab('rotation')}
            class={`cockpit-tab-btn relative z-10 px-3 py-2 sm:py-1.5 min-h-[40px] sm:min-h-[32px] rounded-md font-medium transition-colors duration-150 whitespace-nowrap text-center ${
              activeTab === 'rotation'
                ? 'text-ivory-100'
                : 'text-ivory-400 hover:text-ivory-200'
            }`}
          >
            Weekly rotation
          </button>
        </div>
      </div>

      {/* Slicer Controls (flat section, no nested card) */}
      <div class="px-5 py-4 sm:px-6 border-b border-obsidian-800 bg-obsidian-900/50 space-y-3.5">
        {/* Block Size Slider */}
        <div>
          <div class="flex flex-wrap justify-between gap-1 text-xs text-ivory-300 mb-1.5 font-medium">
            <span>
              Playlist size: <strong class="text-amber-500 font-mono">{blockSize} tracks</strong>{' '}
              <span class="text-ivory-500 font-normal">
                (~{Math.round(blockSize * 4.2)} MB · ~{((blockSize * 50) + 50).toLocaleString()} / 10,000 daily API units)
              </span>
            </span>
            <span class="text-ivory-500 font-mono whitespace-nowrap">
              {blocks.length} {blocks.length === 1 ? 'playlist' : 'playlists'}
            </span>
          </div>
          <input
            type="range"
            aria-label="Playlist size in tracks"
            min="50"
            max="300"
            step="25"
            value={blockSize}
            onInput={(e) => updateBlockSize(parseInt(e.target.value))}
            class="w-full accent-amber-500 cursor-pointer h-6"
          />
        </div>
      </div>

      <div class="p-5 sm:p-6">
        {/* Stacked Grid Tab Body: keeps section height invariant (0px layout jump on tab switch) */}
        <div class="grid">
          {/* Tab Panel 1: Split Playlists */}
          <div
            role="tabpanel"
            aria-hidden={activeTab !== 'blocks'}
            class={`col-start-1 row-start-1 space-y-4 transition-opacity duration-150 ${
              activeTab === 'blocks' ? 'opacity-100 visible' : 'opacity-0 invisible pointer-events-none'
            }`}
          >
            {/* Dynamic Naming Template */}
            <div class="space-y-2">
              <div class="flex flex-wrap items-center justify-between gap-2 text-xs text-ivory-400">
                <span class="flex items-center whitespace-nowrap">
                  <span>Naming pattern:</span>
                  <Tooltip
                    title="Dynamic Naming Variables"
                    text="Use {n} (playlist number), {start} and {end} (track range), and {name} (master playlist title) to format how playlists appear on YouTube Music."
                  />
                </span>
                <div class="flex flex-wrap gap-1.5">
                  {NAMING_PRESETS.map((p) => (
                    <button
                      type="button"
                      key={p.label}
                      onClick={() => updateNamingTemplate(p.template)}
                      class="px-2.5 py-1.5 sm:py-1 min-h-[36px] sm:min-h-[28px] rounded bg-obsidian-800 hover:bg-obsidian-700 text-ivory-300 text-xs font-mono border border-obsidian-700 whitespace-nowrap"
                    >
                      {p.label}
                    </button>
                  ))}
                </div>
              </div>

              <input
                type="text"
                aria-label="Playlist block naming pattern"
                value={namingTemplate}
                onInput={(e) => updateNamingTemplate(e.target.value)}
                placeholder="e.g. [Car] {name} - Vol {n}"
                class="w-full px-3 py-2.5 sm:py-2 min-h-[44px] sm:min-h-[38px] text-sm sm:text-xs rounded-lg bg-obsidian-950 border border-obsidian-700 text-ivory-200 font-mono focus:outline-none focus:border-amber-500"
              />

              {/* Live Preview */}
              <div class="flex items-center space-x-2 text-xs text-ivory-500 truncate">
                <span class="flex-shrink-0">Preview:</span>
                <span class="font-mono text-ivory-300 truncate">{livePreview}</span>
              </div>
            </div>

            {/* Block List */}
            {blocks.length > 0 && (
              <div class="pt-3 border-t border-obsidian-800 grid grid-cols-1 xl:grid-cols-2 divide-y xl:divide-y-0 xl:gap-3 max-h-56 overflow-y-auto pr-1 divide-obsidian-800">
                {blocks.map((block, idx) => (
                  <div
                    key={idx}
                    class="flex items-center justify-between gap-3 py-2.5 xl:py-2 xl:px-3 xl:rounded-lg xl:bg-obsidian-900/60 text-xs"
                  >
                    <div class="min-w-0 flex-1">
                      <p class="font-semibold text-ivory-200 truncate">{block.title}</p>
                      <p class="text-ivory-500 font-mono text-xs truncate">
                        {block.track_count} tracks • ~{Math.round(block.track_count * 4.2)} MB
                      </p>
                    </div>

                    {block.playlist_id ? (
                      <span class="px-2.5 py-1.5 rounded-md bg-phosphor-950/80 text-phosphor-400 font-medium border border-phosphor-950 text-xs flex-shrink-0 whitespace-nowrap">
                        Ready on YT
                      </span>
                    ) : (
                      <button
                        type="button"
                        onClick={() => handlePublishBlock(block, idx)}
                        disabled={publishingIndex === idx || !isConnected}
                        title={!isConnected ? 'Connect your YouTube account to publish playlists' : undefined}
                        class="tactile-btn px-3.5 py-2 sm:py-1.5 min-h-[44px] sm:min-h-[36px] rounded-lg bg-obsidian-800 hover:bg-obsidian-700 disabled:opacity-40 text-ivory-200 font-medium border border-obsidian-700 flex-shrink-0 text-xs whitespace-nowrap"
                      >
                        {publishingIndex === idx ? 'Creating...' : 'Create on YT'}
                      </button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Tab Panel 2: Weekly Rotation */}
          <div
            role="tabpanel"
            aria-hidden={activeTab !== 'rotation'}
            class={`col-start-1 row-start-1 space-y-3 transition-opacity duration-150 ${
              activeTab === 'rotation' ? 'opacity-100 visible' : 'opacity-0 invisible pointer-events-none'
            }`}
          >
            <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <h4 class="font-bold text-ivory-200 text-sm">Rotating car playlist</h4>
                <p class="text-xs text-ivory-500 font-sans mt-0.5">
                  Maintains one playlist in your library and refreshes it with {blockSize} fresh unplayed tracks without repeats.
                </p>
              </div>
              <button
                type="button"
                onClick={handleRefreshRotation}
                disabled={isRotating || !playlist || !isConnected}
                title={!isConnected ? 'Connect your YouTube account to cycle rotation' : undefined}
                class="tactile-btn px-4 py-2.5 sm:py-2 min-h-[44px] sm:min-h-[36px] rounded-xl bg-amber-500 hover:bg-amber-400 disabled:opacity-40 text-obsidian-950 font-bold text-xs flex items-center space-x-1.5 flex-shrink-0 whitespace-nowrap"
              >
                {isRotating ? 'Cycling...' : `Cycle fresh ${blockSize} tracks`}
              </button>
            </div>

            {rotationResult && (
              <div role="status" aria-live="polite" class="p-3 rounded-lg bg-phosphor-950/50 border border-phosphor-950 text-phosphor-400 text-xs">
                <p class="font-semibold">{rotationResult.title} updated</p>
                <p class="text-ivory-400 mt-0.5 font-sans">
                  {rotationResult.unplayed_remaining} unplayed tracks left in vault.
                </p>
              </div>
            )}
          </div>
        </div>

      {/* Disconnected Guard Banner */}
      {!isConnected && playlist && (
        <div class="mt-4 pt-3 border-t border-obsidian-800 flex flex-wrap items-center justify-between gap-2 text-xs">
          <span class="text-ivory-400">
            Connect your YouTube Music account to create or update car playlists.
          </span>
          {onRequestConnect && (
            <button
              type="button"
              onClick={onRequestConnect}
              class="tactile-btn px-3 py-1.5 rounded-lg bg-obsidian-800 hover:bg-obsidian-700 text-amber-400 font-semibold border border-obsidian-600 text-xs"
            >
              Connect account
            </button>
          )}
        </div>
      )}

      {/* Inline Action Error Banner */}
      {actionError && (
        <div
          role="alert"
          aria-live="polite"
          class="mt-3 p-3 rounded-xl bg-rose-950/50 border border-rose-900 text-rose-300 text-xs flex items-center justify-between gap-3"
        >
          <span>{actionError}</span>
          <button
            type="button"
            onClick={() => setActionError(null)}
            aria-label="Dismiss error"
            class="text-xs opacity-75 hover:opacity-100 flex-shrink-0"
          >
            ✕
          </button>
        </div>
      )}
      </div>
    </section>
  );
}
