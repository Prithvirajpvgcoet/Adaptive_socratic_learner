import React, { useState } from "react";
import { api } from "../api/client";
import { Card, PillBadge } from "../components/ui/Primitives";
import { RoadmapData, StudyPlanData } from "../types";

interface StudyPlanPageProps {
  roadmap: RoadmapData | null;
  plans: StudyPlanData[];
  onPlansChange: (plans: StudyPlanData[]) => void;
}

export const StudyPlanPage: React.FC<StudyPlanPageProps> = ({
  roadmap,
  plans,
  onPlansChange,
}) => {
  const [examDate, setExamDate] = useState(roadmap?.exam_date || "2027-01-21");
  const [dailyMinutes, setDailyMinutes] = useState(60);
  const [busy, setBusy] = useState(false);

  const activePlan = plans[0] ?? null;

  async function handleBuildPlan(e: React.FormEvent) {
    e.preventDefault();
    if (!roadmap) return;
    setBusy(true);
    try {
      const { data } = await api.post<StudyPlanData>("/plans", {
        topic_id: roadmap.topic_id,
        exam_date: examDate,
        daily_minutes: dailyMinutes,
      });
      onPlansChange([data, ...plans.filter((p) => p.id !== data.id)]);
    } finally {
      setBusy(false);
    }
  }

  async function handleReplan() {
    if (!activePlan) return;
    setBusy(true);
    try {
      const { data } = await api.post<StudyPlanData>(
        `/plans/${activePlan.id}/replan`
      );
      onPlansChange(plans.map((p) => (p.id === data.id ? data : p)));
    } finally {
      setBusy(false);
    }
  }

  async function handleExportIcs() {
    if (!activePlan) return;
    const { data } = await api.get(`/plans/${activePlan.id}/ics`, {
      responseType: "blob",
    });
    const url = URL.createObjectURL(new Blob([data]));
    const a = document.createElement("a");
    a.href = url;
    a.download = "socratic-study-plan.ics";
    a.click();
    URL.revokeObjectURL(url);
  }

  async function handleToggleTask(taskId: number, currentDone: boolean) {
    if (!activePlan) return;
    await api.patch(`/plans/tasks/${taskId}`, { done: !currentDone });
    const updatedTasks = activePlan.tasks.map((t) =>
      t.id === taskId ? { ...t, done: !currentDone } : t
    );
    onPlansChange(
      plans.map((p) =>
        p.id === activePlan.id ? { ...p, tasks: updatedTasks } : p
      )
    );
  }

  const todayIso = new Date().toISOString().slice(0, 10);

  return (
    <div className="space-y-5">
      <h1 className="text-3xl font-bold tracking-tight text-slate-900">
        Study plan
      </h1>

      {/* Top Build Plan Bar */}
      <Card className="p-3">
        <form
          onSubmit={handleBuildPlan}
          className="flex flex-wrap items-center gap-3"
        >
          <div className="flex-1 min-w-[180px] rounded-full border border-slate-200 px-4 py-2 text-sm text-slate-700">
            {roadmap?.title || "Select a topic"}
          </div>
          <input
            type="date"
            value={examDate}
            onChange={(e) => setExamDate(e.target.value)}
            className="rounded-full border border-slate-200 px-4 py-2 text-sm text-slate-700 focus:border-[#1D3B8B] focus:outline-none"
          />
          <div className="flex items-center gap-1.5 rounded-full border border-slate-200 px-4 py-2 text-sm text-slate-700">
            <input
              type="number"
              min={15}
              max={240}
              value={dailyMinutes}
              onChange={(e) => setDailyMinutes(Number(e.target.value))}
              className="w-12 bg-transparent text-center font-medium focus:outline-none"
            />
            <span className="text-xs text-slate-500">min / day</span>
          </div>
          <button
            type="submit"
            disabled={busy || !roadmap}
            className="rounded-full bg-[#1D3B8B] px-6 py-2 text-sm font-semibold text-white transition hover:bg-[#173074] disabled:opacity-50"
          >
            {busy ? "Building..." : "Build plan"}
          </button>
        </form>
      </Card>

      {/* Main 2-Column Grid */}
      <div className="grid gap-5 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <h2 className="text-base font-bold text-slate-900">Upcoming tasks</h2>
          {!activePlan || activePlan.tasks.length === 0 ? (
            <p className="mt-4 text-sm text-slate-500">
              Click Build plan above to schedule revision before your exam.
            </p>
          ) : (
            <div className="mt-4 overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-slate-100 text-xs font-semibold text-slate-500">
                    <th className="pb-3 pr-4">Date</th>
                    <th className="pb-3 pr-4">Concept</th>
                    <th className="pb-3 pr-4">Task</th>
                    <th className="pb-3 pr-4">Time</th>
                    <th className="pb-3 text-right" />
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {activePlan.tasks.map((task) => {
                    const isToday = task.scheduled_date.startsWith(todayIso);
                    return (
                      <tr
                        key={task.id}
                        onClick={() => handleToggleTask(task.id, task.done)}
                        className="cursor-pointer transition hover:bg-slate-50/80"
                      >
                        <td className="py-3.5 pr-4 text-slate-700">
                          {new Date(task.scheduled_date).toLocaleDateString(
                            "en-GB",
                            {
                              weekday: "short",
                              day: "numeric",
                              month: "short",
                            }
                          )}
                        </td>
                        <td className="py-3.5 pr-4 font-medium text-slate-800">
                          {task.concept_name || "Concept review"}
                        </td>
                        <td className="py-3.5 pr-4 capitalize text-slate-600">
                          {task.task_kind.replace("_", " ")}
                        </td>
                        <td className="py-3.5 pr-4 text-slate-600">
                          {task.minutes} min
                        </td>
                        <td className="py-3.5 text-right">
                          {task.done ? (
                            <PillBadge tone="green">Done</PillBadge>
                          ) : isToday ? (
                            <PillBadge tone="blue">Today</PillBadge>
                          ) : (
                            <PillBadge tone="slate">Planned</PillBadge>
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

        <Card className="flex flex-col justify-between h-fit">
          <div>
            <h2 className="text-base font-bold text-slate-900">
              Keep on track
            </h2>
            <p className="mt-2 text-xs leading-relaxed text-slate-500">
              Missed a day? The plan reschedules unfinished tasks.
            </p>
          </div>
          <div className="mt-5 space-y-2.5">
            <button
              type="button"
              disabled={busy || !activePlan}
              onClick={handleReplan}
              className="w-full rounded-full bg-[#1D3B8B] py-2.5 text-xs font-semibold text-white transition hover:bg-[#173074] disabled:opacity-50"
            >
              Replan missed tasks
            </button>
            <button
              type="button"
              disabled={!activePlan}
              onClick={handleExportIcs}
              className="w-full rounded-full border border-[#1D3B8B] bg-white py-2.5 text-xs font-semibold text-[#1D3B8B] transition hover:bg-slate-50 disabled:opacity-50"
            >
              Export .ics calendar
            </button>
          </div>
        </Card>
      </div>
    </div>
  );
};
