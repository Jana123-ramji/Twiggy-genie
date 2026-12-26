import React, { useEffect, useRef, useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  AlertCircle,
  CheckCircle2,
  Mic,
  MicOff,
  RotateCcw,
  Send,
  Square,
  Volume2,
  VolumeX,
  X,
} from 'lucide-react';

type VoiceState =
  | 'idle'
  | 'requesting_permission'
  | 'listening'
  | 'processing'
  | 'transcript_ready'
  | 'sending'
  | 'error'
  | 'completed';

interface SpeechRecognitionLike {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  onstart: (() => void) | null;
  onresult: ((event: { results: ArrayLike<{ 0: { transcript: string }; isFinal: boolean }> }) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
}

const LANGUAGES = [
  { code: 'en-IN', label: 'English (India)' },
  { code: 'hi-IN', label: 'Hinglish / Hindi' },
  { code: 'ta-IN', label: 'Tanglish / Tamil' },
];

export function VoiceOrderModal({
  open,
  onClose,
  onSubmitTranscript,
  speakEnabled,
  onToggleSpeak,
}: {
  open: boolean;
  onClose: () => void;
  onSubmitTranscript: (text: string) => void;
  speakEnabled: boolean;
  onToggleSpeak: () => void;
}) {
  const [state, setState] = useState<VoiceState>('idle');
  const [lang, setLang] = useState('en-IN');
  const [transcript, setTranscript] = useState('');
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);

  const speechCtor =
    typeof window !== 'undefined'
      ? (window as unknown as Record<string, new () => SpeechRecognitionLike>).SpeechRecognition ||
        (window as unknown as Record<string, new () => SpeechRecognitionLike>).webkitSpeechRecognition
      : undefined;
  const supported = Boolean(speechCtor);

  useEffect(() => {
    if (!open) {
      recognitionRef.current?.abort();
      recognitionRef.current = null;
      setState('idle');
      setErrorMsg(null);
    }
    return () => {
      recognitionRef.current?.abort();
    };
  }, [open]);

  const startListening = () => {
    if (!speechCtor) {
      setState('error');
      setErrorMsg(
        'Your browser does not support Web Speech Recognition. Please use Chrome/Edge or type directly in Genie chat.'
      );
      return;
    }

    setErrorMsg(null);
    setTranscript('');
    setState('requesting_permission');

    try {
      const rec = new speechCtor();
      rec.lang = lang;
      rec.interimResults = true;
      rec.continuous = true;

      rec.onstart = () => setState('listening');
      rec.onresult = (event) => {
        let combined = '';
        for (let i = 0; i < event.results.length; i += 1) {
          combined += event.results[i][0].transcript + ' ';
        }
        setTranscript(combined.trim());
      };
      rec.onerror = (event) => {
        if (event.error === 'not-allowed' || event.error === 'permission-denied') {
          setErrorMsg('Microphone permission denied. Please allow mic access in browser settings and retry.');
        } else if (event.error === 'no-speech') {
          setErrorMsg('No speech detected. Try speaking closer to your microphone.');
        } else {
          setErrorMsg(`Speech recognition error: ${event.error}`);
        }
        setState('error');
      };
      rec.onend = () => {
        setState((curr) => {
          if (curr === 'listening' || curr === 'processing') {
            return 'transcript_ready';
          }
          return curr;
        });
      };

      recognitionRef.current = rec;
      rec.start();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Unable to start microphone.');
      setState('error');
    }
  };

  const stopListening = () => {
    setState('processing');
    try {
      recognitionRef.current?.stop();
    } catch {
      setState('transcript_ready');
    }
  };

  const handleSend = () => {
    const cleaned = transcript.trim();
    if (!cleaned) {
      setErrorMsg('Transcript is empty. Record your request or type it below.');
      setState('error');
      return;
    }
    setState('sending');
    onSubmitTranscript(cleaned);
    setState('completed');
    onClose();
  };

  const statusLabel: Record<VoiceState, string> = {
    idle: supported ? 'Tap the orb to start speaking' : 'Speech recognition unavailable in this browser',
    requesting_permission: 'Requesting microphone access…',
    listening: 'Listening… speak your order clearly',
    processing: 'Finalizing transcript…',
    transcript_ready: 'Review or edit your transcript before sending',
    sending: 'Sending to Genie…',
    error: 'Voice input paused',
    completed: 'Sent to Genie!',
  };

