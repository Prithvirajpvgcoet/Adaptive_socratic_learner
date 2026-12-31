import React from "react";

interface CardProps {
  children: React.ReactNode;
  className?: string;
}

export const Card: React.FC<CardProps> = ({ children, className = "" }) => (
  <div
    className={`bg-white rounded-2xl border border-slate-200/80 shadow-[0_4px_20px_rgba(15,23,42,0.04)] ${className}`}
  >
    {children}
  </div>
);

interface StatCardProps {
  label: string;
  value: string | number;
  sublabel?: string;
  className?: string;
}

export const StatCard: React.FC<StatCardProps> = ({ label, value, sublabel, className = "" }) => (
  <Card className={`p-5 ${className}`}>
    <div className="text-xs font-medium text-slate-500 mb-1.5">{label}</div>
    <div className="text-2xl sm:text-3xl font-extrabold text-slate-900 tracking-tight">{value}</div>
    {sublabel && <div className="text-[11px] text-slate-500 mt-1">{sublabel}</div>}
  </Card>
);

type BadgeTone = "green" | "amber" | "red" | "blue" | "slate";

const TONE_CLASSES: Record<BadgeTone, string> = {
  green: "bg-emerald-50 text-emerald-700 border-emerald-200/60",
  amber: "bg-amber-50 text-amber-800 border-amber-200/60",
  red: "bg-rose-50 text-rose-700 border-rose-200/60",
  blue: "bg-blue-50 text-blue-800 border-blue-200/60",
  slate: "bg-slate-100 text-slate-700 border-slate-200/60",
};

interface PillBadgeProps {
  children: React.ReactNode;
  tone?: BadgeTone;
  className?: string;
}

export const PillBadge: React.FC<PillBadgeProps> = ({
  children,
  tone = "slate",
  className = "",
}) => (
  <span
    className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-[11px] font-semibold border ${TONE_CLASSES[tone]} ${className}`}
  >
    {children}
  </span>
);
