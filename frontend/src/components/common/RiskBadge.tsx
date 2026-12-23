import type { RiskCategory } from "../../types/api";

interface RiskBadgeProps {
  category: RiskCategory;
  size?: "sm" | "md" | "lg";
}

const STYLES: Record<RiskCategory, { wrap: string; dot: string }> = {
  Low: {
    wrap: "bg-emerald-50 text-emerald-800 border-emerald-200/80",
    dot: "bg-emerald-500",
  },
  Moderate: {
    wrap: "bg-amber-50 text-amber-800 border-amber-200/80",
    dot: "bg-amber-500",
  },
  High: {
    wrap: "bg-red-50 text-red-800 border-red-200/80",
    dot: "bg-red-500",
  },
};

export function RiskBadge({ category, size = "sm" }: RiskBadgeProps) {
  const s = STYLES[category];
  const sizing =
    size === "lg"
      ? "px-3.5 py-1.5 text-sm font-semibold gap-2"
      : size === "md"
      ? "px-2.5 py-1 text-xs font-semibold gap-1.5"
      : "px-2 py-0.5 text-xs font-medium gap-1.5";

  return (
    <span className={`inline-flex items-center rounded-full border ${s.wrap} ${sizing}`}>
      <span className={`h-1.5 w-1.5 rounded-full ${s.dot}`} />
      {category} Risk
    </span>
  );
}

