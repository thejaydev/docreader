/** How each kind of dialog arrives and leaves. */
export const VARIANT_MOTION = {
  // Fade and scale only: anything that moves it would show it arriving off centre.
  center: { hidden: { opacity: 0, scale: 0.95 }, shown: { opacity: 1, scale: 1 } },
  drawer: { hidden: { x: "-100%" }, shown: { x: 0 } },
};
