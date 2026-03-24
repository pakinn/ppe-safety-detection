"use client";

import { useCallback, useEffect, useRef, useState } from "react";

/* ── Types ── */
interface DetectionResult {
  type: "ppe" | "forklift";
  classification_class?: string;
  classification_confidence?: number;
  detection_class?: string;
  person_id?: number | null;
  bbox: number[];
}

interface NgAlert {
  timestamp: string;
  filename: string;
  ng_detections: {
    classification_class: string;
    classification_confidence: number;
    person_id: number | null;
    bbox: number[];
  }[];
}

/* ── Helpers ── */
function fmtTime(iso: string) {
  return new Date(iso).toLocaleTimeString("th-TH", { hour12: false });
}

function isNG(r: DetectionResult) {
  return r.type === "ppe" && r.classification_class?.includes("non-safety");
}

/* ── Main Component ── */
export default function Home() {
  const [apiUrl, setApiUrl] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  const [results, setResults] = useState<DetectionResult[]>([]);
  const [alerts, setAlerts] = useState<NgAlert[]>([]);
  const [health, setHealth] = useState<"ok" | "error" | "loading">("loading");
  const [streamKey, setStreamKey] = useState(0); // force-remount img on start

  const audioRef = useRef<HTMLAudioElement | null>(null);
  const ngActive = results.some(isNG);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const alertPollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  /* ── Load config ── */
  useEffect(() => {
    fetch("/config.json")
      .then((r) => r.json())
      .then((d) => setApiUrl(d.API_URL))
      .catch(() => setApiUrl("http://localhost:8080"));
  }, []);

  /* ── Health check ── */
  useEffect(() => {
    if (!apiUrl) return;
    fetch(`${apiUrl}/health`)
      .then((r) => (r.ok ? setHealth("ok") : setHealth("error")))
      .catch(() => setHealth("error"));
  }, [apiUrl]);

  /* ── Status polling ── */
  const startPolling = useCallback(() => {
    if (!apiUrl) return;
    pollRef.current = setInterval(async () => {
      try {
        const res = await fetch(`${apiUrl}/detection/status`);
        const data = await res.json();
        setRunning(data.running);
        setResults(data.results ?? []);
      } catch {
        /* ignore */
      }
    }, 800);

    alertPollRef.current = setInterval(async () => {
      try {
        const res = await fetch(`${apiUrl}/detection/alerts?limit=7`);
        const data = await res.json();
        setAlerts(data.alerts ?? []);
      } catch {
        /* ignore */
      }
    }, 2000);
  }, [apiUrl]);

  const stopPolling = useCallback(() => {
    if (pollRef.current) clearInterval(pollRef.current);
    if (alertPollRef.current) clearInterval(alertPollRef.current);
  }, []);

  useEffect(() => {
    startPolling();
    return stopPolling;
  }, [startPolling, stopPolling]);

  /* ── Sound alert ── */
  useEffect(() => {
    if (ngActive) {
      if (!audioRef.current) {
        audioRef.current = new Audio("/alert.mp3");
        audioRef.current.loop = false;
      }
      audioRef.current.currentTime = 0;
      audioRef.current.play().catch(() => {});
    } else {
      audioRef.current?.pause();
    }
  }, [ngActive]);

  /* ── Controls ── */
  const handleStart = async () => {
    if (!apiUrl) return;
    await fetch(`${apiUrl}/detection/start`, { method: "POST" });
    setStreamKey((k) => k + 1);
    setRunning(true);
  };

  const handleStop = async () => {
    if (!apiUrl) return;
    await fetch(`${apiUrl}/detection/stop`, { method: "POST" });
    setRunning(false);
    setResults([]);
  };

  const handleClearAlerts = async () => {
    if (!apiUrl) return;
    await fetch(`${apiUrl}/detection/alerts`, { method: "DELETE" });
    setAlerts([]);
  };

  /* ── Derived stats ── */
  const ngCount = results.filter(isNG).length;
  const okCount = results.filter((r) => r.type === "ppe" && !isNG(r)).length;

  /* ── Render ── */
  return (
    <div className="hud-bg min-h-screen flex flex-col" style={{ fontFamily: "var(--sans)" }}>

      {/* ── Header ── */}
      <header className="border-b border-(--border) bg-white/80 backdrop-blur px-6 py-3 flex items-center justify-between shadow-sm">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded border border-(--ok) flex items-center justify-center">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="var(--ok)" strokeWidth="2">
              <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>
            </svg>
          </div>
          <div>
            <h1 className="text-sm font-bold tracking-[0.2em] uppercase text-(--text)">
              PPE Safety Monitor
            </h1>
            <p className="text-[10px] tracking-widest uppercase text-(--muted)" style={{ fontFamily: "var(--mono)" }}>
              Industrial Vision System
            </p>
          </div>
        </div>

        <div className="flex items-center gap-6">
          {/* Health */}
          <div className="flex items-center gap-2">
            <div
              className={`w-2 h-2 rounded-full live-dot ${health === "ok" ? "bg-(--ok)" : "bg-(--ng)"}`}
            />
            <span className="text-[11px] uppercase tracking-widest" style={{ fontFamily: "var(--mono)", color: health === "ok" ? "var(--ok)" : "var(--ng)" }}>
              {health === "loading" ? "Connecting..." : health === "ok" ? "Server Online" : "Server Offline"}
            </span>
          </div>

          {/* Clock */}
          <Clock />
        </div>
      </header>

      {/* ── Body ── */}
      <main className="flex-1 grid grid-cols-[1fr_340px] gap-0">

        {/* ── Left: Stream ── */}
        <div className="flex flex-col border-r border-(--border)">

          {/* Stream area */}
          <div className="relative flex-1 bg-black scanline">
            {running && apiUrl ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                key={streamKey}
                src={`${apiUrl}/detection/stream`}
                alt="Live feed"
                className="w-full h-full object-contain"
                style={{ display: "block", maxHeight: "calc(100vh - 180px)" }}
              />
            ) : (
              <div className="w-full flex flex-col items-center justify-center text-(--muted)"
                style={{ minHeight: "420px" }}>
                <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1" className="mb-4 opacity-30">
                  <circle cx="12" cy="12" r="10"/><line x1="4.93" y1="4.93" x2="19.07" y2="19.07"/>
                </svg>
                <span className="text-sm tracking-widest uppercase" style={{ fontFamily: "var(--mono)" }}>
                  No Signal
                </span>
                <span className="text-xs mt-1 opacity-50">Start detection to begin stream</span>
              </div>
            )}

            {/* LIVE badge */}
            {running && (
              <div className="absolute top-3 left-3 flex items-center gap-2 bg-black/60 border border-(--ng) px-2.5 py-1 rounded-sm">
                <div className="w-1.5 h-1.5 rounded-full bg-(--ng) live-dot"/>
                <span className="text-[10px] font-bold tracking-widest uppercase text-(--ng)" style={{ fontFamily: "var(--mono)" }}>LIVE</span>
              </div>
            )}

            {/* Detection count overlay */}
            {running && results.length > 0 && (
              <div className="absolute bottom-3 left-3 flex gap-2">
                <Chip label={`OK ×${okCount}`} color="var(--ok)"/>
                {ngCount > 0 && <Chip label={`NG ×${ngCount}`} color="var(--ng)"/>}
              </div>
            )}
          </div>

          {/* Controls bar */}
          <div className="border-t border-(--border) px-6 py-4 flex items-center gap-4">
            {!running ? (
              <button
                onClick={handleStart}
                disabled={health !== "ok"}
                className="flex items-center gap-2 px-5 py-2.5 rounded-sm text-sm font-semibold tracking-widest uppercase transition-all duration-200
                  bg-(--ok) text-black hover:brightness-110 disabled:opacity-30 disabled:cursor-not-allowed cursor-pointer"
              >
                <span>▶</span> Start
              </button>
            ) : (
              <button
                onClick={handleStop}
                className="flex items-center gap-2 px-5 py-2.5 rounded-sm text-sm font-semibold tracking-widest uppercase transition-all duration-200
                  bg-(--ng) text-white hover:brightness-110"
              >
                <span>■</span> Stop
              </button>
            )}

            <div className="flex-1"/>

            {/* Person count */}
            <div className="text-xs text-(--muted) tracking-wider" style={{ fontFamily: "var(--mono)" }}>
              {running
                ? `${results.filter(r => r.type === "ppe").length} detection(s) active`
                : "Detection inactive"}
            </div>
          </div>
        </div>

        {/* ── Right panel ── */}
        <div className="flex flex-col overflow-hidden">

          {/* STATUS BOX */}
          <div
            className={`m-4 rounded-sm border p-5 flex flex-col items-center justify-center gap-3 transition-all duration-500
              ${ngActive
                ? "border-(--ng) bg-[rgba(255,45,85,0.06)] status-ng"
                : "border-(--ok) bg-[rgba(0,255,136,0.05)] status-ok"
              }`}
          >
            <div
              className={`text-[56px] font-bold tracking-tight leading-none transition-colors duration-500
                ${ngActive ? "text-(--ng)" : "text-(--ok)"}`}
            >
              {ngActive ? "NG" : "OK"}
            </div>
            <div
              className={`text-[11px] tracking-[0.3em] uppercase font-medium transition-colors duration-500
                ${ngActive ? "text-(--ng)" : "text-(--ok)"}`}
              style={{ fontFamily: "var(--mono)" }}
            >
              {ngActive ? "⚠ Non-Safety Detected" : running ? "All Clear" : "Standby"}
            </div>
          </div>

          {/* Detection results */}
          <div className="mx-4 mb-2">
            <SectionLabel text="Active Detections"/>
          </div>
          <div className="mx-4 flex flex-col gap-1.5 overflow-y-auto max-h-40 mb-4">
            {results.filter(r => r.type === "ppe").length === 0 ? (
              <EmptyRow text="No detections"/>
            ) : (
              results.filter(r => r.type === "ppe").map((r, i) => {
                const ng = isNG(r);
                return (
                  <div key={i}
                    className={`flex items-center justify-between px-3 py-2 rounded-sm border text-xs
                      ${ng ? "border-(--ng)/40 bg-(--ng)/5" : "border-(--ok)/30 bg-(--ok)/5"}`}
                  >
                    <span style={{ fontFamily: "var(--mono)", color: ng ? "var(--ng)" : "var(--ok)" }}>
                      {r.classification_class ?? r.detection_class}
                    </span>
                    <span className="text-(--muted)" style={{ fontFamily: "var(--mono)" }}>
                      P{r.person_id} · {((r.classification_confidence ?? 0) * 100).toFixed(0)}%
                    </span>
                  </div>
                );
              })
            )}
          </div>

          {/* Divider */}
          <div className="mx-4 border-t border-(--border) mb-3"/>

          {/* NG Alert log */}
          <div className="mx-4 mb-2 flex items-center justify-between">
            <SectionLabel text="NG Alert Log"/>
            {alerts.length > 0 && (
              <button
                onClick={handleClearAlerts}
                className="text-[10px] text-(--muted) hover:text-(--ng) tracking-widest uppercase transition-colors cursor-pointer"
                style={{ fontFamily: "var(--mono)" }}
              >
                Clear
              </button>
            )}
          </div>
          <div className="mx-4 flex flex-col gap-1.5 overflow-y-auto flex-1 pb-4">
            {alerts.length === 0 ? (
              <EmptyRow text="No alerts recorded"/>
            ) : (
              [...alerts].slice(-7).reverse().map((a, i) => (
                <div key={i}
                  className="alert-item flex flex-col gap-0.5 px-3 py-2 rounded-sm border border-(--ng)/30 bg-(--ng)/5"
                >
                  <div className="flex items-center justify-between">
                    <span className="text-[10px] text-(--ng) font-semibold tracking-widest uppercase" style={{ fontFamily: "var(--mono)" }}>
                      ⚠ NG EVENT
                    </span>
                    <span className="text-[10px] text-(--muted)" style={{ fontFamily: "var(--mono)" }}>
                      {fmtTime(a.timestamp)}
                    </span>
                  </div>
                  {a.ng_detections.map((d, j) => (
                    <span key={j} className="text-[11px] text-(--text)" style={{ fontFamily: "var(--mono)" }}>
                      {d.classification_class} ({(d.classification_confidence * 100).toFixed(0)}%) · P{d.person_id}
                    </span>
                  ))}
                </div>
              ))
            )}
          </div>
        </div>
      </main>
    </div>
  );
}

