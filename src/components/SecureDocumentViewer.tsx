import React, { useEffect, useRef, useState } from 'react';
import { ChevronLeft, ChevronRight, Lock, ShieldAlert, X, ZoomIn, ZoomOut } from 'lucide-react';
import * as pdfjsLib from 'pdfjs-dist';
import pdfjsWorker from 'pdfjs-dist/build/pdf.worker.min.mjs?url';
import { apiFetchBytes, apiRequest } from '../api/client';
import type { StudyMaterialItem, ViewerWatermark } from '../types';

pdfjsLib.GlobalWorkerOptions.workerSrc = pdfjsWorker;

interface SecureDocumentViewerProps {
  materialId: string;
  onClose: () => void;
}

/**
 * Hardened in-app PDF viewer:
 * - Fetches bytes strictly from authenticated backend proxy (/api/materials/{id}/stream).
 * - ZERO Google Drive URLs, folder IDs, file IDs, or public links.
 * - Renders directly to <canvas> (no browser PDF toolbar -> no download/print/save buttons).
 * - Bakes diagonal repeating student-specific watermark directly onto canvas pixels.
 * - Disables text selection, right-click context menu, drag, copy/print/save keyboard shortcuts.
 * - Adds visibility-change blur deterrence.
 *
 * NOTE: Standard web browsers cannot guarantee complete prevention of OS screenshots,
 * screen recording, or external camera photography. See docs/ANDROID_FLAG_SECURE.md.
 */
