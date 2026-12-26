import React, { useState } from 'react';
import { motion } from 'framer-motion';
import { ArrowRight, ShieldCheck, Sparkles, UtensilsCrossed } from 'lucide-react';
import { api, setStoredToken } from '../services/api';
import type { UserProfile } from '../types';
import { BrandLogo } from '../components/Badges';

const CITIES = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune'];
const DIETS = [
  { value: 'veg', label: 'Vegetarian' },
  { value: 'jain', label: 'Jain' },
  { value: 'eggetarian', label: 'Eggetarian' },
  { value: 'nonveg', label: 'Non-Veg' },
];
const ALLERGENS = ['peanut', 'tree_nut', 'dairy', 'gluten', 'soy', 'egg', 'shellfish'];

export function AuthPage({ onAuthenticated }: { onAuthenticated: (user: UserProfile) => void }) {
  const [mode, setMode] = useState<'login' | 'signup'>('login');
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [city, setCity] = useState('Bengaluru');
  const [deliveryAddress, setDeliveryAddress] = useState('');
  const [diet, setDiet] = useState('veg');
  const [allergens, setAllergens] = useState<string[]>([]);
  const [budget, setBudget] = useState('450');
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const toggleAllergen = (a: string) => {
    setAllergens((prev) => (prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      if (mode === 'login') {
        const res = await api.login({ email, password });
        setStoredToken(res.token);
        onAuthenticated(res.user);
      } else {
        const res = await api.register({
          name,
          email,
          password,
          city,
          delivery_address: deliveryAddress || undefined,
          diet,
          allergens,
          default_budget: budget ? Number(budget) : undefined,
        });
        setStoredToken(res.token);
        onAuthenticated(res.user);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="grid min-h-screen lg:grid-cols-12 bg-[#090D16]">
      {/* Left visual showcase */}
      <div className="relative hidden lg:col-span-6 lg:flex flex-col justify-between overflow-hidden p-12">
        <img
          src="https://images.unsplash.com/photo-1585937421612-70a008356fbe?auto=format&fit=crop&w=1400&q=85"
          alt="Indian culinary spread"
          className="absolute inset-0 h-full w-full object-cover opacity-35"
        />
        <div className="absolute inset-0 bg-gradient-to-t from-[#090D16] via-[#090D16]/75 to-[#090D16]/45" />

        <div className="relative z-10">
          <BrandLogo />
        </div>

        <div className="relative z-10 max-w-lg">
          <div className="inline-flex items-center gap-1.5 rounded-full border border-[#FF6B35]/35 bg-[#FF6B35]/15 px-3 py-1 text-xs font-semibold text-[#FF9970]">
            <Sparkles className="h-3.5 w-3.5" />
            AI-Native Ordering Powered by MCP
          </div>
          <h1 className="mt-5 font-display text-4xl font-bold leading-tight text-white">
            Tell Genie what you crave.
            <span className="block text-[#FF8C5A]">We handle the rest safely.</span>
          </h1>
          <p className="mt-4 text-sm leading-relaxed text-slate-300">
            Explore 120 restaurants and 3,000 real dishes across 6 Indian cities with hard server-side diet, allergen, budget, and confirmation guardrails.
          </p>

          <div className="mt-8 grid grid-cols-2 gap-3 text-xs">
            <div className="rounded-xl border border-white/10 bg-black/30 p-3.5 backdrop-blur-md">
              <ShieldCheck className="h-4 w-4 text-emerald-400" />
              <div className="mt-2 font-semibold text-white">Allergy & Diet Guardrails</div>
              <div className="mt-0.5 text-slate-400">Enforced in backend code & MCP</div>
            </div>
            <div className="rounded-xl border border-white/10 bg-black/30 p-3.5 backdrop-blur-md">
              <UtensilsCrossed className="h-4 w-4 text-[#FF8C5A]" />
              <div className="mt-2 font-semibold text-white">Real Remote /mcp</div>
              <div className="mt-0.5 text-slate-400">8 typed Streamable HTTP tools</div>
            </div>
          </div>
        </div>

        <div className="relative z-10 text-xs text-slate-500">
          Bengaluru • Mumbai • Delhi • Hyderabad • Chennai • Pune
        </div>
      </div>

      {/* Right form panel */}
      <div className="flex items-center justify-center p-6 sm:p-10 lg:col-span-6">
        <motion.div
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          className="w-full max-w-md"
        >
          <div className="mb-6 lg:hidden">
            <BrandLogo />
          </div>

          <div className="surface-card rounded-3xl p-7 shadow-2xl shadow-black/40">
            <div className="flex rounded-xl bg-[#0A0F1C] p-1 border border-white/8">
              <button
                type="button"
                onClick={() => {
                  setMode('login');
                  setError(null);
                }}
                className={`flex-1 rounded-lg py-2 text-xs font-semibold transition cursor-pointer ${
                  mode === 'login' ? 'bg-[#FF6B35] text-white' : 'text-slate-400 hover:text-white'
                }`}
              >
                Sign In
              </button>
              <button
                type="button"
                onClick={() => {
                  setMode('signup');
                  setError(null);
                }}
                className={`flex-1 rounded-lg py-2 text-xs font-semibold transition cursor-pointer ${
                  mode === 'signup' ? 'bg-[#FF6B35] text-white' : 'text-slate-400 hover:text-white'
                }`}
              >
                Create Account
              </button>
            </div>

            <h2 className="mt-5 font-display text-2xl font-bold text-white">
              {mode === 'login' ? 'Welcome back' : 'Personalize your Genie'}
            </h2>
            <p className="mt-1 text-xs text-slate-400">
              {mode === 'login'
                ? 'Sign in to access your AI assistant, saved preferences, and live orders.'
                : 'Set your dietary rules and allergens once — Genie enforces them everywhere.'}
            </p>

            {error && (
              <div className="mt-4 rounded-xl border border-rose-500/30 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-200">
                {error}
              </div>
            )}

            <form onSubmit={handleSubmit} className="mt-5 space-y-3.5">
              {mode === 'signup' && (
                <div>
                  <label className="text-[11px] font-medium text-slate-300">Full Name</label>
                  <input
                    required
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="Priya Sharma"
                    className="mt-1 w-full rounded-xl border border-white/12 bg-[#0A0F1C] px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-[#FF6B35] focus:outline-none"
                  />
                </div>
              )}

              <div>
                <label className="text-[11px] font-medium text-slate-300">Email</label>
                <input
                  required
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                  className="mt-1 w-full rounded-xl border border-white/12 bg-[#0A0F1C] px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-[#FF6B35] focus:outline-none"
                />
              </div>

              <div>
                <label className="text-[11px] font-medium text-slate-300">Password</label>
                <input
                  required
                  type="password"
                  minLength={mode === 'signup' ? 8 : 1}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder={mode === 'signup' ? 'Minimum 8 characters' : 'Your password'}
                  className="mt-1 w-full rounded-xl border border-white/12 bg-[#0A0F1C] px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-[#FF6B35] focus:outline-none"
                />
              </div>

              {mode === 'signup' && (
                <>
                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <label className="text-[11px] font-medium text-slate-300">City</label>
                      <select
                        value={city}
                        onChange={(e) => setCity(e.target.value)}
                        className="mt-1 w-full rounded-xl border border-white/12 bg-[#0A0F1C] px-3 py-2.5 text-sm text-white focus:border-[#FF6B35] focus:outline-none"
                      >
                        {CITIES.map((c) => (
                          <option key={c} value={c}>
                            {c}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="text-[11px] font-medium text-slate-300">Default Budget (₹)</label>
                      <input
                        type="number"
                        min={50}
                        value={budget}
                        onChange={(e) => setBudget(e.target.value)}
                        className="mt-1 w-full rounded-xl border border-white/12 bg-[#0A0F1C] px-3.5 py-2.5 text-sm text-white focus:border-[#FF6B35] focus:outline-none"
                      />
                    </div>
                  </div>

                  <div>
                    <label className="text-[11px] font-medium text-slate-300">Delivery Address (optional)</label>
                    <input
                      value={deliveryAddress}
                      onChange={(e) => setDeliveryAddress(e.target.value)}
                      placeholder="Defaults to city center if left blank"
                      className="mt-1 w-full rounded-xl border border-white/12 bg-[#0A0F1C] px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-[#FF6B35] focus:outline-none"
                    />
                  </div>

                  <div>
                    <label className="text-[11px] font-medium text-slate-300">Dietary Preference</label>
                    <div className="mt-1.5 grid grid-cols-4 gap-1.5">
                      {DIETS.map((d) => (
                        <button
                          key={d.value}
                          type="button"
                          onClick={() => setDiet(d.value)}
                          className={`rounded-lg border py-1.5 text-[11px] font-semibold transition cursor-pointer ${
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
                    <label className="text-[11px] font-medium text-slate-300">Allergens to block</label>
                    <div className="mt-1.5 flex flex-wrap gap-1.5">
                      {ALLERGENS.map((a) => {
                        const active = allergens.includes(a);
                        return (
                          <button
                            key={a}
                            type="button"
                            onClick={() => toggleAllergen(a)}
                            className={`rounded-full border px-2.5 py-1 text-[11px] font-medium capitalize transition cursor-pointer ${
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
                </>
              )}

              <button
                type="submit"
                disabled={loading}
                className="mt-2 flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-[#FF6B35] to-[#FF4A4A] py-3 text-sm font-semibold text-white shadow-lg shadow-[#FF6B35]/25 transition hover:brightness-110 disabled:opacity-50 cursor-pointer"
              >
                {loading ? 'Please wait…' : mode === 'login' ? 'Sign In' : 'Create Account'}
                <ArrowRight className="h-4 w-4" />
              </button>
            </form>
          </div>
        </motion.div>
      </div>
    </div>
  );
}
