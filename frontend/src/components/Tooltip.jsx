import { useState, useRef, useEffect, useId } from 'preact/hooks';

export function Tooltip({ text, title, children }) {
  const [isOpen, setIsOpen] = useState(false);
  const containerRef = useRef(null);
  const tooltipId = useId();

  useEffect(() => {
    function handleClickOutside(event) {
      if (containerRef.current && !containerRef.current.contains(event.target)) {
        setIsOpen(false);
      }
    }
    function handleKeyDown(event) {
      if (event.key === 'Escape') {
        setIsOpen(false);
      }
    }
    if (isOpen) {
      document.addEventListener('mousedown', handleClickOutside);
      window.addEventListener('keydown', handleKeyDown);
      return () => {
        document.removeEventListener('mousedown', handleClickOutside);
        window.removeEventListener('keydown', handleKeyDown);
      };
    }
  }, [isOpen]);

  return (
    <span class="relative inline-flex items-center ml-0.5 align-middle" ref={containerRef}>
      <button
        type="button"
        onClick={(e) => {
          e.preventDefault();
          e.stopPropagation();
          setIsOpen(!isOpen);
        }}
        onMouseEnter={() => setIsOpen(true)}
        onMouseLeave={() => setIsOpen(false)}
        aria-expanded={isOpen}
        aria-describedby={isOpen ? tooltipId : undefined}
        aria-label={title ? `More information about ${title}` : 'More information'}
        class="w-8 h-8 -my-1.5 flex items-center justify-center rounded-full text-ivory-400 hover:text-amber-400 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-amber-500"
      >
        <span class="w-5 h-5 rounded-full bg-obsidian-800 hover:bg-obsidian-700 border border-obsidian-600 flex items-center justify-center">
          <svg class="w-3 h-3" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" aria-hidden="true">
            <circle cx="12" cy="12" r="10" />
            <path d="M12 16v-4" />
            <path d="M12 8h.01" />
          </svg>
        </span>
      </button>

      {isOpen && (
        <div
          id={tooltipId}
          role="tooltip"
          class="cockpit-status-in absolute bottom-full left-1/2 -translate-x-1/2 mb-2 w-64 sm:w-72 max-w-[calc(100vw-2rem)] p-3 bg-obsidian-900 border border-obsidian-600 rounded-xl shadow-2xl text-left z-50 pointer-events-auto"
        >
          {title && (
            <div class="text-xs font-bold text-ivory-100 mb-1 flex items-center space-x-1.5">
              <span class="w-1.5 h-1.5 rounded-full bg-amber-500 flex-shrink-0" />
              <span>{title}</span>
            </div>
          )}
          <p class="text-xs leading-relaxed text-ivory-300 font-sans">
            {text}
          </p>
          {children}
          {/* Arrow */}
          <div class="absolute top-full left-1/2 -translate-x-1/2 -mt-px w-2 h-2 bg-obsidian-900 border-r border-b border-obsidian-600 rotate-45" />
        </div>
      )}
    </span>
  );
}
