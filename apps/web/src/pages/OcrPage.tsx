import React, { useRef, useState } from "react";
import { api } from "../api/client";
import { Card, PillBadge, StatCard } from "../components/ui/Primitives";
import { AssessmentItem, RoadmapNodeItem } from "../types";

interface OcrPageProps {
  selectedConcept: RoadmapNodeItem | null;
  onMasteryUpdated: (conceptId: number, mastery: number) => void;
}

export const OcrPage: React.FC<OcrPageProps> = ({
  selectedConcept,
  onMasteryUpdated,
}) => {
  const fileRef = useRef<HTMLInputElement>(null);
  const [assessment, setAssessment] = useState<AssessmentItem | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [editedText, setEditedText] = useState("");
  const [confidence, setConfidence] = useState(3);
  const [loading, setLoading] = useState(false);

  async function handleDownloadTestSheet() {
    if (!selectedConcept) return;
    const { data } = await api.post(
      "/assessments/test-sheet",
      { concept_id: selectedConcept.id, num_questions: 3 },
      { responseType: "blob" }
    );
    const blobUrl = URL.createObjectURL(new Blob([data]));
    const a = document.createElement("a");
    a.href = blobUrl;
    a.download = `${selectedConcept.name.replace(/\s+/g, "_")}_sheet.pdf`;
    a.click();
    URL.revokeObjectURL(blobUrl);
  }

  async function handleUpload(file: File) {
    if (!selectedConcept) return;
    setPreviewUrl(URL.createObjectURL(file));
    setLoading(true);
    try {
      const form = new FormData();
      form.append("file", file);
      form.append("concept_id", String(selectedConcept.id));
      form.append(
        "question_text",
        `Explain ${selectedConcept.name} in your own words.`
      );
      const { data } = await api.post<AssessmentItem>(
        "/assessments/upload",
        form,
        { headers: { "Content-Type": "multipart/form-data" } }
      );
      setAssessment(data);
      setEditedText(data.confirmed_text || data.raw_text || "");
    } finally {
      setLoading(false);
    }
  }

  async function handleConfirmAndGrade() {
    if (!assessment || !selectedConcept) return;
    setLoading(true);
    try {
      const { data } = await api.post<AssessmentItem>(
        `/assessments/${assessment.id}/confirm-text`,
        { confirmed_text: editedText, self_confidence: confidence }
      );
      setAssessment(data);
      if (typeof data.grading_result?.updated_p_l === "number") {
        onMasteryUpdated(selectedConcept.id, data.grading_result.updated_p_l);
      }
    } finally {
      setLoading(false);
    }
  }

  const ocrConfidencePct = assessment
    ? Math.round((assessment.ocr_confidence || 0.86) * 100)
    : 86;
  const lowConfWords = assessment?.low_confidence_tokens ?? [];

  function renderHighlightedWords(text: string, highlights: string[]) {
    if (!highlights.length) return text;
    const set = new Set(highlights.map((w) => w.toLowerCase()));
    return text.split(/(\s+)/).map((part, idx) => {
      const clean = part.replace(/[^a-zA-Z0-9]/g, "").toLowerCase();
      if (clean && set.has(clean)) {
        return (
          <mark
            key={idx}
            className="rounded bg-amber-100 px-1 text-amber-900"
          >
            {part}
          </mark>
        );
      }
      return <span key={idx}>{part}</span>;
    });
  }

  return (
    <div className="space-y-5">
      <h1 className="text-3xl font-bold tracking-tight text-slate-900">
        Handwritten assessment
      </h1>

      <div className="grid gap-4 sm:grid-cols-3">
        <StatCard label="OCR confidence" value={`${ocrConfidencePct}%`} />
        <StatCard
          label="Answer segments"
          value={assessment ? assessment.segmented_answers?.length || 1 : 0}
        />
        <StatCard label="Words to verify" value={lowConfWords.length} />
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <Card className="flex flex-col justify-between">
          <div>
            <h2 className="text-base font-bold text-slate-900">1. Your page</h2>
            <div className="mt-4 flex min-h-[170px] items-center justify-center rounded-2xl border-2 border-dashed border-slate-200 bg-slate-50/60 p-6 text-center">
              {previewUrl ? (
                <img
                  src={previewUrl}
                  alt="Uploaded handwritten sheet"
                  className="max-h-52 rounded-lg object-contain"
                />
              ) : (
                <p className="max-w-sm text-sm italic text-slate-600">
                  Upload a photo of your handwritten answer sheet for{" "}
                  {selectedConcept?.name || "this concept"} to extract and
                  grade your reasoning.
                </p>
              )}
            </div>
          </div>

          <input
            ref={fileRef}
            type="file"
            accept="image/*"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) handleUpload(f);
            }}
          />

          <div className="mt-5 flex flex-wrap gap-3">
            <button
              type="button"
              disabled={!selectedConcept}
              onClick={handleDownloadTestSheet}
              className="rounded-full border border-[#1D3B8B] bg-white px-5 py-2 text-xs font-semibold text-[#1D3B8B] transition hover:bg-slate-50 disabled:opacity-50"
            >
              Download test sheet
            </button>
            <button
              type="button"
              disabled={!selectedConcept || loading}
              onClick={() => fileRef.current?.click()}
              className="rounded-full border border-[#1D3B8B] bg-white px-5 py-2 text-xs font-semibold text-[#1D3B8B] transition hover:bg-slate-50 disabled:opacity-50"
            >
              {assessment ? "Upload another photo" : "Upload handwritten photo"}
            </button>
          </div>
        </Card>

        <Card className="flex flex-col justify-between">
          <div className="space-y-4">
            <h2 className="text-base font-bold text-slate-900">
              2. Review the text
            </h2>

            {lowConfWords.length > 0 && (
              <div className="rounded-2xl border border-slate-200 bg-slate-50 p-3.5 text-sm leading-relaxed text-slate-800">
                {renderHighlightedWords(editedText, lowConfWords)}
              </div>
            )}

            <textarea
              rows={3}
              value={editedText}
              onChange={(e) => setEditedText(e.target.value)}
              placeholder="Recognized text will appear here for review..."
              className="w-full rounded-2xl border border-slate-200 p-3.5 text-sm text-slate-800 focus:border-[#1D3B8B] focus:outline-none"
            />

            <p className="text-xs text-slate-500">
              Correct the highlighted words before grading.
            </p>

            <div>
              <div className="flex items-center justify-between text-xs font-semibold text-slate-700">
                <span>Self-confidence</span>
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

            {assessment?.grading_result && (
              <div className="rounded-2xl border border-slate-200 bg-slate-50 p-3.5 space-y-1.5">
                <PillBadge
                  tone={
                    assessment.grading_result.correctness >= 0.7
                      ? "green"
                      : "amber"
                  }
                >
                  Score: {Math.round(assessment.grading_result.correctness * 100)}%
                </PillBadge>
                {assessment.grading_result.feedback && (
                  <p className="text-xs text-slate-700">
                    {assessment.grading_result.feedback}
                  </p>
                )}
              </div>
            )}
          </div>

          <button
            type="button"
            disabled={!assessment || loading}
            onClick={handleConfirmAndGrade}
            className="mt-5 w-full rounded-full bg-[#1D3B8B] py-3 text-sm font-semibold text-white transition hover:bg-[#173074] disabled:opacity-50"
          >
            {loading ? "Grading..." : "Confirm text and grade"}
          </button>
        </Card>
      </div>
    </div>
  );
};
