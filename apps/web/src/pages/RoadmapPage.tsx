import React, { useMemo, useState } from "react";
import {
  Background,
  BackgroundVariant,
  Edge,
  MarkerType,
  Node,
  ReactFlow,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { api } from "../api/client";
import { Card } from "../components/ui/Primitives";
import { NavSection, RoadmapData, RoadmapNodeItem } from "../types";

interface RoadmapPageProps {
  roadmap: RoadmapData | null;
  selectedConcept: RoadmapNodeItem | null;
  onSelectConcept: (c: RoadmapNodeItem) => void;
  onRoadmapChange: (r: RoadmapData) => void;
  onNavigate: (nav: NavSection) => void;
}

export const RoadmapPage: React.FC<RoadmapPageProps> = ({
  roadmap,
  selectedConcept,
  onSelectConcept,
  onRoadmapChange,
  onNavigate,
}) => {
  const [newTopic, setNewTopic] = useState("");
  const [examDate, setExamDate] = useState("");
  const [loading, setLoading] = useState(false);

  const concepts = roadmap?.nodes ?? [];
  const activeNode = selectedConcept ?? concepts[0] ?? null;

  const { nodes, edges } = useMemo(() => {
    const flowNodes: Node[] = concepts.map((c, idx) => {
      const pct = Math.round(c.mastery_p_l * 100);
      const isMastered = pct >= 80;
      const isWeak = pct < 35;
      const isSelected = activeNode?.id === c.id;

      let borderColor = "#CBD5E1";
      let badgeBg = "#F1F5F9";
      let badgeColor = "#475569";
      let badgeText = `${pct}% in progress`;

      if (c.lock_state === "locked") {
        badgeText = "Locked";
      } else if (isMastered) {
        borderColor = "#10B981";
        badgeBg = "#DCFCE7";
        badgeColor = "#047857";
        badgeText = `${pct}% mastered`;
      } else if (isWeak) {
        borderColor = "#E2E8F0";
        badgeBg = "#FEE2E2";
        badgeColor = "#B91C1C";
        badgeText = `${pct}% weak`;
      } else {
        borderColor = "#1D3B8B";
        badgeBg = "#DBEAFE";
        badgeColor = "#1D4ED8";
        badgeText = `${pct}% in progress`;
      }

      return {
        id: String(c.id),
        position: { x: idx * 245, y: 95 },
        data: {
          label: (
            <div className="px-2 py-1 text-center">
              <div className="text-xs font-bold text-slate-900">{c.name}</div>
              <div
                className="mt-1.5 inline-block rounded-full px-2.5 py-0.5 text-[10px] font-semibold"
                style={{ backgroundColor: badgeBg, color: badgeColor }}
              >
                {badgeText}
              </div>
            </div>
          ),
        },
        style: {
          background: "#FFFFFF",
          border: `2px solid ${isSelected ? "#1D3B8B" : borderColor}`,
          borderRadius: "16px",
          width: 185,
          padding: "8px",
          boxShadow: "0 1px 4px rgba(15, 23, 42, 0.06)",
        },
      };
    });

    const flowEdges: Edge[] = (roadmap?.edges ?? []).map((e, i) => ({
      id: `e-${e.from_concept_id}-${e.to_concept_id}-${i}`,
      source: String(e.from_concept_id),
      target: String(e.to_concept_id),
      markerEnd: { type: MarkerType.ArrowClosed, color: "#64748B" },
      style: { stroke: "#64748B", strokeWidth: 1.5 },
    }));

    return { nodes: flowNodes, edges: flowEdges };
  }, [concepts, roadmap?.edges, activeNode?.id]);

  async function handleGenerate(e: React.FormEvent) {
    e.preventDefault();
    if (!newTopic.trim()) return;
    setLoading(true);
    try {
      const { data } = await api.post<RoadmapData>("/roadmaps", {
        title: newTopic.trim(),
        exam_date: examDate || undefined,
        mode: roadmap?.mode || "free",
      });
      onRoadmapChange(data);
      if (data.nodes[0]) onSelectConcept(data.nodes[0]);
      setNewTopic("");
    } finally {
      setLoading(false);
    }
  }

  async function handleRename() {
    if (!roadmap || !activeNode) return;
    const name = window.prompt("Rename concept", activeNode.name);
    if (!name || !name.trim()) return;
    const { data } = await api.patch<RoadmapData>(
      `/roadmaps/${roadmap.topic_id}/nodes`,
      {
        action: "rename",
        concept_id: activeNode.id,
        name: name.trim(),
      }
    );
    onRoadmapChange(data);
  }

  async function handleAddChild() {
    if (!roadmap || !activeNode) return;
    const name = window.prompt(`New concept after "${activeNode.name}"`);
    if (!name || !name.trim()) return;
    const { data } = await api.patch<RoadmapData>(
      `/roadmaps/${roadmap.topic_id}/nodes`,
      {
        action: "add",
        name: name.trim(),
        prerequisite_ids: [activeNode.id],
      }
    );
    onRoadmapChange(data);
  }

  return (
    <div className="space-y-5">
      <h1 className="text-3xl font-bold tracking-tight text-slate-900">
        Prerequisite roadmap
      </h1>

      <Card className="p-3">
        <form
          onSubmit={handleGenerate}
          className="flex flex-wrap items-center gap-3"
        >
          <input
            type="text"
            value={newTopic}
            onChange={(e) => setNewTopic(e.target.value)}
            placeholder="Generate a new roadmap (e.g. Operating Systems)"
            className="flex-1 min-w-[220px] rounded-full border border-slate-200 px-4 py-2 text-sm text-slate-900 focus:border-[#1D3B8B] focus:outline-none"
          />
          <input
            type="date"
            value={examDate}
            onChange={(e) => setExamDate(e.target.value)}
            aria-label="Exam date"
            className="rounded-full border border-slate-200 px-4 py-2 text-sm text-slate-700 focus:border-[#1D3B8B] focus:outline-none"
          />
          <button
            type="submit"
            disabled={loading}
            className="rounded-full bg-[#1D3B8B] px-6 py-2 text-sm font-semibold text-white transition hover:bg-[#173074] disabled:opacity-50"
          >
            {loading ? "Generating..." : "Generate"}
          </button>
        </form>
      </Card>

      <Card className="h-[340px] p-0 overflow-hidden">
        <ReactFlow
          nodes={nodes}
          edges={edges}
          fitView
          onNodeClick={(_, node) => {
            const found = concepts.find((c) => String(c.id) === node.id);
            if (found) onSelectConcept(found);
          }}
        >
          <Background variant={BackgroundVariant.Dots} gap={18} size={1.2} />
        </ReactFlow>
      </Card>

      {activeNode && (
        <Card className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-base font-bold text-slate-900">
              Selected: {activeNode.name}
            </h2>
            <p className="mt-1 text-xs text-slate-500">
              {activeNode.description ||
                "Click a node above to inspect or adjust your learning path."}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              onClick={handleRename}
              className="rounded-full border border-[#1D3B8B] px-5 py-2 text-xs font-semibold text-[#1D3B8B] transition hover:bg-slate-50"
            >
              Rename
            </button>
            <button
              type="button"
              onClick={handleAddChild}
              className="rounded-full border border-[#1D3B8B] px-5 py-2 text-xs font-semibold text-[#1D3B8B] transition hover:bg-slate-50"
            >
              Add child
            </button>
            <button
              type="button"
              onClick={() => {
                onSelectConcept(activeNode);
                onNavigate("tutor");
              }}
              className="rounded-full bg-[#1D3B8B] px-5 py-2 text-xs font-semibold text-white transition hover:bg-[#173074]"
            >
              Study this
            </button>
          </div>
        </Card>
      )}
    </div>
  );
};
