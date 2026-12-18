export function Navbar({ onToggleCarMode, isConnected, cloudSyncEnabled, onOpenPrivacyModal, onOpenFaqModal, onConnectClick }) {
  return (
    <header class="border-b border-obsidian-700 bg-obsidian-950/90 backdrop-blur-md sticky top-0 z-30 px-3 sm:px-4 py-2.5 sm:py-3">
      <div class="max-w-6xl mx-auto flex items-center justify-between gap-2">
        {/* Brand */}
        <div class="flex items-center space-x-2.5 sm:space-x-3 min-w-0">
          <div class="w-9 h-9 rounded-xl bg-obsidian-900 border border-obsidian-700 flex items-center justify-center shadow-inner flex-shrink-0 overflow-hidden">
            <svg class="w-8 h-8" viewBox="0 0 64 64" fill="none" aria-hidden="true">
              <path d="M 13.3 46.2 A 23.5 23.5 0 1 1 50.7 46.2" stroke="#21212b" stroke-width="3.5" stroke-linecap="round"/>
              <path d="M 32 8.5 A 23.5 23.5 0 0 1 50.7 46.2" stroke="#ff6b00" stroke-width="3.5" stroke-linecap="round"/>
              <line x1="12" y1="32" x2="14.5" y2="32" stroke="#96958e" stroke-width="1.75" stroke-linecap="round"/>
              <line x1="32" y1="12" x2="32" y2="14.5" stroke="#edece8" stroke-width="1.75" stroke-linecap="round"/>
              <line x1="52" y1="32" x2="49.5" y2="32" stroke="#ff6b00" stroke-width="1.75" stroke-linecap="round"/>
              <path d="M 18.5 26 H 24.5 L 36.5 39 H 42.5" stroke="#edece8" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>
              <path d="M 39.5 35 L 43.5 39 L 39.5 43" stroke="#edece8" stroke-width="3.75" stroke-linecap="round" stroke-linejoin="round"/>
              <path d="M 18.5 39 H 24.5 L 36.5 26 H 42.5" stroke="#0c0c10" stroke-width="8" stroke-linecap="round" stroke-linejoin="round"/>
              <path d="M 18.5 39 H 24.5 L 36.5 26 H 42.5" stroke="#ff6b00" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>
              <path d="M 39.5 22 L 43.5 26 L 39.5 30" stroke="#ff8c33" stroke-width="3.75" stroke-linecap="round" stroke-linejoin="round"/>
              <circle cx="32" cy="51.5" r="2.75" fill="#10b981"/>
            </svg>
          </div>
          <div class="min-w-0">
            <div class="flex items-center space-x-2">
              <span class="text-base font-bold tracking-tight text-ivory-100 whitespace-nowrap">
                magik<span class="text-amber-500">O</span>list
              </span>
              <span class="hidden sm:inline-block text-xs font-mono px-1.5 py-0.5 rounded bg-obsidian-850 text-ivory-400 border border-obsidian-700 whitespace-nowrap">
                Hi-Fi
              </span>
            </div>
            <p class="text-xs text-ivory-500 hidden sm:block truncate">
              True shuffle & offline playlist chunker for simple devices
            </p>
          </div>
        </div>

        {/* Status & Actions */}
        <div class="flex items-center space-x-2 sm:space-x-3 flex-shrink-0">
          {/* Zero-Knowledge Privacy Pill (Clickable) */}
          <button
            type="button"
            onClick={onOpenPrivacyModal}
            class="tactile-btn hidden md:flex items-center space-x-1.5 px-3 py-1.5 rounded-full bg-obsidian-900 hover:bg-obsidian-800 border border-obsidian-700 text-xs text-ivory-300 transition-colors cursor-pointer whitespace-nowrap"
            title="Click to inspect zero-knowledge security architecture"
          >
            <span class={`w-1.5 h-1.5 rounded-full flex-shrink-0 ${cloudSyncEnabled ? 'bg-amber-500' : 'bg-phosphor-500'}`} />
            <span>{cloudSyncEnabled ? '24/7 vault active' : 'Zero data on server'}</span>
            <svg class="w-3.5 h-3.5 text-ivory-400 flex-shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <circle cx="12" cy="12" r="10" />
              <path d="M12 16v-4M12 8h.01" />
            </svg>
          </button>

          {/* YouTube Connection Status Pill */}
          <button
            type="button"
            onClick={!isConnected ? onConnectClick : onOpenPrivacyModal}
            class="tactile-btn flex items-center space-x-1.5 px-3 py-2 sm:py-1.5 min-h-[40px] sm:min-h-0 rounded-full bg-obsidian-900 hover:bg-obsidian-800 border border-obsidian-700 text-xs text-ivory-300 transition-colors cursor-pointer whitespace-nowrap"
          >
            <span class={`w-2 h-2 rounded-full flex-shrink-0 ${isConnected ? 'bg-phosphor-500' : 'bg-amber-500'}`} />
            <span class="sm:hidden">{isConnected ? 'Linked' : 'Connect'}</span>
            <span class="hidden sm:inline">{isConnected ? 'YouTube Connected' : 'YouTube Disconnected'}</span>
            {cloudSyncEnabled && (
              <span class="ml-1 px-1.5 py-0.5 rounded bg-amber-950 text-amber-400 text-xs font-mono border border-amber-900">
                24/7
              </span>
            )}
          </button>

          {/* In-Car Mode Button */}
          <button
            type="button"
            onClick={onToggleCarMode}
            class="tactile-btn px-3 sm:px-3.5 py-2 sm:py-1.5 min-h-[40px] sm:min-h-0 rounded-lg bg-obsidian-850 hover:bg-obsidian-800 text-ivory-100 text-xs font-semibold flex items-center space-x-1.5 border border-obsidian-700 hover:border-amber-500/50 shadow-sm whitespace-nowrap"
          >
            <span class="text-amber-500">◉</span>
            <span class="sm:hidden">In-Car</span>
            <span class="hidden sm:inline">In-car view</span>
          </button>

          {/* FAQ / How it works button */}
          <button
            type="button"
            onClick={onOpenFaqModal}
            aria-label="Open FAQ and feature guide"
            title="How magikOlist works & FAQ"
            class="tactile-btn flex items-center justify-center space-x-1 px-2.5 sm:px-3 py-2 sm:py-1.5 min-h-[40px] sm:min-h-0 rounded-lg bg-obsidian-900 hover:bg-obsidian-800 border border-obsidian-700 text-xs text-ivory-300 hover:text-ivory-100 transition-colors cursor-pointer whitespace-nowrap"
          >
            <span class="font-mono font-bold text-amber-500">?</span>
            <span class="hidden sm:inline">FAQ</span>
          </button>

          {/* GitHub Repository Link */}
          <a
            href="https://github.com/WillikinsM/magikOlist"
            target="_blank"
            rel="noreferrer"
            aria-label="View magikOlist on GitHub"
            title="View source on GitHub"
            class="tactile-btn hidden sm:flex items-center justify-center w-8 h-8 rounded-lg bg-obsidian-900 hover:bg-obsidian-800 border border-obsidian-700 text-ivory-300 hover:text-ivory-100 transition-colors flex-shrink-0"
          >
            <svg class="w-4 h-4" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
              <path
                fill-rule="evenodd"
                clip-rule="evenodd"
                d="M12 2C6.477 2 2 6.484 2 12.017c0 4.425 2.865 8.18 6.839 9.504.5.092.682-.217.682-.483 0-.237-.008-.868-.013-1.703-2.782.605-3.369-1.343-3.369-1.343-.454-1.158-1.11-1.466-1.11-1.466-.908-.62.069-.608.069-.608 1.003.07 1.53 1.032 1.53 1.032.892 1.53 2.341 1.088 2.91.832.092-.647.35-1.088.636-1.338-2.22-.253-4.555-1.113-4.555-4.951 0-1.093.39-1.988 1.029-2.688-.103-.253-.446-1.272.098-2.65 0 0 .84-.27 2.75 1.026A9.564 9.564 0 0112 6.844c.85.004 1.705.115 2.504.337 1.909-1.296 2.747-1.027 2.747-1.027.546 1.379.202 2.398.1 2.651.64.7 1.028 1.595 1.028 2.688 0 3.848-2.339 4.695-4.566 4.943.359.309.678.92.678 1.855 0 1.338-.012 2.419-.012 2.747 0 .268.18.58.688.482A10.019 10.019 0 0022 12.017C22 6.484 17.522 2 12 2z"
              />
            </svg>
          </a>
        </div>
      </div>
    </header>
  );
}
