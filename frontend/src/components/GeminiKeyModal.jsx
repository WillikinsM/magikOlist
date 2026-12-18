import { useState, useEffect, useRef } from 'preact/hooks';

export function GeminiKeyModal({ isOpen, onClose }) {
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
      aria-labelledby="gemini-key-modal-title"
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
        class={`bg-obsidian-900 border border-obsidian-700 rounded-2xl max-w-xl w-full max-h-[85vh] flex flex-col shadow-2xl text-ivory-100 focus:outline-none overflow-hidden ${
          isClosing ? 'cockpit-modal-out' : 'cockpit-modal-in'
        }`}
      >
        {/* Header */}
        <div class="flex items-center justify-between px-6 py-4 border-b border-obsidian-700/80 flex-shrink-0">
          <div class="flex items-center space-x-2.5">
            <div class="w-8 h-8 rounded-lg bg-amber-950/70 border border-amber-500/40 flex items-center justify-center text-amber-400">
              <svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
                <path d="M21 2l-2 2m-7.61 7.61a5.5 5.5 0 1 1-7.778 7.778 5.5 5.5 0 0 1 7.777-7.777zm0 0L15.5 7.5m0 0l3 3L22 7l-3-3m-3.5 3.5L19 4" />
              </svg>
            </div>
            <div>
              <h3 id="gemini-key-modal-title" class="text-base sm:text-lg font-bold text-ivory-100">
                How to Get a Gemini API Key & Safety Guide
              </h3>
              <p class="text-xs text-ivory-400 font-sans">
                Optional BYOK setup for AI Vibe Extraction
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close Gemini key guide modal"
            class="text-ivory-400 hover:text-ivory-100 p-2 rounded-lg hover:bg-obsidian-800 transition-colors"
          >
            ✕
          </button>
        </div>

        {/* Body */}
        <div class="p-5 sm:p-6 overflow-y-auto space-y-4 text-xs">
          {/* Step-by-step */}
          <div class="p-4 rounded-xl bg-obsidian-950 border border-obsidian-700/80 space-y-2.5">
            <h4 class="font-bold text-ivory-100 text-xs uppercase tracking-wider font-mono text-amber-400">
              How to get a free key (1 minute)
            </h4>
            <ol class="list-decimal list-inside space-y-2 text-ivory-300 leading-relaxed font-sans">
              <li>
                Open{' '}
                <a
                  href="https://aistudio.google.com/apikey"
                  target="_blank"
                  rel="noreferrer"
                  class="text-amber-400 hover:text-amber-300 underline font-mono"
                >
                  aistudio.google.com/apikey
                </a>{' '}
                and sign in with your Google account.
              </li>
              <li>
                Click <strong class="text-ivory-100">Create API key</strong> (the free tier requires no credit card and is more than enough for AI Vibe Extraction).
              </li>
              <li>
                Copy the key (starts with <code class="text-ivory-200 font-mono">AIza...</code>), paste it into the <strong class="text-ivory-100">Gemini AI Key</strong> field in Settings, and click <strong class="text-ivory-100">Save</strong>.
              </li>
            </ol>
          </div>

          {/* Safety & Privacy Disclosures */}
          <div class="p-4 rounded-xl bg-obsidian-950 border border-amber-500/30 space-y-2.5">
            <h4 class="font-bold text-xs uppercase tracking-wider font-mono text-phosphor-400">
              Safety & Privacy Disclosure
            </h4>
            <ul class="space-y-2 text-ivory-300 leading-relaxed font-sans">
              <li>
                <strong class="text-ivory-100">• Browser-only by default (0 bytes on server):</strong> Your Gemini key is saved strictly in your browser’s private <code class="font-mono text-ivory-200">IndexedDB</code>. It is forwarded to our backend only during an AI Vibe request and immediately dropped from memory afterward.
              </li>
              <li>
                <strong class="text-ivory-100">• If 24/7 Server Automation is enabled:</strong> Your key is encrypted at rest with <strong class="text-ivory-100">AES-256-GCM</strong> and permanently wiped the moment you toggle 24/7 Automation off.
              </li>
              <li>
                <strong class="text-ivory-100">• What is sent to Google Gemini:</strong> Only your mood prompt and the song titles/artists from your loaded playlist—never your YouTube password or OAuth token.
              </li>
              <li>
                <strong class="text-ivory-100">• Free-tier & billing safety:</strong> Use a <strong class="text-ivory-100">free-tier key</strong> (no billing enabled) or set a low monthly spend limit in Google Cloud. Never share your API key publicly, and note that Google’s free tier may log prompts per Google’s AI Studio terms.
              </li>
              <li>
                <strong class="text-ivory-100">• Revoke anytime:</strong> You can delete or regenerate your key in Google AI Studio at any moment, or wipe it locally via <strong class="text-ivory-100">Zero data on server → Clear All Local Data</strong>.
              </li>
            </ul>
          </div>

          <p class="text-ivory-400 font-sans">
            Want to verify how your key is handled? This site runs the exact code published at{' '}
            <a
              href="https://github.com/WillikinsM/magikOlist"
              target="_blank"
              rel="noreferrer"
              class="text-amber-400 hover:text-amber-300 underline font-mono"
            >
              github.com/WillikinsM/magikOlist
            </a>
            .
          </p>
        </div>

        {/* Footer */}
        <div class="px-6 py-3.5 border-t border-obsidian-800 bg-obsidian-950/60 flex items-center justify-between gap-3 text-xs flex-shrink-0">
          <a
            href="https://aistudio.google.com/apikey"
            target="_blank"
            rel="noreferrer"
            class="tactile-btn px-3.5 py-2 rounded-lg bg-amber-500 hover:bg-amber-400 text-obsidian-950 font-bold whitespace-nowrap"
          >
            Open Google AI Studio ↗
          </a>
          <button
            type="button"
            onClick={onClose}
            class="tactile-btn px-4 py-2 rounded-lg bg-obsidian-800 hover:bg-obsidian-700 text-ivory-100 font-semibold border border-obsidian-700 whitespace-nowrap"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
}
