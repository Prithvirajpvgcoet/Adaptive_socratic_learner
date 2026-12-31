import React, { useEffect, useState } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { BarChart3, Bell, Download, Send, X } from "lucide-react";
import { AnalyticsSummaryData, api, ReminderItem } from "../../api/client";

interface AnalyticsModalProps {
  onClose: () => void;
}

export const AnalyticsModal: React.FC<AnalyticsModalProps> = ({ onClose }) => {
  const [summary, setSummary] = useState<AnalyticsSummaryData | null>(null);
  const [selectedConceptId, setSelectedConceptId] = useState<number | null>(null);
  const [notifyTime, setNotifyTime] = useState("08:00");
  const [notifyEnabled, setNotifyEnabled] = useState(true);
  const [reminders, setReminders] = useState<ReminderItem[]>([]);
  const [sending, setSending] = useState(false);

  useEffect(() => {
    api.get<AnalyticsSummaryData>("/analytics/summary").then(({ data }) => {
      setSummary(data);
      if (data.trend_series.length > 0) {
        setSelectedConceptId(data.trend_series[0].concept_id);
      }
    });
    api
      .get<{ notify_time: string; notify_enabled: boolean }>("/notifications/preferences")
      .then(({ data }) => {
        setNotifyTime(data.notify_time);
        setNotifyEnabled(data.notify_enabled);
      });
    api.get<ReminderItem[]>("/notifications/history").then(({ data }) => setReminders(data));
  }, []);

  const handleDownloadPdf = async () => {
    const resp = await api.get("/analytics/report.pdf", { responseType: "blob" });
    const url = URL.createObjectURL(resp.data);
    const a = document.createElement("a");
    a.href = url;
    a.download = "socratic_progress_report.pdf";
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleSavePrefs = async () => {
    await api.patch("/notifications/preferences", {
      notify_time: notifyTime,
      notify_enabled: notifyEnabled,
    });
  };

  const handleSendNow = async () => {
    setSending(true);
    try {
      const { data } = await api.post<ReminderItem>("/notifications/send-now");
      setReminders((prev) => [data, ...prev]);
    } finally {
      setSending(false);
    }
  };

  const activeTrend =
    summary?.trend_series.find((t) => t.concept_id === selectedConceptId) ??
    summary?.trend_series[0];
  const lineData =
    activeTrend?.points.map((p) => ({
      step: `#${p.step}`,
      mastery: Math.round(p.p_l * 100),
      event: p.source_event,
    })) ?? [];

  return (
    <div className="fixed inset-0 z-50 bg-slate-900/45 flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl border border-slate-200 shadow-xl w-full max-w-5xl max-h-[90vh] flex flex-col overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-100 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <div className="h-9 w-9 rounded-xl bg-blue-900 text-white flex items-center justify-center">
              <BarChart3 className="w-4 h-4" />
            </div>
            <div>
              <h2 className="text-base font-bold text-slate-900">
                Notification &amp; Analytics Hub (Module 8)
              </h2>
              <p className="text-xs text-slate-500">
                Refinement trend lines, confidence-vs-competence scatter, heat-map &amp; daily reminders.
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handleDownloadPdf}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-blue-900 hover:bg-blue-800 text-white text-xs font-semibold"
            >
              <Download className="w-3.5 h-3.5" />
              Progress Report PDF
            </button>
            <button
              type="button"
              onClick={onClose}
              className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-100"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        <div className="p-5 overflow-y-auto space-y-5 text-xs">
          {!summary ? (
            <div className="py-10 text-center text-slate-500">Loading analytics...</div>
          ) : (
            <>
              {/* KPI Row */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div className="p-3.5 rounded-xl bg-blue-50 border border-blue-200">
                  <div className="text-[11px] text-blue-800">Overall Mastery</div>
                  <div className="text-xl font-extrabold text-blue-950">
                    {Math.round(summary.overall_mastery * 100)}%
                  </div>
                </div>
                <div className="p-3.5 rounded-xl bg-emerald-50 border border-emerald-200">
                  <div className="text-[11px] text-emerald-800">Mastered Concepts</div>
                  <div className="text-xl font-extrabold text-emerald-950">
                    {summary.mastered_count} / {summary.total_concepts}
                  </div>
                </div>
                <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200">
                  <div className="text-[11px] text-slate-600">Quiz Accuracy</div>
                  <div className="text-xl font-extrabold text-slate-900">
                    {Math.round(summary.quiz_accuracy * 100)}% ({summary.total_answers})
                  </div>
                </div>
                <div className="p-3.5 rounded-xl bg-amber-50 border border-amber-200">
                  <div className="text-[11px] text-amber-800">Study Streak</div>
                  <div className="text-xl font-extrabold text-amber-950">
                    {summary.study_streak_days} day(s)
                  </div>
                </div>
              </div>

              {/* Charts Row */}
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                <div className="p-4 rounded-xl border border-slate-200 bg-white">
                  <div className="flex items-center justify-between gap-2 mb-3">
                    <h3 className="font-bold text-slate-900">Mastery Refinement Trend</h3>
                    <select
                      value={activeTrend?.concept_id ?? ""}
                      onChange={(e) => setSelectedConceptId(Number(e.target.value))}
                      className="px-2 py-1 rounded-lg border border-slate-300 text-[11px]"
                    >
                      {summary.trend_series.map((t) => (
                        <option key={t.concept_id} value={t.concept_id}>
                          {t.concept_name}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="h-52">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={lineData}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                        <XAxis dataKey="step" fontSize={11} />
                        <YAxis domain={[0, 100]} fontSize={11} unit="%" />
                        <Tooltip />
                        <Line
                          type="monotone"
                          dataKey="mastery"
                          stroke="#1E3A8A"
                          strokeWidth={2.5}
                          dot={{ r: 4 }}
                        />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </div>

                <div className="p-4 rounded-xl border border-slate-200 bg-white">
                  <h3 className="font-bold text-slate-900 mb-3">
                    Confidence (1-5) vs. Actual Mastery P(L)%
                  </h3>
                  <div className="h-52">
                    {summary.calibration_scatter.length === 0 ? (
                      <div className="h-full flex items-center justify-center text-slate-400">
                        Submit a quiz with the confidence slider to populate scatter points.
                      </div>
                    ) : (
                      <ResponsiveContainer width="100%" height="100%">
                        <ScatterChart>
                          <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                          <XAxis
                            type="number"
                            dataKey="self_confidence"
                            name="Confidence"
                            domain={[1, 5]}
                            fontSize={11}
                          />
                          <YAxis
                            type="number"
                            dataKey="p_l_pct"
                            name="Mastery %"
                            domain={[0, 100]}
                            fontSize={11}
                            unit="%"
                          />
                          <Tooltip cursor={{ strokeDasharray: "3 3" }} />
                          <Scatter data={summary.calibration_scatter} fill="#2563EB" />
                        </ScatterChart>
                      </ResponsiveContainer>
                    )}
                  </div>
                </div>
              </div>

              {/* Concept Heat-Map */}
              <div className="p-4 rounded-xl border border-slate-200 bg-white">
                <h3 className="font-bold text-slate-900 mb-2.5">Concept Mastery Heat-Map</h3>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                  {summary.heatmap.map((cell) => {
                    const pct = Math.round(cell.p_l * 100);
                    const cls =
                      pct >= 80
                        ? "bg-emerald-100 border-emerald-300 text-emerald-950"
                        : pct >= 50
                        ? "bg-blue-100 border-blue-300 text-blue-950"
                        : "bg-rose-100 border-rose-300 text-rose-950";
                    return (
                      <div key={cell.concept_id} className={`p-2.5 rounded-xl border ${cls}`}>
                        <div className="font-bold truncate">{cell.concept_name}</div>
                        <div className="text-[10px] opacity-80 truncate">{cell.topic_title}</div>
                        <div className="font-extrabold mt-1">
                          {pct}% · {cell.attempts} tries
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>

              {/* Daily Reminder Settings */}
              <div className="p-4 rounded-xl border border-slate-200 bg-slate-50 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 font-bold text-slate-900">
                    <Bell className="w-4 h-4 text-blue-800" />
                    Daily Email Reminders (APScheduler + SMTP)
                  </div>
                  <div className="flex items-center gap-2">
                    <input
                      type="time"
                      value={notifyTime}
                      onChange={(e) => setNotifyTime(e.target.value)}
                      className="px-2 py-1 rounded border border-slate-300 bg-white"
                    />
                    <label className="inline-flex items-center gap-1 text-slate-700">
                      <input
                        type="checkbox"
                        checked={notifyEnabled}
                        onChange={(e) => setNotifyEnabled(e.target.checked)}
                      />
                      Enabled
                    </label>
                    <button
                      type="button"
                      onClick={handleSavePrefs}
                      className="px-2.5 py-1 rounded-lg bg-white border border-slate-300 hover:bg-slate-100 font-semibold"
                    >
                      Save
                    </button>
                    <button
                      type="button"
                      disabled={sending}
                      onClick={handleSendNow}
                      className="inline-flex items-center gap-1 px-3 py-1 rounded-lg bg-blue-900 hover:bg-blue-800 text-white font-semibold"
                    >
                      <Send className="w-3 h-3" />
                      Send Digest Now
                    </button>
                  </div>
                </div>

                {reminders.length > 0 && (
                  <div className="space-y-1.5">
                    {reminders.slice(0, 3).map((r) => (
                      <div
                        key={r.id}
                        className="p-2.5 rounded-lg bg-white border border-slate-200 flex items-center justify-between gap-2"
                      >
                        <div className="truncate">
                          <span className="font-semibold text-slate-900">{r.subject}</span>
                          <div className="text-[11px] text-slate-500 truncate">{r.body_preview}</div>
                        </div>
                        <span className="text-[10px] px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 font-semibold shrink-0">
                          {r.delivery_status}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
};
