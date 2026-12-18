import { useState, useEffect, useRef } from 'preact/hooks';

const GITHUB_REPO_URL = 'https://github.com/WillikinsM/magikOlist';

const FAQ_ITEMS = [
  {
    q: 'Is this site running the exact code from GitHub? Can I verify everything?',
    a: 'Yes. This live site is built and deployed directly from our public GitHub repository (WillikinsM/magikOlist) via automated GitHub Actions CI/CD—exactly as-is, with no hidden tracking or closed-source changes. You can inspect every line of the frontend, backend, API calls, and encryption logic on GitHub, or self-host your own instance.',
    link: { label: 'Inspect the source code & CI/CD on GitHub →', href: GITHUB_REPO_URL },
  },
  {
    q: 'How do I get started step by step?',
    a: '1) Click "Connect Account" in the Master Deck, copy the 8-character code, open google.com/device, and approve access. 2) Pick one of your playlists from the dropdown—or paste any playlist URL/ID (including shared collaborative playlists). 3) Use True Shuffle, Offline Playlist Chunks, Contributor Extraction, or AI Vibe Filter right from the dashboard.',
  },
  {
    q: 'Why use True Shuffle instead of YouTube Music’s built-in shuffle?',
    a: 'YouTube Music’s native shuffle favors recently played and popular songs, often looping the same ~40 tracks even on huge playlists. magikOlist runs a true Fisher-Yates shuffle so every single track has an equal chance to play. You can choose "In-place" (reorders your existing playlist directly) or "Separate copy" (creates a brand-new shuffled playlist with your own custom name), with a live track-by-track progress bar and ETA.',
  },
  {
    q: 'What are Offline Playlist Chunks and Weekly Rotation?',
    a: 'Large playlists with hundreds or thousands of songs often freeze, lag, or fail to finish downloading offline on simple devices, older phones, and low-memory players. "Split playlists" divides your master playlist into small chunks (50–300 tracks each) with customizable names ({n}, {start}, {end}, {name}). "Weekly rotation" builds one fresh rotating offline playlist from unplayed tracks in your library so you never hear the same songs back-to-back.',
  },
  {
    q: 'How do Collaborative Playlists and Contributor Extraction work?',
    a: 'If you collaborate on a playlist owned by someone else, paste its link or ID once in the Master Deck—magikOlist remembers it locally in your browser dropdown for quick switching later. In "Library explorer", magikOlist detects who added each track on collaborative playlists, lets you click any contributor to filter their songs, and creates a new playlist containing only that contributor’s tracks in one click.',
  },
  {
    q: 'What does "Zero data on server" mean? What changes if I enable 24/7 Automation?',
    a: 'By default, 0 bytes of your credentials or playlists are saved on the server—your Google OAuth token, synced track list, and optional Gemini key live strictly inside your browser’s IndexedDB and are dropped from server RAM right after each request. Only if you manually toggle ON "24/7 Server Automation" in Settings are your tokens encrypted (AES-256-GCM) on the server so offline playlists can auto-refresh on your chosen day and time. Toggling it OFF immediately deletes your encrypted keys and cached playlist from the server.',
  },
  {
    q: 'Do I need a Google Gemini API key?',
    a: 'No—it is 100% optional. True Shuffle, Offline Playlist Chunks, Weekly Rotation, Library Search, and Contributor Extraction all work without any Gemini key. You only need to paste your own Gemini API key in Settings if you want to generate mood playlists with "AI Vibe Extraction".',
  },
  {
    q: 'Can I install magikOlist as an app on my phone or PC?',
    a: 'Yes! magikOlist is an installable Progressive Web App (PWA). On Chrome, Edge, or Android, click the Install icon in the address bar; on iOS Safari, tap Share → Add to Home Screen. You can also click "In-car view" in the top bar for a high-contrast, big-button driving screen.',
  },
];

