import React, { createContext, useContext, useEffect, useState } from "react";

type Theme = "dark" | "light";

interface ConsoleContextValue {
  theme: Theme;
  toggleTheme: () => void;
  selectedRepoPath: string;
  setSelectedRepoPath: (path: string) => void;
  settingsOpen: boolean;
  setSettingsOpen: (open: boolean) => void;
}

const ConsoleContext = createContext<ConsoleContextValue | undefined>(undefined);

const THEME_KEY = "github_bridge_theme";
const REPO_KEY = "github_bridge_selected_repo";

export function ConsoleProvider({ children }: { children: React.ReactNode }) {
  const [theme, setTheme] = useState<Theme>(() => {
    const stored = localStorage.getItem(THEME_KEY);
    return stored === "light" ? "light" : "dark";
  });

  const [selectedRepoPath, setSelectedRepoPathState] = useState<string>(() => {
    return localStorage.getItem(REPO_KEY) || "";
  });

  const [settingsOpen, setSettingsOpen] = useState(false);

  useEffect(() => {
    const root = document.documentElement;
    if (theme === "dark") {
      root.classList.add("dark");
    } else {
      root.classList.remove("dark");
    }
    localStorage.setItem(THEME_KEY, theme);
  }, [theme]);

  const setSelectedRepoPath = (path: string) => {
    setSelectedRepoPathState(path);
    localStorage.setItem(REPO_KEY, path);
  };

  const toggleTheme = () => setTheme((prev) => (prev === "dark" ? "light" : "dark"));

  return (
    <ConsoleContext.Provider
      value={{
        theme,
        toggleTheme,
        selectedRepoPath,
        setSelectedRepoPath,
        settingsOpen,
        setSettingsOpen,
      }}
    >
      {children}
    </ConsoleContext.Provider>
  );
}

export function useConsole(): ConsoleContextValue {
  const ctx = useContext(ConsoleContext);
  if (!ctx) {
    throw new Error("useConsole must be used inside ConsoleProvider");
  }
  return ctx;
}
