import React, { useState } from 'react';
import { CheckCircle2, Save, ShieldCheck } from 'lucide-react';
import { api } from '../services/api';
import type { UserProfile } from '../types';

const CITIES = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune'];
const DIETS = [
  { value: 'veg', label: 'Vegetarian' },
  { value: 'jain', label: 'Jain' },
  { value: 'eggetarian', label: 'Eggetarian' },
  { value: 'nonveg', label: 'Non-Veg' },
];
const ALLERGENS = ['peanut', 'tree_nut', 'dairy', 'gluten', 'soy', 'egg', 'shellfish', 'sesame', 'fish'];

export function ProfilePage({
  user,
  onSaved,
}: {
  user: UserProfile;
  onSaved: (updated: UserProfile) => void;
}) {
  const [name, setName] = useState(user.name);
  const [city, setCity] = useState(user.city);
  const [address, setAddress] = useState(user.delivery_address || '');
  const [diet, setDiet] = useState(user.diet);
  const [allergens, setAllergens] = useState<string[]>(user.allergens || []);
  const [budget, setBudget] = useState(user.default_budget ? String(user.default_budget) : '');
  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const toggleAllergen = (a: string) => {
    setAllergens((prev) => (prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]));
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setSavedMsg(null);
    setError(null);
    try {
      const updated = await api.updateProfile({
        name,
        city,
        delivery_address: address,
        diet: diet as UserProfile['diet'],
        allergens,
        default_budget: budget ? Number(budget) : null,
      });
      onSaved(updated);
      setSavedMsg('Profile & safety guardrails updated.');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save profile.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="flex h-full flex-col overflow-hidden">
      <div className="border-b border-white/8 bg-[#0B101D]/90 px-5 py-4 sm:px-8">
        <h1 className="font-display text-2xl font-bold text-white">Preferences & Profile</h1>
        <p className="mt-0.5 text-xs text-slate-400">
          Changes take effect immediately across both Genie AI chat and the `/mcp` server.
        </p>
      </div>

      <div className="flex-1 overflow-y-auto px-5 py-6 sm:px-8">
        <form onSubmit={handleSave} className="mx-auto max-w-2xl space-y-5">
          <div className="surface-card rounded-3xl p-6 space-y-4">
            <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-emerald-400">
              <ShieldCheck className="h-4 w-4" />
              Protected Guardrail Profile
            </div>

            {savedMsg && (
              <div className="flex items-center gap-2 rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-3.5 py-2.5 text-xs text-emerald-200">
                <CheckCircle2 className="h-4 w-4" /> {savedMsg}
              </div>
            )}
            {error && (
              <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-200">
                {error}
              </div>
            )}

            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className="text-xs font-medium text-slate-300">Full Name</label>
                <input
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className="mt-1.5 w-full rounded-xl border border-white/12 bg-[#0A0F1C] px-3.5 py-2.5 text-sm text-white focus:border-[#FF6B35] focus:outline-none"
                />
              </div>
              <div>
                <label className="text-xs font-medium text-slate-300">Email</label>
                <input
                  disabled
                  value={user.email}
                  className="mt-1.5 w-full rounded-xl border border-white/8 bg-[#0A0F1C]/60 px-3.5 py-2.5 text-sm text-slate-400"
                />
              </div>
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className="text-xs font-medium text-slate-300">City</label>
                <select
                  value={city}
                  onChange={(e) => setCity(e.target.value)}
                  className="mt-1.5 w-full rounded-xl border border-white/12 bg-[#0A0F1C] px-3 py-2.5 text-sm text-white focus:border-[#FF6B35] focus:outline-none"
                >
                  {CITIES.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="text-xs font-medium text-slate-300">Default Budget (₹)</label>
                <input
                  type="number"
                  min={50}
                  value={budget}
                  onChange={(e) => setBudget(e.target.value)}
                  placeholder="Optional"
                  className="mt-1.5 w-full rounded-xl border border-white/12 bg-[#0A0F1C] px-3.5 py-2.5 text-sm text-white focus:border-[#FF6B35] focus:outline-none"
                />
              </div>
            </div>

            <div>
              <label className="text-xs font-medium text-slate-300">Delivery Address</label>
              <input
                value={address}
                onChange={(e) => setAddress(e.target.value)}
                className="mt-1.5 w-full rounded-xl border border-white/12 bg-[#0A0F1C] px-3.5 py-2.5 text-sm text-white focus:border-[#FF6B35] focus:outline-none"
              />
              {user.lat !== null && user.lng !== null && (
                <p className="mt-1 text-[11px] text-slate-500">
                  ETA coordinates: {user.lat.toFixed(4)}, {user.lng.toFixed(4)}
                </p>
              )}
            </div>

            <div>
              <label className="text-xs font-medium text-slate-300">Dietary Preference</label>
              <div className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-4">
                {DIETS.map((d) => (
                  <button
                    key={d.value}
                    type="button"
                    onClick={() => setDiet(d.value as UserProfile['diet'])}
                    className={`rounded-xl border py-2.5 text-xs font-semibold transition cursor-pointer ${
                      diet === d.value
                        ? 'border-[#FF6B35] bg-[#FF6B35]/20 text-[#FF9970]'
                        : 'border-white/10 bg-[#0A0F1C] text-slate-400 hover:text-white'
                    }`}
                  >
                    {d.label}
                  </button>
                ))}
              </div>
            </div>

            <div>
              <label className="text-xs font-medium text-slate-300">Blocked Allergens</label>
              <div className="mt-2 flex flex-wrap gap-2">
                {ALLERGENS.map((a) => {
                  const active = allergens.includes(a);
                  return (
                    <button
                      key={a}
                      type="button"
                      onClick={() => toggleAllergen(a)}
                      className={`rounded-full border px-3 py-1.5 text-xs font-medium capitalize transition cursor-pointer ${
                        active
                          ? 'border-amber-400/50 bg-amber-500/20 text-amber-200'
                          : 'border-white/10 bg-[#0A0F1C] text-slate-400 hover:text-white'
                      }`}
                    >
                      {a.replace('_', ' ')}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="pt-2">
              <button
                type="submit"
                disabled={saving}
                className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-[#FF6B35] to-[#FF4A4A] px-6 py-2.5 text-sm font-semibold text-white shadow-lg shadow-[#FF6B35]/25 transition hover:brightness-110 disabled:opacity-50 cursor-pointer"
              >
                <Save className="h-4 w-4" />
                {saving ? 'Saving…' : 'Save Preferences'}
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}
