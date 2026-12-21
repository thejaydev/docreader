import { useContext } from "react";
import type { ReactNode } from "react";
import { createPortal } from "react-dom";

import { HeaderSlotContext } from "./headerSlot";

/** Shows its content in the app header, or in place when there is no header. */
export function InHeader({ children }: { children: ReactNode }) {
  const slot = useContext(HeaderSlotContext);
  return slot ? createPortal(children, slot) : <header>{children}</header>;
}
