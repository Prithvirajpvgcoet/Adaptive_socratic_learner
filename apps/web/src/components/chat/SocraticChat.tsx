import React, { useEffect, useRef, useState } from "react";
import { FileText, Play, Send, Sparkles, X } from "lucide-react";
import { api, ChatMessage, CitationItem, streamTutorTurn, TutorSessionData } from "../../api/client";

interface SocraticChatProps {
  conceptId: number;
  conceptName: string;
}

export const SocraticChat: React.FC<SocraticChatProps> = ({ conceptId, conceptName }) => {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [probeCount, setProbeCount] = useState(0);
  const [hintLevel, setHintLevel] = useState(0);
  const [streaming, setStreaming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [activeVideo, setActiveVideo] = useState<{ videoId: string; start: number; label: string } | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let active = true;
    setError(null);
    api
      .get<TutorSessionData>(`/tutor/session/${conceptId}`)
      .then(({ data }) => {
        if (!active) return;
        setMessages(data.messages);
        setProbeCount(data.probe_count);
        setHintLevel(data.hint_level);
      })
      .catch(() => {
        if (active) setError("Could not load tutor history.");
      });
    return () => {
      active = false;
    };
  }, [conceptId]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streaming]);

  const sendMessage = async (textOverride?: string) => {
    const trimmed = (textOverride ?? input).trim();
    if (!trimmed || streaming) return;

    setInput("");
    setError(null);
    const userMsg: ChatMessage = {
      id: Date.now(),
      role: "user",
      text: trimmed,
      citations: [],
    };
    const draftAssistantId = Date.now() + 1;
    setMessages((prev) => [
      ...prev,
      userMsg,
      { id: draftAssistantId, role: "assistant", text: "", citations: [] },
    ]);
    setStreaming(true);

    let receivedAnyDelta = false;
    try {
      await streamTutorTurn(
        conceptId,
        trimmed,
        (delta) => {
          receivedAnyDelta = true;
          setMessages((prev) =>
            prev.map((m) => (m.id === draftAssistantId ? { ...m, text: m.text + delta } : m))
          );
        },
        (meta: { citations: CitationItem[]; probe_count: number; hint_level: number }) => {
          setProbeCount(meta.probe_count);
          setHintLevel(meta.hint_level);
          setMessages((prev) =>
            prev.map((m) =>
              m.id === draftAssistantId ? { ...m, citations: meta.citations } : m
            )
          );
        },
        async (streamErr) => {
          // If SSE failed before streaming deltas, fall back cleanly to synchronous /tutor/turn
          if (!receivedAnyDelta) {
            try {
              const { data } = await api.post("/tutor/turn", {
                concept_id: conceptId,
                message: trimmed,
                mode: "free",
              });
              setProbeCount(data.probe_count);
              setHintLevel(data.hint_level);
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === draftAssistantId
                    ? { ...m, text: data.reply, citations: data.citations ?? [] }
                    : m
                )
              );
              return;
            } catch (fallbackErr: unknown) {
              const detail =
                (fallbackErr as { response?: { data?: { detail?: string } } })?.response?.data
                  ?.detail ?? streamErr;
              setError(detail);
            }
          } else {
            setError(streamErr);
          }
          setMessages((prev) => prev.filter((m) => m.id !== draftAssistantId));
        }
      );
    } finally {
      setStreaming(false);
    }
  };

  return (
    <div className="flex flex-col h-full bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
      <div className="flex items-center justify-between px-5 py-3.5 border-b border-slate-100">
        <div className="flex items-center gap-3">
          <div className="h-9 w-9 rounded-xl bg-blue-900 text-white flex items-center justify-center">
            <Sparkles className="w-4 h-4" />
          </div>
          <div>
            <div className="text-sm font-bold text-slate-900">Socratic Tutor · Live Session</div>
            <div className="text-xs text-slate-500">Exploring {conceptName}</div>
          </div>
        </div>
        <div className="flex items-center gap-2 text-xs">
          <span className="px-2.5 py-1 rounded-full bg-slate-100 text-slate-700 font-medium">
            Probe {probeCount}/3 · Hint {hintLevel}/3
          </span>
          <span className="px-2.5 py-1 rounded-full bg-emerald-50 text-emerald-700 font-semibold">
            ● Live
          </span>
        </div>
      </div>

      {activeVideo && (
        <div className="bg-slate-900 text-white p-3 border-b border-slate-800">
          <div className="flex items-center justify-between text-xs mb-2">
            <span className="font-semibold truncate">{activeVideo.label}</span>
            <button
              type="button"
              onClick={() => setActiveVideo(null)}
              className="p-1 rounded hover:bg-slate-800"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
          <iframe
            key={`${activeVideo.videoId}-${activeVideo.start}`}
            className="w-full h-48 rounded-lg"
            src={`https://www.youtube.com/embed/${activeVideo.videoId}?start=${activeVideo.start}&autoplay=1`}
            title={activeVideo.label}
            allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
            allowFullScreen
          />
        </div>
      )}

      <div className="flex-1 overflow-y-auto px-5 py-4 space-y-4 bg-slate-50/40">
        {messages.length === 0 && (
          <div className="bg-white border border-slate-200 rounded-xl p-4 text-sm text-slate-600">
            <p className="font-semibold text-slate-800 mb-2">
              Start by explaining {conceptName} in your own words or asking a question:
            </p>
            <div className="flex flex-wrap gap-2">
              {[
                `How does ${conceptName} work?`,
                `I think I understand ${conceptName} — test my reasoning.`,
                "Give me a hint to get started.",
              ].map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => sendMessage(prompt)}
                  className="text-xs px-3 py-1.5 rounded-full bg-blue-50 hover:bg-blue-100 text-blue-900 font-medium transition"
                >
                  {prompt}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((msg) => (
          <div
            key={msg.id}
            className={`flex flex-col ${msg.role === "user" ? "items-end" : "items-start"}`}
          >
            <span className="text-[11px] text-slate-400 mb-1 px-1">
              {msg.role === "user" ? "You" : "Socratic Tutor"}
            </span>
            <div
              className={`max-w-[82%] rounded-2xl px-4 py-3 text-sm leading-relaxed whitespace-pre-wrap ${
                msg.role === "user"
                  ? "bg-slate-100 text-slate-900 rounded-tr-sm"
                  : "bg-blue-900 text-white rounded-tl-sm shadow-sm"
              }`}
            >
              {msg.text || (streaming ? "Thinking..." : "")}
            </div>
            {msg.citations && msg.citations.length > 0 && (
              <div className="mt-1.5 flex flex-wrap gap-1.5">
                {msg.citations.map((c, idx) =>
                  c.source_type === "youtube" && c.video_id ? (
                    <button
                      key={idx}
                      type="button"
                      title={c.snippet}
                      onClick={() =>
                        setActiveVideo({
                          videoId: c.video_id!,
                          start: c.start_time ?? 0,
                          label: c.label,
                        })
                      }
                      className="inline-flex items-center gap-1 text-[11px] px-2.5 py-1 rounded-md bg-rose-50 hover:bg-rose-100 border border-rose-200 text-rose-900 font-medium transition"
                    >
                      <Play className="w-3 h-3 text-rose-700" />
                      {c.label}
                    </button>
                  ) : (
                    <span
                      key={idx}
                      title={c.snippet}
                      className="inline-flex items-center gap-1 text-[11px] px-2.5 py-1 rounded-md bg-white border border-slate-200 text-slate-600 shadow-2xs"
                    >
                      <FileText className="w-3 h-3 text-blue-700" />
                      Source: {c.label}
                    </span>
                  )
                )}
              </div>
            )}
          </div>
        ))}
        <div ref={bottomRef} />
      </div>

      {error && (
        <div className="mx-4 mb-2 px-3 py-2 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-800">
          {error}
        </div>
      )}

      <form
        onSubmit={(e) => {
          e.preventDefault();
          sendMessage();
        }}
        className="p-3.5 border-t border-slate-100 bg-white flex items-center gap-2"
      >
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Think it through, then share your answer..."
          className="flex-1 px-4 py-2.5 rounded-xl border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-blue-600"
        />
        <button
          type="submit"
          disabled={streaming || !input.trim()}
          className="px-4 py-2.5 rounded-xl bg-blue-900 hover:bg-blue-800 text-white text-sm font-medium disabled:opacity-50 transition flex items-center gap-1.5"
        >
          <Send className="w-4 h-4" />
          Send
        </button>
      </form>
    </div>
  );
};
