import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Cloud,
  FileText,
  FolderOpen,
  FolderTree,
  History,
  RefreshCw,
  Trash2,
  Upload,
  X,
  XCircle,
} from 'lucide-react';
import { apiRequest } from '../api/client';
import { StatusBadge } from './StatusBadge';

interface SubjectOption {
  id: number;
  name: string;
  code: string;
  medium: 'Kannada' | 'English';
}

interface AcademicYearOption {
  id: number;
  name: string;
  is_current: boolean;
}

interface UploadConfig {
  class_grade: number;
  class_name: string;
  max_file_size_mb: number;
  max_bulk_files: number;
  drive_configured: boolean;
  storage_mode: string;
  subjects: SubjectOption[];
  academic_years: AcademicYearOption[];
  categories: string[];
}

type QueueStatus = 'QUEUED' | 'UPLOADING' | 'SUCCESS' | 'DUPLICATE' | 'FAILED' | 'CANCELLED';

interface QueuedPdf {
  localId: string;
  file: File;
  title: string;
  medium: 'Kannada' | 'English';
  subjectId: number | '';
  academicYearId: number | '';
  category: string;
  chapterName: string;
  description: string;
  progress: number;
  status: QueueStatus;
  error?: string;
  note?: string;
  folderPath?: string;
  destination?: string;
}

interface UploadHistoryRow {
  id: number;
  batch_id: string;
  original_filename: string;
  title: string;
  medium: string;
  subject_name: string;
  category: string;
  academic_year?: string | null;
  file_size_bytes?: number | null;
  storage_destination: string;
  folder_path?: string | null;
  upload_status: string;
  error_message?: string | null;
  uploaded_by_name?: string | null;
  created_at: string;
}

interface FolderTreeData {
  root: string;
  class_folder: string;
  mediums: {
    medium: string;
    folder_name: string;
    total_materials: number;
    subjects: { subject_id: number; subject_name: string; folder_name: string; material_count: number }[];
  }[];
}

