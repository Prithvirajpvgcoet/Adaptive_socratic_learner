import React, { useEffect, useState } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../api/client";
import { Card, PillBadge, StatCard } from "../components/ui/Primitives";
import { AnalyticsSummaryData, RoadmapNodeItem } from "../types";

interface AnalyticsPageProps {
  concepts: RoadmapNodeItem[];
  selectedConcept: RoadmapNodeItem | null;
}

export const AnalyticsPage: React.FC<AnalyticsPageProps> = ({
  concepts,
  selectedConcept,
}) => {
  const [summary, setSummary] = useState<AnalyticsSummaryData | null>(null);
  const [trend, setTrend] = useState<{ label: string; score: number }[]>([]);
  const [notifyTime, setNotifyTime] = useState("08:00");
  const [notifyEnabled, setNotifyEnabled] = useState(true);
  const [toast, setToast] = useState("");

  useEffect(() => {
    api
      .get<AnalyticsSummaryData>("/analytics/summary")
      .then(({ data }) => setSummary(data))
      .catch(() => {});

    api
      .get<{ notify_time: string; notify_enabled: boolean }>(
        "/notifications/preferences"
      )
      .then(({ data }) => {
        setNotifyTime(data.notify_time || "08:00");
        setNotifyEnabled(Boolean(data.notify_enabled));
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (!selectedConcept) return;
    api
      .get<{ mastery_score: number; recorded_at: string }[]>(
        `/mastery/history/${selectedConcept.id}`
      )
      .then(({ data }) => {
        if (data.length > 0) {
          setTrend(
            data.map((pt, i) => ({
              label: `T${i + 1}`,
              score: Math.round(pt.mastery_score * 100),
            }))
          );
        } else {
          setTrend([
            {
              label: "Now",
              score: Math.round(selectedConcept.mastery_p_l * 100),
            },
          ]);
        }
      })
      .catch(() => {
        setTrend([
          {
            label: "Now",
            score: Math.round(selectedConcept.mastery_p_l * 100),
          },
        ]);
      });
  }, [selectedConcept?.id]);

  async function handleDownloadReport() {
    const { data } = await api.get("/analytics/report.pdf", {
      responseType: "blob",
    });
    const url = URL.createObjectURL(new Blob([data]));
    const a = document.createElement("a");
    a.href = url;
    a.download = "socratic-progress-report.pdf";
    a.click();
    URL.revokeObjectURL(url);
  }

  async function handleSendDigest() {
    await api.post("/notifications/send-now");
    setToast("Digest sent (check notification history / SMTP config).");
  }

  async function handleSaveReminder(e: React.FormEvent) {
    e.preventDefault();
    await api.patch("/notifications/preferences", {
      notify_time: notifyTime,
      notify_enabled: notifyEnabled,
    });
    setToast("Reminder preferences saved.");
  }

  const overallPct = summary
    ? Math.round(summary.overall_mastery * 100)
    : concepts.length
      ? Math.round(
          (concepts.reduce((s, c) => s + c.mastery_p_l, 0) / concepts.length) *
            100
        )
      : 0;
  const masteredCount =
    summary?.mastered_count ??
    concepts.filter((c) => c.mastery_p_l >= 0.8).length;
  const totalCount = summary?.total_concepts ?? concepts.length;
  const accuracyPct = summary ? Math.round(summary.quiz_accuracy * 100) : 0;
  const streakDays = summary?.study_streak_days ?? 0;

  return (
    <div className="space-y-5">
      <h1 className="text-3xl font-bold tracking-tight text-slate-900">
        Analytics and reminders
      </h1>

      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          onClick={handleDownloadReport}
          className="rounded-full bg-[#1D3B8B] px-5 py-2 text-xs font-semibold text-white transition hover:bg-[#173074]"
        >
          Download progress report
        </button>
        <button
          type="button"
          onClick={handleSendDigest}
          className="rounded-full border border-[#1D3B8B] bg-white px-5 py-2 text-xs font-semibold text-[#1D3B8B] transition hover:bg-slate-50"
        >
          Send digest now
        </button>
        {toast && <span className="text-xs text-slate-600">{toast}</span>}
      </div>

      {/* 4 KPI Stat Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Overall mastery" value={`${overallPct}%`} />
        <StatCard
          label="Mastered"
          value={`${masteredCount} / ${totalCount}`}
        />
        <StatCard label="Quiz accuracy" value={`${accuracyPct}%`} />
        <StatCard label="Study streak" value={`${streakDays} days`} />
      </div>

      {/* Trend Chart + Daily Reminder */}
      <div className="grid gap-5 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <h2 className="text-base font-bold text-slate-900">
            Mastery trend · {selectedConcept?.name || "All concepts"}
          </h2>
          <div className="mt-4 h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={trend}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Line
                  type="monotone"
                  dataKey="score"
                  stroke="#1D3B8B"
                  strokeWidth={2.5}
                  dot={{ r: 4, fill: "#1D3B8B" }}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card>
          <h2 className="text-base font-bold text-slate-900">
            Daily email reminder
          </h2>
          <form onSubmit={handleSaveReminder} className="mt-4 space-y-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700">
                Send at
              </label>
              <input
                type="time"
                value={notifyTime}
                onChange={(e) => setNotifyTime(e.target.value)}
                className="mt-1.5 w-full rounded-full border border-slate-200 px-4 py-2 text-sm text-slate-900 focus:border-[#1D3B8B] focus:outline-none"
              />
            </div>

            <button
              type="button"
              onClick={() => setNotifyEnabled((v) => !v)}
              className="block"
            >
              <PillBadge tone={notifyEnabled ? "green" : "slate"}>
                {notifyEnabled ? "Enabled" : "Disabled"}
              </PillBadge>
            </button>

            <button
              type="submit"
              className="w-full rounded-full bg-[#1D3B8B] py-2.5 text-sm font-semibold text-white transition hover:bg-[#173074]"
            >
              Save
            </button>
          </form>
        </Card>
      </div>

      {/* Concept Heat-Map */}
      <Card>
        <h2 className="text-base font-bold text-slate-900">Concept heat-map</h2>
        <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {concepts.map((c) => {
            const pct = Math.round(c.mastery_p_l * 100);
            const strong = pct >= 70;
            return (
              <div
                key={c.id}
                className={`rounded-xl px-4 py-3 ${
                  strong
                    ? "bg-emerald-50 text-emerald-900"
                    : "bg-rose-50 text-rose-900"
                }`}
              >
                <div className="text-sm font-bold">{c.name}</div>
                <div className="mt-0.5 text-xs font-medium opacity-80">
                  {pct}%
                </div>
              </div>
            );
          })}
        </div>
      </Card>
    </div>
  );
};
