import React from 'react';
import { Flame, ShieldAlert, Sparkles } from 'lucide-react';

export function BrandLogo({ compact = false }: { compact?: boolean }) {
  return (
    <div className="flex items-center gap-2.5 select-none">
      <div className="relative flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-[#FF6B35] to-[#FF3D68] shadow-lg shadow-[#FF6B35]/20">
        <Sparkles className="h-5 w-5 text-white" strokeWidth={2.2} />
      </div>
      {!compact && (
        <div className="leading-none">
          <div className="font-display text-[17px] font-bold tracking-tight text-white">
            Twiggy <span className="text-[#FF7F50]">Genie</span>
          </div>
          <div className="mt-0.5 text-[10px] font-medium uppercase tracking-[0.14em] text-slate-400">
            MCP AI Commerce
          </div>
        </div>
      )}
    </div>
  );
}

export function DietBadge({ vegType, jainFriendly }: { vegType: string; jainFriendly?: boolean }) {
  const isVeg = vegType === 'veg';
  const isEgg = vegType === 'egg';
  const color = isVeg ? 'border-emerald-400 text-emerald-400' : isEgg ? 'border-amber-400 text-amber-400' : 'border-rose-400 text-rose-400';
  const dot = isVeg ? 'bg-emerald-400' : isEgg ? 'bg-amber-400' : 'bg-rose-400';

  return (
    <span className="inline-flex items-center gap-1.5">
      <span
        className={`inline-flex h-3.5 w-3.5 items-center justify-center rounded-[3px] border ${color}`}
        title={vegType}
      >
        <span className={`h-1.5 w-1.5 rounded-full ${dot}`} />
      </span>
      {jainFriendly && (
        <span className="rounded-full bg-emerald-500/15 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-emerald-300 border border-emerald-500/25">
          Jain
        </span>
      )}
    </span>
  );
}

export function SpiceMeter({ level }: { level: number }) {
  const clamped = Math.max(0, Math.min(5, level));
  if (clamped === 0) {
    return <span className="text-[11px] text-slate-400">Mild</span>;
  }
  return (
    <span className="inline-flex items-center gap-0.5" title={`Spice level ${clamped}/5`}>
      {Array.from({ length: clamped }).map((_, i) => (
        <Flame key={i} className="h-3 w-3 text-[#FF6B35] fill-[#FF6B35]/70" />
      ))}
      <span className="ml-0.5 text-[11px] text-slate-400">{clamped}/5</span>
    </span>
  );
}

export function AllergenTags({ allergens }: { allergens: string[] }) {
  if (!allergens.length) return null;
  return (
    <div className="flex flex-wrap gap-1">
      {allergens.map((a) => (
        <span
          key={a}
          className="inline-flex items-center gap-1 rounded-md bg-amber-500/10 px-1.5 py-0.5 text-[10px] font-medium text-amber-300 border border-amber-500/20"
        >
          <ShieldAlert className="h-2.5 w-2.5" />
          {a.replace('_', ' ')}
        </span>
      ))}
    </div>
  );
}
