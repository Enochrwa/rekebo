import { useCallback, useEffect, useState } from 'react';

/** Counts down whole seconds to 0; `start(n)` restarts. */
export function useCountdown(): [number, (seconds: number) => void] {
  const [left, setLeft] = useState(0);
  useEffect(() => {
    if (left <= 0) return;
    const t = setTimeout(() => setLeft((s) => s - 1), 1000);
    return () => clearTimeout(t);
  }, [left]);
  const start = useCallback((s: number) => setLeft(Math.max(0, Math.ceil(s))), []);
  return [left, start];
}
