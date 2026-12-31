import React from "react";
import { TrendingUp } from "lucide-react";
import { MasteryData } from "../../api/client";

interface MasteryBarProps {
  mastery: MasteryData | null;
}

export const MasteryBar: React.FC<MasteryBarProps> = ({ mastery }) => {
  if (!mastery) return null;
  const pct = Math.round(mastery.p_l * 100);
  const firstPct =
    mastery.history.length > 0 ? Math.round(mastery.history[0].p_l * 100) : pct;
  const delta = pct - firstPct;

  return (
    <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-5">
      <div className="flex items-start justify-between mb-2">
        <div>
          <div className="text-[11px] font-bold tracking-wider uppercase text-slate-400">
            Bayesian Knowledge Tracing
          </div>
          <h3 className="text-base font-bold text-slate-900">Topic Mastery</h3>
        </div>
        <span
          className={`inline-flex items-center gap-1 text-xs font-semibold px-2 py-0.5 rounded-full ${
            delta >= 0 ? "bg-emerald-50 text-emerald-700" : "bg-amber-50 text-amber-700"
          }`}
        >
          <TrendingUp className="w-3 h-3" />
          {delta >= 0 ? `+${delta}%` : `${delta}%`}
        </span>
      </div>

      <div className="text-xs text-slate-500 mb-2">{mastery.concept_name}</div>

      <div className="flex items-baseline gap-2 mb-3">
        <span className="text-3xl font-extrabold text-slate-900">{pct}%</span>
        <span className="text-xs text-slate-500">Mastery probability</span>
      </div>

      <div className="w-full h-2.5 bg-slate-100 rounded-full overflow-hidden mb-2">
        <div
          className="h-full bg-blue-900 rounded-full transition-all duration-500"
          style={{ width: `${pct}%` }}
        />
      </div>

      <div className="flex justify-between text-[11px] text-slate-500 mb-3">
        <span>Start: {firstPct}%</span>
        <span>Goal: 80%</span>
      </div>

      <div className="pt-2 border-t border-slate-100 flex items-center justify-between text-[11px] text-slate-600">
        <span>Attempts: {mastery.attempts}</span>
        <span>Next level: {mastery.recommended_difficulty.replace("_", " ")}</span>
      </div>
    </div>
  );
};
