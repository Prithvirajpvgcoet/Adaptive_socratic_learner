import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  Background,
  Controls,
  Edge,
  MarkerType,
  Node,
  ReactFlow,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { CheckCircle2, Lock, Plus, Sparkles, Trash2, Unlock, X } from "lucide-react";
import { api, RoadmapData, RoadmapNodeItem } from "../../api/client";

interface RoadmapViewProps {
  topicId?: number;
  onSelectConcept: (conceptId: number) => void;
  onTopicsChanged: () => void;
  onClose: () => void;
}

export const RoadmapView: React.FC<RoadmapViewProps> = ({
  topicId,
  onSelectConcept,
  onTopicsChanged,
  onClose,
}) => {
  const [roadmap, setRoadmap] = useState<RoadmapData | null>(null);
  const [activeTopicId, setActiveTopicId] = useState<number | undefined>(topicId);
  const [newTitle, setNewTitle] = useState("");
  const [newExamDate, setNewExamDate] = useState("");
  const [newMode, setNewMode] = useState<"free" | "guided">("free");
  const [generating, setGenerating] = useState(false);

  const [addNodeName, setAddNodeName] = useState("");
  const [selectedNode, setSelectedNode] = useState<RoadmapNodeItem | null>(null);
  const [renameText, setRenameText] = useState("");
  const [notice, setNotice] = useState<string | null>(null);

  const loadRoadmap = useCallback(async (id: number) => {
    const { data } = await api.get<RoadmapData>(`/roadmaps/${id}`);
    setRoadmap(data);
  }, []);

  useEffect(() => {
    if (activeTopicId) {
      loadRoadmap(activeTopicId).catch(() => {});
    }
  }, [activeTopicId, loadRoadmap]);

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newTitle.trim()) return;
    setGenerating(true);
    setNotice(null);
    try {
      const { data } = await api.post<RoadmapData>("/roadmaps", {
        title: newTitle.trim(),
        exam_date: newExamDate || null,
        mode: newMode,
      });
      setRoadmap(data);
      setActiveTopicId(data.topic_id);
      setNewTitle("");
      onTopicsChanged();
    } catch {
      setNotice("Could not generate roadmap.");
    } finally {
      setGenerating(false);
    }
  };

  const handleModeToggle = async (mode: "free" | "guided") => {
    if (!roadmap) return;
    const { data } = await api.patch<RoadmapData>(`/roadmaps/${roadmap.topic_id}/mode`, {
      mode,
    });
    setRoadmap(data);
    onTopicsChanged();
  };

  const handleAddNode = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!roadmap || !addNodeName.trim()) return;
    const { data } = await api.patch<RoadmapData>(`/roadmaps/${roadmap.topic_id}/nodes`, {
      action: "add",
      name: addNodeName.trim(),
      prerequisite_ids: selectedNode ? [selectedNode.id] : [],
    });
    setRoadmap(data);
    setAddNodeName("");
    onTopicsChanged();
  };

  const handleRenameNode = async () => {
    if (!roadmap || !selectedNode || !renameText.trim()) return;
    const { data } = await api.patch<RoadmapData>(`/roadmaps/${roadmap.topic_id}/nodes`, {
      action: "rename",
      concept_id: selectedNode.id,
      name: renameText.trim(),
    });
    setRoadmap(data);
    setSelectedNode(null);
    setRenameText("");
    onTopicsChanged();
  };

  const handleRemoveNode = async () => {
    if (!roadmap || !selectedNode) return;
    const { data } = await api.patch<RoadmapData>(`/roadmaps/${roadmap.topic_id}/nodes`, {
      action: "remove",
      concept_id: selectedNode.id,
    });
    setRoadmap(data);
    setSelectedNode(null);
    onTopicsChanged();
  };

  const { flowNodes, flowEdges } = useMemo(() => {
    if (!roadmap) return { flowNodes: [] as Node[], flowEdges: [] as Edge[] };

    const rowCounter: Record<number, number> = {};
    const nodes: Node[] = roadmap.nodes.map((n) => {
      const row = rowCounter[n.level] ?? 0;
      rowCounter[n.level] = row + 1;

      const colors =
        n.lock_state === "mastered"
          ? { bg: "#ECFDF5", border: "#10B981", text: "#065F46" }
          : n.lock_state === "locked"
          ? { bg: "#F1F5F9", border: "#94A3B8", text: "#64748B" }
          : { bg: "#EFF6FF", border: "#2563EB", text: "#1E3A8A" };

      const pct = Math.round(n.mastery_p_l * 100);
      return {
        id: String(n.id),
        position: { x: n.level * 260 + 30, y: row * 125 + 30 },
        data: {
          label: (
            <div className="text-left">
              <div className="flex items-center justify-between gap-2 mb-1">
                <span className="font-bold text-xs truncate">{n.name}</span>
                {n.lock_state === "mastered" ? (
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                ) : n.lock_state === "locked" ? (
                  <Lock className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                ) : (
                  <Unlock className="w-3.5 h-3.5 text-blue-600 shrink-0" />
                )}
              </div>
              <div className="flex items-center justify-between text-[10px] opacity-80">
                <span>{pct}% mastery</span>
                <span>{n.est_minutes}m · {n.difficulty}</span>
              </div>
            </div>
          ),
        },
        style: {
          width: 215,
          background: colors.bg,
          border: `2px solid ${colors.border}`,
          color: colors.text,
          borderRadius: 12,
          padding: 10,
        },
      };
    });

    const edges: Edge[] = roadmap.edges.map((e) => ({
      id: `e-${e.id}`,
      source: String(e.from_concept_id),
      target: String(e.to_concept_id),
      animated: roadmap.mode === "guided",
      markerEnd: { type: MarkerType.ArrowClosed, color: "#64748B" },
      style: { stroke: "#64748B", strokeWidth: 1.6 },
    }));

    return { flowNodes: nodes, flowEdges: edges };
  }, [roadmap]);

  return (
    <div className="fixed inset-0 z-50 bg-slate-900/45 flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl border border-slate-200 shadow-xl w-full max-w-6xl h-[88vh] flex flex-col overflow-hidden">
        {/* Header */}
        <div className="px-5 py-3.5 border-b border-slate-100 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-bold text-slate-900">
              Prerequisite Roadmap DAG (Module 3)
            </h2>
            {roadmap && (
              <p className="text-xs text-slate-500">
                <strong>{roadmap.title}</strong> · {roadmap.nodes.length} concepts · ~
                {roadmap.total_est_minutes} min total
                {roadmap.exam_date ? ` · Exam: ${roadmap.exam_date}` : ""}
              </p>
            )}
          </div>

          <div className="flex items-center gap-2">
            {roadmap && (
              <div className="flex rounded-lg bg-slate-100 p-0.5 text-xs font-semibold">
                <button
                  type="button"
                  onClick={() => handleModeToggle("free")}
                  className={`px-3 py-1 rounded-md transition ${
                    roadmap.mode === "free" ? "bg-white text-blue-900 shadow-xs" : "text-slate-600"
                  }`}
                >
                  Free Topic
                </button>
                <button
                  type="button"
                  onClick={() => handleModeToggle("guided")}
                  className={`px-3 py-1 rounded-md transition ${
                    roadmap.mode === "guided" ? "bg-white text-blue-900 shadow-xs" : "text-slate-600"
                  }`}
                >
                  Guided (80% Gate)
                </button>
              </div>
            )}
            <button
              type="button"
              onClick={onClose}
              className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-100"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Generate New Roadmap Bar */}
        <form
          onSubmit={handleGenerate}
          className="px-5 py-2.5 bg-slate-50 border-b border-slate-200 flex flex-wrap items-center gap-2 text-xs"
        >
          <input
            type="text"
            required
            value={newTitle}
            onChange={(e) => setNewTitle(e.target.value)}
            placeholder="Generate new roadmap (e.g. Operating Systems, DBMS)..."
            className="flex-1 min-w-[210px] px-3 py-1.5 rounded-lg border border-slate-300 bg-white"
          />
          <input
            type="date"
            value={newExamDate}
            onChange={(e) => setNewExamDate(e.target.value)}
            className="px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white"
          />
          <select
            value={newMode}
            onChange={(e) => setNewMode(e.target.value as "free" | "guided")}
            className="px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white"
          >
            <option value="free">Free Topic</option>
            <option value="guided">Guided Short Course</option>
          </select>
          <button
            type="submit"
            disabled={generating}
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-blue-900 hover:bg-blue-800 text-white font-semibold disabled:opacity-60"
          >
            <Sparkles className="w-3.5 h-3.5" />
            {generating ? "Researching & Building..." : "Generate DAG"}
          </button>
        </form>

        {/* React Flow Canvas */}
        <div className="flex-1 relative">
          <ReactFlow
            nodes={flowNodes}
            edges={flowEdges}
            fitView
            onNodeClick={(_, node) => {
              const found = roadmap?.nodes.find((n) => String(n.id) === node.id) ?? null;
              setSelectedNode(found);
              setRenameText(found?.name ?? "");
              if (found && found.lock_state === "locked") {
                setNotice(
                  `Locked in Guided mode: reach 80% mastery on prerequisites before opening '${found.name}'.`
                );
              } else {
                setNotice(null);
              }
            }}
          >
            <Background color="#E2E8F0" gap={20} />
            <Controls />
          </ReactFlow>

          {notice && (
            <div className="absolute top-3 left-1/2 -translate-x-1/2 px-4 py-2 rounded-xl bg-amber-50 border border-amber-300 text-xs text-amber-900 shadow-sm">
              {notice}
            </div>
          )}
        </div>

        {/* Bottom Node Editor Bar */}
        <div className="px-5 py-3 border-t border-slate-200 bg-slate-50 flex flex-wrap items-center justify-between gap-3 text-xs">
          <form onSubmit={handleAddNode} className="flex items-center gap-2">
            <input
              type="text"
              value={addNodeName}
              onChange={(e) => setAddNodeName(e.target.value)}
              placeholder={
                selectedNode
                  ? `Add child concept after '${selectedNode.name}'...`
                  : "Add standalone concept..."
              }
              className="px-3 py-1.5 rounded-lg border border-slate-300 bg-white w-64"
            />
            <button
              type="submit"
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-white border border-slate-300 hover:bg-slate-100 font-semibold"
            >
              <Plus className="w-3.5 h-3.5" />
              Add Node
            </button>
          </form>

          {selectedNode && (
            <div className="flex items-center gap-2">
              <input
                type="text"
                value={renameText}
                onChange={(e) => setRenameText(e.target.value)}
                className="px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white"
              />
              <button
                type="button"
                onClick={handleRenameNode}
                className="px-3 py-1.5 rounded-lg bg-white border border-slate-300 hover:bg-slate-100 font-semibold"
              >
                Rename
              </button>
              <button
                type="button"
                onClick={handleRemoveNode}
                className="p-1.5 rounded-lg border border-rose-200 text-rose-700 hover:bg-rose-50"
                title="Remove node"
              >
                <Trash2 className="w-3.5 h-3.5" />
              </button>
              {selectedNode.lock_state !== "locked" && (
                <button
                  type="button"
                  onClick={() => {
                    onSelectConcept(selectedNode.id);
                    onClose();
                  }}
                  className="px-3.5 py-1.5 rounded-lg bg-blue-900 hover:bg-blue-800 text-white font-semibold"
                >
                  Study '{selectedNode.name}'
                </button>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
