export const duration = { fast: 0.15, base: 0.25, slow: 0.4 } as const;

export const easing = { enter: "easeOut", exit: "easeIn" } as const;

export const fadeUp = {
  initial: { opacity: 0, y: 12 },
  animate: { opacity: 1, y: 0 },
  transition: { duration: duration.base, ease: easing.enter },
} as const;
