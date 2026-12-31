import React from "react";
import { Card, PillBadge, StatCard } from "../components/ui/Primitives";
import { GapReportData, NavSection, RoadmapNodeItem } from "../types";

interface GapReportPageProps {
  gaps: GapReportData | null;
  concepts: RoadmapNodeItem[];
  onSelectConcept: (c: RoadmapNodeItem) => void;
  onNavigate: (nav: NavSection) => void;
}

export const GapReportPage: React.FC<GapReportPageProps> = ({
  gaps,
  concepts,
  onSelectConcept,
  onNavigate,
}) => {
  const weakConcepts = gaps?.weak_concepts ?? [];
  const overconfidentCount = gaps?.overconfident_count ?? 0;
  const extensionReadyCount = gaps?.extension_ready_concepts?.length ?? 0;

  const primaryWeak = weakConcepts[0];
  const rootCauseId = primaryWeak?.root_cause_concept_id;
  const rootCauseName = primaryWeak?.root_cause_concept_name;
  const rootCauseIds = new Set(
    weakConcepts
      .map((w) => w.root_cause_concept_id)
      .filter((id): id is number => id != null)
  );

  function jumpToRootCause() {
    if (rootCauseId) {
      const found = concepts.find((c) => c.id === rootCauseId);
      if (found) onSelectConcept(found);
    } else if (primaryWeak) {
      const found = concepts.find((c) => c.id === primaryWeak.concept_id);
      if (found) onSelectConcept(found);
    }
    onNavigate("tutor");
  }

  return (
    <div className="space-y-5">
      <h1 className="text-3xl font-bold tracking-tight text-slate-900">
        Why am I stuck?
      </h1>

      <div className="grid gap-4 sm:grid-cols-3">
        <StatCard label="Weak concepts" value={weakConcepts.length} />
        <StatCard label="Overconfidence flags" value={overconfidentCount} />
        <StatCard label="Extension ready" value={extensionReadyCount} />
      </div>

      <div className="grid gap-5 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <h2 className="text-base font-bold text-slate-900">Cause found</h2>
          <p className="mt-1.5 text-sm text-slate-600">
            {primaryWeak && rootCauseName
              ? `${primaryWeak.concept_name} is weak because ${rootCauseName} is not yet secure.`
              : "Your prerequisite chain looks healthy across current concepts."}
          </p>

          <div className="mt-5 overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-100 text-xs font-semibold text-slate-500">
                  <th className="pb-3 pr-4">Prerequisite check</th>
                  <th className="pb-3">Result</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {concepts.map((c) => {
                  const pct = Math.round(c.mastery_p_l * 100);
                  const isPass = pct >= 70;
                  const isRoot = rootCauseIds.has(c.id);

                  return (
                    <tr key={c.id}>
                      <td className="py-3.5 pr-4 font-medium text-slate-800">
                        {c.name}
                      </td>
                      <td className="py-3.5">
                        {isPass ? (
                          <PillBadge tone="green">{pct}% Pass</PillBadge>
                        ) : isRoot ? (
                          <PillBadge tone="amber">{pct}% below gate</PillBadge>
                        ) : (
                          <PillBadge tone="red">{pct}% blocked</PillBadge>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Card>

        <Card className="flex flex-col justify-between h-fit">
          <div>
            <h2 className="text-base font-bold text-slate-900">
              What to do next
            </h2>
            <p className="mt-2 text-sm leading-relaxed text-slate-600">
              {rootCauseName
                ? `Rebuild ${rootCauseName}, then return to ${
                    primaryWeak?.concept_name || "advanced topics"
                  }.`
                : "Continue your Socratic sessions or test yourself with Quick check."}
            </p>
          </div>

          <div className="mt-6 space-y-2.5">
            <button
              type="button"
              onClick={jumpToRootCause}
              className="w-full rounded-full bg-[#1D3B8B] py-2.5 text-sm font-semibold text-white transition hover:bg-[#173074]"
            >
              Practise root cause
            </button>
            <button
              type="button"
              onClick={() => onNavigate("plan")}
              className="w-full rounded-full border border-[#1D3B8B] bg-white py-2.5 text-sm font-semibold text-[#1D3B8B] transition hover:bg-slate-50"
            >
              Add to study plan
            </button>
          </div>
        </Card>
      </div>
    </div>
  );
};
