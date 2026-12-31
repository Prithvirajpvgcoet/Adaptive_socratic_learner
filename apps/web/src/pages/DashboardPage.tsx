import React from "react";
import { Card, PillBadge, StatCard } from "../components/ui/Primitives";
import {
  GapReportData,
  NavSection,
  RoadmapData,
  RoadmapNodeItem,
  StudyPlanData,
} from "../types";

interface DashboardPageProps {
  roadmap: RoadmapData | null;
  gaps: GapReportData | null;
  plans: StudyPlanData[];
  searchQuery: string;
  onSelectConcept: (concept: RoadmapNodeItem) => void;
  onNavigate: (nav: NavSection) => void;
}

export const DashboardPage: React.FC<DashboardPageProps> = ({
  roadmap,
  gaps,
  plans,
  searchQuery,
  onSelectConcept,
  onNavigate,
}) => {
  const concepts = roadmap?.nodes ?? [];
  const filteredConcepts = searchQuery.trim()
    ? concepts.filter((c) =>
        c.name.toLowerCase().includes(searchQuery.toLowerCase())
      )
    : concepts;

  const avgMastery = concepts.length
    ? Math.round(
        (concepts.reduce((sum, c) => sum + c.mastery_p_l, 0) /
          concepts.length) *
          100
      )
    : 0;
  const masteredCount = concepts.filter((c) => c.mastery_p_l >= 0.8).length;

  const activePlan = plans[0];
  const pendingTasks = (activePlan?.tasks ?? []).filter((t) => !t.done);
  const dueTodayCount = pendingTasks.slice(0, 2).length;

  let daysToExam = "—";
  if (roadmap?.exam_date) {
    const diff = Math.ceil(
      (new Date(roadmap.exam_date).getTime() - Date.now()) /
        (1000 * 60 * 60 * 24)
    );
    daysToExam = String(Math.max(0, diff));
  }

  const rootCauseIds = new Set(
    (gaps?.weak_concepts ?? [])
      .map((w) => w.root_cause_concept_id)
      .filter((id): id is number => id != null)
  );

  const rankedConcepts = [...filteredConcepts].sort(
    (a, b) => a.mastery_p_l - b.mastery_p_l
  );

  return (
    <div className="space-y-6">
      <h1 className="text-3xl font-bold tracking-tight text-slate-900">
        Your learning today
      </h1>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Overall mastery" value={`${avgMastery}%`} />
        <StatCard
          label="Mastered concepts"
          value={`${masteredCount} / ${concepts.length}`}
        />
        <StatCard label="Due today" value={dueTodayCount} />
        <StatCard label="Days to exam" value={daysToExam} />
      </div>

      <div className="grid gap-5 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <h2 className="text-base font-bold text-slate-900">
            Concepts ranked by priority
          </h2>

          {rankedConcepts.length === 0 ? (
            <p className="mt-4 text-sm text-slate-500">
              No concepts found yet. Build a roadmap or adjust your search.
            </p>
          ) : (
            <div className="mt-4 overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-slate-100 text-xs font-semibold text-slate-500">
                    <th className="pb-3 pr-4">Concept</th>
                    <th className="pb-3 pr-4">Mastery</th>
                    <th className="pb-3 pr-4">Next action</th>
                    <th className="pb-3 text-right" />
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {rankedConcepts.map((c) => {
                    const pct = Math.round(c.mastery_p_l * 100);
                    const isMastered = pct >= 80;
                    const isRoot = rootCauseIds.has(c.id);
                    const isVeryWeak = pct < 35 && !isRoot;

                    let nextAction = "Tutor session";
                    if (isMastered) nextAction = "Extension question";
                    else if (isVeryWeak) nextAction = "Fix prerequisite first";

                    return (
                      <tr
                        key={c.id}
                        onClick={() => {
                          onSelectConcept(c);
                          onNavigate("tutor");
                        }}
                        className="cursor-pointer transition hover:bg-slate-50/80"
                      >
                        <td className="py-3.5 pr-4 font-medium text-slate-800">
                          {c.name}
                        </td>
                        <td className="py-3.5 pr-4 text-slate-600">{pct}%</td>
                        <td className="py-3.5 pr-4 text-slate-600">
                          {nextAction}
                        </td>
                        <td className="py-3.5 text-right">
                          {isMastered ? (
                            <PillBadge tone="green">Mastered</PillBadge>
                          ) : isVeryWeak ? (
                            <PillBadge tone="red">Needs prerequisite</PillBadge>
                          ) : (
                            <PillBadge tone="amber">
                              {isRoot ? "Root cause" : "Weak"}
                            </PillBadge>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <Card className="flex flex-col justify-between">
          <div>
            <h2 className="text-base font-bold text-slate-900">
              Today&apos;s plan
            </h2>
            <div className="mt-4 space-y-4">
              {pendingTasks.length === 0 ? (
                <p className="text-sm text-slate-500">
                  No tasks scheduled yet. Visit Study plan to generate one.
                </p>
              ) : (
                pendingTasks.slice(0, 3).map((task) => (
                  <div key={task.id} className="space-y-1.5">
                    <div className="text-sm font-medium text-slate-800">
                      {task.concept_name || task.task_kind} · {task.minutes}{" "}
                      min
                    </div>
                    <PillBadge tone="amber">Open</PillBadge>
                  </div>
                ))
              )}
            </div>
          </div>

          <button
            type="button"
            onClick={() => onNavigate("tutor")}
            className="mt-6 w-full rounded-full bg-[#1D3B8B] py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-[#173074]"
          >
            Start studying
          </button>
        </Card>
      </div>
    </div>
  );
};
