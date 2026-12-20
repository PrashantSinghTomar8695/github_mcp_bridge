import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Camera, Columns2, Download, Grid2x2, Trash2 } from "lucide-react";
import { apiRequest } from "../api/client";
import type { ScreenshotRecord, ScreenshotResult } from "../api/types";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { StatusBadge } from "../components/common/StatusBadge";

type Viewport = "desktop" | "tablet" | "mobile";
type Scheme = "dark" | "light" | "no-preference";

export function ScreenshotStudioPage() {
  const queryClient = useQueryClient();
  const [url, setUrl] = useState("http://127.0.0.1:8765");
  const [viewport, setViewport] = useState<Viewport>("desktop");
  const [colorScheme, setColorScheme] = useState<Scheme>("dark");
  const [fullPage, setFullPage] = useState(true);
  const [selector, setSelector] = useState("");
  const [waitUntil, setWaitUntil] = useState<"load" | "domcontentloaded" | "networkidle">("networkidle");
  const [settleMs, setSettleMs] = useState(500);
  const [activeImage, setActiveImage] = useState<{
    src: string;
    title: string;
    meta: string;
    downloadName: string;
  } | null>(null);

  // ---- #5 Matrix Capture ----
  const [matrixViewports, setMatrixViewports] = useState<Viewport[]>(["desktop", "mobile"]);
  const [matrixSchemes, setMatrixSchemes] = useState<Scheme[]>(["dark", "light"]);
  const [matrixResults, setMatrixResults] = useState<ScreenshotResult[]>([]);

  // ---- #9 Visual Compare Slider ----
  const [compareBeforeId, setCompareBeforeId] = useState<number | "">("");
  const [compareAfterId, setCompareAfterId] = useState<number | "">("");
  const [sliderPos, setSliderPos] = useState(50);

  const historyQuery = useQuery({
    queryKey: ["screenshots"],
    queryFn: () => apiRequest<ScreenshotRecord[]>("/screenshots"),
  });

  const captureMutation = useMutation({
    mutationFn: () =>
      apiRequest<ScreenshotResult>("/screenshots/capture", {
        method: "POST",
        body: {
          url: url.trim(),
          viewport,
          color_scheme: colorScheme,
          full_page: fullPage,
          selector: selector.trim() || undefined,
          wait_until: waitUntil,
          settle_ms: Number(settleMs) || 0,
        },
      }),
    onSuccess: (res) => {
      const src = res.image_url || (res.base64_png ? `data:image/png;base64,${res.base64_png}` : "");
      setActiveImage({
        src,
        title: res.url,
        meta: `${res.viewport_name} (${res.viewport.width}×${res.viewport.height}) • ${res.color_scheme} • HTTP ${res.http_status ?? "n/a"}`,
        downloadName: `screenshot-${res.viewport_name}-${res.color_scheme}.png`,
      });
      queryClient.invalidateQueries({ queryKey: ["screenshots"] });
      queryClient.invalidateQueries({ queryKey: ["audit-events"] });
    },
  });

  const matrixMutation = useMutation({
    mutationFn: () =>
      apiRequest<ScreenshotResult[]>("/screenshots/matrix", {
        method: "POST",
        body: {
          url: url.trim(),
          viewports: matrixViewports,
          color_schemes: matrixSchemes,
          full_page: fullPage,
          selector: selector.trim() || undefined,
          wait_until: waitUntil,
          settle_ms: Number(settleMs) || 0,
        },
      }),
    onSuccess: (items) => {
      setMatrixResults(items);
      queryClient.invalidateQueries({ queryKey: ["screenshots"] });
      queryClient.invalidateQueries({ queryKey: ["audit-events"] });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: number) => apiRequest(`/screenshots/${id}`, { method: "DELETE" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["screenshots"] }),
  });

  const toggleArr = <T,>(arr: T[], val: T, setter: (v: T[]) => void) => {
    setter(arr.includes(val) ? arr.filter((x) => x !== val) : [...arr, val]);
  };

  const beforeRec = historyQuery.data?.find((r) => r.id === compareBeforeId);
  const afterRec = historyQuery.data?.find((r) => r.id === compareAfterId);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Playwright Screenshot Studio</h1>
        <p className="text-sm text-[var(--text-secondary)]">
          Capture deterministic single shots, multi-viewport matrices, and visually compare before/after screenshots.
        </p>
      </div>

      {/* Capture Form */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          captureMutation.mutate();
        }}
        className="telemetry-panel space-y-4 p-5"
      >
        <div className="grid gap-3 md:grid-cols-4">
          <label className="space-y-1 text-xs md:col-span-2">
            <span className="text-[var(--text-secondary)]">Target HTTP(S) URL</span>
            <input
              type="url"
              required
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              placeholder="http://127.0.0.1:5173"
              className="telemetry-input font-mono-code w-full px-3 py-2 text-xs"
            />
          </label>
          <label className="space-y-1 text-xs">
            <span className="text-[var(--text-secondary)]">Viewport</span>
            <select
              value={viewport}
              onChange={(e) => setViewport(e.target.value as Viewport)}
              className="telemetry-input w-full px-3 py-2 text-xs"
            >
              <option value="desktop">Desktop (1440×900)</option>
              <option value="tablet">Tablet (820×1180)</option>
              <option value="mobile">Mobile (390×844)</option>
            </select>
          </label>
          <label className="space-y-1 text-xs">
            <span className="text-[var(--text-secondary)]">Color Scheme</span>
            <select
              value={colorScheme}
              onChange={(e) => setColorScheme(e.target.value as Scheme)}
              className="telemetry-input w-full px-3 py-2 text-xs"
            >
              <option value="dark">Dark</option>
              <option value="light">Light</option>
              <option value="no-preference">No Preference</option>
            </select>
          </label>
        </div>

        <div className="grid gap-3 md:grid-cols-4">
          <label className="space-y-1 text-xs md:col-span-2">
            <span className="text-[var(--text-secondary)]">CSS Selector (optional)</span>
            <input
              type="text"
              value={selector}
              onChange={(e) => setSelector(e.target.value)}
              placeholder="e.g. main, #hero, .card"
              className="telemetry-input font-mono-code w-full px-3 py-2 text-xs"
            />
          </label>
          <label className="space-y-1 text-xs">
            <span className="text-[var(--text-secondary)]">Wait Until</span>
            <select
              value={waitUntil}
              onChange={(e) =>
                setWaitUntil(e.target.value as "load" | "domcontentloaded" | "networkidle")
              }
              className="telemetry-input w-full px-3 py-2 text-xs"
            >
              <option value="networkidle">networkidle</option>
              <option value="load">load</option>
              <option value="domcontentloaded">domcontentloaded</option>
            </select>
          </label>
          <label className="space-y-1 text-xs">
            <span className="text-[var(--text-secondary)]">Settle (ms)</span>
            <input
              type="number"
              min={0}
              max={10000}
              value={settleMs}
              onChange={(e) => setSettleMs(Number(e.target.value))}
              className="telemetry-input font-mono-code w-full px-3 py-2 text-xs"
            />
          </label>
        </div>

        {/* Matrix Options (#5) */}
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)]/60 p-3 text-xs">
          <div className="flex flex-wrap items-center gap-3">
            <span className="font-mono-code text-[11px] uppercase text-[var(--text-muted)]">Matrix:</span>
            {(["desktop", "tablet", "mobile"] as const).map((vp) => (
              <label key={vp} className="flex items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={matrixViewports.includes(vp)}
                  onChange={() => toggleArr(matrixViewports, vp, setMatrixViewports)}
                  className="accent-cyan-500"
                />
                {vp}
              </label>
            ))}
            <span className="text-[var(--text-muted)]">×</span>
            {(["dark", "light"] as const).map((cs) => (
              <label key={cs} className="flex items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={matrixSchemes.includes(cs)}
                  onChange={() => toggleArr(matrixSchemes, cs, setMatrixSchemes)}
                  className="accent-cyan-500"
                />
                {cs}
              </label>
            ))}
          </div>
          <button
            type="button"
            disabled={matrixMutation.isPending || !matrixViewports.length || !matrixSchemes.length}
            onClick={() => matrixMutation.mutate()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-500/40 bg-cyan-500/12 px-3 py-1.5 text-xs font-semibold text-cyan-600 hover:bg-cyan-500/20 dark:text-cyan-300 disabled:opacity-45"
          >
            <Grid2x2 className="h-3.5 w-3.5" />
            {matrixMutation.isPending
              ? "Capturing Matrix..."
              : `Capture Matrix (${matrixViewports.length * matrixSchemes.length})`}
          </button>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3">
          <label className="flex items-center gap-2 text-xs text-[var(--text-secondary)]">
            <input
              type="checkbox"
              checked={fullPage}
              disabled={Boolean(selector.trim())}
              onChange={(e) => setFullPage(e.target.checked)}
              className="accent-cyan-500"
            />
            Capture full scrollable page
          </label>
          <button
            type="submit"
            disabled={captureMutation.isPending}
            className="inline-flex items-center gap-2 rounded-lg bg-cyan-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
          >
            <Camera className="h-4 w-4" />
            {captureMutation.isPending ? "Rendering in Chromium..." : "Capture Screenshot"}
          </button>
        </div>

        {captureMutation.error && <ErrorAlert error={captureMutation.error} title="Screenshot capture failed" />}
        {matrixMutation.error && <ErrorAlert error={matrixMutation.error} title="Matrix capture failed" />}
      </form>

      {/* Matrix Output Grid */}
      {matrixResults.length > 0 && (
        <section className="telemetry-panel space-y-3 p-5">
          <h2 className="text-sm font-semibold">Latest Matrix Capture ({matrixResults.length} shots)</h2>
          <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
            {matrixResults.map((shot, idx) => (
              <div
                key={shot.id ?? idx}
                className="overflow-hidden rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)]"
              >
                <img
                  src={shot.image_url || `data:image/png;base64,${shot.base64_png}`}
                  alt={`${shot.viewport_name} ${shot.color_scheme}`}
                  className="h-44 w-full object-cover object-top"
                />
                <div className="flex items-center justify-between p-2.5 text-xs">
                  <div className="flex gap-1.5">
                    <StatusBadge variant="cyan">{shot.viewport_name}</StatusBadge>
                    <StatusBadge variant="neutral">{shot.color_scheme}</StatusBadge>
                  </div>
                  <span className="font-mono-code text-[11px] text-[var(--text-muted)]">
                    {shot.viewport.width}×{shot.viewport.height}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Active Single Preview */}
      {activeImage && (
        <section className="telemetry-panel space-y-3 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <div className="font-mono-code text-xs font-semibold">{activeImage.title}</div>
              <div className="font-mono-code text-[11px] text-[var(--text-muted)]">{activeImage.meta}</div>
            </div>
            <a
              href={activeImage.src}
              download={activeImage.downloadName}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] px-3 py-1.5 text-xs font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)]"
            >
              <Download className="h-3.5 w-3.5" />
              Download PNG
            </a>
          </div>
          <div className="overflow-auto rounded-lg border border-[var(--border-subtle)] bg-black/30 p-2">
            <img
              src={activeImage.src}
              alt={`Screenshot of ${activeImage.title}`}
              className="mx-auto max-h-[640px] rounded object-contain"
            />
          </div>
        </section>
      )}

      {/* Visual Compare Slider (#9) */}
      {(historyQuery.data?.length || 0) >= 2 && (
        <section className="telemetry-panel space-y-4 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="flex items-center gap-2 text-base font-semibold">
              <Columns2 className="h-4 w-4 text-cyan-400" />
              Before / After Visual Compare Slider
            </h2>
            <div className="flex flex-wrap gap-2 text-xs">
              <select
                value={compareBeforeId}
                onChange={(e) => setCompareBeforeId(e.target.value ? Number(e.target.value) : "")}
                className="telemetry-input px-2.5 py-1.5 text-xs"
              >
                <option value="">Select Before (Left)</option>
                {historyQuery.data?.map((r) => (
                  <option key={r.id} value={r.id}>
                    #{r.id} {r.viewport}/{r.color_scheme} — {r.url}
                  </option>
                ))}
              </select>
              <select
                value={compareAfterId}
                onChange={(e) => setCompareAfterId(e.target.value ? Number(e.target.value) : "")}
                className="telemetry-input px-2.5 py-1.5 text-xs"
              >
                <option value="">Select After (Right)</option>
                {historyQuery.data?.map((r) => (
                  <option key={r.id} value={r.id}>
                    #{r.id} {r.viewport}/{r.color_scheme} — {r.url}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {beforeRec && afterRec && (
            <div className="space-y-2.5">
              <div className="relative mx-auto max-w-4xl overflow-hidden rounded-lg border border-[var(--border-subtle)] bg-black/40">
                <img src={afterRec.image_url} alt="After screenshot" className="block w-full" />
                <img
                  src={beforeRec.image_url}
                  alt="Before screenshot"
                  className="pointer-events-none absolute inset-0 h-full w-full object-cover object-top"
                  style={{ clipPath: `inset(0 ${100 - sliderPos}% 0 0)` }}
                />
                <div
                  className="pointer-events-none absolute inset-y-0 w-0.5 bg-cyan-400 shadow"
                  style={{ left: `${sliderPos}%` }}
                />
              </div>
              <div className="mx-auto flex max-w-4xl items-center gap-3 text-xs">
                <span className="font-mono-code text-[var(--text-muted)]">Before #{beforeRec.id}</span>
                <input
                  type="range"
                  min={0}
                  max={100}
                  value={sliderPos}
                  onChange={(e) => setSliderPos(Number(e.target.value))}
                  aria-label="Comparison split position"
                  className="flex-1 accent-cyan-500"
                />
                <span className="font-mono-code text-[var(--text-muted)]">After #{afterRec.id}</span>
              </div>
            </div>
          )}
        </section>
      )}

      {/* History */}
      <section className="telemetry-panel space-y-3 p-5">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold">Saved Screenshots</h2>
          <span className="font-mono-code text-xs text-[var(--text-muted)]">
            {historyQuery.data?.length ?? 0} saved
          </span>
        </div>

        {historyQuery.data?.length ? (
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {historyQuery.data.map((item) => (
              <div
                key={item.id}
                className="overflow-hidden rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)]"
              >
                <button
                  type="button"
                  onClick={() =>
                    setActiveImage({
                      src: item.image_url,
                      title: item.url,
                      meta: `${item.viewport} • ${item.color_scheme} • HTTP ${item.http_status ?? "n/a"}`,
                      downloadName: `screenshot-${item.id}-${item.viewport}.png`,
                    })
                  }
                  className="block h-36 w-full overflow-hidden bg-black/40"
                >
                  <img
                    src={item.image_url}
                    alt={item.url}
                    loading="lazy"
                    className="h-full w-full object-cover object-top transition hover:scale-[1.02]"
                  />
                </button>
                <div className="space-y-2 p-3 text-xs">
                  <div className="font-mono-code truncate font-medium" title={item.url}>
                    #{item.id} {item.url}
                  </div>
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex gap-1">
                      <StatusBadge variant="cyan">{item.viewport}</StatusBadge>
                      <StatusBadge variant="neutral">{item.color_scheme}</StatusBadge>
                    </div>
                    <button
                      type="button"
                      aria-label="Delete screenshot"
                      onClick={() => deleteMutation.mutate(item.id)}
                      className="rounded p-1 text-rose-400 hover:bg-rose-500/10"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <p className="text-xs text-[var(--text-muted)]">No screenshots captured yet.</p>
        )}
      </section>
    </div>
  );
}
