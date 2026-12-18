import { useState, useEffect, useRef } from 'preact/hooks';

const FAQ_ITEMS = [
  {
    q: 'Why use True Shuffle instead of YouTube Music’s built-in shuffle?',
    a: 'YouTube Music’s native shuffle favors recently played or popular tracks and often loops the same ~40 songs on large playlists. magikOlist uses an unbiased Fisher-Yates algorithm so every song in your playlist has an equal probability of playing. You can reorder the playlist in-place or create a separate shuffled copy with a custom name, watching live track-by-track progress.',
  },
  {
    q: 'What are Offline Playlist Chunks and Weekly Rotation?',
    a: 'Huge playlists (hundreds or thousands of songs) often freeze or fail to download offline on simple devices, older phones, or low-memory players. Offline Playlist Chunks splits your master playlist into lightweight pieces (50–300 tracks each) using your custom naming pattern ({n}, {start}, {end}, {name}). Weekly Rotation maintains a single rotating offline playlist refreshed with fresh unplayed tracks so you don’t hear repeats.',
  },
  {
    q: 'How do collaborative playlists and Contributor Extraction work?',
    a: 'If you collaborate on a playlist owned by someone else, paste its YouTube Music link or ID once in the Master Deck—magikOlist remembers it locally in your dropdown for easy switching. In the Library Explorer, magikOlist detects who added each song on collaborative playlists, lets you filter by contributor, and extracts all tracks from a specific person into a brand-new playlist in one click.',
  },
  {
    q: 'What does Zero-Knowledge Privacy mean? What if I turn on 24/7 Automation?',
    a: 'By default, magikOlist persists 0 bytes of your credentials or playlists on the server—your Google OAuth token, synced track list, and optional Gemini key stay strictly inside your browser’s IndexedDB. Only if you explicitly enable 24/7 Server Automation in Settings are your credentials encrypted (AES-256-GCM) on the server so scheduled rotations can run while your browser is closed. Toggling 24/7 Automation off immediately deletes your keys and cached playlist from the server.',
  },
  {
    q: 'Do I need a Google Gemini API key?',
    a: 'No—it is 100% optional. True Shuffle, Offline Playlist Chunks, Weekly Rotation, Library Search, and Contributor Extraction all work without a Gemini key. You only need to paste your own Gemini API key in Settings if you want to use AI Vibe Extraction.',
  },
  {
    q: 'Can I install magikOlist as an app on my phone or computer?',
    a: 'Yes! magikOlist is a Progressive Web App (PWA). On Chrome, Edge, or Android, click the Install icon in the address bar; on iOS Safari, tap Share → Add to Home Screen. You can also tap In-car view in the top bar for a high-contrast, big-button driving screen.',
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
                Quick guide to every feature and how your data is handled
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
                  <p class="pb-3 pr-6 text-xs text-ivory-300 leading-relaxed font-sans cockpit-status-in">
                    {item.a}
                  </p>
                )}
              </div>
            );
          })}
        </div>

        {/* Footer */}
        <div class="px-6 py-3.5 border-t border-obsidian-800 bg-obsidian-950/60 flex items-center justify-between gap-3 text-xs flex-shrink-0">
          <span class="text-ivory-400 font-sans">
            Need self-hosting setup steps? Check the README on GitHub.
          </span>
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
