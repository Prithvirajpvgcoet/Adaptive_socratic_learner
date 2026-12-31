import React, { useState } from "react";
import { api } from "../api/client";
import { Card } from "../components/ui/Primitives";
import { RoadmapData } from "../types";

type SourceTab = "youtube" | "course_text" | "notes" | "pdf";

interface SetupSpacePageProps {
  onComplete: (roadmap: RoadmapData) => void;
  onSkipToDashboard?: () => void;
}

export const SetupSpacePage: React.FC<SetupSpacePageProps> = ({
  onComplete,
  onSkipToDashboard,
}) => {
  const [mode, setMode] = useState<"free" | "guided">("free");
  const [topic, setTopic] = useState("Data Structures");
  const [examDate, setExamDate] = useState("2027-01-21");
  const [sourceTab, setSourceTab] = useState<SourceTab>("youtube");

  const [youtubeUrl, setYoutubeUrl] = useState("");
  const [platformLabel, setPlatformLabel] = useState("Udemy / Coursera");
  const [rawText, setRawText] = useState("");
  const [pdfFile, setPdfFile] = useState<File | null>(null);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleBuild(e: React.FormEvent) {
    e.preventDefault();
    if (!topic.trim()) {
      setError("Please enter a topic name.");
      return;
    }
    setError("");
    setLoading(true);
    try {
      const { data: roadmap } = await api.post<RoadmapData>("/roadmaps", {
        title: topic.trim(),
        exam_date: examDate || undefined,
        mode,
      });

      if (sourceTab === "youtube" && youtubeUrl.trim()) {
        await api.post("/sources", {
          source_type: "youtube",
          title: `${topic.trim()} Video`,
          url: youtubeUrl.trim(),
          topic_id: roadmap.topic_id,
        });
      } else if (
        (sourceTab === "course_text" || sourceTab === "notes") &&
        rawText.trim()
      ) {
        await api.post("/sources", {
          source_type: sourceTab === "course_text" ? "course_paste" : "notes",
          title:
            sourceTab === "course_text"
              ? `${topic.trim()} Course Text`
              : `${topic.trim()} Notes`,
          platform_label:
            sourceTab === "course_text" ? platformLabel : undefined,
          text: rawText.trim(),
          topic_id: roadmap.topic_id,
        });
      } else if (sourceTab === "pdf" && pdfFile) {
        const form = new FormData();
        form.append("file", pdfFile);
        form.append("title", pdfFile.name);
        form.append("topic_id", String(roadmap.topic_id));
        await api.post("/sources/upload-pdf", form, {
          headers: { "Content-Type": "multipart/form-data" },
        });
      }

      onComplete(roadmap);
    } catch (err: unknown) {
      const msg =
        (err as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail || "Could not build roadmap. Please try again.";
      setError(msg);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="soft-sky-bg min-h-screen px-6 py-10 text-slate-900">
      <div className="mx-auto max-w-5xl">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <h1 className="text-3xl font-bold tracking-tight text-slate-900">
            Set up your study space
          </h1>
          {onSkipToDashboard && (
            <button
              type="button"
              onClick={onSkipToDashboard}
              className="text-xs font-medium text-slate-600 underline underline-offset-4 hover:text-slate-900"
            >
              Back to dashboard
            </button>
          )}
        </div>

        {/* Step 1: Learning Mode */}
        <div className="mt-8">
          <h2 className="text-sm font-bold text-slate-800">
            1. Choose your learning mode
          </h2>
          <div className="mt-3 grid gap-4 md:grid-cols-2">
            <Card className="flex flex-col justify-between">
              <div>
                <h3 className="text-base font-bold text-slate-900">
                  Free topic
                </h3>
                <p className="mt-1 text-xs text-slate-500">
                  Explore any concept in any order
                </p>
              </div>
              <button
                type="button"
                onClick={() => setMode("free")}
                className={`mt-5 w-full rounded-full py-2.5 text-xs font-semibold transition ${
                  mode === "free"
                    ? "bg-[#1D3B8B] text-white"
                    : "border border-[#1D3B8B] bg-white text-[#1D3B8B] hover:bg-slate-50"
                }`}
              >
                {mode === "free" ? "Selected" : "Select"}
              </button>
            </Card>

            <Card className="flex flex-col justify-between">
              <div>
                <h3 className="text-base font-bold text-slate-900">
                  Guided short course
                </h3>
                <p className="mt-1 text-xs text-slate-500">
                  Unlock concepts at 80% mastery
                </p>
              </div>
              <button
                type="button"
                onClick={() => setMode("guided")}
                className={`mt-5 w-full rounded-full py-2.5 text-xs font-semibold transition ${
                  mode === "guided"
                    ? "bg-[#1D3B8B] text-white"
                    : "border border-[#1D3B8B] bg-white text-[#1D3B8B] hover:bg-slate-50"
                }`}
              >
                {mode === "guided" ? "Selected" : "Select"}
              </button>
            </Card>
          </div>
        </div>

        {/* Step 2: Topic + Source */}
        <div className="mt-8">
          <h2 className="text-sm font-bold text-slate-800">
            2. Name your topic and add a source
          </h2>
          <Card className="mt-3">
            <form onSubmit={handleBuild} className="space-y-5">
              <div className="grid gap-4 md:grid-cols-2">
                <div>
                  <label className="block text-xs font-semibold text-slate-700">
                    Topic
                  </label>
                  <input
                    type="text"
                    value={topic}
                    onChange={(e) => setTopic(e.target.value)}
                    placeholder="Data Structures"
                    className="mt-1.5 w-full rounded-full border border-slate-200 px-4 py-2.5 text-sm text-slate-900 focus:border-[#1D3B8B] focus:outline-none focus:ring-2 focus:ring-[#1D3B8B]/15"
                  />
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-700">
                    Exam date (optional)
                  </label>
                  <input
                    type="date"
                    value={examDate}
                    onChange={(e) => setExamDate(e.target.value)}
                    className="mt-1.5 w-full rounded-full border border-slate-200 px-4 py-2.5 text-sm text-slate-900 focus:border-[#1D3B8B] focus:outline-none focus:ring-2 focus:ring-[#1D3B8B]/15"
                  />
                </div>
              </div>

              {/* 4 Source Tabs */}
              <div className="flex flex-wrap gap-2">
                {[
                  { id: "youtube" as SourceTab, label: "YouTube link" },
                  { id: "course_text" as SourceTab, label: "Course text" },
                  { id: "notes" as SourceTab, label: "Notes" },
                  { id: "pdf" as SourceTab, label: "PDF upload" },
                ].map((tab) => {
                  const active = sourceTab === tab.id;
                  return (
                    <button
                      key={tab.id}
                      type="button"
                      onClick={() => setSourceTab(tab.id)}
                      className={`rounded-full px-5 py-2 text-xs font-semibold transition ${
                        active
                          ? "bg-[#1D3B8B] text-white"
                          : "border border-[#1D3B8B]/40 bg-white text-[#1D3B8B] hover:bg-slate-50"
                      }`}
                    >
                      {tab.label}
                    </button>
                  );
                })}
              </div>

              {/* Tab Content */}
              {sourceTab === "youtube" && (
                <div>
                  <label className="block text-xs font-semibold text-slate-700">
                    Video URL
                  </label>
                  <input
                    type="url"
                    value={youtubeUrl}
                    onChange={(e) => setYoutubeUrl(e.target.value)}
                    placeholder="https://www.youtube.com/watch?v=..."
                    className="mt-1.5 w-full rounded-full border border-slate-200 px-4 py-2.5 text-sm text-slate-900 focus:border-[#1D3B8B] focus:outline-none focus:ring-2 focus:ring-[#1D3B8B]/15"
                  />
                  <p className="mt-2 text-xs text-slate-500">
                    No public captions? You can paste the transcript instead.
                  </p>
                </div>
              )}

              {sourceTab === "course_text" && (
                <div className="space-y-3">
                  <div>
                    <label className="block text-xs font-semibold text-slate-700">
                      Platform &amp; section label
                    </label>
                    <input
                      type="text"
                      value={platformLabel}
                      onChange={(e) => setPlatformLabel(e.target.value)}
                      placeholder="Udemy: Section 3, Lecture 5"
                      className="mt-1.5 w-full rounded-full border border-slate-200 px-4 py-2.5 text-sm text-slate-900 focus:border-[#1D3B8B] focus:outline-none"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700">
                      Course text or syllabus excerpt
                    </label>
                    <textarea
                      rows={4}
                      value={rawText}
                      onChange={(e) => setRawText(e.target.value)}
                      placeholder="Paste lecture transcript, syllabus, or key definitions..."
                      className="mt-1.5 w-full rounded-2xl border border-slate-200 p-4 text-sm text-slate-900 focus:border-[#1D3B8B] focus:outline-none"
                    />
                  </div>
                </div>
              )}

              {sourceTab === "notes" && (
                <div>
                  <label className="block text-xs font-semibold text-slate-700">
                    Study notes
                  </label>
                  <textarea
                    rows={4}
                    value={rawText}
                    onChange={(e) => setRawText(e.target.value)}
                    placeholder="Paste your chapter notes or summary..."
                    className="mt-1.5 w-full rounded-2xl border border-slate-200 p-4 text-sm text-slate-900 focus:border-[#1D3B8B] focus:outline-none"
                  />
                </div>
              )}

              {sourceTab === "pdf" && (
                <div>
                  <label className="block text-xs font-semibold text-slate-700">
                    Upload PDF textbook or slides
                  </label>
                  <input
                    type="file"
                    accept="application/pdf"
                    onChange={(e) => setPdfFile(e.target.files?.[0] || null)}
                    className="mt-1.5 block w-full text-xs text-slate-600 file:mr-4 file:rounded-full file:border-0 file:bg-slate-100 file:px-4 file:py-2 file:text-xs file:font-semibold file:text-slate-800 hover:file:bg-slate-200"
                  />
                </div>
              )}

              {error && (
                <div className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs text-rose-700">
                  {error}
                </div>
              )}

              <button
                type="submit"
                disabled={loading}
                className="rounded-full bg-[#1D3B8B] px-7 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-[#173074] disabled:opacity-60"
              >
                {loading ? "Building roadmap..." : "Build my roadmap"}
              </button>
            </form>
          </Card>
        </div>
      </div>
    </div>
  );
};