/* ── Sub-components ── */
function Clock() {
  const [time, setTime] = useState("");
  useEffect(() => {
    const tick = () => setTime(new Date().toLocaleTimeString("th-TH", { hour12: false }));
    tick();
    const id = setInterval(tick, 1000);
    return () => clearInterval(id);
  }, []);
  return (
    <span className="text-xs text-(--muted)" style={{ fontFamily: "var(--mono)" }}>
      {time}
    </span>
  );
}

function SectionLabel({ text }: { text: string }) {
  return (
    <div className="flex items-center gap-2">
      <span className="text-[10px] font-semibold tracking-[0.25em] uppercase text-(--muted)"
        style={{ fontFamily: "var(--mono)" }}>{text}</span>
      <div className="flex-1 border-t border-(--border)"/>
    </div>
  );
}

function Chip({ label, color }: { label: string; color: string }) {
  return (
    <div className="px-2.5 py-1 rounded-sm border text-[11px] font-bold tracking-widest uppercase"
      style={{ fontFamily: "var(--mono)", borderColor: color, color, backgroundColor: `${color}18` }}>
      {label}
    </div>
  );
}

function EmptyRow({ text }: { text: string }) {
  return (
    <div className="text-[11px] text-(--muted) px-3 py-2 border border-dashed border-(--border) rounded-sm text-center tracking-widest"
      style={{ fontFamily: "var(--mono)" }}>
      {text}
    </div>
  );
}