  return (
    <AnimatePresence>
      {open && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm"
          onClick={onClose}
        >
          <motion.div
            initial={{ opacity: 0, scale: 0.94, y: 12 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.96 }}
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-md rounded-3xl border border-white/12 bg-[#0F1625] p-6 shadow-2xl"
          >
            <div className="flex items-center justify-between">
              <div>
                <h2 className="font-display text-lg font-bold text-white">Genie Voice Order</h2>
                <p className="text-[11px] text-slate-400">
                  Enters the exact same Genie & safety confirmation pipeline
                </p>
              </div>
              <div className="flex items-center gap-1.5">
                <button
                  onClick={onToggleSpeak}
                  className={`rounded-lg border p-1.5 transition cursor-pointer ${
                    speakEnabled
                      ? 'border-[#FF6B35]/40 bg-[#FF6B35]/15 text-[#FF9970]'
                      : 'border-white/10 bg-white/5 text-slate-400'
                  }`}
                  title={speakEnabled ? 'Read-aloud enabled (click to mute)' : 'Read-aloud muted'}
                >
                  {speakEnabled ? <Volume2 className="h-4 w-4" /> : <VolumeX className="h-4 w-4" />}
                </button>
                <button
                  onClick={onClose}
                  className="rounded-lg p-1.5 text-slate-400 hover:bg-white/10 hover:text-white cursor-pointer"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
            </div>

            {/* Language Selector */}
            <div className="mt-4 flex flex-wrap gap-1.5">
              {LANGUAGES.map((l) => (
                <button
                  key={l.code}
                  type="button"
                  disabled={state === 'listening'}
                  onClick={() => setLang(l.code)}
                  className={`rounded-full border px-3 py-1 text-[11px] font-medium transition cursor-pointer ${
                    lang === l.code
                      ? 'border-[#FF6B35] bg-[#FF6B35]/20 text-[#FF9970]'
                      : 'border-white/10 bg-white/4 text-slate-400 hover:text-white'
                  }`}
                >
                  {l.label}
                </button>
              ))}
            </div>

            {/* Glowing Orange Voice Orb + Waveform */}
            <div className="mt-6 flex flex-col items-center">
              <div className="relative flex h-28 w-28 items-center justify-center">
                {state === 'listening' && (
                  <>
                    <motion.span
                      animate={{ scale: [1, 1.45, 1], opacity: [0.45, 0, 0.45] }}
                      transition={{ repeat: Infinity, duration: 1.8 }}
                      className="absolute inset-0 rounded-full bg-[#FF6B35]/30"
                    />
                    <motion.span
                      animate={{ scale: [1, 1.25, 1], opacity: [0.55, 0.1, 0.55] }}
                      transition={{ repeat: Infinity, duration: 1.4 }}
                      className="absolute inset-2 rounded-full bg-[#FF6B35]/35"
                    />
                  </>
                )}
                <button
                  type="button"
                  onClick={state === 'listening' ? stopListening : startListening}
                  className={`relative z-10 flex h-20 w-20 items-center justify-center rounded-full shadow-2xl transition cursor-pointer ${
                    state === 'listening'
                      ? 'bg-gradient-to-br from-[#FF514A] to-[#FF6B35] shadow-[#FF6B35]/45'
                      : state === 'error'
                      ? 'bg-slate-800 border border-rose-500/40 text-rose-300'
                      : 'bg-gradient-to-br from-[#FF6B35] to-[#FF3D68] shadow-[#FF6B35]/30 hover:brightness-110'
                  }`}
                >
                  {state === 'listening' ? (
                    <Square className="h-7 w-7 fill-white text-white" />
                  ) : supported ? (
                    <Mic className="h-8 w-8 text-white" />
                  ) : (
                    <MicOff className="h-8 w-8 text-slate-300" />
                  )}
                </button>
              </div>

              {/* Waveform Bars */}
              <div className="mt-4 flex h-6 items-center gap-1">
                {Array.from({ length: 11 }).map((_, idx) => (
                  <motion.span
                    key={idx}
                    animate={
                      state === 'listening'
                        ? { height: [6, 10 + ((idx * 7) % 14), 6] }
                        : { height: 5 }
                    }
                    transition={
                      state === 'listening'
                        ? { repeat: Infinity, duration: 0.6 + (idx % 4) * 0.12, ease: 'easeInOut' }
                        : undefined
                    }
                    className="w-1 rounded-full bg-[#FF7F50]"
                  />
                ))}
              </div>

              <div className="mt-2 flex items-center gap-1.5 text-xs text-slate-300">
                {state === 'completed' && <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />}
                <span>{statusLabel[state]}</span>
              </div>
            </div>

            {errorMsg && (
              <div className="mt-4 flex items-start gap-2 rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-200">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
                <span>{errorMsg}</span>
              </div>
            )}

            {/* Editable Transcript Preview */}
            <div className="mt-4">
              <label className="text-[11px] font-medium text-slate-400">
                Transcript (editable before sending — audio is never stored)
              </label>
              <textarea
                rows={3}
                value={transcript}
                onChange={(e) => {
                  setTranscript(e.target.value);
                  if (state === 'idle' || state === 'error') setState('transcript_ready');
                }}
                placeholder='Example: "Enakku 300 rupees kulla spicy veg food venum, peanuts venda."'
                className="mt-1.5 w-full resize-none rounded-xl border border-white/12 bg-[#0A0F1C] p-3 text-xs text-white placeholder-slate-500 focus:border-[#FF6B35] focus:outline-none"
              />
            </div>

            <div className="mt-4 flex items-center justify-between gap-2">
              <button
                type="button"
                onClick={startListening}
                className="inline-flex items-center gap-1.5 rounded-xl border border-white/12 bg-white/5 px-3.5 py-2 text-xs font-medium text-slate-200 hover:bg-white/10 cursor-pointer"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                {state === 'listening' ? 'Restart' : 'Retry'}
              </button>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={onClose}
                  className="rounded-xl border border-white/12 bg-white/5 px-3.5 py-2 text-xs font-medium text-slate-300 hover:bg-white/10 cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  disabled={!transcript.trim()}
                  onClick={handleSend}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-[#FF6B35] to-[#FF514A] px-4 py-2 text-xs font-semibold text-white shadow-lg shadow-[#FF6B35]/20 hover:brightness-110 disabled:opacity-40 cursor-pointer"
                >
                  <Send className="h-3.5 w-3.5" />
                  Send to Genie
                </button>
              </div>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
