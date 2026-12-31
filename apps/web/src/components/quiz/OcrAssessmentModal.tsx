import React, { useState } from "react";
import { AlertTriangle, Camera, CheckCircle2, Download, FileCheck2, X, XCircle } from "lucide-react";
import { api, AssessmentItem } from "../../api/client";

interface OcrAssessmentModalProps {
  conceptId: number;
  conceptName: string;
  onMasteryUpdated: () => void;
  onClose: () => void;
}

export const OcrAssessmentModal: React.FC<OcrAssessmentModalProps> = ({
  conceptId,
  conceptName,
  onMasteryUpdated,
  onClose,
}) => {
  const [questionText, setQuestionText] = useState(
    `Explain ${conceptName} and its core invariant or complexity.`
  );
  const [file, setFile] = useState<File | null>(null);
  const [assessment, setAssessment] = useState<AssessmentItem | null>(null);
  const [editedText, setEditedText] = useState("");
  const [confidence, setConfidence] = useState(3);
  const [uploading, setUploading] = useState(false);
  const [grading, setGrading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleDownloadSheet = async () => {
    const resp = await api.post(
      "/assessments/test-sheet",
      { concept_id: conceptId, num_questions: 3 },
      { responseType: "blob" }
    );
    const url = URL.createObjectURL(resp.data);
    const a = document.createElement("a");
    a.href = url;
    a.download = `test_sheet_${conceptId}.pdf`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) {
      setError("Please select a photo (PNG, JPG, or WEBP) of your handwritten answer.");
      return;
    }
    setError(null);
    setUploading(true);
    try {
      const form = new FormData();
      form.append("file", file);
      form.append("concept_id", String(conceptId));
      form.append("question_text", questionText);
      const { data } = await api.post<AssessmentItem>("/assessments/upload", form, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      setAssessment(data);
      setEditedText(data.raw_text);
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ??
        "Could not process handwritten image.";
      setError(detail);
    } finally {
      setUploading(false);
    }
  };

  const handleConfirmAndGrade = async () => {
    if (!assessment || !editedText.trim()) return;
    setError(null);
    setGrading(true);
    try {
      const { data } = await api.post<AssessmentItem>(
        `/assessments/${assessment.id}/confirm-text`,
        { confirmed_text: editedText.trim(), self_confidence: confidence }
      );
      setAssessment(data);
      onMasteryUpdated();
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ??
        "Could not grade confirmed text.";
      setError(detail);
    } finally {
      setGrading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-slate-900/45 flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl border border-slate-200 shadow-xl w-full max-w-2xl max-h-[88vh] flex flex-col overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-100 flex items-center justify-between">
          <div>
            <h2 className="text-base font-bold text-slate-900">
              Handwritten Assessment &amp; OCR (Module 5)
            </h2>
            <p className="text-xs text-slate-500">
              Print sheet, write on paper, photograph, review extracted text, and update BKT mastery.
            </p>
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
          {/* Step 1: Print or Upload */}
          {!assessment && (
            <form onSubmit={handleUpload} className="space-y-3 bg-slate-50 p-4 rounded-xl border border-slate-200">
              <div className="flex items-center justify-between gap-2 pb-2 border-b border-slate-200">
                <span className="font-bold text-slate-800">Concept: {conceptName}</span>
                <button
                  type="button"
                  onClick={handleDownloadSheet}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white border border-slate-300 hover:bg-slate-100 font-semibold text-slate-800"
                >
                  <Download className="w-3.5 h-3.5 text-blue-800" />
                  Download Printable PDF Sheet
                </button>
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">
                  Prompt / Question on Your Sheet
                </label>
                <input
                  type="text"
                  value={questionText}
                  onChange={(e) => setQuestionText(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white"
                />
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">
                  Upload Photo of Handwritten Answer (PNG / JPG / WEBP)
                </label>
                <input
                  type="file"
                  accept="image/png,image/jpeg,image/webp"
                  onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                  className="block w-full text-slate-600 file:mr-3 file:py-1.5 file:px-3 file:rounded-lg file:border-0 file:bg-blue-50 file:text-blue-900 file:font-semibold"
                />
              </div>

              <button
                type="submit"
                disabled={uploading}
                className="w-full py-2.5 rounded-xl bg-blue-900 hover:bg-blue-800 text-white font-semibold flex items-center justify-center gap-2 disabled:opacity-60"
              >
                <Camera className="w-4 h-4" />
                {uploading ? "Cleaning & Extracting Text..." : "Run OpenCV + OCR"}
              </button>
            </form>
          )}

          {/* Step 2: Review & Correct */}
          {assessment && assessment.status === "pending_review" && (
            <div className="space-y-3">
              <div className="flex items-center justify-between bg-slate-50 px-3.5 py-2.5 rounded-xl border border-slate-200">
                <span className="font-semibold text-slate-800">
                  OCR Confidence: {Math.round(assessment.ocr_confidence * 100)}%
                </span>
                <span className="text-slate-500">
                  {assessment.segmented_answers.length} answer segment(s) detected
                </span>
              </div>

              {assessment.low_confidence_tokens.length > 0 && (
                <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 text-amber-900">
                  <div className="font-semibold flex items-center gap-1.5 mb-1">
                    <AlertTriangle className="w-3.5 h-3.5 text-amber-700" />
                    Low-confidence words to verify before grading:
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {assessment.low_confidence_tokens.map((tok, idx) => (
                      <span
                        key={idx}
                        className="px-2 py-0.5 rounded bg-amber-200/70 text-amber-950 font-mono font-semibold"
                      >
                        {tok}
                      </span>
                    ))}
                  </div>
                </div>
              )}

              <div>
                <label className="block font-semibold text-slate-700 mb-1">
                  Review &amp; Correct Extracted Text (Graceful Fallback)
                </label>
                <textarea
                  rows={6}
                  value={editedText}
                  onChange={(e) => setEditedText(e.target.value)}
                  placeholder="Review or type your handwritten answer here if OCR missed words..."
                  className="w-full p-3 rounded-xl border border-slate-300 font-mono text-xs focus:outline-none focus:ring-2 focus:ring-blue-600"
                />
              </div>

              <div>
                <div className="flex justify-between text-slate-600 mb-1">
                  <span>Self-confidence before grading</span>
                  <span className="font-bold">{confidence} / 5</span>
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
                disabled={grading || !editedText.trim()}
                onClick={handleConfirmAndGrade}
                className="w-full py-2.5 rounded-xl bg-blue-900 hover:bg-blue-800 text-white font-semibold flex items-center justify-center gap-2 disabled:opacity-50"
              >
                <FileCheck2 className="w-4 h-4" />
                {grading ? "Grading & Updating BKT..." : "Confirm Text & Grade"}
              </button>
            </div>
          )}

          {/* Step 3: Graded Result */}
          {assessment && assessment.status === "graded" && assessment.grading_result && (
            <div
              className={`p-4 rounded-xl border space-y-2.5 ${
                assessment.grading_result.is_correct
                  ? "bg-emerald-50 border-emerald-200 text-emerald-950"
                  : "bg-rose-50 border-rose-200 text-rose-950"
              }`}
            >
              <div className="flex items-center justify-between font-bold text-sm">
                <span className="flex items-center gap-1.5">
                  {assessment.grading_result.is_correct ? (
                    <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                  ) : (
                    <XCircle className="w-4 h-4 text-rose-600" />
                  )}
                  Handwritten Score: {Math.round(assessment.grading_result.correctness * 100)}%
                </span>
                <span>
                  P(L): {Math.round(assessment.grading_result.previous_p_l * 100)}% &rarr;{" "}
                  {Math.round(assessment.grading_result.updated_p_l * 100)}%
                </span>
              </div>
              <p className="leading-relaxed">{assessment.grading_result.feedback}</p>
              {assessment.grading_result.key_points_missed.length > 0 && (
                <div>
                  <span className="font-semibold">Key points missed:</span>
                  <ul className="list-disc pl-4 mt-1 space-y-0.5">
                    {assessment.grading_result.key_points_missed.map((kp, i) => (
                      <li key={i}>{kp}</li>
                    ))}
                  </ul>
                </div>
              )}
              <button
                type="button"
                onClick={() => {
                  setAssessment(null);
                  setFile(null);
                  setEditedText("");
                }}
                className="px-4 py-2 rounded-lg bg-white border border-slate-200 hover:bg-slate-50 font-semibold text-slate-800"
              >
                Upload Another Page
              </button>
            </div>
          )}

          {error && (
            <div className="p-2.5 rounded-lg bg-rose-50 border border-rose-200 text-rose-800">
              {error}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
