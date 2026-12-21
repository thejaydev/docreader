import { ChatList } from "@/features/chats";
import { ProjectSources, TestRetrievalDialog, useRefreshSources } from "@/features/documents";
import { ProjectDetailPage } from "@/features/projects/components/ProjectDetailPage";

export function ProjectRoute() {
  const refreshSources = useRefreshSources();
  return (
    <ProjectDetailPage
      renderChats={(projectId) => <ChatList projectId={projectId} />}
      renderSources={(projectId) => <ProjectSources projectId={projectId} />}
      renderRetrieval={(projectId, strategy, onClose) => (
        <TestRetrievalDialog projectId={projectId} defaultStrategy={strategy} onClose={onClose} />
      )}
      onSettingsSaved={refreshSources}
    />
  );
}
