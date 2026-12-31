import React, { useEffect, useState } from "react";
import { api } from "../api/client";
import { Card, PillBadge } from "../components/ui/Primitives";
import { QuizAnswerResult, QuizQuestion, RoadmapNodeItem } from "../types";

interface QuickCheckPageProps {
  selectedConcept: RoadmapNodeItem | null;
  onMasteryUpdated: (conceptId: number, mastery: number) => void;
}

export const QuickCheckPage: React.FC<QuickCheckPageProps> = ({
  selectedConcept,
  onMasteryUpdated,
}) => {
  const [question, setQuestion] = useState<QuizQuestion | null>(null);
  const [preferredType, setPreferredType] = useState<"mcq" | "typed">("mcq");
  const [selectedOption, setSelectedOption] = useState("");
  const [typedAnswer, setTypedAnswer] = useState("");
  const [confidence, setConfidence] = useState(4);
  const [result, setResult] = useState<QuizAnswerResult | null>(null);
  const [loading, setLoading] = useState(false);

  async function loadQuestion(type: "mcq" | "typed" = preferredType) {
    if (!selectedConcept) return;
    setLoading(true);
    setResult(null);
    setSelectedOption("");
    setTypedAnswer("");
    try {
      const { data } = await api.post<QuizQuestion>("/quiz/next", {
        concept_id: selectedConcept.id,
        preferred_type: type,
      });
      setQuestion(data);
    } catch {
      setQuestion(null);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadQuestion(preferredType);
  }, [selectedConcept?.id]);

  async function handleSubmit() {
    if (!question || !selectedConcept) return;
    const response =
      question.q_type === "mcq" ? selectedOption : typedAnswer;
    if (!response.trim()) return;
    setLoading(true);
    try {
      const { data } = await api.post<QuizAnswerResult>("/quiz/answer", {
        question_id: question.question_id,
        learner_response: response,
        self_confidence: confidence,
      });
      setResult(data);
      onMasteryUpdated(selectedConcept.id, data.updated_p_l);
    } finally {
      setLoading(false);
    }
  }

  if (!selectedConcept) {
    return (
      <Card>
        <p className="text-sm text-slate-600">
          Select a concept from your Dashboard or Roadmap to start a Quick check.
        </p>
      </Card>
    );
  }

  const masteryPct = Math.round(
    (result?.updated_p_l ?? selectedConcept.mastery_p_l) * 100
  );
  const difficultyLabel = question?.difficulty
    ? question.difficulty.charAt(0).toUpperCase() + question.difficulty.slice(1)
    : "Explain";

  return (
    <div className="space-y-5">
      <h1 className="text-3xl font-bold tracking-tight text-slate-900">
        Quick check
      </h1>

      <div className="grid gap-5 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold text-slate-900">
              {selectedConcept.name}
            </h2>
            <div className="flex items-center gap-2">
              {question?.q_type === "extension" && (
                <PillBadge tone="blue">Extension</PillBadge>
              )}
              <PillBadge tone="blue">{difficultyLabel} level</PillBadge>
            </div>
          </div>

          {loading && !question ? (
            <p className="mt-6 text-sm text-slate-500">
              Generating adaptive question...
            </p>
          ) : question ? (
            <div className="mt-5 space-y-5">
              <p className="text-sm font-medium text-slate-800">
                {question.question_text}
              </p>

              {question.q_type === "mcq" && question.options?.length > 0 ? (
                <div className="space-y-2.5">
                  {question.options.map((opt) => {
                    const active = selectedOption === opt;
                    return (
                      <button
                        key={opt}
                        type="button"
                        onClick={() => setSelectedOption(opt)}
                        className={`w-full rounded-full border px-5 py-3 text-left text-sm transition ${
                          active
                            ? "border-[#1D3B8B] bg-blue-50/70 font-medium text-slate-900"
                            : "border-slate-200 bg-white text-slate-700 hover:border-slate-300"
                        }`}
                      >
                        {opt}
                      </button>
                    );
                  })}
                </div>
              ) : (
                <textarea
                  rows={4}
                  value={typedAnswer}
                  onChange={(e) => setTypedAnswer(e.target.value)}
                  placeholder="Write your explanation here..."
                  className="w-full rounded-2xl border border-slate-200 p-4 text-sm text-slate-900 focus:border-[#1D3B8B] focus:outline-none"
                />
              )}

              <div>
                <div className="flex items-center justify-between text-xs font-semibold text-slate-700">
                  <span>How confident are you?</span>
                  <span>{confidence} / 5</span>
                </div>
                <input
                  type="range"
                  min={1}
                  max={5}
                  value={confidence}
                  onChange={(e) => setConfidence(Number(e.target.value))}
                  className="mt-2 h-2 w-full cursor-pointer accent-[#1D3B8B]"
                />
              </div>

              <div className="flex flex-wrap items-center gap-3 pt-1">
                <button
                  type="button"
                  disabled={loading}
                  onClick={handleSubmit}
                  className="rounded-full bg-[#1D3B8B] px-6 py-2.5 text-sm font-semibold text-white transition hover:bg-[#173074] disabled:opacity-50"
                >
                  Check answer
                </button>
                <button
                  type="button"
                  onClick={() => {
                    const nextType =
                      preferredType === "mcq" ? "typed" : "mcq";
                    setPreferredType(nextType);
                    loadQuestion(nextType);
                  }}
                  className="rounded-full border border-[#1D3B8B] bg-white px-6 py-2.5 text-sm font-semibold text-[#1D3B8B] transition hover:bg-slate-50"
                >
                  {preferredType === "mcq"
                    ? "Switch to typed answer"
                    : "Switch to MCQ"}
                </button>
              </div>

              {result && (
                <div className="rounded-2xl border border-slate-200 bg-slate-50 p-4 space-y-2">
                  <div className="flex items-center gap-2">
                    <PillBadge tone={result.is_correct ? "green" : "red"}>
                      {result.is_correct ? "Correct" : "Needs review"}
                    </PillBadge>
                    {result.misconception_label && (
                      <PillBadge tone="amber">
                        {result.misconception_label}
                      </PillBadge>
                    )}
                  </div>
                  <p className="text-sm text-slate-700">{result.feedback}</p>
                  <button
                    type="button"
                    onClick={() => loadQuestion(preferredType)}
                    className="text-xs font-semibold text-[#1D3B8B] hover:underline"
                  >
                    Next question →
                  </button>
                </div>
              )}
            </div>
          ) : (
            <p className="mt-6 text-sm text-slate-500">
              Could not load question. Check that your LLM backend is connected.
            </p>
          )}
        </Card>

        <Card className="h-fit">
          <h2 className="text-base font-bold text-slate-900">This concept</h2>
          <div className="mt-4 divide-y divide-slate-100 text-sm">
            <div className="flex items-center justify-between py-2.5 text-xs font-semibold text-slate-500">
              <span>Measure</span>
              <span>Now</span>
            </div>
            <div className="flex items-center justify-between py-3">
              <span className="text-slate-600">Mastery</span>
              <span className="font-semibold text-slate-900">{masteryPct}%</span>
            </div>
            <div className="flex items-center justify-between py-3">
              <span className="text-slate-600">Goal</span>
              <span className="font-semibold text-slate-900">80%</span>
            </div>
            <div className="flex items-center justify-between py-3">
              <span className="text-slate-600">Difficulty</span>
              <span className="font-semibold text-slate-900">
                {difficultyLabel}
              </span>
            </div>
          </div>
          <p className="mt-4 text-xs leading-relaxed text-slate-500">
            Your confidence is compared with your mastery to flag
            overconfidence.
          </p>
        </Card>
      </div>
    </div>
  );
};
