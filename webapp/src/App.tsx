import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { type ComponentType, lazy, Suspense } from "react";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { AppLayout } from "./components/layout/AppLayout";
import { Dashboard } from "./pages/dashboard";

// Route-level code splitting: every page but the dashboard (the landing page) loads on
// first visit, which keeps the entry chunk under Vite's 500 kB warning.
const page = <K extends string>(load: () => Promise<Record<K, ComponentType>>, name: K) =>
  lazy(() => load().then((m) => ({ default: m[name] })));

const AvatarsPage = page(() => import("./pages/avatars"), "AvatarsPage");
const BackupsPage = page(() => import("./pages/backups"), "BackupsPage");
const ChatPage = page(() => import("./pages/chat"), "ChatPage");
const EntitiesPage = page(() => import("./pages/entities"), "EntitiesPage");
const HelpPage = page(() => import("./pages/help"), "HelpPage");
const InboxPage = page(() => import("./pages/inbox"), "InboxPage");
const LocationsPage = page(() => import("./pages/locations"), "LocationsPage");
const LogsPage = page(() => import("./pages/logs"), "LogsPage");
const MapPage = page(() => import("./pages/map"), "MapPage");
const ModelsPage = page(() => import("./pages/models"), "ModelsPage");
const ProjectsPage = page(() => import("./pages/projects"), "ProjectsPage");
const ScriptingPage = page(() => import("./pages/scripting"), "ScriptingPage");
const SettingsPage = page(() => import("./pages/settings"), "SettingsPage");
const SkillsPage = page(() => import("./pages/skills"), "SkillsPage");
const TexturesPage = page(() => import("./pages/textures"), "TexturesPage");
const ToolsPage = page(() => import("./pages/tools"), "ToolsPage");

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      refetchOnWindowFocus: false,
      retry: 1,
    },
  },
});

function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AppLayout>
          <Suspense
            fallback={
              <div className="p-6 text-sm text-slate-400" data-testid="page-loading">
                Loading…
              </div>
            }
          >
            <Routes>
              <Route path="/" element={<Dashboard />} />
              <Route path="/avatars" element={<AvatarsPage />} />
              <Route path="/chat" element={<ChatPage />} />
              <Route path="/entities" element={<EntitiesPage />} />
              <Route path="/map" element={<MapPage />} />
              <Route path="/models" element={<ModelsPage />} />
              <Route path="/textures" element={<TexturesPage />} />
              <Route path="/backups" element={<BackupsPage />} />
              <Route path="/help" element={<HelpPage />} />
              <Route path="/inbox" element={<InboxPage />} />
              <Route path="/locations" element={<LocationsPage />} />
              <Route path="/logs" element={<LogsPage />} />
              <Route path="/projects" element={<ProjectsPage />} />
              <Route path="/scripting" element={<ScriptingPage />} />
              <Route path="/settings" element={<SettingsPage />} />
              <Route path="/skills" element={<SkillsPage />} />
              <Route path="/tools" element={<ToolsPage />} />
            </Routes>
          </Suspense>
        </AppLayout>
      </BrowserRouter>
    </QueryClientProvider>
  );
}

export default App;
