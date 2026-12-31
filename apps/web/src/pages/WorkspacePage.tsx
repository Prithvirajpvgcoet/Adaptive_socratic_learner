import React, { useCallback, useEffect, useState } from "react";
import { BarChart3, BookOpen, BrainCircuit, Calendar, Camera, CheckCircle2, Circle, GitBranch, Lock, LogOut, PlusCircle } from "lucide-react";
import { api, ConceptItem, MasteryData, TopicItem } from "../api/client";
import { AuthUser } from "../stores/authStore";
import { SocraticChat } from "../components/chat/SocraticChat";
import { QuizPanel } from "../components/quiz/QuizPanel";
import { OcrAssessmentModal } from "../components/quiz/OcrAssessmentModal";
import { MasteryBar } from "../components/dashboard/MasteryBar";
import { GapReportCard } from "../components/dashboard/GapReportCard";
import { PlannerModal } from "../components/dashboard/PlannerModal";
import { AnalyticsModal } from "../components/dashboard/AnalyticsModal";
import { SourcesPanel } from "../components/course/SourcesPanel";
import { ResourcePanel } from "../components/course/ResourcePanel";
import { RoadmapView } from "../components/graph/RoadmapView";

interface WorkspacePageProps {
  user: AuthUser;
  onLogout: () => void;
}

