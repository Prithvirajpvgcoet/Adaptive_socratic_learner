import React, { useEffect, useState } from "react";
import { api } from "../api/client";
import { Card, PillBadge } from "../components/ui/Primitives";
import { CuratedResourceItem, RoadmapNodeItem, SourceItem } from "../types";

interface SourcesPageProps {
  topicId?: number;
  selectedConcept: RoadmapNodeItem | null;
  searchQuery: string;
}

type AddTab = "youtube" | "course_text" | "notes" | "pdf";

export const SourcesPage: React.FC<SourcesPageProps> = ({
  topicId,
  selectedConcept,
  searchQuery,
}) => {
  const [sources, setSources] = useState<SourceItem[]>([]);
  const [resources, setResources] = useState<CuratedResourceItem[]>([]);
  const [showAdd, setShowAdd] = useState(false);
  const [addTab, setAddTab] = useState<AddTab>("youtube");
  const [title, setTitle] = useState("");
  const [url, setUrl] = useState("");
  const [platformLabel, setPlatformLabel] = useState("");
  const [rawText, setRawText] = useState("");
  const [pdfFile, setPdfFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");

  async function fetchSources() {
    try {
      const { data } = await api.get<SourceItem[]>("/sources");
      setSources(data);
    } catch {
      setSources([]);
    }
  }

  async function fetchResources(conceptId: number) {
    try {
      const { data } = await api.get<CuratedResourceItem[]>(
        `/curation/concepts/${conceptId}/resources`
      );
      setResources(data);
    } catch {
      setResources([]);
    }
  }

  useEffect(() => {
    fetchSources();
  }, []);

  useEffect(() => {
    if (selectedConcept) {
      fetchResources(selectedConcept.id);
    }
  }, [selectedConcept?.id]);

  // Poll processing sources
  useEffect(() => {
    const processing = sources.filter(
      (s) => s.status === "pending" || s.status === "processing"
    );
    if (processing.length === 0) return;
    const timer = setInterval(() => {
      fetchSources();
    }, 3000);
    return () => clearInterval(timer);
  }, [sources]);

  async function handleAddSource(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setStatusMsg("");
    try {
      if (addTab === "pdf" && pdfFile) {
        const form = new FormData();
        form.append("file", pdfFile);
        form.append("title", title.trim() || pdfFile.name);
        if (topicId) form.append("topic_id", String(topicId));
        await api.post("/sources/upload-pdf", form, {
          headers: { "Content-Type": "multipart/form-data" },
        });
      } else {
        await api.post("/sources", {
          source_type: addTab === "course_text" ? "course_paste" : addTab,
          title: title.trim() || "Study source",
          url: addTab === "youtube" ? url.trim() : undefined,
          platform_label:
            addTab === "course_text" ? platformLabel.trim() : undefined,
          text:
            addTab === "course_text" || addTab === "notes"
              ? rawText.trim()
              : undefined,
          topic_id: topicId,
        });
      }
      setShowAdd(false);
      setTitle("");
      setUrl("");
      setRawText("");
      setPdfFile(null);
      await fetchSources();
    } catch {
      setStatusMsg("Could not add source. Check the input and try again.");
    } finally {
      setBusy(false);
    }
  }

  async function handleCheckLinks() {
    if (!selectedConcept) return;
    setBusy(true);
    try {
      await api.post(`/curation/concepts/${selectedConcept.id}/check-links`);
      await fetchResources(selectedConcept.id);
      setStatusMsg("Links verified.");
    } finally {
      setBusy(false);
    }
  }

  async function handleAddResourceToSources(resId: number) {
    await api.post(`/curation/resources/${resId}/add-to-sources`);
    await fetchSources();
    setStatusMsg("Added curated resource to your indexed sources.");
  }

  const filteredSources = searchQuery.trim()
    ? sources.filter((s) =>
        s.title.toLowerCase().includes(searchQuery.toLowerCase())
      )
    : sources;

  return (
    <div className="space-y-5">
      <h1 className="text-3xl font-bold tracking-tight text-slate-900">
        Sources and resources
      </h1>

      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          onClick={() => setShowAdd((v) => !v)}
          className="rounded-full bg-[#1D3B8B] px-5 py-2 text-xs font-semibold text-white transition hover:bg-[#173074]"
        >
          {showAdd ? "Close" : "Add source"}
        </button>
        <button
          type="button"
          disabled={busy || !selectedConcept}
          onClick={handleCheckLinks}
          className="rounded-full border border-[#1D3B8B] bg-white px-5 py-2 text-xs font-semibold text-[#1D3B8B] transition hover:bg-slate-50 disabled:opacity-50"
        >
          Check links
        </button>
        {statusMsg && (
          <span className="text-xs font-medium text-slate-600">
            {statusMsg}
          </span>
        )}
      </div>

      {showAdd && (
        <Card>
          <form onSubmit={handleAddSource} className="space-y-4">
            <div className="flex flex-wrap gap-2">
              {[
                { id: "youtube" as AddTab, label: "YouTube link" },
                { id: "course_text" as AddTab, label: "Course text" },
                { id: "notes" as AddTab, label: "Notes" },
                { id: "pdf" as AddTab, label: "PDF upload" },
              ].map((t) => (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setAddTab(t.id)}
                  className={`rounded-full px-4 py-1.5 text-xs font-semibold ${
                    addTab === t.id
                      ? "bg-[#1D3B8B] text-white"
                      : "border border-slate-200 text-slate-700"
                  }`}
                >
                  {t.label}
                </button>
              ))}
            </div>

            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Source title (e.g. BST lecture)"
              className="w-full rounded-full border border-slate-200 px-4 py-2 text-sm focus:border-[#1D3B8B] focus:outline-none"
            />

            {addTab === "youtube" && (
              <input
                type="url"
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                placeholder="https://www.youtube.com/watch?v=..."
                className="w-full rounded-full border border-slate-200 px-4 py-2 text-sm focus:border-[#1D3B8B] focus:outline-none"
              />
            )}

            {addTab === "course_text" && (
              <input
                type="text"
                value={platformLabel}
                onChange={(e) => setPlatformLabel(e.target.value)}
                placeholder="Platform label (e.g. Udemy: Section 3, Lecture 5)"
                className="w-full rounded-full border border-slate-200 px-4 py-2 text-sm focus:border-[#1D3B8B] focus:outline-none"
              />
            )}

            {(addTab === "course_text" || addTab === "notes") && (
              <textarea
                rows={3}
                value={rawText}
                onChange={(e) => setRawText(e.target.value)}
                placeholder="Paste your text or notes..."
                className="w-full rounded-2xl border border-slate-200 p-3 text-sm focus:border-[#1D3B8B] focus:outline-none"
              />
            )}

            {addTab === "pdf" && (
              <input
                type="file"
                accept="application/pdf"
                onChange={(e) => setPdfFile(e.target.files?.[0] || null)}
                className="block text-xs text-slate-600"
              />
            )}

            <button
              type="submit"
              disabled={busy}
              className="rounded-full bg-[#1D3B8B] px-6 py-2 text-xs font-semibold text-white"
            >
              {busy ? "Saving..." : "Index source"}
            </button>
          </form>
        </Card>
      )}

      {/* Indexed Sources Table */}
      <Card>
        <h2 className="text-base font-bold text-slate-900">Indexed sources</h2>
        {filteredSources.length === 0 ? (
          <p className="mt-3 text-sm text-slate-500">
            No sources indexed yet. Click Add source to upload notes, YouTube
            links, or PDFs.
          </p>
        ) : (
          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-100 text-xs font-semibold text-slate-500">
                  <th className="pb-3 pr-4">Source</th>
                  <th className="pb-3 pr-4">Type</th>
                  <th className="pb-3 pr-4">Cited as</th>
                  <th className="pb-3 text-right">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredSources.map((src) => {
                    const typeLabel =
                    src.source_type === "youtube"
                      ? "YouTube"
                      : src.source_type === "pdf"
                        ? "PDF"
                        : src.source_type === "course_paste"
                          ? "Course text"
                          : "Notes";
                  const citedAs =
                    src.platform_label ||
                    (src.source_type === "youtube"
                      ? "Timestamp range"
                      : src.source_type === "pdf"
                        ? "Page number"
                        : "Section chunks");
                  const statusTone =
                    src.status === "ready"
                      ? "green"
                      : src.status === "failed"
                        ? "red"
                        : "amber";

                  return (
                    <tr key={src.id}>
                      <td className="py-3.5 pr-4 font-medium text-slate-800">
                        {src.title}
                      </td>
                      <td className="py-3.5 pr-4 text-slate-600">
                        {typeLabel}
                      </td>
                      <td className="py-3.5 pr-4 text-slate-600">{citedAs}</td>
                      <td className="py-3.5 text-right">
                        <PillBadge tone={statusTone}>
                          {src.status.charAt(0).toUpperCase() +
                            src.status.slice(1)}
                        </PillBadge>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* Suggested Curated Resources */}
      <Card>
        <h2 className="text-base font-bold text-slate-900">
          Suggested for {selectedConcept?.name || "current concept"}
        </h2>
        {resources.length === 0 ? (
          <p className="mt-3 text-sm text-slate-500">
            Select a concept to view curated external resources.
          </p>
        ) : (
          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-100 text-xs font-semibold text-slate-500">
                  <th className="pb-3 pr-4">Resource</th>
                  <th className="pb-3 pr-4">Domain</th>
                  <th className="pb-3 text-right" />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {resources.map((res) => (
                  <tr key={res.id}>
                    <td className="py-3.5 pr-4 font-medium text-slate-800">
                      <a
                        href={res.url}
                        target="_blank"
                        rel="noreferrer"
                        className="hover:text-[#1D3B8B] hover:underline"
                      >
                        {res.title}
                      </a>
                    </td>
                    <td className="py-3.5 pr-4 text-slate-500">
                      {res.domain}
                    </td>
                    <td className="py-3.5 text-right">
                      <button
                        type="button"
                        onClick={() => handleAddResourceToSources(res.id)}
                        className="rounded-full border border-[#1D3B8B] px-4 py-1.5 text-xs font-semibold text-[#1D3B8B] transition hover:bg-slate-50"
                      >
                        Add to my sources
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
};
