import React, { useCallback, useEffect, useState } from "react";
import {
  CheckCircle2,
  Circle,
  ExternalLink,
  Link2,
  Plus,
  RefreshCw,
  ShieldAlert,
} from "lucide-react";
import { api, CuratedResourceItem } from "../../api/client";

interface ResourcePanelProps {
  conceptId: number;
  conceptName: string;
  onSourceAdded: () => void;
}

export const ResourcePanel: React.FC<ResourcePanelProps> = ({
  conceptId,
  conceptName,
  onSourceAdded,
}) => {
  const [resources, setResources] = useState<CuratedResourceItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [checking, setChecking] = useState(false);

  const loadResources = useCallback(async () => {
    setLoading(true);
    try {
      const { data } = await api.get<CuratedResourceItem[]>(
        `/curation/concepts/${conceptId}/resources`
      );
      setResources(data);
    } finally {
      setLoading(false);
    }
  }, [conceptId]);

  useEffect(() => {
    loadResources().catch(() => {});
  }, [loadResources]);

  const handleRefresh = async () => {
    setLoading(true);
    try {
      const { data } = await api.post<CuratedResourceItem[]>(
        `/curation/concepts/${conceptId}/refresh`
      );
      setResources(data);
    } finally {
      setLoading(false);
    }
  };

  const handleCheckLinks = async () => {
    setChecking(true);
    try {
      const { data } = await api.post<CuratedResourceItem[]>(
        `/curation/concepts/${conceptId}/check-links`
      );
      setResources(data);
    } finally {
      setChecking(false);
    }
  };

  const handleToggleDone = async (item: CuratedResourceItem) => {
    const { data } = await api.patch<CuratedResourceItem>(
      `/curation/resources/${item.id}/done`,
      { is_done: !item.is_done }
    );
    setResources((prev) => prev.map((r) => (r.id === item.id ? data : r)));
  };

  const handleAddToSources = async (item: CuratedResourceItem) => {
    setBusyId(item.id);
    try {
      const { data } = await api.post<{ id: number }>(`/curation/resources/${item.id}/add-to-sources`);
      setResources((prev) =>
        prev.map((r) => (r.id === item.id ? { ...r, ingested_source_id: data.id } : r))
      );
      onSourceAdded();
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-4">
      <div className="flex items-center justify-between gap-2 mb-3">
        <div>
          <div className="text-[11px] font-bold tracking-wider uppercase text-slate-400">
            Content Curation (M4)
          </div>
          <h3 className="text-sm font-bold text-slate-900 truncate">
            Resources · {conceptName}
          </h3>
        </div>
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={handleCheckLinks}
            disabled={checking || loading}
            title="Verify links are alive"
            className="p-1.5 rounded-lg border border-slate-200 text-slate-600 hover:bg-slate-50 disabled:opacity-50"
          >
            <Link2 className={`w-3.5 h-3.5 ${checking ? "animate-pulse" : ""}`} />
          </button>
          <button
            type="button"
            onClick={handleRefresh}
            disabled={loading}
            title="Refresh curated resources"
            className="p-1.5 rounded-lg border border-slate-200 text-slate-600 hover:bg-slate-50 disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
          </button>
        </div>
      </div>

      {loading && resources.length === 0 ? (
        <div className="py-5 text-center text-xs text-slate-500">
          Curating trusted open-source links...
        </div>
      ) : (
        <div className="space-y-2.5">
          {resources.map((res) => (
            <div
              key={res.id}
              className={`p-2.5 rounded-xl border text-xs transition ${
                res.is_done
                  ? "bg-emerald-50/40 border-emerald-200"
                  : "bg-slate-50/60 border-slate-200"
              }`}
            >
              <div className="flex items-start justify-between gap-2">
                <a
                  href={res.url}
                  target="_blank"
                  rel="noreferrer"
                  className="font-semibold text-blue-900 hover:underline flex items-center gap-1 leading-snug"
                >
                  <span className="line-clamp-2">{res.title}</span>
                  <ExternalLink className="w-3 h-3 shrink-0" />
                </a>
                <span className="text-[10px] font-bold text-slate-500 shrink-0">
                  {Math.round(res.relevance_score * 100)}%
                </span>
              </div>

              <div className="flex items-center gap-1.5 mt-1 flex-wrap">
                <span className="text-[10px] px-1.5 py-0.5 rounded bg-white border border-slate-200 text-slate-600">
                  {res.domain}
                </span>
                <span className="text-[10px] px-1.5 py-0.5 rounded bg-blue-50 text-blue-800 font-medium">
                  {res.resource_type}
                </span>
                {!res.is_alive && (
                  <span className="inline-flex items-center gap-0.5 text-[10px] px-1.5 py-0.5 rounded bg-rose-50 text-rose-700 font-semibold">
                    <ShieldAlert className="w-3 h-3" />
                    Dead link
                  </span>
                )}
              </div>

              <div className="flex items-center justify-between gap-2 mt-2 pt-1.5 border-t border-slate-200/70">
                <button
                  type="button"
                  onClick={() => handleToggleDone(res)}
                  className="inline-flex items-center gap-1 text-[11px] font-medium text-slate-700 hover:text-emerald-700"
                >
                  {res.is_done ? (
                    <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
                  ) : (
                    <Circle className="w-3.5 h-3.5 text-slate-400" />
                  )}
                  {res.is_done ? "Done" : "Mark done"}
                </button>

                {res.ingested_source_id ? (
                  <span className="text-[11px] font-semibold text-emerald-700">
                    Added to Tutor
                  </span>
                ) : (
                  <button
                    type="button"
                    disabled={busyId === res.id}
                    onClick={() => handleAddToSources(res)}
                    className="inline-flex items-center gap-1 text-[11px] font-semibold text-blue-900 hover:text-blue-700 disabled:opacity-50"
                  >
                    <Plus className="w-3 h-3" />
                    {busyId === res.id ? "Adding..." : "Add to my sources"}
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
