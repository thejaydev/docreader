import { useEffect, useRef } from "react";

/** Calls `onReach` when the marker scrolls into view. A button stays for keyboard users. */
export function useReachEnd(onReach: () => void, enabled: boolean) {
  const marker = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!enabled || marker.current === null || !("IntersectionObserver" in window)) return;
    const observer = new IntersectionObserver((entries) => {
      if (entries.some((entry) => entry.isIntersecting)) onReach();
    });
    observer.observe(marker.current);
    return () => {
      observer.disconnect();
    };
  }, [onReach, enabled]);
  return marker;
}