export const WorkspacePage: React.FC<WorkspacePageProps> = ({ user, onLogout }) => {
  const [topics, setTopics] = useState<TopicItem[]>([]);
  const [selectedConcept, setSelectedConcept] = useState<ConceptItem | null>(null);
  const [mastery, setMastery] = useState<MasteryData | null>(null);
  const [llmStatus, setLlmStatus] = useState<string>("Checking LLM...");
  const [showSourcesModal, setShowSourcesModal] = useState(false);
  const [showRoadmapModal, setShowRoadmapModal] = useState(false);
  const [showOcrModal, setShowOcrModal] = useState(false);
  const [showGapModal, setShowGapModal] = useState(false);
  const [showPlannerModal, setShowPlannerModal] = useState(false);
  const [showAnalyticsModal, setShowAnalyticsModal] = useState(false);

  const fetchTopics = useCallback(async () => {
    const { data } = await api.get<TopicItem[]>("/topics");
    setTopics(data);
    setSelectedConcept((prev) => {
      if (prev) {
        for (const t of data) {
          const updated = t.concepts.find((c) => c.id === prev.id);
          if (updated) return updated;
        }
      }
      const bst = data[0]?.concepts.find((c) => c.name.includes("Binary Search")) ?? data[0]?.concepts[0];
      return bst ?? null;
    });
  }, []);

  const fetchMastery = useCallback(async (conceptId: number) => {
    const { data } = await api.get<MasteryData>(`/mastery/${conceptId}`);
    setMastery(data);
  }, []);

  useEffect(() => {
    fetchTopics();
    api
      .get<{ ok: boolean; provider: string; model?: string }>("/llm/ping")
      .then(({ data }) => {
        setLlmStatus(data.ok ? `${data.provider} (${data.model})` : `${data.provider} offline`);
      })
      .catch(() => setLlmStatus("API offline"));
  }, [fetchTopics]);

  useEffect(() => {
    if (selectedConcept) {
      fetchMastery(selectedConcept.id);
    }
  }, [selectedConcept, fetchMastery]);

  const handleMasteryUpdated = () => {
    fetchTopics();
    if (selectedConcept) fetchMastery(selectedConcept.id);
  };

  const activeTopic = topics[0];

  return (
    <div className="min-h-screen flex flex-col bg-slate-50">
      {/* Top Bar */}
      <header className="h-14 bg-white border-b border-slate-200 px-5 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="h-8 w-8 rounded-lg bg-blue-900 text-white flex items-center justify-center">
            <BookOpen className="w-4 h-4" />
          </div>
          <span className="font-bold text-slate-900">Socratic Tutor</span>
          {activeTopic && selectedConcept && (
            <span className="hidden md:inline text-xs text-slate-500 ml-4">
              {activeTopic.title} &rsaquo;{" "}
              <strong className="text-slate-800">{selectedConcept.name}</strong>
            </span>
          )}
        </div>

        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => setShowRoadmapModal(true)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-800 text-xs font-semibold transition"
          >
            <GitBranch className="w-3.5 h-3.5 text-blue-800" />
            Roadmap DAG
          </button>
          {selectedConcept && (
            <button
              type="button"
              onClick={() => setShowOcrModal(true)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-800 text-xs font-semibold transition"
            >
              <Camera className="w-3.5 h-3.5 text-blue-800" />
              Handwritten OCR
            </button>
          )}
          <button
            type="button"
            onClick={() => setShowGapModal(true)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-800 text-xs font-semibold transition"
          >
            <BrainCircuit className="w-3.5 h-3.5 text-blue-800" />
            Gap Report
          </button>
          <button
            type="button"
            onClick={() => setShowPlannerModal(true)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-800 text-xs font-semibold transition"
          >
            <Calendar className="w-3.5 h-3.5 text-blue-800" />
            Study Plan
          </button>
          <button
            type="button"
            onClick={() => setShowAnalyticsModal(true)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-800 text-xs font-semibold transition"
          >
            <BarChart3 className="w-3.5 h-3.5 text-blue-800" />
            Analytics
          </button>
          <span className="hidden sm:inline-block text-[11px] px-2.5 py-1 rounded-full bg-slate-100 text-slate-600 font-medium">
            LLM: {llmStatus}
          </span>
          {mastery && (
            <div className="flex items-center gap-2 px-3 py-1 rounded-full bg-blue-50 text-blue-900 text-xs font-semibold">
              <span>{Math.round(mastery.p_l * 100)}%</span>
              <span>{mastery.status}</span>
            </div>
          )}
          <div className="text-xs font-semibold text-slate-700">{user.name}</div>
          <button
            type="button"
            onClick={onLogout}
            title="Sign out"
            className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-100 hover:text-slate-800"
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </header>

      {/* Main 3-Column Layout */}
      <main className="flex-1 max-w-7xl w-full mx-auto p-4 grid grid-cols-1 lg:grid-cols-12 gap-4">
        {/* Left Sidebar: Topics & Concepts + Add Source */}
        <aside className="lg:col-span-3 bg-white rounded-2xl border border-slate-200 shadow-sm p-4 flex flex-col">
          <div className="flex items-center justify-between mb-3">
            <div>
              <div className="text-[11px] font-bold tracking-wider uppercase text-slate-400">
                Course Roadmap
              </div>
              <h2 className="text-sm font-bold text-slate-900">
                {activeTopic?.title ?? "Knowledge Graph"}
              </h2>
            </div>
            <button
              type="button"
              onClick={() => setShowSourcesModal(true)}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-blue-900 hover:bg-blue-800 text-white text-[11px] font-semibold transition"
            >
              <PlusCircle className="w-3.5 h-3.5" />
              Add Source
            </button>
          </div>

          <div className="space-y-3 flex-1 overflow-y-auto">
            {topics.map((topic) => (
              <div key={topic.id} className="space-y-1.5">
                {topics.length > 1 && (
                  <div className="text-[11px] font-bold text-slate-500 px-1 pt-1">{topic.title}</div>
                )}
                {topic.concepts.map((c) => {
                  const isSelected = selectedConcept?.id === c.id;
                  const pct = Math.round(c.mastery_p_l * 100);
                  const isLocked = c.lock_state === "locked";
                  return (
                    <button
                      key={c.id}
                      type="button"
                      disabled={isLocked}
                      title={isLocked ? "Locked in Guided mode — master prerequisites to 80% first" : c.description}
                      onClick={() => setSelectedConcept(c)}
                      className={`w-full text-left p-2.5 rounded-xl border transition flex items-center justify-between ${
                        isLocked
                          ? "border-slate-100 bg-slate-50 opacity-55 cursor-not-allowed"
                          : isSelected
                          ? "border-blue-600 bg-blue-50/70"
                          : "border-slate-100 hover:bg-slate-50"
                      }`}
                    >
                      <div className="flex items-center gap-2 min-w-0">
                        {c.lock_state === "mastered" ? (
                          <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                        ) : isLocked ? (
                          <Lock className="w-4 h-4 text-slate-400 shrink-0" />
                        ) : (
                          <Circle className="w-4 h-4 text-blue-600 shrink-0" />
                        )}
                        <div className="truncate">
                          <div className="text-xs font-semibold text-slate-900 truncate">{c.name}</div>
                          <div className="text-[11px] text-slate-500">
                            {isLocked ? "Locked" : c.status}
                          </div>
                        </div>
                      </div>
                      <span className="text-xs font-bold text-slate-700 ml-2">{pct}%</span>
                    </button>
                  );
                })}
              </div>
            ))}
          </div>
        </aside>

        {/* Center: Socratic Tutor Chat */}
        <section className="lg:col-span-6 h-[680px]">
          {selectedConcept ? (
            <SocraticChat conceptId={selectedConcept.id} conceptName={selectedConcept.name} />
          ) : (
            <div className="h-full bg-white rounded-2xl border border-slate-200 flex items-center justify-center text-sm text-slate-500">
              Loading concepts...
            </div>
          )}
        </section>

        {/* Right: Quick Check Quiz + BKT Mastery + Curated Resources */}
        <aside className="lg:col-span-3 space-y-4">
          {selectedConcept && (
            <>
              <QuizPanel conceptId={selectedConcept.id} onMasteryUpdated={handleMasteryUpdated} />
              <MasteryBar mastery={mastery} />
              <ResourcePanel
                conceptId={selectedConcept.id}
                conceptName={selectedConcept.name}
                onSourceAdded={fetchTopics}
              />
            </>
          )}
        </aside>
      </main>

      {showSourcesModal && (
        <SourcesPanel
          topicId={activeTopic?.id}
          onSourceReady={fetchTopics}
          onClose={() => setShowSourcesModal(false)}
        />
      )}

      {showRoadmapModal && (
        <RoadmapView
          topicId={selectedConcept?.topic_id ?? activeTopic?.id}
          onSelectConcept={(cid) => {
            for (const t of topics) {
              const found = t.concepts.find((c) => c.id === cid);
              if (found) setSelectedConcept(found);
            }
          }}
          onTopicsChanged={fetchTopics}
          onClose={() => setShowRoadmapModal(false)}
        />
      )}

      {showOcrModal && selectedConcept && (
        <OcrAssessmentModal
          conceptId={selectedConcept.id}
          conceptName={selectedConcept.name}
          onMasteryUpdated={handleMasteryUpdated}
          onClose={() => setShowOcrModal(false)}
        />
      )}

      {showGapModal && (
        <GapReportCard
          topicId={selectedConcept?.topic_id ?? activeTopic?.id}
          onSelectConcept={(cid) => {
            for (const t of topics) {
              const found = t.concepts.find((c) => c.id === cid);
              if (found) setSelectedConcept(found);
            }
          }}
          onClose={() => setShowGapModal(false)}
        />
      )}

      {showPlannerModal && (
        <PlannerModal
          topics={topics}
          defaultTopicId={selectedConcept?.topic_id ?? activeTopic?.id}
          onSelectConcept={(cid) => {
            for (const t of topics) {
              const found = t.concepts.find((c) => c.id === cid);
              if (found) setSelectedConcept(found);
            }
          }}
          onClose={() => setShowPlannerModal(false)}
        />
      )}

      {showAnalyticsModal && <AnalyticsModal onClose={() => setShowAnalyticsModal(false)} />}
    </div>
  );
};
