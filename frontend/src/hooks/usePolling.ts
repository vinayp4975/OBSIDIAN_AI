import { useEffect, useRef } from 'react';

/**
 * Lightweight authenticated polling hook:
 * - Prevents overlapping invocations
 * - Pauses when browser tab is hidden
 * - Cleans up on unmount
 */
export function usePolling(callback: () => Promise<void> | void, intervalMs = 5000, enabled = true) {
  const inFlightRef = useRef(false);
  const callbackRef = useRef(callback);
  callbackRef.current = callback;

  useEffect(() => {
    if (!enabled) return;

    const run = async () => {
      if (inFlightRef.current) return;
      if (typeof document !== 'undefined' && document.visibilityState === 'hidden') return;
      inFlightRef.current = true;
      try {
        await callbackRef.current();
      } finally {
        inFlightRef.current = false;
      }
    };

    const timer = window.setInterval(() => {
      void run();
    }, intervalMs);

    return () => {
      window.clearInterval(timer);
    };
  }, [intervalMs, enabled]);
}
