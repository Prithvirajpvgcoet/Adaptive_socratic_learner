import React, { useState } from "react";
import { api } from "../api/client";
import { useAuthState } from "../stores/authStore";
import { TokenResponse } from "../types";

interface AuthPageProps {
  onSuccess: () => void;
  onBackHome: () => void;
}

export const AuthPage: React.FC<AuthPageProps> = ({
  onSuccess,
  onBackHome,
}) => {
  const { loginSuccess } = useAuthState();
  const [mode, setMode] = useState<"signin" | "register">("signin");
  const [email, setEmail] = useState("demo@socratic.local");
  const [password, setPassword] = useState("demo1234");
  const [fullName, setFullName] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const endpoint = mode === "signin" ? "/auth/login" : "/auth/register";
      const payload =
        mode === "signin"
          ? { email, password }
          : { email, password, name: fullName || email.split("@")[0] };
      const { data } = await api.post<TokenResponse>(endpoint, payload);
      loginSuccess(data);
      onSuccess();
    } catch (err: unknown) {
      const msg =
        (err as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail || "Authentication failed. Please check your credentials.";
      setError(msg);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      {/* Left Brand Gradient Panel */}
      <div className="relative hidden flex-col justify-between overflow-hidden bg-[#071026] p-10 text-white lg:flex">
        <div
          className="pointer-events-none absolute inset-0"
          style={{
            background:
              "radial-gradient(circle at 20% 20%, rgba(29, 78, 216, 0.45), transparent 55%), radial-gradient(circle at 85% 85%, rgba(5, 150, 105, 0.42), transparent 55%)",
          }}
        />
        <div className="relative z-10 text-lg font-bold tracking-tight">
          Socratic Tutor
        </div>

        <div className="relative z-10 max-w-md">
          <h1 className="text-5xl font-bold leading-tight tracking-tight">
            Question.
            <br />
            Reason.
            <br />
            Master.
          </h1>
        </div>

        <div className="relative z-10 rounded-xl border border-white/15 bg-white/5 px-5 py-3.5 text-sm text-slate-200 backdrop-blur-sm">
          You do the thinking. The tutor asks the next question.
        </div>
      </div>

      {/* Right Auth Form Panel */}
      <div className="flex flex-col items-center justify-center bg-white px-6 py-12">
        <div className="w-full max-w-sm">
          <h2 className="text-2xl font-bold text-slate-900">
            {mode === "signin" ? "Welcome back" : "Create your account"}
          </h2>

          {/* Segmented Toggle */}
          <div className="mt-5 grid grid-cols-2 rounded-full bg-slate-100 p-1">
            <button
              type="button"
              onClick={() => {
                setMode("signin");
                setError("");
              }}
              className={`rounded-full py-2 text-xs font-semibold transition ${
                mode === "signin"
                  ? "bg-white text-slate-900 shadow-sm"
                  : "text-slate-500 hover:text-slate-800"
              }`}
            >
              Sign in
            </button>
            <button
              type="button"
              onClick={() => {
                setMode("register");
                setError("");
              }}
              className={`rounded-full py-2 text-xs font-semibold transition ${
                mode === "register"
                  ? "bg-white text-slate-900 shadow-sm"
                  : "text-slate-500 hover:text-slate-800"
              }`}
            >
              Create account
            </button>
          </div>

          <form onSubmit={handleSubmit} className="mt-6 space-y-4">
            {mode === "register" && (
              <div>
                <label className="block text-xs font-semibold text-slate-700">
                  Full name
                </label>
                <input
                  type="text"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Demo Learner"
                  className="mt-1.5 w-full rounded-full border border-slate-200 px-4 py-2.5 text-sm text-slate-900 focus:border-[#1D3B8B] focus:outline-none focus:ring-2 focus:ring-[#1D3B8B]/15"
                />
              </div>
            )}

            <div>
              <label className="block text-xs font-semibold text-slate-700">
                Email
              </label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@college.edu"
                className="mt-1.5 w-full rounded-full border border-slate-200 px-4 py-2.5 text-sm text-slate-900 focus:border-[#1D3B8B] focus:outline-none focus:ring-2 focus:ring-[#1D3B8B]/15"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700">
                Password
              </label>
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="mt-1.5 w-full rounded-full border border-slate-200 px-4 py-2.5 text-sm text-slate-900 focus:border-[#1D3B8B] focus:outline-none focus:ring-2 focus:ring-[#1D3B8B]/15"
              />
            </div>

            {error && (
              <div className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs text-rose-700">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={loading}
              className="w-full rounded-full bg-[#1D3B8B] py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-[#173074] disabled:opacity-60"
            >
              {loading
                ? "Entering workspace..."
                : mode === "signin"
                  ? "Enter workspace"
                  : "Create workspace"}
            </button>
          </form>

          <div className="mt-6 text-center">
            <button
              type="button"
              onClick={onBackHome}
              className="text-xs font-medium text-slate-600 underline underline-offset-4 hover:text-slate-900"
            >
              Back to home
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
