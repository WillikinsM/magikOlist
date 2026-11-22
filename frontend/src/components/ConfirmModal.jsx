import { useEffect } from 'preact/hooks';

export function ConfirmModal({
  isOpen,
  title,
  message,
  confirmLabel = 'Confirm',
  cancelLabel = 'Cancel',
  isDestructive = false,
  onConfirm,
  onCancel,
}) {
  useEffect(() => {
    if (!isOpen) return;
    const handleKeyDown = (e) => {
      if (e.key === 'Escape') {
        onCancel?.();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, onCancel]);

  if (!isOpen) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="confirm-modal-title"
      class="cockpit-backdrop-in fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-sm"
    >
      <div class="cockpit-modal-in bg-obsidian-900 border border-obsidian-700 rounded-2xl max-w-md w-full p-6 shadow-2xl space-y-4 text-ivory-100">
        <div class="space-y-1.5">
          <h3 id="confirm-modal-title" class="text-base font-bold text-ivory-100">
            {title}
          </h3>
          <p class="text-xs text-ivory-300 leading-relaxed font-sans">
            {message}
          </p>
        </div>

        <div class="flex items-center justify-end space-x-2.5 pt-2">
          <button
            type="button"
            onClick={onCancel}
            class="tactile-btn px-4 py-2 text-xs font-semibold rounded-xl bg-obsidian-800 hover:bg-obsidian-700 text-ivory-200 border border-obsidian-700"
          >
            {cancelLabel}
          </button>
          <button
            type="button"
            onClick={onConfirm}
            class={`tactile-btn px-4 py-2 text-xs font-bold rounded-xl border ${
              isDestructive
                ? 'bg-rose-950 hover:bg-rose-900 text-rose-200 border-rose-800'
                : 'bg-amber-600 hover:bg-amber-500 text-ivory-50 border-amber-400/40'
            }`}
          >
            {confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}
