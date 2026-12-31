import React from "react";
import { Card, PillBadge } from "../components/ui/Primitives";

interface LandingPageProps {
  onGetStarted: () => void;
  onSignIn: () => void;
}

const HOW_IT_WORKS = [
  {
    step: "1 · Add sources",
    desc: "YouTube links, course text, notes or PDFs.",
  },
  {
    step: "2 · Think it through",
    desc: "The tutor probes first, then gives a three-step hint ladder.",
  },
  {
    step: "3 · Check yourself",
    desc: "Adaptive quizzes and handwritten answers update mastery.",
  },
  {
    step: "4 · Revise on time",
    desc: "A plan built around your gaps and exam date.",
  },
];

const FEATURES = [
  {
    title: "Socratic tutor",
    desc: "Guiding questions with cited sources.",
  },
  {
    title: "Prerequisite roadmap",
    desc: "See what to learn first.",
  },
  {
    title: "Quick check",
    desc: "MCQ and typed answers, graded with feedback.",
  },
  {
    title: "Handwritten OCR",
    desc: "Photograph, review and grade paper answers.",
  },
  {
    title: "Gap report",
    desc: "Weak concepts and their root causes.",
  },
  {
    title: "Study plan",
    desc: "Daily tasks with calendar export.",
  },
];

export const LandingPage: React.FC<LandingPageProps> = ({
  onGetStarted,
  onSignIn,
}) => {
  return (
    <div className="soft-sky-bg min-h-screen text-slate-900">
      {/* Top Nav */}
      <header className="mx-auto flex max-w-6xl items-center justify-between px-6 py-6">
        <span className="text-lg font-bold tracking-tight text-slate-900">
          Socratic Tutor
        </span>
        <nav className="hidden items-center gap-7 text-sm font-medium text-slate-600 md:flex">
          <a href="#how-it-works" className="hover:text-slate-900">
            How it works
          </a>
          <a href="#features" className="hover:text-slate-900">
            Features
          </a>
          <a href="#modes" className="hover:text-slate-900">
            Modes
          </a>
          <a href="#privacy" className="hover:text-slate-900">
            Privacy
          </a>
        </nav>
        <button
          type="button"
          onClick={onSignIn}
          className="rounded-full border border-slate-200 bg-white px-5 py-2 text-sm font-medium text-slate-700 shadow-sm transition hover:border-slate-300 hover:bg-slate-50"
        >
          Sign in
        </button>
      </header>

      {/* Hero Section */}
      <section className="mx-auto max-w-4xl px-6 pt-10 pb-16 text-center">
        <h1 className="text-4xl font-bold tracking-tight text-slate-900 sm:text-5xl">
          Learn it by reasoning.
          <br />
          Prove it with mastery.
        </h1>
        <p className="mx-auto mt-5 max-w-xl text-base leading-relaxed text-slate-600">
          A tutor that asks guiding questions, cites your own sources and tracks
          what you really know, concept by concept.
        </p>

        <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
          <button
            type="button"
            onClick={onGetStarted}
            className="rounded-full bg-[#1D3B8B] px-7 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-[#173074]"
          >
            Get started
          </button>
          <a
            href="#how-it-works"
            className="rounded-full border border-slate-300 bg-white px-7 py-3 text-sm font-semibold text-slate-700 transition hover:bg-slate-50"
          >
            See how it works
          </a>
        </div>

        {/* Hero Diagnostic Preview Card */}
        <Card className="mx-auto mt-12 max-w-xl text-left">
          <h2 className="text-sm font-semibold text-slate-900">
            Why am I stuck on AVL Trees?
          </h2>
          <div className="mt-4 divide-y divide-slate-100 text-sm">
            <div className="flex items-center justify-between py-2.5">
              <span className="text-slate-600">Linked Lists</span>
              <PillBadge tone="green">84% mastered</PillBadge>
            </div>
            <div className="flex items-center justify-between py-2.5">
              <span className="text-slate-600">Binary Search Trees</span>
              <PillBadge tone="amber">45% · root cause</PillBadge>
            </div>
            <div className="flex items-center justify-between pt-2.5">
              <span className="text-slate-600">Next step</span>
              <button
                type="button"
                onClick={onGetStarted}
                className="font-semibold text-[#1D3B8B] hover:underline"
              >
                Practise BST ordering
              </button>
            </div>
          </div>
        </Card>
      </section>

      {/* How It Works */}
      <section id="how-it-works" className="mx-auto max-w-5xl px-6 py-12">
        <h2 className="text-center text-2xl font-bold text-slate-900">
          How it works
        </h2>
        <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {HOW_IT_WORKS.map((item) => (
            <Card key={item.step}>
              <h3 className="text-sm font-bold text-slate-900">{item.step}</h3>
              <p className="mt-2 text-xs leading-relaxed text-slate-600">
                {item.desc}
              </p>
            </Card>
          ))}
        </div>
      </section>

      {/* Features */}
      <section id="features" className="mx-auto max-w-5xl px-6 py-12">
        <h2 className="text-center text-2xl font-bold text-slate-900">
          One platform, whole study cycle
        </h2>
        <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map((feat) => (
            <Card key={feat.title}>
              <h3 className="text-sm font-bold text-slate-900">{feat.title}</h3>
              <p className="mt-2 text-xs leading-relaxed text-slate-600">
                {feat.desc}
              </p>
            </Card>
          ))}
        </div>
      </section>

      {/* Two Ways To Learn */}
      <section id="modes" className="mx-auto max-w-5xl px-6 py-12">
        <h2 className="text-center text-2xl font-bold text-slate-900">
          Two ways to learn
        </h2>
        <div className="mt-8 grid gap-4 sm:grid-cols-2">
          <Card>
            <h3 className="text-sm font-bold text-slate-900">Free topic</h3>
            <p className="mt-2 text-xs text-slate-600">
              Open any concept whenever you like.
            </p>
          </Card>
          <Card>
            <h3 className="text-sm font-bold text-slate-900">
              Guided short course
            </h3>
            <p className="mt-2 text-xs text-slate-600">
              Concepts unlock at 80% mastery of their prerequisites.
            </p>
          </Card>
        </div>
      </section>

      {/* Local-First Dark Navy Banner */}
      <section id="privacy" className="mx-auto max-w-5xl px-6 pt-8 pb-12">
        <div className="rounded-3xl bg-[#0B132B] px-8 py-12 text-center text-white shadow-lg">
          <h2 className="text-2xl font-bold">Local-first by design</h2>
          <p className="mt-3 text-xs text-slate-300">
            Runs on Ollama by default · Cloud models only with your consent ·
            Answers cite your sources
          </p>
          <button
            type="button"
            onClick={onGetStarted}
            className="mt-6 rounded-full bg-white px-7 py-2.5 text-sm font-semibold text-slate-900 transition hover:bg-slate-100"
          >
            Start with one topic
          </button>
        </div>
      </section>

      <footer className="pb-10 text-center text-xs text-slate-400">
        Socratic Tutor · PVG&apos;s COET &amp; M, Pune
      </footer>
    </div>
  );
};
