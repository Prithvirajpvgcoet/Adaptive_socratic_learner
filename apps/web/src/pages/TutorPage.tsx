import React, { useEffect, useRef, useState } from "react";
import { api, streamTutorTurn } from "../api/client";
import { Card, PillBadge } from "../components/ui/Primitives";
import {
  ChatMessage,
  CitationItem,
  NavSection,
  RoadmapNodeItem,
  TutorSessionData,
} from "../types";

interface TutorPageProps {
  concepts: RoadmapNodeItem[];
  selectedConcept: RoadmapNodeItem | null;
  onSelectConcept: (c: RoadmapNodeItem) => void;
  onMasteryUpdated: (conceptId: number, mastery: number) => void;
  onNavigate: (nav: NavSection) => void;
}

export const TutorPage: React.FC<TutorPageProps> = ({
  concepts,
  selectedConcept,
  onSelectConcept,
  onMasteryUpdated,
  onNavigate,
}) => {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [probeCount, setProbeCount] = useState(1);
  const [hintLevel, setHintLevel] = useState(0);
  const [mastery, setMastery] = useState(selectedConcept?.mastery_p_l ?? 0.45);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [videoJump, setVideoJump] = useState<{
    url: string;
    seconds: number;
  } | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!selectedConcept) return;
    setMastery(selectedConcept.mastery_p_l);
    setVideoJump(null);
    api
      .get<TutorSessionData>(`/tutor/session/${selectedConcept.id}`)
      .then(({ data }) => {
        setMessages(data.messages ?? []);
        setProbeCount(data.probe_count || 1);
        setHintLevel(data.hint_level || 0);
      })
      .catch(() => {
        setMessages([]);
      });
  }, [selectedConcept?.id]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  async function sendTurn(mode: "probe" | "hint", overrideText?: string) {
    if (!selectedConcept || sending) return;
    const text = (overrideText ?? input).trim();
    if (mode === "probe" && !text) return;

    const msgText = mode === "hint" ? "Can you give me a hint?" : text;
    const userMsg: ChatMessage = {
      id: Date.now(),
      role: "user",
      text: msgText,
      citations: [],
    };
    const placeholder: ChatMessage = {
      id: Date.now() + 1,
      role: "assistant",
      text: "",
      citations: [],
    };

    setMessages((prev) => [...prev, userMsg, placeholder]);
    if (mode === "probe") setInput("");
    setSending(true);

    let streamedError = false;
    await streamTutorTurn(
      selectedConcept.id,
      msgText,
      (delta) => {
        setMessages((prev) => {
          const next = [...prev];
          const last = next[next.length - 1];
          if (last && last.role === "assistant") {
            next[next.length - 1] = { ...last, text: last.text + delta };
          }
          return next;
        });
      },
      (meta) => {
        setProbeCount(meta.probe_count);
        setHintLevel(meta.hint_level);
        setMessages((prev) => {
          const next = [...prev];
          const last = next[next.length - 1];
          if (last && last.role === "assistant") {
            next[next.length - 1] = {
              ...last,
              citations: meta.citations ?? [],
            };
          }
          return next;
        });
      },
      () => {
        streamedError = true;
      }
    );

    if (streamedError) {
      try {
        const { data } = await api.post<{
          reply: string;
          citations?: CitationItem[];
          probe_count: number;
          hint_level: number;
          mastery_p_l?: number;
        }>("/tutor/turn", {
          concept_id: selectedConcept.id,
          message: msgText,
          mode,
        });
        setMessages((prev) => {
          const next = [...prev];
          next[next.length - 1] = {
            id: Date.now() + 2,
            role: "assistant",
            text: data.reply,
            citations: data.citations ?? [],
          };
          return next;
        });
        setProbeCount(data.probe_count);
        setHintLevel(data.hint_level);
        if (typeof data.mastery_p_l === "number") {
          setMastery(data.mastery_p_l);
          onMasteryUpdated(selectedConcept.id, data.mastery_p_l);
        }
      } catch {
        setMessages((prev) => {
          const next = [...prev];
          next[next.length - 1] = {
            id: Date.now() + 3,
            role: "assistant",
            text: "Tutor backend unavailable. Check that the API and LLM provider are running.",
            citations: [],
          };
          return next;
        });
      }
    }

    setSending(false);
  }

  function extractYouTubeEmbed(url: string, startSec: number): string | null {
    const match = url.match(/(?:v=|youtu\.be\/)([A-Za-z0-9_-]{11})/);
    if (!match) return null;
    return `https://www.youtube.com/embed/${match[1]}?start=${Math.floor(
      startSec
    )}&autoplay=1`;
  }

  const pct = Math.round(mastery * 100);
  const nextLevel = pct < 40 ? "recall" : pct < 75 ? "explain" : "apply";

  if (!selectedConcept) {
    return (
      <Card>
        <p className="text-sm text-slate-600">
          Select or generate a roadmap first to start a Socratic session.
        </p>
      </Card>
    );
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-3xl font-bold tracking-tight text-slate-900">
          {selectedConcept.name}
        </h1>
        {concepts.length > 1 && (
          <select
            value={selectedConcept.id}
            onChange={(e) => {
              const found = concepts.find(
                (c) => c.id === Number(e.target.value)
              );
              if (found) onSelectConcept(found);
            }}
            className="rounded-full border border-slate-200 bg-white px-4 py-2 text-xs font-medium text-slate-700 shadow-sm focus:outline-none"
          >
            {concepts.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name} ({Math.round(c.mastery_p_l * 100)}%)
              </option>
            ))}
          </select>
        )}
      </div>

      <div className="grid gap-5 lg:grid-cols-3">
        <Card className="flex flex-col justify-between lg:col-span-2 min-h-[500px]">
          <div>
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h2 className="text-sm font-bold text-slate-900">Live session</h2>
              <PillBadge tone="slate">
                Probe {probeCount} of 3 · Hint {hintLevel} of 3
              </PillBadge>
            </div>

            <div className="mt-4 max-h-[380px] space-y-4 overflow-y-auto pr-1">
              {messages.length === 0 && (
                <div className="inline-block max-w-[82%] rounded-2xl bg-[#1D3B8B] px-5 py-3 text-sm text-white">
                  Let&apos;s explore {selectedConcept.name}. In your own words,
                  what is the core idea behind it?
                </div>
              )}

              {messages.map((msg) => (
                <div
                  key={msg.id}
                  className={`flex flex-col ${
                    msg.role === "user" ? "items-end" : "items-start"
                  }`}
                >
                  <div
                    className={`max-w-[82%] rounded-2xl px-5 py-3 text-sm leading-relaxed ${
                      msg.role === "assistant"
                        ? "bg-[#1D3B8B] text-white"
                        : "bg-slate-100 text-slate-800"
                    }`}
                  >
                    {msg.text || (sending ? "..." : "")}
                  </div>

                  {msg.citations && msg.citations.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-2">
                      {msg.citations.map((cit, cIdx) => (
                        <button
                          key={cIdx}
                          type="button"
                          onClick={() => {
                            if (cit.url && cit.start_time != null) {
                              setVideoJump({
                                url: cit.url,
                                seconds: cit.start_time,
                              });
                            }
                          }}
                          className="rounded-full bg-blue-50 px-3 py-1 text-xs font-medium text-[#1D3B8B] hover:bg-blue-100"
                        >
                          Source: {cit.title || cit.label}
                          {cit.start_time != null
                            ? ` (${Math.floor(cit.start_time / 60)}:${String(
                                Math.floor(cit.start_time % 60)
                              ).padStart(2, "0")})`
                            : ""}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              ))}
              <div ref={bottomRef} />
            </div>

            {videoJump &&
              extractYouTubeEmbed(videoJump.url, videoJump.seconds) && (
                <div className="mt-4 overflow-hidden rounded-xl border border-slate-200">
                  <iframe
                    title="Source video segment"
                    src={
                      extractYouTubeEmbed(videoJump.url, videoJump.seconds) || ""
                    }
                    className="h-48 w-full"
                    allowFullScreen
                  />
                </div>
              )}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendTurn("probe");
            }}
            className="mt-5 flex items-center gap-3 border-t border-slate-100 pt-4"
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Think it through, then share your answer..."
              className="flex-1 rounded-full border border-slate-200 bg-white px-5 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-[#1D3B8B] focus:outline-none"
            />
            <button
              type="submit"
              disabled={sending || !input.trim()}
              className="rounded-full bg-[#1D3B8B] px-6 py-2.5 text-sm font-semibold text-white transition hover:bg-[#173074] disabled:opacity-50"
            >
              Send
            </button>
          </form>
        </Card>

        <div className="space-y-5">
          <Card>
            <h2 className="text-sm font-bold text-slate-900">Topic mastery</h2>
            <div className="mt-3 text-4xl font-bold text-slate-900">{pct}%</div>
            <div className="mt-3 h-2 w-full overflow-hidden rounded-full bg-slate-100">
              <div
                className="h-full rounded-full bg-[#1D3B8B] transition-all"
                style={{ width: `${Math.min(100, Math.max(4, pct))}%` }}
              />
            </div>
            <p className="mt-2.5 text-xs text-slate-500">
              Goal 80% · Next level: {nextLevel}
            </p>
          </Card>

          <Card>
            <h2 className="text-sm font-bold text-slate-900">Need a nudge?</h2>
            <p className="mt-2 text-xs leading-relaxed text-slate-500">
              Hints go from a nudge, to a bigger hint, to a short explanation.
            </p>
            <div className="mt-5 space-y-2.5">
              <button
                type="button"
                disabled={sending}
                onClick={() => sendTurn("hint")}
                className="w-full rounded-full border border-[#1D3B8B] bg-white py-2.5 text-xs font-semibold text-[#1D3B8B] transition hover:bg-slate-50 disabled:opacity-50"
              >
                Give me a hint
              </button>
              <button
                type="button"
                onClick={() => onNavigate("quiz")}
                className="w-full rounded-full bg-[#1D3B8B] py-2.5 text-xs font-semibold text-white transition hover:bg-[#173074]"
              >
                Test my understanding
              </button>
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
};
