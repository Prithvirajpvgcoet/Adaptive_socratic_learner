import { useEffect, useState } from "react";
import { api } from "./api/client";
import { AppShell } from "./components/layout/AppShell";
import { AnalyticsPage } from "./pages/AnalyticsPage";
import { AuthPage } from "./pages/AuthPage";
import { DashboardPage } from "./pages/DashboardPage";
import { GapReportPage } from "./pages/GapReportPage";
import { LandingPage } from "./pages/LandingPage";
import { OcrPage } from "./pages/OcrPage";
import { QuickCheckPage } from "./pages/QuickCheckPage";
import { RoadmapPage } from "./pages/RoadmapPage";
import { SetupSpacePage } from "./pages/SetupSpacePage";
import { SourcesPage } from "./pages/SourcesPage";
import { StudyPlanPage } from "./pages/StudyPlanPage";
import { TutorPage } from "./pages/TutorPage";
import { useAuthState } from "./stores/authStore";
import {
  GapReportData,
  NavSection,
  RoadmapData,
  RoadmapNodeItem,
  StudyPlanData,
  TopicItem,
} from "./types";

type Screen = "landing" | "auth" | "setup" | "workspace";

export default function App() {
  const { user, logout } = useAuthState();
  const [screen, setScreen] = useState<Screen>(
    user?.token ? "workspace" : "landing"
  );
  const [activeNav, setActiveNav] = useState<NavSection>("dashboard");
  const [searchQuery, setSearchQuery] = useState("");

  const [roadmap, setRoadmap] = useState<RoadmapData | null>(null);
  const [selectedConcept, setSelectedConcept] =
    useState<RoadmapNodeItem | null>(null);
  const [gaps, setGaps] = useState<GapReportData | null>(null);
  const [plans, setPlans] = useState<StudyPlanData[]>([]);
  const [llmLabel, setLlmLabel] = useState("Ollama (local)");
  const [bootstrapped, setBootstrapped] = useState(false);

  useEffect(() => {
    if (!user?.token) {
      setBootstrapped(false);
      return;
    }

    async function bootstrap() {
      try {
        const [topicsRes, plansRes, pingRes] = await Promise.all([
          api
            .get<TopicItem[]>("/topics")
            .catch(() => ({ data: [] as TopicItem[] })),
          api
            .get<StudyPlanData[]>("/plans")
            .catch(() => ({ data: [] as StudyPlanData[] })),
          api
            .get<{ ok: boolean; provider?: string; model?: string }>("/llm/ping")
            .catch(() => ({
              data: { ok: false } as {
                ok: boolean;
                provider?: string;
                model?: string;
              },
            })),
        ]);

        if (pingRes.data?.provider) {
          setLlmLabel(
            pingRes.data.provider === "openrouter"
              ? "OpenRouter"
              : "Ollama (local)"
          );
        }
        setPlans(plansRes.data || []);

        if (topicsRes.data && topicsRes.data.length > 0) {
          const latestTopic = topicsRes.data[0];
          const { data: rm } = await api.get<RoadmapData>(
            `/roadmaps/${latestTopic.id}`
          );
          setRoadmap(rm);
          if (rm.nodes.length > 0) {
            setSelectedConcept(rm.nodes[0]);
          }
          const { data: gapData } = await api
            .get<GapReportData>(`/gaps?roadmap_id=${rm.topic_id}`)
            .catch(() => ({ data: null }));
          setGaps(gapData);
          if (screen === "landing" || screen === "auth") {
            setScreen("workspace");
          }
        } else {
          setScreen("setup");
        }
      } finally {
        setBootstrapped(true);
      }
    }

    bootstrap();
  }, [user?.token]);

  function handleMasteryUpdated(conceptId: number, newMastery: number) {
    setRoadmap((prev) => {
      if (!prev) return prev;
      return {
        ...prev,
        nodes: prev.nodes.map((c) =>
          c.id === conceptId ? { ...c, mastery_p_l: newMastery } : c
        ),
      };
    });
    setSelectedConcept((prev) =>
      prev && prev.id === conceptId ? { ...prev, mastery_p_l: newMastery } : prev
    );
  }

  function handleSignOut() {
    logout();
    setRoadmap(null);
    setSelectedConcept(null);
    setGaps(null);
    setPlans([]);
    setScreen("landing");
  }

  if (screen === "landing") {
    return (
      <LandingPage
        onGetStarted={() => setScreen(user?.token ? "setup" : "auth")}
        onSignIn={() => setScreen(user?.token ? "workspace" : "auth")}
      />
    );
  }

  if (screen === "auth" || !user?.token) {
    return (
      <AuthPage
        onSuccess={() => setScreen("workspace")}
        onBackHome={() => setScreen("landing")}
      />
    );
  }

  if (screen === "setup") {
    return (
      <SetupSpacePage
        onComplete={(rm) => {
          setRoadmap(rm);
          setSelectedConcept(rm.nodes[0] ?? null);
          setActiveNav("dashboard");
          setScreen("workspace");
        }}
        onSkipToDashboard={
          roadmap ? () => setScreen("workspace") : undefined
        }
      />
    );
  }

  const concepts = roadmap?.nodes ?? [];
  const normalizedMode = roadmap?.mode === "guided" ? "guided" : "free";

  return (
    <AppShell
      activeNav={activeNav}
      onNavigate={setActiveNav}
      user={user}
      onSignOut={handleSignOut}
      searchQuery={searchQuery}
      onSearchChange={setSearchQuery}
      topicTitle={roadmap?.title || (bootstrapped ? "New Topic" : "Loading...")}
      learningMode={normalizedMode}
      llmLabel={llmLabel}
      onOpenSetup={() => setScreen("setup")}
    >
      {activeNav === "dashboard" && (
        <DashboardPage
          roadmap={roadmap}
          gaps={gaps}
          plans={plans}
          searchQuery={searchQuery}
          onSelectConcept={setSelectedConcept}
          onNavigate={setActiveNav}
        />
      )}

      {activeNav === "tutor" && (
        <TutorPage
          concepts={concepts}
          selectedConcept={selectedConcept}
          onSelectConcept={setSelectedConcept}
          onMasteryUpdated={handleMasteryUpdated}
          onNavigate={setActiveNav}
        />
      )}

      {activeNav === "quiz" && (
        <QuickCheckPage
          selectedConcept={selectedConcept}
          onMasteryUpdated={handleMasteryUpdated}
        />
      )}

      {activeNav === "roadmap" && (
        <RoadmapPage
          roadmap={roadmap}
          selectedConcept={selectedConcept}
          onSelectConcept={setSelectedConcept}
          onRoadmapChange={(rm) => {
            setRoadmap(rm);
            if (rm.nodes.length > 0) setSelectedConcept(rm.nodes[0]);
          }}
          onNavigate={setActiveNav}
        />
      )}

      {activeNav === "sources" && (
        <SourcesPage
          topicId={roadmap?.topic_id}
          selectedConcept={selectedConcept}
          searchQuery={searchQuery}
        />
      )}

      {activeNav === "ocr" && (
        <OcrPage
          selectedConcept={selectedConcept}
          onMasteryUpdated={handleMasteryUpdated}
        />
      )}

      {activeNav === "gaps" && (
        <GapReportPage
          gaps={gaps}
          concepts={concepts}
          onSelectConcept={setSelectedConcept}
          onNavigate={setActiveNav}
        />
      )}

      {activeNav === "plan" && (
        <StudyPlanPage
          roadmap={roadmap}
          plans={plans}
          onPlansChange={setPlans}
        />
      )}

      {activeNav === "analytics" && (
        <AnalyticsPage
          concepts={concepts}
          selectedConcept={selectedConcept}
        />
      )}
    </AppShell>
  );
}
