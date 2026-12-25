"use client";

import * as React from "react";
import { useRef, useState, useEffect, useCallback } from "react";
import { cn } from "@/lib/utils";

// Adapted from qa-chat-input.md for LexiTrace:
// - Removed external model list (GPT, Opus, etc.) and image attachments.
// - Replaced model picker with mode: "Exact quotes" or "Simple explanation" (disabled without API key).
// - Replaced effort with search depth: "Quick" or "Deep".
// - Removed simulated voice fallback; mic renders only when real SpeechRecognition is supported.
// - Styled with LexiTrace legal theme tokens (no orange demo background).

const SPRING_TRANSITION =
  "max-width 0.4s cubic-bezier(0.175, 0.885, 0.32, 1.275), height 0.4s cubic-bezier(0.175, 0.885, 0.32, 1.275)";
const SMOOTH_HEIGHT_TRANSITION =
  "max-width 0.4s cubic-bezier(0.175, 0.885, 0.32, 1.275), height 0.15s ease-out";

function MorphingText({ text }: { text: string }) {
  const [width, setWidth] = useState<number | "auto">("auto");
  const spanRef = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    if (spanRef.current) {
      setWidth(spanRef.current.offsetWidth);
    }
  }, [text]);

  return (
    <span
      className="relative inline-flex items-center justify-center overflow-hidden transition-all duration-300 ease-[cubic-bezier(0.175,0.885,0.32,1.275)]"
      style={{ width }}
    >
      <span ref={spanRef} className="invisible whitespace-nowrap px-1">
        {text}
      </span>
      <span
        key={text}
        className="absolute inset-0 flex items-center justify-center whitespace-nowrap animate-in fade-in zoom-in-95 duration-300"
      >
        {text}
      </span>
    </span>
  );
}

function ArrowUpIcon() {
  return (
    <svg width="13" height="13" viewBox="0 0 14 14" fill="none" aria-hidden="true">
      <path
        d="M7 12V2M7 2L2.5 6.5M7 2L11.5 6.5"
        stroke="currentColor"
        strokeWidth="1.75"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function MicIcon() {
  return (
    <svg width="13" height="13" viewBox="0 0 14 14" fill="none" aria-hidden="true">
      <rect x="5" y="1" width="4" height="7" rx="2" stroke="currentColor" strokeWidth="1.5" />
      <path
        d="M2.75 6.5V7a4.25 4.25 0 0 0 8.5 0v-.5M7 11.25V13"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
    </svg>
  );
}

function StopIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 14 14" fill="none" aria-hidden="true">
      <rect x="3.5" y="3.5" width="7" height="7" rx="1.5" fill="currentColor" />
    </svg>
  );
}

function QuoteIcon() {
  return (
    <svg width="13" height="13" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path
        d="M3.5 9.5h2.5V12H3V8.8C3 6.2 4.3 4.5 6.3 3.8l.5 1.1c-1.3.5-2 1.6-2.1 3.1H6v1.5H3.5zm6.5 0h2.5V12H9.5V8.8c0-2.6 1.3-4.3 3.3-5l.5 1.1c-1.3.5-2 1.6-2.1 3.1h1.3v1.5H10z"
        fill="currentColor"
      />
    </svg>
  );
}

function DepthBarsIcon({ depth }: { depth: "Quick" | "Deep" }) {
  const isDeep = depth === "Deep";
  return (
    <svg width="14" height="14" viewBox="0 0 14 14" fill="none" aria-hidden="true">
      <rect x="1.5" y="8" width="2.5" height="4.5" rx="1" fill="currentColor" opacity={1} />
      <rect
        x="5.75"
        y="5"
        width="2.5"
        height="7.5"
        rx="1"
        fill="currentColor"
        className="transition-opacity duration-300"
        opacity={isDeep ? 1 : 0.45}
      />
      <rect
        x="10"
        y="2"
        width="2.5"
        height="10.5"
        rx="1"
        fill="currentColor"
        className="transition-opacity duration-300"
        opacity={isDeep ? 1 : 0.25}
      />
    </svg>
  );
}

export type AnswerMode = "Exact quotes" | "Simple explanation";
export type SearchDepth = "Quick" | "Deep";

