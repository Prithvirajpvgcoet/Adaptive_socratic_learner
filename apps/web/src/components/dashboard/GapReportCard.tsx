import React, { useEffect, useState } from "react";
import { AlertTriangle, ArrowRight, BrainCircuit, CheckCircle2, Sparkles, X } from "lucide-react";
import { api, GapReportData } from "../../api/client";

interface GapReportCardProps {
  topicId?: number;
  onSelectConcept: (conceptId: number) => void;
  onClose: () => void;
}

export const GapReportCard: React.FC<GapReportCardProps> = ({
  topicId,
  onSelectConcept,
  onClose,
}) => {
  const [report, setReport] = useState<GapReportData | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    api
      .get<GapReportData>("/gaps", { params: topicId ? { roadmap_id: topicId } : {} })
      .then(({ data }) => setReport(data))
      .finally(() => setLoading(false));
  }, [topicId]);

  return (
    <div className="fixed inset-0 z-50 bg-slate-900/45 flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl border border-slate-200 shadow-xl w-full max-w-2xl max-h-[88vh] flex flex-col overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-100 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="h-9 w-9 rounded-xl bg-blue-900 text-white flex items-center justify-center">
              <BrainCircuit className="w-4 h-4" />
            </div>
            <div>
              <h2 className="text-base font-bold text-slate-900">
                Bayesian Gap &amp; Root-Cause Report (Module 6)
              </h2>
              <p className="text-xs text-slate-500">
                Pinpoints weak concepts, root-cause prerequisites, misconceptions, and calibration.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-100"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-5 overflow-y-auto space-y-4 text-xs">
          {loading ? (
            <div className="py-10 text-center text-slate-500">Analyzing concept graph &amp; mastery...</div>
          ) : !report ? (
            <div className="py-8 text-center text-slate-500">Could not load Gap Report.</div>
          ) : (
            <>
              {/* Summary Badges */}
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
                  <div className="text-[11px] text-slate-500">Weak Concepts (&lt;80%)</div>
                  <div className="text-lg font-extrabold text-slate-900">
                    {report.weak_concepts.length}
                  </div>
                </div>
                <div className="p-3 rounded-xl bg-amber-50 border border-amber-200">
                  <div className="text-[11px] text-amber-800">Overconfidence Flags</div>
                  <div className="text-lg font-extrabold text-amber-900">
                    {report.overconfident_count}
                  </div>
                </div>
                <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200">
                  <div className="text-[11px] text-emerald-800">Extension Ready (&gt;70%)</div>
                  <div className="text-lg font-extrabold text-emerald-900">
                    {report.extension_ready_concepts.length}
                  </div>
                </div>
              </div>

              {report.extension_ready_concepts.length > 0 && (
                <div className="p-3 rounded-xl bg-emerald-50/70 border border-emerald-200 flex items-center gap-2 text-emerald-900">
                  <Sparkles className="w-4 h-4 text-emerald-700 shrink-0" />
                  <span>
                    <strong>Extension questions unlocked</strong> for:{" "}
                    {report.extension_ready_concepts.join(", ")} (use Auto Quiz).
                  </span>
                </div>
              )}

              {report.weak_concepts.length === 0 ? (
                <div className="p-6 rounded-xl bg-emerald-50 border border-emerald-200 text-center text-emerald-900">
                  <CheckCircle2 className="w-7 h-7 text-emerald-600 mx-auto mb-1.5" />
                  All concepts in this roadmap meet or exceed the 80% mastery gate!
                </div>
              ) : (
                <div className="space-y-3">
                  {report.weak_concepts.map((item) => (
                    <div
                      key={item.concept_id}
                      className="p-3.5 rounded-xl border border-slate-200 bg-white space-y-2"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <span className="font-bold text-sm text-slate-900">{item.concept_name}</span>
                          {item.calibration_flag === "overconfident" && (
                            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-amber-100 text-amber-900 font-semibold text-[10px]">
                              <AlertTriangle className="w-3 h-3" />
                              Overconfident
                            </span>
                          )}
                        </div>
                        <span className="font-bold text-rose-700">
                          {Math.round(item.p_l * 100)}% P(L)
                        </span>
                      </div>

                      {item.root_cause_concept_name && item.root_cause_concept_id && (
                        <div className="p-2 rounded-lg bg-blue-50 border border-blue-200 text-blue-950 flex items-center justify-between gap-2">
                          <span>
                            <strong>Root-Cause Prerequisite:</strong> {item.root_cause_concept_name}
                          </span>
                          <button
                            type="button"
                            onClick={() => {
                              onSelectConcept(item.root_cause_concept_id!);
                              onClose();
                            }}
                            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-blue-900 text-white font-semibold hover:bg-blue-800 shrink-0"
                          >
                            Practice Root Cause
                            <ArrowRight className="w-3 h-3" />
                          </button>
                        </div>
                      )}

                      {item.likely_misconception && (
                        <div className="p-2 rounded-lg bg-rose-50 border border-rose-200 text-rose-950">
                          <div>
                            <strong>Likely Misconception:</strong> {item.likely_misconception}
                          </div>
                          {item.misconception_explanation && (
                            <div className="text-[11px] mt-0.5 opacity-90">
                              {item.misconception_explanation}
                            </div>
                          )}
                        </div>
                      )}

                      <div className="flex items-center justify-between text-slate-600 pt-1">
                        <span>{item.recommended_action}</span>
                        <button
                          type="button"
                          onClick={() => {
                            onSelectConcept(item.concept_id);
                            onClose();
                          }}
                          className="text-blue-900 font-semibold hover:underline shrink-0 ml-2"
                        >
                          Focus Here
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
};
