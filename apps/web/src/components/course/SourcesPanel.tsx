import React, { useCallback, useEffect, useState } from "react";
import { BookOpen, FileText, GraduationCap, Trash2, Upload, X, Youtube } from "lucide-react";
import { api, SourceItem, SourceStatusItem } from "../../api/client";

interface SourcesPanelProps {
  topicId?: number;
  onSourceReady: () => void;
  onClose: () => void;
}

type TabKind = "youtube" | "course_paste" | "notes" | "pdf";

export const SourcesPanel: React.FC<SourcesPanelProps> = ({
  topicId,
  onSourceReady,
  onClose,
}) => {
  const [tab, setTab] = useState<TabKind>("youtube");
  const [title, setTitle] = useState("");
  const [url, setUrl] = useState("");
  const [platformLabel, setPlatformLabel] = useState("");
  const [text, setText] = useState("");
  const [pdfFile, setPdfFile] = useState<File | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sources, setSources] = useState<SourceItem[]>([]);

  const loadSources = useCallback(async () => {
    const { data } = await api.get<SourceItem[]>("/sources");
    setSources(data);
  }, []);

  useEffect(() => {
    loadSources().catch(() => {});
  }, [loadSources]);

  const pollUntilDone = async (sourceId: number) => {
    for (let i = 0; i < 30; i++) {
      await new Promise((r) => setTimeout(r, 900));
      const { data } = await api.get<SourceStatusItem>(`/sources/${sourceId}/status`);
      if (data.status === "ready" || data.status === "failed") {
        await loadSources();
        if (data.status === "ready") onSourceReady();
        return;
      }
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      let created: SourceItem;
      if (tab === "pdf") {
        if (!pdfFile) {
          setError("Please select a .pdf file.");
          setSubmitting(false);
          return;
        }
        const form = new FormData();
        form.append("file", pdfFile);
        form.append("title", title.trim() || pdfFile.name);
        if (topicId) form.append("topic_id", String(topicId));
        const { data } = await api.post<SourceItem>("/sources/upload-pdf", form, {
          headers: { "Content-Type": "multipart/form-data" },
        });
        created = data;
      } else {
        const { data } = await api.post<SourceItem>("/sources", {
          source_type: tab,
          title: title.trim() || "Study Material",
          url: url.trim() || null,
          platform_label: platformLabel.trim() || null,
          text: text.trim() || null,
          topic_id: topicId ?? null,
        });
        created = data;
      }
      setTitle("");
      setUrl("");
      setPlatformLabel("");
      setText("");
      setPdfFile(null);
      await loadSources();
      pollUntilDone(created.id);
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ??
        "Could not ingest source.";
      setError(detail);
    } finally {
      setSubmitting(false);
    }
  };

  const handleDelete = async (id: number) => {
    await api.delete(`/sources/${id}`);
    await loadSources();
  };

  return (
    <div className="fixed inset-0 z-50 bg-slate-900/45 flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl border border-slate-200 shadow-xl w-full max-w-2xl max-h-[88vh] flex flex-col overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-100 flex items-center justify-between">
          <div>
            <h2 className="text-base font-bold text-slate-900">Add Learning Source (Module 2)</h2>
            <p className="text-xs text-slate-500">
              YouTube captions, Udemy/Coursera text + section label, personal notes, or textbook PDF.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-100"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-5 overflow-y-auto space-y-5">
          {/* 4 Tabs */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs font-semibold">
            {(
              [
                { id: "youtube", label: "YouTube Link", Icon: Youtube },
                { id: "course_paste", label: "Course Text", Icon: GraduationCap },
                { id: "notes", label: "Notes", Icon: BookOpen },
                { id: "pdf", label: "PDF Upload", Icon: Upload },
              ] as const
            ).map(({ id, label, Icon }) => (
              <button
                key={id}
                type="button"
                onClick={() => {
                  setTab(id);
                  setError(null);
                }}
                className={`py-2 px-3 rounded-xl border flex items-center justify-center gap-1.5 transition ${
                  tab === id
                    ? "bg-blue-900 text-white border-blue-900"
                    : "bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100"
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                {label}
              </button>
            ))}
          </div>

          <form onSubmit={handleSubmit} className="space-y-3 bg-slate-50/70 p-4 rounded-xl border border-slate-200">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Source Title</label>
              <input
                type="text"
                required={tab !== "pdf"}
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder={
                  tab === "youtube"
                    ? "e.g., Binary Search Trees Lecture"
                    : tab === "course_paste"
                    ? "e.g., Hash Collision Resolution"
                    : "e.g., Chapter 4 Notes"
                }
                className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs bg-white"
              />
            </div>

            {tab === "youtube" && (
              <>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    YouTube Video URL
                  </label>
                  <input
                    type="url"
                    required
                    value={url}
                    onChange={(e) => setUrl(e.target.value)}
                    placeholder="https://www.youtube.com/watch?v=..."
                    className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs bg-white"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    Fallback Transcript (optional — used only if video has no public captions)
                  </label>
                  <textarea
                    rows={2}
                    value={text}
                    onChange={(e) => setText(e.target.value)}
                    placeholder="Paste transcript only if YouTube captions are disabled..."
                    className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs bg-white"
                  />
                </div>
              </>
            )}

            {tab === "course_paste" && (
              <>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">
                      Platform &amp; Section Label
                    </label>
                    <input
                      type="text"
                      required
                      value={platformLabel}
                      onChange={(e) => setPlatformLabel(e.target.value)}
                      placeholder="Udemy: Section 3, Lecture 5"
                      className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs bg-white"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">
                      Course URL (optional reference)
                    </label>
                    <input
                      type="url"
                      value={url}
                      onChange={(e) => setUrl(e.target.value)}
                      placeholder="https://www.udemy.com/course/..."
                      className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs bg-white"
                    />
                  </div>
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    Pasted Lecture Notes / Syllabus / Transcript
                  </label>
                  <textarea
                    rows={4}
                    required
                    value={text}
                    onChange={(e) => setText(e.target.value)}
                    placeholder="Paste the lecture notes or syllabus content from your Udemy/Coursera lesson..."
                    className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs bg-white"
                  />
                </div>
              </>
            )}

            {tab === "notes" && (
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Study Notes / Textbook Excerpt
                </label>
                <textarea
                  rows={5}
                  required
                  value={text}
                  onChange={(e) => setText(e.target.value)}
                  placeholder="Paste your chapter notes or summary here..."
                  className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs bg-white"
                />
              </div>
            )}

            {tab === "pdf" && (
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Select PDF File (max 15 MB)
                </label>
                <input
                  type="file"
                  accept=".pdf,application/pdf"
                  onChange={(e) => setPdfFile(e.target.files?.[0] ?? null)}
                  className="block w-full text-xs text-slate-600 file:mr-3 file:py-1.5 file:px-3 file:rounded-lg file:border-0 file:bg-blue-50 file:text-blue-900 file:font-semibold"
                />
              </div>
            )}

            {error && (
              <div className="p-2.5 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-800">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={submitting}
              className="w-full py-2.5 rounded-xl bg-blue-900 hover:bg-blue-800 text-white text-xs font-semibold disabled:opacity-60 transition"
            >
              {submitting ? "Starting background ingestion..." : "Ingest & Extract Concepts"}
            </button>
          </form>

          {/* Ingested Sources List */}
          <div>
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-2">
              Your Indexed Sources ({sources.length})
            </h3>
            {sources.length === 0 ? (
              <p className="text-xs text-slate-500">
                No custom sources added yet. Add one above so the Socratic Tutor cites it.
              </p>
            ) : (
              <div className="space-y-2">
                {sources.map((src) => (
                  <div
                    key={src.id}
                    className="p-3 rounded-xl border border-slate-200 bg-white flex items-start justify-between gap-3"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <FileText className="w-3.5 h-3.5 text-blue-800 shrink-0" />
                        <span className="text-xs font-bold text-slate-900 truncate">{src.title}</span>
                        <span className="text-[10px] px-2 py-0.5 rounded-full bg-slate-100 text-slate-600 font-semibold">
                          {src.source_type}
                        </span>
                        <span
                          className={`text-[10px] px-2 py-0.5 rounded-full font-semibold ${
                            src.status === "ready"
                              ? "bg-emerald-50 text-emerald-700"
                              : src.status === "failed"
                              ? "bg-rose-50 text-rose-700"
                              : "bg-amber-50 text-amber-700"
                          }`}
                        >
                          {src.status}
                        </span>
                        <span className="text-[11px] text-slate-500">{src.chunk_count} chunks</span>
                      </div>
                      {src.platform_label && (
                        <div className="text-[11px] text-amber-800 mt-1">{src.platform_label}</div>
                      )}
                      {src.error_message && (
                        <div className="text-[11px] text-rose-700 mt-1">{src.error_message}</div>
                      )}
                      {src.concepts.length > 0 && (
                        <div className="flex flex-wrap gap-1 mt-1.5">
                          {src.concepts.map((c) => (
                            <span
                              key={c}
                              className="text-[10px] px-2 py-0.5 rounded-md bg-blue-50 text-blue-800 font-medium"
                            >
                              {c}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                    <button
                      type="button"
                      onClick={() => handleDelete(src.id)}
                      title="Delete source"
                      className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
