import { createContext } from "react";

/** The place in the app header that a page can put its own title into. */
export const HeaderSlotContext = createContext<HTMLElement | null>(null);
