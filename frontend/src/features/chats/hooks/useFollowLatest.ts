import { useEffect, useLayoutEffect, useState } from "react";

const NEAR_BOTTOM_PX = 80;

// The very end of the page: stopping at the last message would leave it under the message box.
function scrollToEnd() {
  window.scrollTo(0, document.documentElement.scrollHeight);
}

/** Keeps the newest text in view unless the reader has scrolled up to read something else. */
export function useFollowLatest(latest: unknown) {
  const [following, setFollowing] = useState(true);

  useEffect(() => {
    const onScroll = () => {
      const below = document.documentElement.scrollHeight - window.scrollY - window.innerHeight;
      setFollowing(below < NEAR_BOTTOM_PX);
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      window.removeEventListener("scroll", onScroll);
    };
  }, []);

  useLayoutEffect(() => {
    if (following) scrollToEnd();
  }, [latest, following]);

  function jumpToLatest() {
    setFollowing(true);
    scrollToEnd();
  }

  return { following, jumpToLatest };
}
