import React from "react";
import { AuthUser, NavSection } from "../../types";

interface NavItem {
  id: NavSection;
  label: string;
}

const NAV_ITEMS: NavItem[] = [
  { id: "dashboard", label: "Dashboard" },
  { id: "tutor", label: "Socratic tutor" },
  { id: "quiz", label: "Quick check" },
  { id: "roadmap", label: "Roadmap" },
  { id: "sources", label: "Sources" },
  { id: "ocr", label: "Handwritten OCR" },
  { id: "gaps", label: "Gap report" },
  { id: "plan", label: "Study plan" },
  { id: "analytics", label: "Analytics" },
];

interface AppShellProps {
  activeNav: NavSection;
  onNavigate: (nav: NavSection) => void;
  user: AuthUser | null;
  onSignOut: () => void;
  searchQuery: string;
  onSearchChange: (q: string) => void;
  topicTitle?: string;
  learningMode?: "free" | "guided";
  llmLabel?: string;
  onOpenSetup?: () => void;
  children: React.ReactNode;
}

export const AppShell: React.FC<AppShellProps> = ({
  activeNav,
  onNavigate,
  user,
  onSignOut,
  searchQuery,
  onSearchChange,
  topicTitle = "Data Structures",
  learningMode = "free",
  llmLabel = "Ollama (local)",
  onOpenSetup,
  children,
}) => {
  const modeLabel = learningMode === "guided" ? "Guided course" : "Free topic";

  return (
    <div className="flex min-h-screen bg-[#0B132B]">
      {/* Persistent Dark Navy Sidebar */}
      <aside className="flex w-60 shrink-0 flex-col justify-between bg-[#0B132B] px-4 py-6 text-slate-300">
        <div>
          <button
            type="button"
            onClick={() => onNavigate("dashboard")}
            className="mb-8 px-3 text-left text-lg font-bold tracking-tight text-white transition hover:opacity-90"
          >
            Socratic Tutor
          </button>

          <nav className="space-y-1">
            {NAV_ITEMS.map((item) => {
              const active = activeNav === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => onNavigate(item.id)}
                  className={`flex w-full items-center rounded-full px-4 py-2.5 text-left text-sm font-medium transition ${
                    active
                      ? "bg-[#1D4ED8] text-white shadow-sm"
                      : "text-slate-300 hover:bg-white/5 hover:text-white"
                  }`}
                >
                  {item.label}
                </button>
              );
            })}
          </nav>
        </div>

        <div className="border-t border-white/10 pt-4 px-2">
          <div className="flex items-center justify-between text-xs text-slate-300">
            <span className="truncate font-medium">
              {user?.name || user?.email || "Demo Learner"}
            </span>
            <span className="mx-1.5 text-slate-500">·</span>
            <button
              type="button"
              onClick={onSignOut}
              className="shrink-0 text-slate-400 transition hover:text-white"
            >
              Sign out
            </button>
          </div>
        </div>
      </aside>

      {/* Main Content Area with Soft Sky Gradient */}
      <div className="soft-sky-bg flex flex-1 flex-col min-w-0">
        {/* Top Bar */}
        <header className="flex flex-wrap items-center justify-between gap-4 px-8 pt-6 pb-2">
          <div className="w-full max-w-xs sm:w-80">
            <input
              type="search"
              value={searchQuery}
              onChange={(e) => onSearchChange(e.target.value)}
              placeholder="Search concepts, sources, notes"
              aria-label="Search concepts, sources, notes"
              className="w-full rounded-full border border-slate-200/90 bg-white/90 px-4 py-2 text-sm text-slate-800 placeholder:text-slate-400 shadow-sm focus:border-[#1D3B8B] focus:outline-none focus:ring-2 focus:ring-[#1D3B8B]/15"
            />
          </div>

          <div className="flex items-center gap-2 text-xs text-slate-500">
            <button
              type="button"
              onClick={onOpenSetup}
              className="rounded-full px-2.5 py-1 transition hover:bg-white/70 hover:text-slate-800"
              title="Change study topic or mode"
            >
              {topicTitle} · {modeLabel} · {llmLabel}
            </button>
          </div>
        </header>

        {/* Page Body */}
        <main className="flex-1 px-8 py-4">{children}</main>
      </div>
    </div>
  );
};
