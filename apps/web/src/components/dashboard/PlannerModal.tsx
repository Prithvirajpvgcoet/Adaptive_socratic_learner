import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  Calendar,
  CheckCircle2,
  Circle,
  Download,
  RefreshCw,
  X,
} from "lucide-react";
import { api, PlanTaskItem, StudyPlanData, TopicItem } from "../../api/client";

interface PlannerModalProps {
  topics: TopicItem[];
  defaultTopicId?: number;
  onSelectConcept: (conceptId: number) => void;
  onClose: () => void;
}

function defaultExamDate(): string {
  const d = new Date();
  d.setDate(d.getDate() + 14);
  return d.toISOString().slice(0, 10);
}

export const PlannerModal: React.FC<PlannerModalProps> = ({
  topics,
  defaultTopicId,
  onSelectConcept,
  onClose,
}) => {
  const [topicId, setTopicId] = useState<number>(defaultTopicId ?? topics[0]?.id ?? 0);
  const [examDate, setExamDate] = useState<string>(defaultExamDate());
  const [dailyMinutes, setDailyMinutes] = useState<number>(90);
  const [plan, setPlan] = useState<StudyPlanData | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .get<StudyPlanData[]>("/plans")
      .then(({ data }) => {
        if (data.length > 0) setPlan(data[0]);
      })
      .catch(() => {});
  }, []);

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!topicId) return;
    setLoading(true);
    setError(null);
    try {
      const { data } = await api.post<StudyPlanData>("/plans", {
        topic_id: topicId,
        exam_date: examDate,
        daily_minutes: dailyMinutes,
      });
      setPlan(data);
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ??
        "Could not generate study plan.";
      setError(detail);
    } finally {
      setLoading(false);
    }
  };

  const handleReplan = async () => {
    if (!plan) return;
    setLoading(true);
    try {
      const { data } = await api.post<StudyPlanData>(`/plans/${plan.id}/replan`);
      setPlan(data);
    } finally {
      setLoading(false);
    }
  };

  const handleToggleTask = async (task: PlanTaskItem) => {
    const { data } = await api.patch<PlanTaskItem>(`/plans/tasks/${task.id}`, {
      done: !task.done,
    });
    setPlan((prev) =>
      prev ? { ...prev, tasks: prev.tasks.map((t) => (t.id === task.id ? data : t)) } : prev
    );
  };

  const handleDownloadIcs = async () => {
    if (!plan) return;
    const resp = await api.get(`/plans/${plan.id}/ics`, { responseType: "blob" });
    const url = URL.createObjectURL(resp.data);
    const a = document.createElement("a");
    a.href = url;
    a.download = `study_plan_${plan.id}.ics`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const todayStr = new Date().toISOString().slice(0, 10);

  return (
    <div className="fixed inset-0 z-50 bg-slate-900/45 flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl border border-slate-200 shadow-xl w-full max-w-3xl max-h-[88vh] flex flex-col overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-100 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="h-9 w-9 rounded-xl bg-blue-900 text-white flex items-center justify-center">
              <Calendar className="w-4 h-4" />
            </div>
            <div>
              <h2 className="text-base font-bold text-slate-900">
                Deadline-Aware Study Planner (Module 7)
              </h2>
              <p className="text-xs text-slate-500">
                Spaced repetition (R = e^(-t/s)), topological order, 15% revision buffer &amp; .ics export.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-100"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <form
          onSubmit={handleGenerate}
          className="px-5 py-3 bg-slate-50 border-b border-slate-200 flex flex-wrap items-end gap-2.5 text-xs"
        >
          <div className="flex-1 min-w-[160px]">
            <label className="block font-semibold text-slate-700 mb-1">Topic</label>
            <select
              value={topicId}
              onChange={(e) => setTopicId(Number(e.target.value))}
              className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white"
            >
              {topics.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.title}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block font-semibold text-slate-700 mb-1">Exam Date</label>
            <input
              type="date"
              required
              value={examDate}
              onChange={(e) => setExamDate(e.target.value)}
              className="px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white"
            />
          </div>
          <div>
            <label className="block font-semibold text-slate-700 mb-1">Min / Day</label>
            <input
              type="number"
              min={15}
              max={480}
              step={15}
              value={dailyMinutes}
              onChange={(e) => setDailyMinutes(Number(e.target.value))}
              className="w-24 px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white"
            />
          </div>
          <button
            type="submit"
            disabled={loading}
            className="px-4 py-1.5 rounded-lg bg-blue-900 hover:bg-blue-800 text-white font-semibold disabled:opacity-60 h-[34px]"
          >
            {loading ? "Scheduling..." : "Build Plan"}
          </button>
        </form>

        <div className="p-5 overflow-y-auto space-y-4 text-xs">
          {error && (
            <div className="p-2.5 rounded-lg bg-rose-50 border border-rose-200 text-rose-800">
              {error}
            </div>
          )}

          {plan && (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <span className="font-bold text-sm text-slate-900">{plan.topic_title}</span>
                  <span className="text-slate-500 ml-2">
                    Exam: {plan.exam_date} · {plan.daily_minutes}m/day ·{" "}
                    {plan.total_scheduled_minutes}m scheduled
                  </span>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={handleReplan}
                    disabled={loading}
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 font-semibold text-slate-700"
                  >
                    <RefreshCw className="w-3.5 h-3.5" />
                    Replan Missed
                  </button>
                  <button
                    type="button"
                    onClick={handleDownloadIcs}
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-emerald-700 hover:bg-emerald-600 text-white font-semibold"
                  >
                    <Download className="w-3.5 h-3.5" />
                    Export .ics Calendar
                  </button>
                </div>
              </div>

              {plan.impossible_deadline && plan.warning_message && (
                <div className="p-3 rounded-xl bg-amber-50 border border-amber-300 text-amber-900 flex items-start gap-2">
                  <AlertTriangle className="w-4 h-4 text-amber-700 shrink-0 mt-0.5" />
                  <span>{plan.warning_message}</span>
                </div>
              )}

              <div className="space-y-2">
                {plan.tasks.map((task) => {
                  const isToday = task.scheduled_date === todayStr;
                  return (
                    <div
                      key={task.id}
                      className={`p-3 rounded-xl border flex items-center justify-between gap-3 ${
                        task.done
                          ? "bg-emerald-50/50 border-emerald-200 opacity-75"
                          : isToday
                          ? "bg-blue-50/50 border-blue-200"
                          : "bg-white border-slate-200"
                      }`}
                    >
                      <div className="flex items-center gap-2.5 min-w-0">
                        <button
                          type="button"
                          onClick={() => handleToggleTask(task)}
                          className="shrink-0"
                        >
                          {task.done ? (
                            <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                          ) : (
                            <Circle className="w-4 h-4 text-slate-400 hover:text-blue-700" />
                          )}
                        </button>
                        <div className="min-w-0">
                          <div className="flex items-center gap-2 flex-wrap">
                            <span
                              className={`font-bold ${
                                task.done ? "line-through text-slate-500" : "text-slate-900"
                              }`}
                            >
                              {task.concept_name}
                            </span>
                            <span className="text-[10px] px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 font-semibold">
                              {task.task_kind.replace("_", " ")}
                            </span>
                            {isToday && (
                              <span className="text-[10px] px-2 py-0.5 rounded-full bg-blue-100 text-blue-900 font-bold">
                                Today
                              </span>
                            )}
                          </div>
                          <div className="text-[11px] text-slate-500">
                            {task.scheduled_date} · {task.minutes} min · priority {task.priority_score}
                          </div>
                        </div>
                      </div>
                      <button
                        type="button"
                        onClick={() => {
                          onSelectConcept(task.concept_id);
                          onClose();
                        }}
                        className="text-blue-900 font-semibold hover:underline shrink-0"
                      >
                        Study
                      </button>
                    </div>
                  );
                })}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
};
