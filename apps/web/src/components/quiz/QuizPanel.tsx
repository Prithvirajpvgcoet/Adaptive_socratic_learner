import React, { useEffect, useState } from "react";
import { CheckCircle2, HelpCircle, RefreshCw, XCircle } from "lucide-react";
import { api, QuizAnswerResult, QuizQuestion } from "../../api/client";

interface QuizPanelProps {
  conceptId: number;
  onMasteryUpdated: () => void;
}

export const QuizPanel: React.FC<QuizPanelProps> = ({ conceptId, onMasteryUpdated }) => {
  const [question, setQuestion] = useState<QuizQuestion | null>(null);
  const [selectedOption, setSelectedOption] = useState("");
  const [typedAnswer, setTypedAnswer] = useState("");
  const [confidence, setConfidence] = useState<number>(3);
  const [result, setResult] = useState<QuizAnswerResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadNextQuestion = async (preferredType: "auto" | "mcq" | "typed" = "auto") => {
    setLoading(true);
    setError(null);
    setResult(null);
    setSelectedOption("");
    setTypedAnswer("");
    try {
      const { data } = await api.post<QuizQuestion>("/quiz/next", {
        concept_id: conceptId,
        preferred_type: preferredType,
      });
      setQuestion(data);
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ??
        "Unable to generate quiz question.";
      setError(detail);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    setQuestion(null);
    setResult(null);
    setError(null);
  }, [conceptId]);

  const handleSubmit = async () => {
    if (!question) return;
    const responseText = question.q_type === "mcq" ? selectedOption : typedAnswer.trim();
    if (!responseText) return;

    setSubmitting(true);
    setError(null);
    try {
      const { data } = await api.post<QuizAnswerResult>("/quiz/answer", {
        question_id: question.question_id,
        learner_response: responseText,
        self_confidence: confidence,
      });
      setResult(data);
      onMasteryUpdated();
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ??
        "Could not evaluate answer.";
      setError(detail);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-5">
      <div className="flex items-center justify-between mb-3">
        <div>
          <div className="text-[11px] font-bold tracking-wider uppercase text-slate-400">
            Knowledge Check
          </div>
          <h2 className="text-base font-bold text-slate-900">Quick Check</h2>
        </div>
        {question && (
          <span className="text-[11px] px-2.5 py-0.5 rounded-full bg-blue-50 text-blue-800 font-semibold">
            {question.difficulty.replace("_", " ")}
          </span>
        )}
      </div>

      {!question && !loading && (
        <div className="py-4 text-center">
          <HelpCircle className="w-8 h-8 text-blue-900/70 mx-auto mb-2" />
          <p className="text-xs text-slate-500 mb-3">
            Generate an adaptive question tuned to your current BKT mastery.
          </p>
          <div className="flex gap-2 justify-center">
            <button
              type="button"
              onClick={() => loadNextQuestion("mcq")}
              className="px-3 py-2 rounded-lg bg-blue-900 hover:bg-blue-800 text-white text-xs font-semibold transition"
            >
              Start MCQ
            </button>
            <button
              type="button"
              onClick={() => loadNextQuestion("typed")}
              className="px-3 py-2 rounded-lg border border-slate-300 hover:bg-slate-50 text-slate-700 text-xs font-semibold transition"
            >
              Typed Explain
            </button>
          </div>
        </div>
      )}

      {loading && (
        <div className="py-8 text-center text-xs text-slate-500">Generating adaptive question...</div>
      )}

      {error && (
        <div className="mt-2 p-2.5 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-800">
          {error}
        </div>
      )}

      {question && !loading && (
        <div className="space-y-3">
          <p className="text-sm font-medium text-slate-800 leading-snug">{question.question_text}</p>

          {question.q_type === "mcq" ? (
            <div className="space-y-2">
              {question.options.map((opt) => (
                <label
                  key={opt}
                  className={`flex items-center gap-2.5 p-2.5 rounded-xl border text-xs cursor-pointer transition ${
                    selectedOption === opt
                      ? "border-emerald-500 bg-emerald-50/70 text-slate-900 font-medium"
                      : "border-slate-200 hover:bg-slate-50 text-slate-700"
                  }`}
                >
                  <input
                    type="radio"
                    name={`q-${question.question_id}`}
                    value={opt}
                    checked={selectedOption === opt}
                    onChange={() => setSelectedOption(opt)}
                    disabled={!!result}
                    className="accent-emerald-600"
                  />
                  <span>{opt}</span>
                </label>
              ))}
            </div>
          ) : (
            <textarea
              rows={3}
              value={typedAnswer}
              onChange={(e) => setTypedAnswer(e.target.value)}
              disabled={!!result}
              placeholder="Explain your reasoning..."
              className="w-full p-2.5 rounded-xl border border-slate-200 text-xs focus:outline-none focus:ring-2 focus:ring-blue-600"
            />
          )}

          {!result && (
            <>
              <div className="pt-1">
                <div className="flex justify-between text-[11px] text-slate-500 mb-1">
                  <span>Confidence before submitting</span>
                  <span className="font-semibold text-slate-700">{confidence} / 5</span>
                </div>
                <input
                  type="range"
                  min={1}
                  max={5}
                  value={confidence}
                  onChange={(e) => setConfidence(Number(e.target.value))}
                  className="w-full accent-blue-900"
                />
              </div>

              <button
                type="button"
                onClick={handleSubmit}
                disabled={
                  submitting || (question.q_type === "mcq" ? !selectedOption : !typedAnswer.trim())
                }
                className="w-full py-2.5 rounded-xl bg-blue-900 hover:bg-blue-800 text-white text-xs font-semibold disabled:opacity-50 transition"
              >
                {submitting ? "Evaluating..." : "Check answer >"}
              </button>
            </>
          )}

          {result && (
            <div
              className={`p-3 rounded-xl border text-xs space-y-2 ${
                result.is_correct
                  ? "bg-emerald-50 border-emerald-200 text-emerald-950"
                  : "bg-rose-50 border-rose-200 text-rose-950"
              }`}
            >
              <div className="flex items-center justify-between font-bold">
                <span className="flex items-center gap-1.5">
                  {result.is_correct ? (
                    <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                  ) : (
                    <XCircle className="w-4 h-4 text-rose-600" />
                  )}
                  Score: {Math.round(result.correctness * 100)}%
                </span>
                <span>
                  P(L): {Math.round(result.previous_p_l * 100)}% &rarr;{" "}
                  {Math.round(result.updated_p_l * 100)}%
                </span>
              </div>
              <p className="leading-relaxed">{result.feedback}</p>
              {result.misconception_label && (
                <div className="p-2 rounded-lg bg-white/80 border border-rose-200 text-rose-900">
                  <div className="font-semibold">Likely Misconception: {result.misconception_label}</div>
                  {result.misconception_explanation && (
                    <div className="text-[11px] mt-0.5">{result.misconception_explanation}</div>
                  )}
                </div>
              )}
              {result.calibration_flag === "overconfident" && (
                <div className="text-[11px] font-semibold text-amber-800 bg-amber-100/80 px-2 py-1 rounded">
                  Overconfidence flag: high self-confidence despite low P(L).
                </div>
              )}
              {result.key_points_missed.length > 0 && (
                <div>
                  <span className="font-semibold">Key points missed:</span>
                  <ul className="list-disc pl-4 mt-0.5 space-y-0.5">
                    {result.key_points_missed.map((kp, i) => (
                      <li key={i}>{kp}</li>
                    ))}
                  </ul>
                </div>
              )}
              <button
                type="button"
                onClick={() => loadNextQuestion("auto")}
                className="w-full mt-1 py-2 rounded-lg bg-white border border-slate-200 hover:bg-slate-50 text-slate-800 font-semibold flex items-center justify-center gap-1.5"
              >
                <RefreshCw className="w-3.5 h-3.5" />
                Next Adaptive Question
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