export function FaqModal({ isOpen, onClose }) {
  const [openIndex, setOpenIndex] = useState(0);
  const [shouldRender, setShouldRender] = useState(isOpen);
  const [isClosing, setIsClosing] = useState(false);
  const dialogRef = useRef(null);

  useEffect(() => {
    if (isOpen) {
      setShouldRender(true);
      setIsClosing(false);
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

  if (!shouldRender) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="faq-modal-title"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose?.();
      }}
      class={`fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-sm ${
        isClosing ? 'cockpit-backdrop-out' : 'cockpit-backdrop-in'
      }`}
    >
      <div
        ref={dialogRef}
        tabIndex={-1}
        class={`bg-obsidian-900 border border-obsidian-700 rounded-2xl max-w-2xl w-full max-h-[85vh] flex flex-col shadow-2xl text-ivory-100 focus:outline-none overflow-hidden ${
          isClosing ? 'cockpit-modal-out' : 'cockpit-modal-in'
        }`}
      >
        {/* Header */}
        <div class="flex items-center justify-between px-6 py-4 border-b border-obsidian-700/80 flex-shrink-0">
          <div class="flex items-center space-x-2.5">
            <div class="w-8 h-8 rounded-lg bg-amber-950/70 border border-amber-500/40 flex items-center justify-center text-amber-400 font-mono font-bold text-sm">
              ?
            </div>
            <div>
              <h3 id="faq-modal-title" class="text-lg font-bold text-ivory-100">
                How magik<span class="text-amber-500">O</span>list works & FAQ
              </h3>
              <p class="text-xs text-ivory-400 font-sans">
                Deployed as-is from GitHub · Full feature & privacy guide
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close FAQ modal"
            class="text-ivory-400 hover:text-ivory-100 p-2 rounded-lg hover:bg-obsidian-800 transition-colors"
          >
            ✕
          </button>
        </div>

        {/* Open-Verification Banner */}
        <div class="px-6 py-2.5 bg-phosphor-950/30 border-b border-obsidian-800 flex flex-wrap items-center justify-between gap-2 text-xs flex-shrink-0">
          <span class="text-ivory-300 font-sans">
            <strong class="text-phosphor-400">100% Verifiable:</strong> This live app is deployed as-is directly from GitHub.
          </span>
          <a
            href={GITHUB_REPO_URL}
            target="_blank"
            rel="noreferrer"
            class="text-amber-400 hover:text-amber-300 font-mono underline whitespace-nowrap"
          >
            github.com/WillikinsM/magikOlist
          </a>
        </div>

        {/* Scrollable Accordion List */}
        <div class="p-5 sm:p-6 overflow-y-auto divide-y divide-obsidian-800 space-y-1">
          {FAQ_ITEMS.map((item, idx) => {
            const isExpanded = openIndex === idx;
            return (
              <div key={item.q} class="pt-3 first:pt-0">
                <button
                  type="button"
                  aria-expanded={isExpanded}
                  onClick={() => setOpenIndex(isExpanded ? -1 : idx)}
                  class="w-full flex items-center justify-between gap-3 py-2 text-left text-sm font-semibold text-ivory-100 hover:text-amber-400 transition-colors"
                >
                  <span>{item.q}</span>
                  <span
                    aria-hidden="true"
                    class={`text-amber-500 font-mono text-base flex-shrink-0 transition-transform duration-150 ${
                      isExpanded ? 'rotate-45' : 'rotate-0'
                    }`}
                  >
                    +
                  </span>
                </button>
                {isExpanded && (
                  <div class="pb-3 pr-6 space-y-2 cockpit-status-in">
                    <p class="text-xs text-ivory-300 leading-relaxed font-sans">
                      {item.a}
                    </p>
                    {item.link && (
                      <a
                        href={item.link.href}
                        target="_blank"
                        rel="noreferrer"
                        class="inline-block text-xs font-mono text-amber-400 hover:text-amber-300 underline"
                      >
                        {item.link.label}
                      </a>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>

        {/* Footer */}
        <div class="px-6 py-3.5 border-t border-obsidian-800 bg-obsidian-950/60 flex items-center justify-between gap-3 text-xs flex-shrink-0">
          <a
            href={GITHUB_REPO_URL}
            target="_blank"
            rel="noreferrer"
            class="text-ivory-300 hover:text-amber-400 font-sans underline"
          >
            View full source code & self-host tutorial on GitHub
          </a>
          <button
            type="button"
            onClick={onClose}
            class="tactile-btn px-4 py-2 rounded-lg bg-obsidian-800 hover:bg-obsidian-700 text-ivory-100 font-semibold border border-obsidian-700 whitespace-nowrap"
          >
            Got it
          </button>
        </div>
      </div>
    </div>
  );
}