export const SecureDocumentViewer: React.FC<SecureDocumentViewerProps> = ({ materialId, onClose }) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [pdfDoc, setPdfDoc] = useState<pdfjsLib.PDFDocumentProxy | null>(null);
  const [pageNum, setPageNum] = useState(1);
  const [numPages, setNumPages] = useState(0);
  const [scale, setScale] = useState(1.25);
  const [material, setMaterial] = useState<StudyMaterialItem | null>(null);
  const [watermark, setWatermark] = useState<ViewerWatermark | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [windowHidden, setWindowHidden] = useState(false);

  // Load metadata + authenticated PDF bytes
  useEffect(() => {
    let cancelled = false;
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const meta = await apiRequest<{ material: StudyMaterialItem; watermark: ViewerWatermark }>(
          `/materials/${materialId}/viewer-meta`
        );
        if (cancelled) return;
        setMaterial(meta.material);
        setWatermark(meta.watermark);

        const bytes = await apiFetchBytes(`/materials/${materialId}/stream`);
        if (cancelled) return;
        const doc = await pdfjsLib.getDocument({ data: new Uint8Array(bytes) }).promise;
        if (cancelled) return;
        setPdfDoc(doc);
        setNumPages(doc.numPages);
        setPageNum(1);
      } catch (err: any) {
        if (!cancelled) setError(err?.message || 'Unable to open study material.');
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    load();
    return () => {
      cancelled = true;
    };
  }, [materialId]);

  // Render page + bake diagonal student watermark onto canvas pixels
  useEffect(() => {
    if (!pdfDoc || !canvasRef.current || !watermark) return;
    let renderTask: any = null;
    let cancelled = false;

    async function renderPage() {
      const page = await pdfDoc!.getPage(pageNum);
      if (cancelled) return;
      const viewport = page.getViewport({ scale });
      const canvas = canvasRef.current!;
      const ctx = canvas.getContext('2d');
      if (!ctx) return;

      canvas.width = viewport.width;
      canvas.height = viewport.height;

      renderTask = page.render({ canvasContext: ctx, viewport });
      await renderTask.promise;
      if (cancelled) return;

      // Paint semi-transparent diagonal repeating watermark directly onto the rendered canvas
      ctx.save();
      ctx.globalAlpha = 0.16;
      ctx.fillStyle = '#0f2557';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';

      const line1 = watermark!.header;
      const line2 = `${watermark!.student_name} | ${watermark!.student_id}`;
      const line3 = `${watermark!.class_name} - ${watermark!.medium} | ${watermark!.timestamp}`;

      const stepX = 360;
      const stepY = 230;

      for (let y = -canvas.height * 0.2; y < canvas.height * 1.25; y += stepY) {
        for (let x = -canvas.width * 0.2; x < canvas.width * 1.25; x += stepX) {
          ctx.save();
          ctx.translate(x, y);
          ctx.rotate((-32 * Math.PI) / 180);
          ctx.font = 'bold 13px Inter, sans-serif';
          ctx.fillText(line1, 0, -16);
          ctx.font = '600 12px Inter, sans-serif';
          ctx.fillText(line2, 0, 2);
          ctx.font = '500 11px Inter, sans-serif';
          ctx.fillText(line3, 0, 18);
          ctx.restore();
        }
      }
      ctx.restore();
    }

    renderPage().catch(() => {});
    return () => {
      cancelled = true;
      if (renderTask && renderTask.cancel) renderTask.cancel();
    };
  }, [pdfDoc, pageNum, scale, watermark]);

  // Deterrence: disable copy, print, save shortcuts & blur when window loses focus
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const k = e.key.toLowerCase();
      if ((e.ctrlKey || e.metaKey) && ['c', 's', 'p', 'u', 'a'].includes(k)) {
        e.preventDefault();
        e.stopPropagation();
      }
      if (e.key === 'PrintScreen') {
        setWindowHidden(true);
        setTimeout(() => setWindowHidden(false), 1500);
      }
    };
    const onVisChange = () => setWindowHidden(document.hidden);
    const onBlur = () => setWindowHidden(true);
    const onFocus = () => setWindowHidden(false);

    window.addEventListener('keydown', onKeyDown, true);
    document.addEventListener('visibilitychange', onVisChange);
    window.addEventListener('blur', onBlur);
    window.addEventListener('focus', onFocus);
    return () => {
      window.removeEventListener('keydown', onKeyDown, true);
      document.removeEventListener('visibilitychange', onVisChange);
      window.removeEventListener('blur', onBlur);
      window.removeEventListener('focus', onFocus);
    };
  }, []);

  return (
    <div
      className="fixed inset-0 z-50 bg-navy-950/95 flex flex-col protected-viewer"
      onContextMenu={(e) => e.preventDefault()}
      onCopy={(e) => e.preventDefault()}
      onCut={(e) => e.preventDefault()}
      onDragStart={(e) => e.preventDefault()}
    >
      {/* Print blocked fallback */}
      <div className="print-blocked-notice fixed inset-0 bg-white items-center justify-center p-8 text-center">
        <div>
          <h2 className="text-2xl font-bold text-navy-900">Printing Disabled</h2>
          <p className="text-slate-600 mt-2">
            JNANASIRI study materials are protected for online viewing only.
          </p>
        </div>
      </div>

      {/* Viewer Header (NO download, NO print, NO share, NO external link buttons!) */}
      <div className="no-print-viewer h-16 px-4 sm:px-6 bg-navy-900 border-b border-navy-700 text-white flex items-center justify-between gap-4 shrink-0">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <Lock className="w-4 h-4 text-skyLight-400 shrink-0" />
            <h3 className="font-bold text-sm sm:text-base truncate">
              {material?.title || 'Protected Study Material'}
            </h3>
          </div>
          {material && (
            <p className="text-xs text-slate-300 truncate">
              10th Standard &bull; {material.medium} Medium &bull; {material.subject_name}
              {material.chapter_name ? ` • ${material.chapter_name}` : ''}
            </p>
          )}
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <div className="hidden sm:flex items-center gap-1 bg-navy-800 px-2.5 py-1 rounded-lg border border-navy-700 text-xs text-skyLight-100">
            <ShieldAlert className="w-3.5 h-3.5 text-amber-400" />
            View Only • Watermarked
          </div>
          <button
            onClick={onClose}
            className="p-2 rounded-lg bg-white/10 hover:bg-rose-600 text-white transition"
            aria-label="Close viewer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>
      </div>

      {/* Viewer Controls */}
      {!loading && !error && numPages > 0 && (
        <div className="no-print-viewer px-4 py-2 bg-navy-800 border-b border-navy-700 flex items-center justify-center gap-3 text-white text-sm shrink-0">
          <button
            disabled={pageNum <= 1}
            onClick={() => setPageNum((p) => Math.max(1, p - 1))}
            className="p-1.5 rounded bg-white/10 hover:bg-white/20 disabled:opacity-30"
          >
            <ChevronLeft className="w-4 h-4" />
          </button>
          <span className="font-medium min-w-[100px] text-center">
            Page {pageNum} of {numPages}
          </span>
          <button
            disabled={pageNum >= numPages}
            onClick={() => setPageNum((p) => Math.min(numPages, p + 1))}
            className="p-1.5 rounded bg-white/10 hover:bg-white/20 disabled:opacity-30"
          >
            <ChevronRight className="w-4 h-4" />
          </button>
          <div className="w-px h-5 bg-navy-600 mx-1" />
          <button
            onClick={() => setScale((s) => Math.max(0.75, +(s - 0.2).toFixed(2)))}
            className="p-1.5 rounded bg-white/10 hover:bg-white/20"
            title="Zoom out"
          >
            <ZoomOut className="w-4 h-4" />
          </button>
          <span className="text-xs w-12 text-center">{Math.round(scale * 100)}%</span>
          <button
            onClick={() => setScale((s) => Math.min(2.2, +(s + 0.2).toFixed(2)))}
            className="p-1.5 rounded bg-white/10 hover:bg-white/20"
            title="Zoom in"
          >
            <ZoomIn className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* Document Canvas Surface */}
      <div className="no-print-viewer flex-1 overflow-auto p-4 sm:p-8 flex justify-center items-start relative">
        {loading && (
          <div className="mt-24 text-center text-white">
            <div className="w-10 h-10 border-4 border-skyLight-400 border-t-transparent rounded-full animate-spin mx-auto mb-3" />
            <p className="text-sm text-slate-300">Loading protected document securely...</p>
          </div>
        )}

        {error && (
          <div className="mt-16 max-w-md bg-rose-950/80 border border-rose-500/40 text-rose-100 rounded-2xl p-6 text-center">
            <ShieldAlert className="w-10 h-10 text-rose-400 mx-auto mb-3" />
            <h4 className="font-bold text-lg">Access Unavailable</h4>
            <p className="text-sm mt-2 text-rose-200">{error}</p>
            <button
              onClick={onClose}
              className="mt-4 px-4 py-2 rounded-lg bg-white text-navy-900 font-semibold text-sm"
            >
              Back to Materials
            </button>
          </div>
        )}

        {!loading && !error && (
          <div className={`relative shadow-2xl rounded-md overflow-hidden bg-white transition ${windowHidden ? 'blur-xl opacity-30' : ''}`}>
            <canvas ref={canvasRef} className="block max-w-full h-auto" />
            {/* Secondary non-interactive overlay layer so watermark persists clearly */}
            {watermark && (
              <div
                aria-hidden="true"
                className="pointer-events-none absolute inset-0 overflow-hidden select-none"
                style={{
                  backgroundImage: `repeating-linear-gradient(-32deg, rgba(15,37,87,0.03) 0px, rgba(15,37,87,0.03) 1px, transparent 1px, transparent 120px)`,
                }}
              />
            )}
          </div>
        )}
      </div>

      {/* Footer note */}
      <div className="no-print-viewer px-4 py-2 bg-navy-900 border-t border-navy-800 text-center text-[11px] text-slate-400 shrink-0">
        Licensed to <span className="text-white font-semibold">{watermark?.student_name}</span> ({watermark?.student_id}) &bull; Viewing is logged &bull; Do not capture or redistribute.
      </div>
    </div>
  );
};