export interface PromptInputProps {
  onSubmit?: (value: string, meta: { mode: AnswerMode; depth: SearchDepth }) => void;
  placeholder?: string;
  className?: string;
  defaultValue?: string;
  value?: string;
  onChange?: (value: string) => void;
  llmEnabled?: boolean;
  disabled?: boolean;
}

function hasSpeechRecognitionSupport(): boolean {
  if (typeof window === "undefined") return false;
  const w = window as unknown as {
    SpeechRecognition?: unknown;
    webkitSpeechRecognition?: unknown;
  };
  return Boolean(w.SpeechRecognition || w.webkitSpeechRecognition);
}

export const PromptInput = React.forwardRef<HTMLDivElement, PromptInputProps>(
  (
    {
      onSubmit,
      placeholder = "Ask about termination, liability, deadlines...",
      className,
      defaultValue = "",
      value: controlledValue,
      onChange,
      llmEnabled = false,
      disabled = false,
    },
    ref
  ) => {
    const [expanded, setExpanded] = useState(false);
    const [isSmoothResize, setIsSmoothResize] = useState(false);
    const [localValue, setLocalValue] = useState(defaultValue);
    const [selectedMode, setSelectedMode] = useState<AnswerMode>("Exact quotes");
    const [depth, setDepth] = useState<SearchDepth>("Quick");
    const [isModeSelectOpen, setIsModeSelectOpen] = useState(false);
    const [speechSupported, setSpeechSupported] = useState(false);

    const [isRecording, setIsRecording] = useState(false);
    const [audioData, setAudioData] = useState<number[]>(new Array(5).fill(0));
    const valueRef = useRef(controlledValue !== undefined ? controlledValue : localValue);

    const streamRef = useRef<MediaStream | null>(null);
    const audioContextRef = useRef<AudioContext | null>(null);
    const rafRef = useRef<number | null>(null);
    const recognitionRef = useRef<{ stop: () => void } | null>(null);

    const [containerHeight, setContainerHeight] = useState(118);
    const [textareaHeight, setTextareaHeight] = useState(68);
    const [isScrolling, setIsScrolling] = useState(false);

    const isControlled = controlledValue !== undefined;
    const value = isControlled ? controlledValue : localValue;
    const hasValue = value.trim() !== "";

    const textareaRef = useRef<HTMLTextAreaElement>(null);
    const internalContainerRef = useRef<HTMLDivElement>(null);
    const topFadeRef = useRef<HTMLDivElement>(null);
    const bottomFadeRef = useRef<HTMLDivElement>(null);

    useEffect(() => {
      setSpeechSupported(hasSpeechRecognitionSupport());
    }, []);

    useEffect(() => {
      valueRef.current = value;
    }, [value]);

    const updateFades = () => {
      const el = textareaRef.current;
      if (!el) return;
      const { scrollTop, scrollHeight, clientHeight } = el;
      if (topFadeRef.current) {
        topFadeRef.current.style.opacity = Math.min(scrollTop / 20, 1).toString();
      }
      if (bottomFadeRef.current) {
        const bottomScroll = scrollHeight - clientHeight - scrollTop;
        bottomFadeRef.current.style.opacity = Math.min(Math.max(bottomScroll - 16, 0) / 10, 1).toString();
      }
    };

    const handleValueChange = useCallback(
      (val: string) => {
        setIsSmoothResize(true);
        if (!isControlled) setLocalValue(val);
        onChange?.(val);
      },
      [isControlled, onChange]
    );

    const stopRecording = useCallback(() => {
      if (recognitionRef.current) {
        try {
          recognitionRef.current.stop();
        } catch {
          // ignore
        }
        recognitionRef.current = null;
      }
      if (rafRef.current) {
        cancelAnimationFrame(rafRef.current);
        rafRef.current = null;
      }
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((track) => track.stop());
        streamRef.current = null;
      }
      if (audioContextRef.current) {
        audioContextRef.current.close().catch(() => {});
        audioContextRef.current = null;
      }
      setIsRecording(false);
      setAudioData(new Array(5).fill(0));
    }, []);

    const startRecording = useCallback(async () => {
      if (!speechSupported || disabled) return;
      const w = window as unknown as {
        SpeechRecognition?: new () => any;
        webkitSpeechRecognition?: new () => any;
        AudioContext?: typeof AudioContext;
        webkitAudioContext?: typeof AudioContext;
      };
      const SpeechRec = w.SpeechRecognition || w.webkitSpeechRecognition;
      if (!SpeechRec) return;

      setIsSmoothResize(false);
      setExpanded(true);

      let stream: MediaStream | null = null;
      try {
        stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      } catch {
        // Real mic unavailable — abort cleanly (no fake demo fallback).
        return;
      }

      streamRef.current = stream;
      setIsRecording(true);

      const AudioCtx = w.AudioContext || w.webkitAudioContext;
      if (AudioCtx) {
        const audioCtx = new AudioCtx();
        audioContextRef.current = audioCtx;
        const analyser = audioCtx.createAnalyser();
        analyser.fftSize = 64;
        const source = audioCtx.createMediaStreamSource(stream);
        source.connect(analyser);
        const dataArray = new Uint8Array(analyser.frequencyBinCount);
        const updateVisualizer = () => {
          analyser.getByteFrequencyData(dataArray);
          const bands = new Array(5).fill(0);
          const step = Math.max(1, Math.floor(dataArray.length / 5));
          for (let i = 0; i < 5; i++) {
            let sum = 0;
            for (let j = 0; j < step; j++) sum += dataArray[i * step + j] || 0;
            bands[i] = sum / step / 255;
          }
          setAudioData(bands);
          rafRef.current = requestAnimationFrame(updateVisualizer);
        };
        updateVisualizer();
      }

      const recognition = new SpeechRec();
      recognition.continuous = true;
      recognition.interimResults = true;
      let baseline = valueRef.current;

      recognition.onresult = (event: any) => {
        let interim = "";
        let finalText = "";
        for (let i = event.resultIndex; i < event.results.length; ++i) {
          if (event.results[i].isFinal) finalText += event.results[i][0].transcript;
          else interim += event.results[i][0].transcript;
        }
        if (finalText) baseline += (baseline ? " " : "") + finalText;
        handleValueChange((baseline + (interim ? " " + interim : "")).trim());
      };
      recognition.onerror = () => stopRecording();
      recognition.onend = () => stopRecording();
      recognitionRef.current = recognition;
      recognition.start();
    }, [disabled, handleValueChange, speechSupported, stopRecording]);

    useEffect(() => () => stopRecording(), [stopRecording]);

    useEffect(() => {
      if (value.trim() !== "" && !expanded) {
        setIsSmoothResize(false);
        setExpanded(true);
      }
    }, [value, expanded]);

    useEffect(() => {
      if (expanded && !isRecording) {
        const timer = setTimeout(() => {
          textareaRef.current?.focus();
        }, 50);
        return () => clearTimeout(timer);
      }
    }, [expanded, isRecording]);

    useEffect(() => {
      const el = textareaRef.current;
      if (!el) return;
      el.style.transition = "none";
      el.style.height = "0px";
      const scrollHeight = el.scrollHeight;
      el.style.transition = "";
      const newHeight = Math.max(68, Math.min(scrollHeight, 160));
      el.style.height = `${newHeight}px`;
      setTextareaHeight(newHeight);
      setIsScrolling(scrollHeight > 160);
      setTimeout(updateFades, 0);
    }, [value, expanded]);

    useEffect(() => {
      setContainerHeight(Math.max(118, textareaHeight + 50));
      setTimeout(updateFades, 0);
    }, [textareaHeight]);

    useEffect(() => {
      if (!isModeSelectOpen) return;
      const handleOutsideClick = (e: MouseEvent) => {
        if (internalContainerRef.current && !internalContainerRef.current.contains(e.target as Node)) {
          setIsModeSelectOpen(false);
        }
      };
      document.addEventListener("mousedown", handleOutsideClick);
      return () => document.removeEventListener("mousedown", handleOutsideClick);
    }, [isModeSelectOpen]);

    const handleBlur = (e: React.FocusEvent<HTMLDivElement>) => {
      if (internalContainerRef.current && internalContainerRef.current.contains(e.relatedTarget as Node)) {
        return;
      }
      if (value.trim() === "" && !isRecording) {
        setIsSmoothResize(false);
        setExpanded(false);
        setIsModeSelectOpen(false);
      }
    };

    const handleSubmit = () => {
      if (disabled || value.trim() === "") return;
      setIsSmoothResize(false);
      onSubmit?.(value.trim(), { mode: selectedMode, depth });
      handleValueChange("");
      setExpanded(false);
      setIsModeSelectOpen(false);
    };

    const modes: { value: AnswerMode; label: string; enabled: boolean; note?: string }[] = [
      { value: "Exact quotes", label: "Exact quotes", enabled: true, note: "Local • Verified" },
      {
        value: "Simple explanation",
        label: "Simple explanation",
        enabled: llmEnabled,
        note: llmEnabled ? "API key active" : "Needs API key",
      },
    ];

    const showArrow = hasValue && !isRecording;
    const showStop = isRecording;
    const showMic = !hasValue && !isRecording && speechSupported;

    const onActionClick = (e: React.MouseEvent) => {
      e.preventDefault();
      if (isRecording) stopRecording();
      else if (hasValue) handleSubmit();
      else if (speechSupported) startRecording();
    };

    return (
      <div
        ref={(node) => {
          if (typeof ref === "function") ref(node);
          else if (ref) ref.current = node;
          (internalContainerRef as React.MutableRefObject<HTMLDivElement | null>).current = node;
        }}
        onBlur={handleBlur}
        className={cn("relative flex flex-col w-full mx-auto", className)}
        style={{
          maxWidth: expanded ? 680 : 520,
          transition: isSmoothResize
            ? "max-width 0.15s ease-out"
            : "max-width 0.4s cubic-bezier(0.175, 0.885, 0.32, 1.275)",
        }}
      >
        <div
          onMouseDown={(e) => {
            if (expanded && e.target !== textareaRef.current && !isRecording) {
              e.preventDefault();
              textareaRef.current?.focus();
            }
          }}
          style={{
            borderRadius: 22,
            height: expanded ? containerHeight : 50,
            transition: isSmoothResize ? SMOOTH_HEIGHT_TRANSITION : SPRING_TRANSITION,
            overflow: expanded ? "visible" : "hidden",
          }}
          className={cn(
            "relative w-full border border-border bg-card shadow-md focus-within:border-gold focus-within:ring-2 focus-within:ring-gold/20 z-10",
            expanded ? "cursor-text" : "cursor-default",
            disabled && "opacity-70 pointer-events-none"
          )}
        >
          <textarea
            ref={textareaRef}
            value={value}
            onChange={(e) => handleValueChange(e.target.value)}
            onScroll={updateFades}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                handleSubmit();
              }
              if (e.key === "Escape" && value.trim() === "") {
                setIsSmoothResize(false);
                setExpanded(false);
                setIsModeSelectOpen(false);
              }
            }}
            placeholder={placeholder}
            aria-label="Ask a question about the contract"
            disabled={isRecording || disabled}
            className={cn(
              "absolute top-0 inset-x-0 z-[1] w-full resize-none bg-transparent pl-4 pr-14 py-3.5 text-sm leading-[22px] text-foreground outline-none placeholder:font-medium placeholder:text-muted-foreground/80",
              expanded
                ? "opacity-100 scale-100 translate-y-0"
                : "opacity-0 scale-95 -translate-y-1 pointer-events-none",
              isScrolling ? "overflow-y-auto" : "overflow-y-hidden"
            )}
          />

          <div
            ref={topFadeRef}
            className="absolute left-4 right-14 top-0 z-[2] h-7 bg-gradient-to-b from-card via-card/90 to-transparent pointer-events-none opacity-0"
          />
          <div
            ref={bottomFadeRef}
            className="absolute left-4 right-14 z-[2] h-7 bg-gradient-to-t from-card via-card/90 to-transparent pointer-events-none opacity-0"
            style={{ top: `${textareaHeight - 28}px` }}
          />

          <button
            type="button"
            onClick={() => {
              setIsSmoothResize(false);
              setExpanded(true);
            }}
            className={cn(
              "absolute inset-x-0 top-0 z-[1] cursor-text pl-4 pr-14 py-[15px] text-left text-sm font-medium leading-[18px] text-muted-foreground/85 outline-none transition-all duration-300",
              !expanded
                ? "opacity-100 scale-100 pointer-events-auto"
                : "opacity-0 scale-105 pointer-events-none"
            )}
          >
            {placeholder}
          </button>

          {/* Bottom Controls: Mode & Search Depth */}
          <div
            className={cn(
              "absolute bottom-2 left-3 right-14 z-[10] flex items-center gap-1.5 transition-all duration-300",
              expanded && !isRecording
                ? "opacity-100 translate-y-0 pointer-events-auto"
                : "opacity-0 translate-y-2 pointer-events-none"
            )}
          >
            <div className="relative">
              <button
                type="button"
                onMouseDown={(e) => e.preventDefault()}
                onClick={(e) => {
                  e.stopPropagation();
                  setIsModeSelectOpen((prev) => !prev);
                }}
                className={cn(
                  "flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold text-muted-foreground border border-border/70 bg-secondary/50 transition-colors hover:bg-accent hover:text-foreground",
                  isModeSelectOpen && "bg-accent text-foreground border-gold"
                )}
              >
                <QuoteIcon />
                <MorphingText text={selectedMode} />
              </button>

              {isModeSelectOpen && (
                <div className="absolute bottom-full left-0 mb-2 z-50 w-56 rounded-xl border border-border bg-popover p-1.5 shadow-xl">
                  {modes.map((m) => (
                    <button
                      key={m.value}
                      type="button"
                      disabled={!m.enabled}
                      onMouseDown={(e) => e.preventDefault()}
                      onClick={(e) => {
                        e.stopPropagation();
                        if (!m.enabled) return;
                        setSelectedMode(m.value);
                        setIsModeSelectOpen(false);
                      }}
                      className={cn(
                        "flex w-full items-center justify-between rounded-lg px-2.5 py-2 text-left text-xs transition-colors",
                        m.enabled
                          ? "hover:bg-accent text-foreground cursor-pointer"
                          : "opacity-50 cursor-not-allowed text-muted-foreground",
                        selectedMode === m.value && "bg-accent/70 font-semibold"
                      )}
                    >
                      <span>{m.label}</span>
                      <span className="text-[10px] text-muted-foreground">{m.note}</span>
                    </button>
                  ))}
                </div>
              )}
            </div>

            <button
              type="button"
              onMouseDown={(e) => e.preventDefault()}
              onClick={(e) => {
                e.stopPropagation();
                setDepth((prev) => (prev === "Quick" ? "Deep" : "Quick"));
              }}
              className="flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold text-muted-foreground border border-border/70 bg-secondary/50 transition-colors hover:bg-accent hover:text-foreground"
              title="Toggle search depth between Quick and Deep"
            >
              <DepthBarsIcon depth={depth} />
              <MorphingText text={depth} />
            </button>
          </div>

          {/* Audio Visualizer */}
          <div
            className={cn(
              "absolute right-12 bottom-2.5 z-[10] flex h-8 items-center justify-end gap-[3px] transition-all duration-300",
              isRecording ? "w-14 opacity-100" : "w-0 opacity-0 pointer-events-none"
            )}
          >
            {audioData.map((val, i) => (
              <div
                key={i}
                className="w-1 rounded-full bg-gold transition-[height] duration-75"
                style={{ height: `${Math.max(4, val * 22)}px` }}
              />
            ))}
          </div>

          {/* Submit / Stop / Real Mic button */}
          {(showArrow || showStop || showMic || !expanded) && (
            <button
              type="button"
              onMouseDown={(e) => {
                e.preventDefault();
                e.stopPropagation();
              }}
              onClick={onActionClick}
              disabled={!hasValue && !isRecording && !speechSupported}
              aria-label={
                showArrow ? "Send question" : showStop ? "Stop recording" : "Voice input"
              }
              className={cn(
                "absolute right-2 bottom-2 z-[10] flex h-8 w-8 items-center justify-center rounded-full bg-primary text-primary-foreground transition-all hover:opacity-90 disabled:opacity-35"
              )}
            >
              {showStop ? <StopIcon /> : showMic ? <MicIcon /> : <ArrowUpIcon />}
            </button>
          )}
        </div>
      </div>
    );
  }
);

PromptInput.displayName = "PromptInput";
