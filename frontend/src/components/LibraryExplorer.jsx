import { useState, useMemo } from 'preact/hooks';
import { api } from '../utils/api';

const VIBE_IDEAS = [
  'Night drive atmospheric',
  '90s and 2000s rock and pop',
  'Mellow acoustic morning',
  'High energy road trip',
];

export function LibraryExplorer({ playlist, isConnected }) {
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedContributor, setSelectedContributor] = useState('');
  const [extractTitle, setExtractTitle] = useState('');
  const [isExtractingContributor, setIsExtractingContributor] = useState(false);
  const [extractResult, setExtractResult] = useState(null);
  const [extractError, setExtractError] = useState(null);
  const [vibePrompt, setVibePrompt] = useState('');
  const [targetCount, setTargetCount] = useState(50);
  const [isCurating, setIsCurating] = useState(false);
  const [curationResult, setCurationResult] = useState(null);
  const [curationError, setCurationError] = useState(null);
  const [failedThumbs, setFailedThumbs] = useState({});

  const markThumbFailed = (key) => {
    setFailedThumbs((prev) => (prev[key] ? prev : { ...prev, [key]: true }));
  };

  const tracks = playlist?.tracks || [];

  // Contributors breakdown (for collaborative / multi-owner playlists)
  const contributors = useMemo(() => {
    const counts = new Map();
    for (const t of tracks) {
      if (t.added_by) {
        counts.set(t.added_by, (counts.get(t.added_by) || 0) + 1);
      }
    }
    return Array.from(counts.entries())
      .map(([name, count]) => ({ name, count }))
      .sort((a, b) => b.count - a.count);
  }, [tracks]);

  // Statistics
  const stats = useMemo(() => {
    if (!tracks.length) return { totalHours: 0, uniqueArtists: 0 };
    const totalSec = tracks.reduce((acc, t) => acc + (t.duration_seconds || 0), 0);
    const hours = (totalSec / 3600).toFixed(1);
    const artists = new Set();
    tracks.forEach((t) => t.artists?.forEach((a) => artists.add(a)));
    return { totalHours: hours, uniqueArtists: artists.size };
  }, [tracks]);

  // Real-time search & contributor filter
  const filteredTracks = useMemo(() => {
    let list = tracks;
    if (selectedContributor) {
      list = list.filter((t) => t.added_by === selectedContributor);
    }
    if (!searchQuery.trim()) return list;
    const q = searchQuery.toLowerCase();
    return list.filter(
      (t) =>
        t.title.toLowerCase().includes(q) ||
        t.artists?.some((a) => a.toLowerCase().includes(q)) ||
        (t.album && t.album.toLowerCase().includes(q)) ||
        (t.added_by && t.added_by.toLowerCase().includes(q))
    );
  }, [tracks, searchQuery, selectedContributor]);

  const selectedContributorObj = useMemo(
    () => contributors.find((c) => c.name === selectedContributor) || null,
    [contributors, selectedContributor]
  );

  const handleExtractContributor = async (e) => {
    e?.preventDefault();
    if (!selectedContributor || !playlist?.playlist_id || !isConnected) return;
    setIsExtractingContributor(true);
    setExtractError(null);
    setExtractResult(null);
    try {
      const defaultName = `${playlist.title} · ${selectedContributor}`;
      const res = await api.extractByContributor(
        playlist.playlist_id,
        selectedContributor,
        tracks,
        extractTitle.trim() || defaultName,
        'PRIVATE'
      );
      setExtractResult(res);
      setExtractTitle('');
    } catch (err) {
      setExtractError(err.message || 'Could not extract contributor playlist.');
    } finally {
      setIsExtractingContributor(false);
    }
  };

  const handleCurate = async (e) => {
    e?.preventDefault();
    if (!vibePrompt.trim() || !playlist?.playlist_id) return;
    setIsCurating(true);
    setCurationError(null);
    setCurationResult(null);
    try {
      const data = await api.curate(playlist.playlist_id, vibePrompt.trim(), targetCount, playlist.tracks);
      setCurationResult(data);
    } catch (e) {
      setCurationError(e.message || 'Curation failed');
    } finally {
      setIsCurating(false);
    }
  };

  if (!playlist) {
    return (
      <section class="rounded-2xl bg-obsidian-850 border border-obsidian-700 p-5 sm:p-6 flex flex-col justify-center items-center text-center min-h-[260px]">
        <h3 class="text-base font-bold text-ivory-200">Library explorer & vibe filter</h3>
        <p class="text-xs text-ivory-500 mt-1.5 max-w-xs font-sans">
          Load a master playlist above to search tracks locally or extract mood playlists.
        </p>
      </section>
    );
  }

  return (
    <section class="rounded-2xl bg-obsidian-850 border border-obsidian-700 overflow-hidden flex flex-col">
      {/* Header & Stats */}
      <div class="p-5 sm:p-6 pb-4 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <div>
          <h3 class="text-base font-bold text-ivory-100">
            Library explorer & vibe filter
          </h3>
          <p class="text-xs text-ivory-500 mt-0.5 font-sans">
            Search tracks locally or extract a mood playlist.
          </p>
        </div>

        <span class="px-2.5 py-1 rounded-lg bg-obsidian-900 border border-obsidian-800 text-ivory-400 text-xs font-mono self-start sm:self-auto whitespace-nowrap">
          {stats.uniqueArtists} artists
        </span>
      </div>

      {/* Live Search Bar + Collaborative Contributor Filter/Extractor */}
      <div class="px-5 sm:px-6 pb-4 space-y-3">
        <div class="relative">
          <input
            type="text"
            aria-label="Filter tracks by title, artist, album, or contributor"
            placeholder="Filter by song title, artist, or contributor..."
            value={searchQuery}
            onInput={(e) => setSearchQuery(e.target.value)}
            class="w-full px-4 py-2.5 pl-9 pr-16 min-h-[44px] sm:min-h-[38px] text-sm sm:text-xs rounded-xl bg-obsidian-950 border border-obsidian-700 text-ivory-200 placeholder-ivory-500 focus:outline-none focus:border-amber-500"
          />
          <svg
            class="w-4 h-4 text-ivory-500 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none"
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
          >
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
          </svg>
          {searchQuery && (
            <button
              type="button"
              onClick={() => setSearchQuery('')}
              class="absolute right-2 top-1/2 -translate-y-1/2 px-2 py-1 text-xs text-ivory-400 hover:text-ivory-200"
            >
              Clear
            </button>
          )}
        </div>

        {/* Collaborative Contributors Bar */}
        {contributors.length > 0 && (
          <div class="space-y-2.5">
            <div class="flex flex-wrap items-center gap-1.5 text-xs">
              <span class="text-ivory-500 mr-1">
                {contributors.length > 1 ? 'Contributors:' : 'Owner:'}
              </span>
              <button
                type="button"
                onClick={() => {
                  setSelectedContributor('');
                  setExtractResult(null);
                  setExtractError(null);
                }}
                class={`px-2.5 py-1 rounded-lg border text-xs font-mono transition-colors ${
                  !selectedContributor
                    ? 'bg-obsidian-700 border-amber-500/60 text-ivory-100'
                    : 'bg-obsidian-900 border-obsidian-800 text-ivory-400 hover:text-ivory-200'
                }`}
              >
                All ({tracks.length.toLocaleString()})
              </button>
              {contributors.map((c) => (
                <button
                  key={c.name}
                  type="button"
                  onClick={() => {
                    setSelectedContributor(c.name);
                    setExtractResult(null);
                    setExtractError(null);
                  }}
                  class={`px-2.5 py-1 rounded-lg border text-xs font-mono transition-colors ${
                    selectedContributor === c.name
                      ? 'bg-amber-950/50 border-amber-500 text-amber-300'
                      : 'bg-obsidian-900 border-obsidian-800 text-ivory-300 hover:border-obsidian-600'
                  }`}
                >
                  {c.name} ({c.count.toLocaleString()})
                </button>
              ))}
            </div>

            {/* Extract Selected Contributor's Tracks to a New Playlist */}
            {selectedContributorObj && (
              <form
                onSubmit={handleExtractContributor}
                class="p-3 rounded-xl bg-obsidian-900/80 border border-obsidian-700 space-y-2 cockpit-status-in"
              >
                <div class="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <span class="text-ivory-200 font-medium">
                    Extract <strong class="text-amber-400 font-mono">{selectedContributorObj.count.toLocaleString()}</strong> tracks added by{' '}
                    <strong>{selectedContributorObj.name}</strong>
                  </span>
                  {selectedContributorObj.count > 180 && (
                    <span class="text-amber-400 font-mono text-xs">
                      ~{((selectedContributorObj.count * 50) + 50).toLocaleString()} API units
                    </span>
                  )}
                </div>
                <div class="flex flex-col sm:flex-row gap-2">
                  <input
                    type="text"
                    aria-label="New playlist name for extracted contributor tracks"
                    placeholder={`${playlist.title} · ${selectedContributorObj.name}`}
                    value={extractTitle}
                    onInput={(e) => setExtractTitle(e.target.value)}
                    class="flex-1 min-w-0 px-3 py-2 sm:py-1.5 min-h-[40px] sm:min-h-[34px] text-xs rounded-lg bg-obsidian-950 border border-obsidian-700 text-ivory-200 placeholder-ivory-500 focus:outline-none focus:border-amber-500"
                  />
                  <button
                    type="submit"
                    disabled={isExtractingContributor || !isConnected}
                    title={!isConnected ? 'Connect your YouTube account to create playlists' : undefined}
                    class="tactile-btn px-4 py-2 sm:py-1.5 min-h-[40px] sm:min-h-[34px] rounded-lg bg-amber-500 hover:bg-amber-400 disabled:opacity-40 text-obsidian-950 font-bold text-xs whitespace-nowrap flex-shrink-0"
                  >
                    {isExtractingContributor ? 'Extracting...' : 'Create playlist on YT'}
                  </button>
                </div>

                {extractResult && (
                  <p class="text-xs text-phosphor-400 font-medium">
                    Created "{extractResult.title}" ({extractResult.track_count?.toLocaleString()} tracks) on YouTube!
                  </p>
                )}
                {extractError && (
                  <p class="text-xs text-rose-300 font-medium">{extractError}</p>
                )}
              </form>
            )}
          </div>
        )}
      </div>

      {/* Scrollable Track Explorer List (flat edge-to-edge hairline viewport) */}
      <div class="max-h-56 overflow-y-auto divide-y divide-obsidian-800 border-y border-obsidian-800 bg-obsidian-950/60">
        {filteredTracks.slice(0, 80).map((t, idx) => (
          <div
            key={t.video_id + idx}
            class="flex items-center justify-between px-3 py-2 text-xs hover:bg-obsidian-800/50 transition-colors"
          >
            <div class="flex items-center space-x-3 min-w-0">
              <span class="text-ivory-500 font-mono text-xs w-6 text-right flex-shrink-0">
                {idx + 1}
              </span>
              {t.thumbnail_url && !failedThumbs[t.video_id + idx] ? (
                <img
                  src={t.thumbnail_url}
                  alt=""
                  onError={() => markThumbFailed(t.video_id + idx)}
                  class="w-6 h-6 rounded object-cover flex-shrink-0 border border-obsidian-800"
                  loading="lazy"
                />
              ) : (
                <div class="w-6 h-6 rounded bg-obsidian-800 flex items-center justify-center text-ivory-400 text-xs flex-shrink-0">
                  ♪
                </div>
              )}
              <div class="truncate">
                <span class="font-medium text-ivory-200 truncate mr-2">{t.title}</span>
                <span class="text-ivory-500 text-xs truncate">{t.artists?.join(', ')}</span>
                {contributors.length > 1 && t.added_by && (
                  <span class="text-amber-400/80 text-xs font-mono ml-2">· {t.added_by}</span>
                )}
              </div>
            </div>

            <span class="text-ivory-500 font-mono text-xs ml-2 flex-shrink-0">
              {t.duration_text || '3:30'}
            </span>
          </div>
        ))}

        {filteredTracks.length > 80 && (
          <div class="px-3 py-2 text-center text-xs text-ivory-500 font-mono bg-obsidian-900/60">
            Showing 80 of {filteredTracks.length.toLocaleString()} tracks — use search above to filter
          </div>
        )}

        {filteredTracks.length === 0 && (
          <div class="p-6 text-center text-xs text-ivory-500">
            No tracks found matching "{searchQuery}".
          </div>
        )}
      </div>

      {/* AI Vibe DJ Curation Bar */}
      <div class="p-5 sm:p-6">
        <form onSubmit={handleCurate} class="space-y-2.5">
          <div class="flex items-center justify-between text-xs text-ivory-400">
            <span>AI Vibe Extraction:</span>
            <div class="flex items-center space-x-2">
              <span class="text-xs text-ivory-500 font-mono">{targetCount} tracks</span>
              <input
                type="range"
                aria-label="Target track count for AI vibe extraction"
                min="25"
                max="100"
                step="25"
                value={targetCount}
                onInput={(e) => setTargetCount(parseInt(e.target.value))}
                class="w-20 accent-amber-500 cursor-pointer h-6"
              />
            </div>
          </div>

          <div class="flex space-x-2">
            <input
              type="text"
              aria-label="Describe a playlist vibe or mood"
              placeholder="Describe a vibe (e.g. 'rainy night synthwave', 'acoustic roadtrip')..."
              value={vibePrompt}
              onInput={(e) => setVibePrompt(e.target.value)}
              class="flex-1 min-w-0 px-3 py-2.5 sm:py-2 min-h-[44px] sm:min-h-[38px] text-sm sm:text-xs rounded-lg bg-obsidian-950 border border-obsidian-700 text-ivory-200 placeholder-ivory-500 focus:outline-none focus:border-amber-500"
            />
            <button
              type="submit"
              disabled={isCurating || !vibePrompt.trim()}
              class="tactile-btn px-4 py-2.5 sm:py-2 min-h-[44px] sm:min-h-[38px] rounded-lg bg-obsidian-700 hover:bg-obsidian-600 disabled:opacity-40 text-ivory-200 font-semibold text-xs border border-obsidian-600 flex-shrink-0 whitespace-nowrap"
            >
              {isCurating ? 'Filtering...' : 'Extract Vibe'}
            </button>
          </div>

          {/* Quick Idea Pills (balanced 2x2 grid on mobile & desktop) */}
          <div class="grid grid-cols-2 gap-2 pt-1">
            {VIBE_IDEAS.map((idea) => (
              <button
                key={idea}
                type="button"
                onClick={() => setVibePrompt(idea)}
                class="px-3 py-2 sm:py-1.5 min-h-[36px] sm:min-h-[30px] rounded-lg bg-obsidian-900 hover:bg-obsidian-800 text-ivory-300 text-xs border border-obsidian-800 transition-colors truncate text-left"
              >
                {idea}
              </button>
            ))}
          </div>
        </form>

        {curationResult && (
          <div class="mt-3 p-3 rounded-lg bg-phosphor-950/40 border border-phosphor-950 text-phosphor-400 text-xs">
            <p class="font-bold">{curationResult.title} created</p>
            <p class="text-ivory-400 mt-0.5">
              Filtered {curationResult.track_count} tracks matching your mood.
            </p>
          </div>
        )}

        {curationError && (
          <div class="mt-3 p-3 rounded-lg bg-rose-950/40 border border-rose-950 text-rose-400 text-xs">
            {curationError}
          </div>
        )}
      </div>
    </section>
  );
}
