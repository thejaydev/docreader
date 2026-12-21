import { ChatList } from "@/features/chats";
import { GraphPanel } from "@/features/graph";
import { ProjectSources, TestRetrievalDialog, useRefreshSources } from "@/features/documents";
import { ProjectDetailPage } from "@/features/projects/components/ProjectDetailPage";

export function ProjectRoute() {
  const refreshSources = useRefreshSources();
  return (
    <ProjectDetailPage
      renderChats={(projectId) => <ChatList projectId={projectId} />}
      renderSources={(projectId) => (
        <div className="space-y-6">
          <ProjectSources projectId={projectId} />
          <GraphPanel projectId={projectId} />
        </div>
      )}
      renderRetrieval={(projectId, strategy, onClose) => (
        <TestRetrievalDialog projectId={projectId} defaultStrategy={strategy} onClose={onClose} />
      )}
      onSettingsSaved={refreshSources}
    />
  );
}
