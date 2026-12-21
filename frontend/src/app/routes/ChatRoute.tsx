import { useParams } from "react-router";
import { z } from "zod";

import { ChatPage } from "@/features/chats/page";
import { useProject } from "@/features/projects/hooks/useProjects";

function NamedChatPage({ projectId }: { projectId: string }) {
  const project = useProject(projectId).data;
  return <ChatPage projectName={project?.name} strategy={project?.default_strategy} />;
}

export function ChatRoute() {
  const projectId = z.uuid().safeParse(useParams().projectId);
  if (!projectId.success) return <ChatPage projectName={undefined} />;
  return <NamedChatPage projectId={projectId.data} />;
}