interface BulkMaterialUploaderProps {
  onUploaded?: () => void;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function readCookie(name: string): string | null {
  const match = document.cookie.match(new RegExp(`(^| )${name}=([^;]+)`));
  return match ? decodeURIComponent(match[2]) : null;
}

function guessSubjectId(
  filename: string,
  medium: 'Kannada' | 'English',
  subjects: SubjectOption[],
  fallbackId: number | ''
): number | '' {
  const lower = filename.toLowerCase();
  const mediumSubjects = subjects.filter((s) => s.medium === medium);
  const rules: [RegExp, string][] = [
    [/social[\s_-]*science|\bsocial\b|\bsoc\b/, 'social science'],
    [/\bmath(s|ematics)?\b|\bmat\b/, 'mathematics'],
    [/\bscience\b|\bsci\b/, 'science'],
    [/\bkannada\b|\bkan\b/, 'kannada'],
    [/\benglish\b|\beng\b/, 'english'],
    [/\bhindi\b|\bhin\b/, 'hindi'],
  ];
  for (const [re, targetName] of rules) {
    if (re.test(lower)) {
      const match = mediumSubjects.find((s) => s.name.toLowerCase() === targetName);
      if (match) return match.id;
    }
  }
  if (fallbackId && mediumSubjects.some((s) => s.id === fallbackId)) return fallbackId;
  return mediumSubjects[0]?.id ?? '';
}

function cleanTitleFromFilename(name: string): string {
  return name
    .replace(/\.pdf$/i, '')
    .replace(/[_-]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

export const BulkMaterialUploader: React.FC<BulkMaterialUploaderProps> = ({ onUploaded }) => {
  const [config, setConfig] = useState<UploadConfig | null>(null);
  const [defaultMedium, setDefaultMedium] = useState<'Kannada' | 'English'>('English');
  const [defaultSubjectId, setDefaultSubjectId] = useState<number | ''>('');
  const [defaultYearId, setDefaultYearId] = useState<number | ''>('');
  const [defaultCategory, setDefaultCategory] = useState<string>('Chapter-wise Notes');

  const [queue, setQueue] = useState<QueuedPdf[]>([]);
  const [dragActive, setDragActive] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [globalError, setGlobalError] = useState<string | null>(null);
  const [folderTree, setFolderTree] = useState<FolderTreeData | null>(null);
  const [history, setHistory] = useState<UploadHistoryRow[]>([]);
  const [showSubTab, setShowSubTab] = useState<'upload' | 'folders' | 'history'>('upload');

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const activeXhrsRef = useRef<Map<string, XMLHttpRequest>>(new Map());
  const cancelledAllRef = useRef(false);

  const loadMeta = useCallback(async () => {
    try {
      const cfg = await apiRequest<UploadConfig>('/materials/upload-config');
      setConfig(cfg);
      const curYear = cfg.academic_years.find((y) => y.is_current) || cfg.academic_years[0];
      if (curYear) setDefaultYearId(curYear.id);
      const firstSubj = cfg.subjects.find((s) => s.medium === 'English') || cfg.subjects[0];
      if (firstSubj) setDefaultSubjectId(firstSubj.id);
    } catch {
      // ignore
    }
    apiRequest<FolderTreeData>('/materials/folder-tree').then(setFolderTree).catch(() => {});
    apiRequest<UploadHistoryRow[]>('/materials/upload-history?limit=30').then(setHistory).catch(() => {});
  }, []);

  useEffect(() => {
    loadMeta();
    return () => {
      activeXhrsRef.current.forEach((xhr) => xhr.abort());
    };
  }, [loadMeta]);

  const mediumSubjects = useMemo(
    () => (config?.subjects || []).filter((s) => s.medium === defaultMedium),
    [config?.subjects, defaultMedium]
  );

  useEffect(() => {
    if (mediumSubjects.length > 0 && !mediumSubjects.some((s) => s.id === defaultSubjectId)) {
      setDefaultSubjectId(mediumSubjects[0].id);
    }
  }, [mediumSubjects, defaultSubjectId]);

  const addFiles = useCallback(
    (incoming: FileList | File[]) => {
      setGlobalError(null);
      if (!config) return;
      const list = Array.from(incoming);
      const maxFiles = config.max_bulk_files;
      const maxBytes = config.max_file_size_mb * 1024 * 1024;
      const rejected: string[] = [];

      setQueue((prev) => {
        const next = [...prev];
        for (const file of list) {
          if (next.length >= maxFiles) {
            rejected.push(`Batch limit reached (${maxFiles} PDFs max). Skipped ${file.name}.`);
            continue;
          }
          const isPdfExt = file.name.toLowerCase().endsWith('.pdf');
          const isPdfMime = !file.type || file.type === 'application/pdf' || file.type === 'application/x-pdf';
          if (!isPdfExt || !isPdfMime) {
            rejected.push(`${file.name}: Only PDF files (.pdf) are allowed.`);
            continue;
          }
          if (file.size === 0) {
            rejected.push(`${file.name}: File is empty.`);
            continue;
          }
          if (file.size > maxBytes) {
            rejected.push(`${file.name}: Exceeds ${config.max_file_size_mb} MB limit.`);
            continue;
          }
          // Skip exact same file already queued in current list
          const alreadyQueued = next.some(
            (q) => q.file.name === file.name && q.file.size === file.size && q.status !== 'FAILED' && q.status !== 'CANCELLED'
          );
          if (alreadyQueued) {
            rejected.push(`${file.name}: Already added to this upload queue.`);
            continue;
          }

          const guessedSubj = guessSubjectId(file.name, defaultMedium, config.subjects, defaultSubjectId);
          next.push({
            localId: `${Date.now()}-${Math.random().toString(36).slice(2, 9)}`,
            file,
            title: cleanTitleFromFilename(file.name),
            medium: defaultMedium,
            subjectId: guessedSubj,
            academicYearId: defaultYearId,
            category: defaultCategory,
            chapterName: '',
            description: '',
            progress: 0,
            status: 'QUEUED',
          });
        }
        return next;
      });

      if (rejected.length > 0) {
        setGlobalError(rejected.join(' '));
      }
    },
    [config, defaultMedium, defaultSubjectId, defaultYearId, defaultCategory]
  );

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      addFiles(e.dataTransfer.files);
    }
  };

  const updateItem = (localId: string, patch: Partial<QueuedPdf>) => {
    setQueue((prev) => prev.map((item) => (item.localId === localId ? { ...item, ...patch } : item)));
  };

  const removeItem = (localId: string) => {
    const active = activeXhrsRef.current.get(localId);
    if (active) {
      active.abort();
      activeXhrsRef.current.delete(localId);
    }
    setQueue((prev) => prev.filter((item) => item.localId !== localId));
  };

  const uploadSingleItem = (item: QueuedPdf, batchId: string): Promise<void> => {
    return new Promise((resolve) => {
      if (cancelledAllRef.current) {
        updateItem(item.localId, { status: 'CANCELLED', progress: 0 });
        resolve();
        return;
      }

      if (!item.subjectId) {
        updateItem(item.localId, { status: 'FAILED', error: 'Please select a subject before uploading.' });
        resolve();
        return;
      }

      const fd = new FormData();
      fd.append('files', item.file);
      fd.append('batch_id', batchId);
      fd.append(
        'metadata_json',
        JSON.stringify([
          {
            title: item.title || cleanTitleFromFilename(item.file.name),
            medium: item.medium,
            subject_id: Number(item.subjectId),
            academic_year_id: item.academicYearId ? Number(item.academicYearId) : null,
            category: item.category,
            chapter_name: item.chapterName,
            description: item.description,
            is_published: true,
          },
        ])
      );

      const xhr = new XMLHttpRequest();
      activeXhrsRef.current.set(item.localId, xhr);
      updateItem(item.localId, { status: 'UPLOADING', progress: 2, error: undefined, note: undefined });

      xhr.open('POST', '/api/materials/bulk-upload', true);
      xhr.withCredentials = true;
      const csrf = readCookie('jnanasiri_csrf');
      if (csrf) xhr.setRequestHeader('X-CSRF-Token', csrf);

      xhr.upload.onprogress = (ev) => {
        if (ev.lengthComputable) {
          const pct = Math.min(95, Math.round((ev.loaded / ev.total) * 100));
          updateItem(item.localId, { progress: pct });
        }
      };

      xhr.onload = () => {
        activeXhrsRef.current.delete(item.localId);
        try {
          const body = JSON.parse(xhr.responseText);
          if (xhr.status >= 200 && xhr.status < 300 && body.results?.[0]) {
            const r = body.results[0];
            if (r.status === 'SUCCESS') {
              updateItem(item.localId, {
                status: 'SUCCESS',
                progress: 100,
                folderPath: r.folder_path,
                destination: r.storage_destination,
                note: r.note || undefined,
              });
            } else if (r.status === 'DUPLICATE') {
              updateItem(item.localId, { status: 'DUPLICATE', progress: 100, error: r.error });
            } else {
              updateItem(item.localId, { status: 'FAILED', progress: 0, error: r.error || 'Upload failed.' });
            }
          } else {
            updateItem(item.localId, {
              status: 'FAILED',
              progress: 0,
              error: body.detail || `Server error (${xhr.status})`,
            });
          }
        } catch {
          updateItem(item.localId, { status: 'FAILED', progress: 0, error: `Upload failed (${xhr.status})` });
        }
        resolve();
      };

      xhr.onerror = () => {
        activeXhrsRef.current.delete(item.localId);
        updateItem(item.localId, { status: 'FAILED', progress: 0, error: 'Network error while uploading PDF.' });
        resolve();
      };

      xhr.onabort = () => {
        activeXhrsRef.current.delete(item.localId);
        updateItem(item.localId, { status: 'CANCELLED', progress: 0, error: 'Upload cancelled.' });
        resolve();
      };

      xhr.send(fd);
    });
  };

  const runUpload = async (onlyRetryFailed = false) => {
    const targets = queue.filter((q) =>
      onlyRetryFailed ? q.status === 'FAILED' || q.status === 'CANCELLED' : q.status === 'QUEUED' || q.status === 'FAILED' || q.status === 'CANCELLED'
    );
    if (targets.length === 0) return;

    cancelledAllRef.current = false;
    setUploading(true);
    setGlobalError(null);
    const batchId = `batch-${Date.now()}`;

    // Upload up to 2 files at a time for smooth progress bars and reliable DB commits
    const concurrency = 2;
    let index = 0;
    const workers = Array.from({ length: Math.min(concurrency, targets.length) }, async () => {
      while (index < targets.length && !cancelledAllRef.current) {
        const current = targets[index++];
        await uploadSingleItem(current, batchId);
      }
    });
    await Promise.all(workers);

    setUploading(false);
    loadMeta();
    onUploaded?.();
  };

  const cancelAll = () => {
    cancelledAllRef.current = true;
    activeXhrsRef.current.forEach((xhr) => xhr.abort());
    activeXhrsRef.current.clear();
    setUploading(false);
  };

  const cancelOne = (localId: string) => {
    const xhr = activeXhrsRef.current.get(localId);
    if (xhr) xhr.abort();
  };

  const retryOne = async (item: QueuedPdf) => {
    cancelledAllRef.current = false;
    setUploading(true);
    await uploadSingleItem(item, `retry-${Date.now()}`);
    setUploading(false);
    loadMeta();
    onUploaded?.();
  };

  const totalProgress = useMemo(() => {
    if (queue.length === 0) return 0;
    const sum = queue.reduce((acc, q) => acc + q.progress, 0);
    return Math.round(sum / queue.length);
  }, [queue]);

  const successItems = queue.filter((q) => q.status === 'SUCCESS');
  const failedItems = queue.filter((q) => q.status === 'FAILED' || q.status === 'DUPLICATE' || q.status === 'CANCELLED');
  const pendingCount = queue.filter((q) => q.status === 'QUEUED').length;

  return (
    <div className="space-y-5">
      {/* Header & Sub-navigation */}
      <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-lg font-extrabold text-navy-900 flex items-center gap-2">
            <Upload className="w-5 h-5 text-royal-600" />
            Bulk Study Material PDF Upload (10th Standard Only)
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Drag &amp; drop multiple subject-wise PDFs &bull; Auto-organized by Medium &amp; Subject &bull;{' '}
            {config?.drive_configured ? (
              <span className="text-emerald-700 font-semibold inline-flex items-center gap-1">
                <Cloud className="w-3.5 h-3.5" /> Private Google Drive Active
              </span>
            ) : (
              <span className="text-amber-700 font-semibold">Private Server Storage (Drive credentials not configured yet)</span>
            )}
          </p>
        </div>

        <div className="flex items-center gap-1.5 bg-slate-100 p-1 rounded-xl">
          {[
            { key: 'upload', label: 'Bulk Upload', icon: <Upload className="w-3.5 h-3.5" /> },
            { key: 'folders', label: 'Folder Tree', icon: <FolderTree className="w-3.5 h-3.5" /> },
            { key: 'history', label: 'Upload History', icon: <History className="w-3.5 h-3.5" /> },
          ].map((tab) => (
            <button
              key={tab.key}
              type="button"
              onClick={() => setShowSubTab(tab.key as any)}
              className={`px-3 py-1.5 rounded-lg text-xs font-bold flex items-center gap-1.5 transition ${
                showSubTab === tab.key ? 'bg-white text-navy-900 shadow-sm' : 'text-slate-600 hover:text-navy-900'
              }`}
            >
              {tab.icon}
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      {showSubTab === 'upload' && (
        <>
          {/* Defaults Toolbar */}
          <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
            <div>
              <label className="block text-[11px] font-bold uppercase text-slate-500 mb-1">Class</label>
              <div className="px-3 py-2 rounded-xl bg-navy-50 border border-navy-100 text-navy-900 font-bold text-sm">
                10th Standard Only
              </div>
            </div>
            <div>
              <label className="block text-[11px] font-bold uppercase text-slate-500 mb-1">Default Medium</label>
              <select
                value={defaultMedium}
                onChange={(e) => setDefaultMedium(e.target.value as 'Kannada' | 'English')}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 bg-white text-sm"
              >
                <option value="Kannada">Kannada Medium</option>
                <option value="English">English Medium</option>
              </select>
            </div>
            <div>
              <label className="block text-[11px] font-bold uppercase text-slate-500 mb-1">Default Subject</label>
              <select
                value={defaultSubjectId}
                onChange={(e) => setDefaultSubjectId(Number(e.target.value))}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 bg-white text-sm"
              >
                {mediumSubjects.map((s) => (
                  <option key={s.id} value={s.id}>{s.name}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-[11px] font-bold uppercase text-slate-500 mb-1">Academic Year</label>
              <select
                value={defaultYearId}
                onChange={(e) => setDefaultYearId(Number(e.target.value))}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 bg-white text-sm"
              >
                {(config?.academic_years || []).map((y) => (
                  <option key={y.id} value={y.id}>
                    {y.name} {y.is_current ? '(Current)' : ''}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-[11px] font-bold uppercase text-slate-500 mb-1">Default Category</label>
              <select
                value={defaultCategory}
                onChange={(e) => setDefaultCategory(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 bg-white text-sm"
              >
                {(config?.categories || ['Chapter-wise Notes', 'Mathematics Formula', 'Model Question Papers', 'Previous Year Question Papers']).map((cat) => (
                  <option key={cat} value={cat}>{cat}</option>
                ))}
              </select>
            </div>
          </div>

          {/* Large Drag & Drop Zone */}
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragActive(true);
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={handleDrop}
            onClick={() => fileInputRef.current?.click()}
            className={`cursor-pointer rounded-3xl border-2 border-dashed p-10 text-center transition ${
              dragActive
                ? 'border-royal-600 bg-royal-50 scale-[1.01]'
                : 'border-slate-300 bg-white hover:border-royal-400 hover:bg-royal-50/40'
            }`}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept="application/pdf,.pdf"
              multiple
              className="hidden"
              onChange={(e) => {
                if (e.target.files) addFiles(e.target.files);
                e.target.value = '';
              }}
            />
            <div className="w-16 h-16 rounded-2xl bg-gradient-to-br from-royal-600 to-accentPurple-600 text-white flex items-center justify-center mx-auto mb-4 shadow-lg">
              <Upload className="w-8 h-8" />
            </div>
            <h3 className="text-lg font-extrabold text-navy-900">
              Drag &amp; Drop multiple PDF files here
            </h3>
            <p className="text-sm text-slate-600 mt-1">
              or click to <span className="text-royal-700 font-bold underline">Browse Files</span> from your computer
            </p>
            <p className="text-xs text-slate-400 mt-2">
              PDF only &bull; Up to {config?.max_bulk_files ?? 20} files per batch &bull; Max {config?.max_file_size_mb ?? 25} MB each &bull; Subject auto-detected from filename
            </p>
          </div>

          {globalError && (
            <div className="p-4 rounded-xl bg-amber-50 border border-amber-200 text-amber-900 text-xs flex items-start gap-2">
              <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
              <span>{globalError}</span>
            </div>
          )}

          {/* Success / Failure Separate Summary Banners */}
          {successItems.length > 0 && (
            <div className="p-4 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-900 text-sm">
              <div className="font-bold flex items-center gap-2">
                <CheckCircle2 className="w-5 h-5 text-emerald-600" />
                {successItems.length} PDF file(s) uploaded and organized successfully!
              </div>
              <ul className="mt-1.5 text-xs text-emerald-800 space-y-0.5 pl-7 list-disc">
                {successItems.map((s) => (
                  <li key={s.localId}>
                    <strong>{s.file.name}</strong> → {s.folderPath} ({s.destination})
                    {s.note && <span className="text-amber-700"> — {s.note}</span>}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {failedItems.length > 0 && (
            <div className="p-4 rounded-xl bg-rose-50 border border-rose-200 text-rose-900 text-sm">
              <div className="font-bold flex items-center gap-2">
                <XCircle className="w-5 h-5 text-rose-600" />
                {failedItems.length} file(s) failed, skipped, or cancelled
              </div>
              <ul className="mt-1.5 text-xs text-rose-800 space-y-0.5 pl-7 list-disc">
                {failedItems.map((f) => (
                  <li key={f.localId}>
                    <strong>{f.file.name}</strong> ({f.status}): {f.error || 'Could not upload.'}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* Selected Files Preview & Bulk Controls */}
          {queue.length > 0 && (
            <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
              <div className="p-5 border-b border-slate-200 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <h3 className="font-bold text-navy-900">
                      Selected Files ({queue.length})
                    </h3>
                    <p className="text-xs text-slate-500">
                      Assign subject, medium, title &amp; category individually before clicking Upload All.
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {uploading ? (
                      <button
                        type="button"
                        onClick={cancelAll}
                        className="px-4 py-2 rounded-xl bg-rose-600 hover:bg-rose-700 text-white text-xs font-bold inline-flex items-center gap-1.5"
                      >
                        <X className="w-4 h-4" /> Cancel All
                      </button>
                    ) : (
                      <>
                        {failedItems.length > 0 && (
                          <button
                            type="button"
                            onClick={() => runUpload(true)}
                            className="px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-600 text-white text-xs font-bold inline-flex items-center gap-1.5"
                          >
                            <RefreshCw className="w-3.5 h-3.5" /> Retry Failed
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => setQueue((prev) => prev.filter((q) => q.status !== 'SUCCESS'))}
                          className="px-3 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-semibold"
                        >
                          Clear Finished
                        </button>
                        <button
                          type="button"
                          disabled={pendingCount === 0 && failedItems.length === 0}
                          onClick={() => runUpload(false)}
                          className="px-5 py-2 rounded-xl bg-gradient-to-r from-royal-600 to-accentPurple-600 hover:from-royal-700 hover:to-accentPurple-700 text-white text-xs font-bold inline-flex items-center gap-1.5 shadow disabled:opacity-50"
                        >
                          <Upload className="w-4 h-4" /> Upload All ({pendingCount + failedItems.length})
                        </button>
                      </>
                    )}
                  </div>
                </div>

                {/* Total Progress Bar */}
                <div>
                  <div className="flex justify-between text-[11px] font-semibold text-slate-600 mb-1">
                    <span>Total Upload Progress</span>
                    <span>{totalProgress}%</span>
                  </div>
                  <div className="w-full h-2.5 bg-slate-100 rounded-full overflow-hidden">
                    <div
                      className="h-full bg-gradient-to-r from-royal-600 to-emerald-500 transition-all duration-300"
                      style={{ width: `${totalProgress}%` }}
                    />
                  </div>
                </div>
              </div>

              <div className="divide-y divide-slate-100">
                {queue.map((item) => {
                  const itemSubjects = (config?.subjects || []).filter((s) => s.medium === item.medium);
                  const locked = item.status === 'UPLOADING' || item.status === 'SUCCESS';
                  return (
                    <div key={item.localId} className="p-4 sm:p-5 space-y-3">
                      <div className="flex items-start justify-between gap-3">
                        <div className="flex items-center gap-3 min-w-0">
                          <div className="w-10 h-10 rounded-xl bg-royal-50 text-royal-700 flex items-center justify-center shrink-0">
                            <FileText className="w-5 h-5" />
                          </div>
                          <div className="min-w-0">
                            <div className="font-bold text-sm text-navy-900 truncate">{item.file.name}</div>
                            <div className="text-xs text-slate-500">{formatBytes(item.file.size)}</div>
                          </div>
                        </div>

                        <div className="flex items-center gap-2 shrink-0">
                          <StatusBadge status={item.status} />
                          {item.status === 'UPLOADING' && (
                            <button
                              type="button"
                              onClick={() => cancelOne(item.localId)}
                              className="px-2.5 py-1 rounded-lg bg-rose-100 text-rose-700 text-xs font-bold"
                            >
                              Cancel
                            </button>
                          )}
                          {(item.status === 'FAILED' || item.status === 'CANCELLED') && (
                            <button
                              type="button"
                              onClick={() => retryOne(item)}
                              className="px-2.5 py-1 rounded-lg bg-amber-100 text-amber-800 text-xs font-bold inline-flex items-center gap-1"
                            >
                              <RefreshCw className="w-3 h-3" /> Retry
                            </button>
                          )}
                          {item.status !== 'UPLOADING' && (
                            <button
                              type="button"
                              onClick={() => removeItem(item.localId)}
                              className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50"
                              title="Remove file"
                            >
                              <Trash2 className="w-4 h-4" />
                            </button>
                          )}
                        </div>
                      </div>

                      {/* Per-file Metadata Fields */}
                      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-2.5">
                        <input
                          disabled={locked}
                          placeholder="Material Title *"
                          value={item.title}
                          onChange={(e) => updateItem(item.localId, { title: e.target.value })}
                          className="lg:col-span-2 px-3 py-1.5 rounded-lg border border-slate-300 text-xs disabled:bg-slate-50"
                        />
                        <select
                          disabled={locked}
                          value={item.medium}
                          onChange={(e) => {
                            const nextMed = e.target.value as 'Kannada' | 'English';
                            const nextSubj = guessSubjectId(item.file.name, nextMed, config?.subjects || [], '');
                            updateItem(item.localId, { medium: nextMed, subjectId: nextSubj });
                          }}
                          className="px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-xs disabled:bg-slate-50"
                        >
                          <option value="Kannada">Kannada Medium</option>
                          <option value="English">English Medium</option>
                        </select>
                        <select
                          disabled={locked}
                          value={item.subjectId}
                          onChange={(e) => updateItem(item.localId, { subjectId: Number(e.target.value) })}
                          className="px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-xs disabled:bg-slate-50"
                        >
                          {itemSubjects.map((s) => (
                            <option key={s.id} value={s.id}>{s.name}</option>
                          ))}
                        </select>
                        <select
                          disabled={locked}
                          value={item.category}
                          onChange={(e) => updateItem(item.localId, { category: e.target.value })}
                          className="px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-xs disabled:bg-slate-50"
                        >
                          {(config?.categories || ['Chapter-wise Notes', 'Mathematics Formula', 'Model Question Papers', 'Previous Year Question Papers']).map((cat) => (
                            <option key={cat} value={cat}>{cat}</option>
                          ))}
                        </select>
                        <input
                          disabled={locked}
                          placeholder="Chapter (optional)"
                          value={item.chapterName}
                          onChange={(e) => updateItem(item.localId, { chapterName: e.target.value })}
                          className="px-3 py-1.5 rounded-lg border border-slate-300 text-xs disabled:bg-slate-50"
                        />
                        <input
                          disabled={locked}
                          placeholder="Description (optional)"
                          value={item.description}
                          onChange={(e) => updateItem(item.localId, { description: e.target.value })}
                          className="sm:col-span-2 lg:col-span-6 px-3 py-1.5 rounded-lg border border-slate-200 text-xs disabled:bg-slate-50"
                        />
                      </div>

                      {/* Per-file Progress Bar */}
                      {(item.status === 'UPLOADING' || item.status === 'SUCCESS') && (
                        <div className="w-full h-1.5 bg-slate-100 rounded-full overflow-hidden">
                          <div
                            className={`h-full transition-all duration-200 ${
                              item.status === 'SUCCESS' ? 'bg-emerald-500' : 'bg-royal-600'
                            }`}
                            style={{ width: `${item.progress}%` }}
                          />
                        </div>
                      )}

                      {item.error && <p className="text-xs text-rose-600 font-medium">{item.error}</p>}
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </>
      )}

      {/* Organized Folder Tree View */}
      {showSubTab === 'folders' && folderTree && (
        <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm space-y-5">
          <div className="flex items-center gap-2 font-bold text-navy-900">
            <FolderOpen className="w-5 h-5 text-royal-600" />
            {folderTree.root} / {folderTree.class_folder}
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            {folderTree.mediums.map((m) => (
              <div key={m.medium} className="rounded-2xl border border-slate-200 p-5 bg-slate-50/70">
                <div className="flex items-center justify-between mb-3">
                  <span className="font-extrabold text-sm text-navy-900">{m.folder_name}</span>
                  <span className="px-2.5 py-0.5 rounded-full bg-royal-100 text-royal-800 text-xs font-bold">
                    {m.total_materials} PDFs
                  </span>
                </div>
                <div className="space-y-2">
                  {m.subjects.map((s) => (
                    <div
                      key={s.subject_id}
                      className="flex items-center justify-between px-3 py-2 rounded-xl bg-white border border-slate-200 text-sm"
                    >
                      <span className="flex items-center gap-2 font-medium text-slate-800">
                        <FolderOpen className="w-4 h-4 text-accentPurple-600" />
                        {s.folder_name}
                      </span>
                      <span className="text-xs font-bold text-slate-500">{s.material_count}</span>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Upload History Table */}
      {showSubTab === 'history' && (
        <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="px-6 py-4 border-b border-slate-200 font-bold text-navy-900">
            Bulk Upload History
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="bg-slate-50 uppercase text-slate-600">
                <tr>
                  <th className="text-left px-4 py-3">Date</th>
                  <th className="text-left px-4 py-3">File Name / Title</th>
                  <th className="text-left px-4 py-3">Medium / Subject</th>
                  <th className="text-left px-4 py-3">Size</th>
                  <th className="text-left px-4 py-3">Destination</th>
                  <th className="text-left px-4 py-3">Status</th>
                  <th className="text-left px-4 py-3">Uploaded By</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {history.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="px-4 py-8 text-center text-slate-500">
                      No upload history recorded yet.
                    </td>
                  </tr>
                ) : (
                  history.map((h) => (
                    <tr key={h.id}>
                      <td className="px-4 py-2.5 whitespace-nowrap">{new Date(h.created_at).toLocaleString()}</td>
                      <td className="px-4 py-2.5">
                        <div className="font-semibold text-navy-900">{h.title}</div>
                        <div className="text-slate-500">{h.original_filename}</div>
                        {h.error_message && <div className="text-rose-600 mt-0.5">{h.error_message}</div>}
                      </td>
                      <td className="px-4 py-2.5">{h.medium} / {h.subject_name}</td>
                      <td className="px-4 py-2.5">{h.file_size_bytes ? formatBytes(h.file_size_bytes) : '-'}</td>
                      <td className="px-4 py-2.5 font-semibold">{h.storage_destination}</td>
                      <td className="px-4 py-2.5"><StatusBadge status={h.upload_status} /></td>
                      <td className="px-4 py-2.5">{h.uploaded_by_name || '-'}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
