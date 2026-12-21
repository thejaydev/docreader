import { AnimatePresence } from "motion/react";
import { Pencil, Trash2 } from "lucide-react";
import { useState } from "react";

import { RowMenu } from "@/components/ui/row-menu";

import type { Chat } from "../schemas";
import { DeleteChatDialog } from "./DeleteChatDialog";
import { RenameChatDialog } from "./RenameChatDialog";

/** The "..." of one chat, with the dialogs it opens. */
export function ChatMenu({ chat, onDeleted }: { chat: Chat; onDeleted?: () => void }) {
  const [dialog, setDialog] = useState<"rename" | "delete" | null>(null);
  const close = () => {
    setDialog(null);
  };
  return (
    <>
      <RowMenu
        label={`Options for ${chat.title}`}
        items={[
          {
            label: "Rename",
            icon: Pencil,
            onSelect: () => {
              setDialog("rename");
            },
          },
          {
            label: "Delete",
            icon: Trash2,
            onSelect: () => {
              setDialog("delete");
            },
          },
        ]}
      />
      <AnimatePresence>
        {dialog === "rename" && <RenameChatDialog key="rename" chat={chat} onClose={close} />}
        {dialog === "delete" && (
          <DeleteChatDialog key="delete" chat={chat} onClose={close} onDeleted={onDeleted} />
        )}
      </AnimatePresence>
    </>
  );
}
