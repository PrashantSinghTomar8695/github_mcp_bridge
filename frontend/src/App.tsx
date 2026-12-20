import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { ErrorBoundary } from "./components/common/ErrorBoundary";
import { AppShell } from "./components/layout/AppShell";
import { ConsoleProvider } from "./context/ConsoleContext";
import { AuditLogPage } from "./pages/AuditLogPage";
import { GitHubOpsPage } from "./pages/GitHubOpsPage";
import { GitWorkbenchPage } from "./pages/GitWorkbenchPage";
import { OverviewPage } from "./pages/OverviewPage";
import { ProfileStudioPage } from "./pages/ProfileStudioPage";
import { ScreenshotStudioPage } from "./pages/ScreenshotStudioPage";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 15_000,
      refetchOnWindowFocus: false,
    },
  },
});

export function App() {
  return (
    <ErrorBoundary>
      <QueryClientProvider client={queryClient}>
        <ConsoleProvider>
          <BrowserRouter>
            <AppShell>
              <Routes>
                <Route path="/" element={<OverviewPage />} />
                <Route path="/profile" element={<ProfileStudioPage />} />
                <Route path="/github-ops" element={<GitHubOpsPage />} />
                <Route path="/git" element={<GitWorkbenchPage />} />
                <Route path="/screenshots" element={<ScreenshotStudioPage />} />
                <Route path="/audit" element={<AuditLogPage />} />
                <Route path="*" element={<Navigate to="/" replace />} />
              </Routes>
            </AppShell>
          </BrowserRouter>
        </ConsoleProvider>
      </QueryClientProvider>
    </ErrorBoundary>
  );
}

export default App;
