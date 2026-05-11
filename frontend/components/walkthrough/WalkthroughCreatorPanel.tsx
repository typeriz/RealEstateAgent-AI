'use client';

import {
  ArrowsClockwise,
  CheckCircle,
  CloudArrowUp,
  CopySimple,
  FilmSlate,
  LinkSimple,
  PaperPlaneTilt,
  Play,
  Record,
  Sparkle,
  StopCircle,
  VideoCamera,
  WarningCircle,
  X,
} from '@phosphor-icons/react';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

import { downloadBlobFile, fetchJson, sendFormData, sendJson } from '@/lib/api';
import type {
  PropertyWalkthrough,
  WalkthroughConfig,
  WalkthroughListResponse,
  WalkthroughMarketingCopyResponse,
  WalkthroughShareResponse,
  WalkthroughViewerResponse,
} from '@/types/walkthroughs';

import GaussianSplatViewer from './GaussianSplatViewer';
import styles from './WalkthroughCreatorPanel.module.css';

const ACCEPTED_VIDEO_EXTENSIONS = ['.mp4', '.webm', '.mov'];
const ACCEPTED_VIDEO_MIME = ['video/mp4', 'video/webm', 'video/quicktime', 'video/mov'];
const TERMINAL_STATES = new Set(['ready', 'failed', 'processor_not_configured', 'ffmpeg_missing', 'colmap_missing', 'opensplat_missing']);

type WalkthroughCreatorPanelProps = {
  listingId?: number | null;
  leadId?: number | null;
  propertyAddress?: string | null;
  title?: string;
  compact?: boolean;
};

function formatTimer(seconds: number) {
  const minutes = Math.floor(seconds / 60).toString().padStart(2, '0');
  const remainder = Math.floor(seconds % 60).toString().padStart(2, '0');
  return `${minutes}:${remainder}`;
}

function hasVideoExtension(file: File) {
  const name = file.name.toLowerCase();
  return ACCEPTED_VIDEO_EXTENSIONS.some((extension) => name.endsWith(extension));
}

function validateVideoFile(file: File, config?: WalkthroughConfig | null) {
  if (!hasVideoExtension(file) && !ACCEPTED_VIDEO_MIME.includes(file.type)) {
    return 'Upload an MP4, WebM, or MOV walkthrough video.';
  }
  const maxMb = config?.max_video_size_mb ?? 250;
  if (file.size > maxMb * 1024 * 1024) {
    return `Walkthrough videos must be ${maxMb} MB or smaller.`;
  }
  return null;
}

function statusLabel(status: string) {
  return status.replace(/_/g, ' ');
}

function numericMetric(value: unknown) {
  if (typeof value === 'number' && Number.isFinite(value)) return value;
  if (typeof value === 'string' && value.trim() !== '' && Number.isFinite(Number(value))) return Number(value);
  return null;
}

function formatBytes(value: unknown) {
  const bytes = numericMetric(value);
  if (!bytes || bytes <= 0) return null;
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  if (bytes >= 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${bytes} B`;
}

function formatSeconds(value: unknown) {
  const seconds = numericMetric(value);
  if (!seconds || seconds <= 0) return null;
  if (seconds >= 60) return `${Math.floor(seconds / 60)}m ${Math.round(seconds % 60)}s`;
  return `${Math.round(seconds)}s`;
}

function statusMessage(walkthrough: PropertyWalkthrough | null) {
  if (!walkthrough) return 'Record or upload a walkthrough video to begin.';
  if (walkthrough.status === 'processor_not_configured') {
    const detail = walkthrough.processing_job?.error_message || 'Upload an existing splat asset or configure processing.';
    return `Processor not configured. The video was saved. ${detail}`;
  }
  if (walkthrough.status === 'ffmpeg_missing') return 'ffmpeg is missing, so frames could not be extracted. The saved video remains available.';
  if (walkthrough.status === 'colmap_missing') return 'COLMAP is missing, so local reconstruction cannot run yet. Frames are saved when extraction completed.';
  if (walkthrough.status === 'opensplat_missing') return 'OpenSplat is missing, so splat generation cannot run yet. Upload an existing splat or install OpenSplat.';
  if (walkthrough.status === 'ready') return '3D walkthrough ready for listing, email, and social workflows.';
  if (walkthrough.status === 'failed') return walkthrough.processing_job?.error_message || 'Processing failed. The saved video remains available.';
  if (walkthrough.status === 'frames_extracted') return 'Frames extracted. Waiting for a configured Gaussian Splat processor.';
  if (walkthrough.status === 'colmap_running') return 'Running COLMAP reconstruction from extracted walkthrough frames.';
  if (walkthrough.status === 'colmap_complete') return 'COLMAP reconstruction complete. Preparing the Gaussian Splat processor.';
  if (walkthrough.status === 'splat_training') return 'Training the local Gaussian Splat asset with the configured processor.';
  if (walkthrough.status === 'splat_generated') return 'Splat asset generated. Registering the managed viewer asset.';
  if (walkthrough.status === 'processing') return 'Processing walkthrough frames and reconstruction inputs.';
  if (walkthrough.status === 'queued') return 'Processing job queued.';
  if (walkthrough.status === 'uploaded') return 'Video was saved. Submit for processing when ready.';
  return 'Draft ready for video capture.';
}

function qualityLabel(value?: string | null) {
  if (!value || value === 'unknown') return 'Unknown';
  return value.charAt(0).toUpperCase() + value.slice(1);
}

export default function WalkthroughCreatorPanel({
  listingId,
  leadId,
  propertyAddress,
  title = 'Create 3D walkthrough',
  compact = false,
}: WalkthroughCreatorPanelProps) {
  const [config, setConfig] = useState<WalkthroughConfig | null>(null);
  const [walkthroughs, setWalkthroughs] = useState<PropertyWalkthrough[]>([]);
  const [activeWalkthrough, setActiveWalkthrough] = useState<PropertyWalkthrough | null>(null);
  const [selectedVideo, setSelectedVideo] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [viewer, setViewer] = useState<WalkthroughViewerResponse | null>(null);
  const [marketingCopy, setMarketingCopy] = useState<WalkthroughMarketingCopyResponse | null>(null);
  const [shareUrl, setShareUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [recording, setRecording] = useState(false);
  const [recordingSeconds, setRecordingSeconds] = useState(0);
  const [mediaSupported, setMediaSupported] = useState(true);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<BlobPart[]>([]);
  const uploadInputRef = useRef<HTMLInputElement | null>(null);
  const splatInputRef = useRef<HTMLInputElement | null>(null);

  const activeVideoAsset = useMemo(
    () => activeWalkthrough?.assets.find((asset) => asset.asset_type === 'video') ?? null,
    [activeWalkthrough],
  );

  const activeSplatAsset = useMemo(
    () => activeWalkthrough?.assets.find((asset) => asset.asset_type === 'gaussian_splat') ?? null,
    [activeWalkthrough],
  );

  const processingSummary = useMemo(() => {
    const job = activeWalkthrough?.processing_job;
    if (!job) return [];
    const metrics = job.metrics ?? {};
    const items: Array<{ label: string; value: string; tone?: 'warn' | 'good' }> = [];
    const frames = numericMetric(metrics.extracted_frame_count ?? job.frame_count);
    if (frames !== null) items.push({ label: 'Frames extracted', value: String(frames) });
    const duration = formatSeconds(metrics.source_video_duration_seconds);
    if (duration) items.push({ label: 'Video length', value: duration });
    const registeredImages = numericMetric(metrics.colmap_registered_images);
    if (registeredImages !== null) items.push({ label: 'Images registered', value: String(registeredImages) });
    const sparsePoints = numericMetric(metrics.colmap_sparse_points);
    if (sparsePoints !== null) items.push({ label: 'Sparse points', value: sparsePoints.toLocaleString() });
    const outputSize = formatBytes(metrics.splat_output_size_bytes);
    if (outputSize) items.push({ label: 'Output asset', value: `${String(metrics.viewer_asset_format || 'splat').toUpperCase()} · ${outputSize}` });
    const processingTime = formatSeconds(metrics.processing_duration_seconds);
    if (processingTime) items.push({ label: 'Processing time', value: processingTime });
    items.push({
      label: 'Quality estimate',
      value: qualityLabel(job.quality_estimate),
      tone: job.quality_estimate === 'good' ? 'good' : job.quality_estimate && job.quality_estimate !== 'unknown' ? 'warn' : undefined,
    });
    return items;
  }, [activeWalkthrough]);

  const loadWalkthroughs = useCallback(async () => {
    const params = new URLSearchParams();
    if (listingId) params.set('listing_id', String(listingId));
    if (leadId) params.set('lead_id', String(leadId));
    params.set('limit', '8');
    const [configPayload, listPayload] = await Promise.all([
      fetchJson<WalkthroughConfig>('/walkthroughs/config'),
      fetchJson<WalkthroughListResponse>(`/walkthroughs?${params.toString()}`),
    ]);
    setConfig(configPayload);
    setWalkthroughs(listPayload.items);
    if (!activeWalkthrough && listPayload.items.length > 0) {
      setActiveWalkthrough(listPayload.items[0]);
    }
  }, [activeWalkthrough, leadId, listingId]);

  useEffect(() => {
    loadWalkthroughs().catch((loadError: Error) => setError(loadError.message));
  }, [loadWalkthroughs]);

  useEffect(() => {
    if (!activeWalkthrough || TERMINAL_STATES.has(activeWalkthrough.status)) return undefined;
    const handle = window.setInterval(async () => {
      try {
        const latest = await fetchJson<PropertyWalkthrough>(`/walkthroughs/${activeWalkthrough.id}`);
        setActiveWalkthrough(latest);
      } catch {
        window.clearInterval(handle);
      }
    }, 3000);
    return () => window.clearInterval(handle);
  }, [activeWalkthrough]);

  useEffect(() => {
    if (!selectedVideo) {
      setPreviewUrl(null);
      return undefined;
    }
    if (!window.URL?.createObjectURL) return undefined;
    const url = window.URL.createObjectURL(selectedVideo);
    setPreviewUrl(url);
    return () => window.URL.revokeObjectURL(url);
  }, [selectedVideo]);

  useEffect(() => {
    if (typeof window === 'undefined') return;
    setMediaSupported(
      typeof navigator.mediaDevices?.getUserMedia === 'function'
      && typeof window.MediaRecorder !== 'undefined',
    );
  }, []);

  useEffect(() => {
    if (!recording) return undefined;
    const timer = window.setInterval(() => setRecordingSeconds((current) => current + 1), 1000);
    return () => window.clearInterval(timer);
  }, [recording]);

  function stopTracks() {
    mediaStreamRef.current?.getTracks().forEach((track) => track.stop());
    mediaStreamRef.current = null;
  }

  async function ensureWalkthrough() {
    if (activeWalkthrough) return activeWalkthrough;
    const payload = await sendJson<PropertyWalkthrough>('/walkthroughs', {
      title: propertyAddress ? `${propertyAddress} walkthrough` : 'Property walkthrough',
      property_address: propertyAddress || null,
      listing_id: listingId || null,
      lead_id: leadId || null,
    });
    setActiveWalkthrough(payload);
    setWalkthroughs((items) => [payload, ...items]);
    return payload;
  }

  function selectVideo(file: File | null) {
    setViewer(null);
    setMarketingCopy(null);
    setShareUrl(null);
    if (!file) {
      setSelectedVideo(null);
      setError(null);
      return;
    }
    const validation = validateVideoFile(file, config);
    if (validation) {
      setSelectedVideo(null);
      setError(validation);
      return;
    }
    setError(null);
    setSelectedVideo(file);
  }

  async function submitVideoForProcessing() {
    if (!selectedVideo) {
      setError('Record or upload a walkthrough video first.');
      return;
    }
    setBusy('processing');
    setError(null);
    try {
      const walkthrough = await ensureWalkthrough();
      const formData = new FormData();
      formData.append('video', selectedVideo);
      const uploaded = await sendFormData<PropertyWalkthrough>(`/walkthroughs/${walkthrough.id}/video`, formData);
      setActiveWalkthrough(uploaded);
      const processed = await fetchJson<PropertyWalkthrough>(`/walkthroughs/${walkthrough.id}/process`, { method: 'POST' });
      setActiveWalkthrough(processed);
      setWalkthroughs((items) => [processed, ...items.filter((item) => item.id !== processed.id)]);
    } catch (submitError) {
      setError(submitError instanceof Error ? submitError.message : 'Walkthrough upload failed.');
    } finally {
      setBusy(null);
    }
  }

  async function startRecording() {
    if (!mediaSupported) {
      setError('This browser does not support MediaRecorder video capture.');
      return;
    }
    setError(null);
    setRecordingSeconds(0);
    try {
      let stream: MediaStream;
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: { ideal: 'environment' } },
          audio: true,
        });
      } catch {
        stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: { ideal: 'environment' } },
          audio: false,
        });
      }
      mediaStreamRef.current = stream;
      chunksRef.current = [];
      const mimeType = MediaRecorder.isTypeSupported('video/webm;codecs=vp9') ? 'video/webm;codecs=vp9' : 'video/webm';
      const recorder = new MediaRecorder(stream, { mimeType });
      mediaRecorderRef.current = recorder;
      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) chunksRef.current.push(event.data);
      };
      recorder.onstop = () => {
        const blob = new Blob(chunksRef.current, { type: 'video/webm' });
        selectVideo(new File([blob], `walkthrough-${Date.now()}.webm`, { type: 'video/webm' }));
        chunksRef.current = [];
        stopTracks();
        setRecording(false);
      };
      recorder.start();
      setRecording(true);
    } catch (recordError) {
      stopTracks();
      setRecording(false);
      setError(recordError instanceof Error ? recordError.message : 'Camera permission was denied or unavailable.');
    }
  }

  function stopRecording() {
    if (mediaRecorderRef.current?.state === 'recording') {
      mediaRecorderRef.current.stop();
    } else {
      stopTracks();
      setRecording(false);
    }
  }

  async function uploadManualSplat(file: File | null) {
    if (!file) return;
    setBusy('splat');
    setError(null);
    try {
      const walkthrough = await ensureWalkthrough();
      const formData = new FormData();
      formData.append('asset', file);
      const updated = await sendFormData<PropertyWalkthrough>(`/walkthroughs/${walkthrough.id}/splat-asset`, formData);
      setActiveWalkthrough(updated);
      setWalkthroughs((items) => [updated, ...items.filter((item) => item.id !== updated.id)]);
    } catch (uploadError) {
      setError(uploadError instanceof Error ? uploadError.message : 'Splat asset upload failed.');
    } finally {
      setBusy(null);
      if (splatInputRef.current) splatInputRef.current.value = '';
    }
  }

  async function openViewer() {
    if (!activeWalkthrough) return;
    setBusy('viewer');
    setError(null);
    try {
      const payload = await fetchJson<WalkthroughViewerResponse>(`/walkthroughs/${activeWalkthrough.id}/viewer`);
      setViewer(payload);
    } catch (viewerError) {
      setError(viewerError instanceof Error ? viewerError.message : 'Viewer could not be opened.');
    } finally {
      setBusy(null);
    }
  }

  async function attachToListing() {
    if (!activeWalkthrough || !listingId) return;
    setBusy('attach');
    try {
      const updated = await sendJson<PropertyWalkthrough>(`/walkthroughs/${activeWalkthrough.id}/attach`, { listing_id: listingId });
      setActiveWalkthrough(updated);
    } catch (attachError) {
      setError(attachError instanceof Error ? attachError.message : 'Could not attach walkthrough to listing.');
    } finally {
      setBusy(null);
    }
  }

  async function generateCopy(channel: 'listing' | 'social' | 'email') {
    if (!activeWalkthrough) return;
    setBusy(channel);
    try {
      const payload = await sendJson<WalkthroughMarketingCopyResponse>(`/walkthroughs/${activeWalkthrough.id}/marketing-copy`, { channel });
      setMarketingCopy(payload);
    } catch (copyError) {
      setError(copyError instanceof Error ? copyError.message : 'Could not generate walkthrough marketing copy.');
    } finally {
      setBusy(null);
    }
  }

  async function createShareLink() {
    if (!activeWalkthrough) return;
    setBusy('share');
    try {
      const payload = await sendJson<WalkthroughShareResponse>(`/walkthroughs/${activeWalkthrough.id}/share-link`, { expires_in_hours: 168 });
      setShareUrl(payload.public_url);
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(payload.public_url);
      }
    } catch (shareError) {
      setError(shareError instanceof Error ? shareError.message : 'Could not create walkthrough share link.');
    } finally {
      setBusy(null);
    }
  }

  const progress = activeWalkthrough?.processing_job?.progress_percent ?? (activeWalkthrough?.status === 'ready' ? 100 : 0);

  return (
    <section className={`${styles.panel} ${compact ? styles.compact : ''}`} aria-label="Walkthrough Creator">
      <div className={styles.header}>
        <div>
          <span className={styles.eyebrow}>Listing tour lab</span>
          <h2>{title}</h2>
          <p>
            Capture a slow property walkthrough, store it safely, and turn a real splat asset into a reusable listing tour.
          </p>
        </div>
        <div className={styles.statusPill} data-status={activeWalkthrough?.status || 'draft'}>
          {statusLabel(activeWalkthrough?.status || 'draft')}
        </div>
      </div>

      <div className={styles.guidanceCard} aria-label="Capture guidance">
        <strong>Capture recipe</strong>
        <div className={styles.guidance}>
          <span>Move slowly</span>
          <span>Keep the camera steady</span>
          <span>Overlap each room</span>
          <span>Avoid rapid turns</span>
          <span>Use bright, even light</span>
          <span>Skip blank or reflective sweeps</span>
          <span>Prefer landscape</span>
          <span>30-90 seconds</span>
        </div>
      </div>

      <div className={styles.captureGrid}>
        <div className={styles.captureBox}>
          <input
            ref={uploadInputRef}
            className={styles.hiddenInput}
            aria-label="Upload walkthrough video"
            type="file"
            accept="video/mp4,video/webm,video/quicktime,.mp4,.webm,.mov"
            onChange={(event) => selectVideo(event.target.files?.[0] ?? null)}
          />
          <button type="button" className={styles.toolButton} onClick={() => uploadInputRef.current?.click()}>
            <CloudArrowUp size={20} weight="bold" />
            Upload video
          </button>
          <button type="button" className={styles.toolButton} onClick={recording ? stopRecording : startRecording}>
            {recording ? <StopCircle size={20} weight="bold" /> : <Record size={20} weight="bold" />}
            {recording ? `Stop ${formatTimer(recordingSeconds)}` : 'Record video'}
          </button>
          {!mediaSupported ? <span className={styles.softError}>MediaRecorder is not supported in this browser.</span> : null}
        </div>

        <div className={styles.previewBox}>
          {previewUrl ? (
            <video src={previewUrl} controls playsInline className={styles.videoPreview} />
          ) : activeVideoAsset ? (
            <div className={styles.assetPreview}>
              <FilmSlate size={24} weight="duotone" />
              <strong>{activeVideoAsset.filename}</strong>
              <span>Source video saved</span>
            </div>
          ) : (
            <div className={styles.assetPreview}>
              <VideoCamera size={24} weight="duotone" />
              <strong>No walkthrough video yet</strong>
              <span>Record from camera or upload an existing tour.</span>
            </div>
          )}
        </div>
      </div>

      <div className={styles.actionRow}>
        <button type="button" className={styles.primaryButton} disabled={busy !== null || !selectedVideo} onClick={submitVideoForProcessing}>
          <Play size={18} weight="bold" />
          {busy === 'processing' ? 'Submitting...' : 'Submit for processing'}
        </button>
        <button type="button" className={styles.secondaryButton} onClick={() => selectVideo(null)} disabled={!selectedVideo}>
          <X size={18} weight="bold" />
          Retake/remove video
        </button>
        <input
          ref={splatInputRef}
          className={styles.hiddenInput}
          aria-label="Upload existing splat asset"
          type="file"
          accept=".splat,.ksplat,.ply,application/octet-stream"
          onChange={(event) => uploadManualSplat(event.target.files?.[0] ?? null)}
        />
        <button
          type="button"
          className={styles.secondaryButton}
          disabled={busy !== null || config?.manual_splat_upload_enabled === false}
          onClick={() => splatInputRef.current?.click()}
        >
          <CloudArrowUp size={18} weight="bold" />
          Upload existing splat asset
        </button>
      </div>

      <div className={styles.statusCard}>
        <div className={styles.statusHeader}>
          <div>
            <strong>{activeWalkthrough ? statusLabel(activeWalkthrough.status) : 'Draft'}</strong>
            <p>{statusMessage(activeWalkthrough)}</p>
            {!activeWalkthrough && config?.processor_health?.status && config.processor_health.status !== 'ready' ? (
              <p className={styles.healthNote}>{config.processor_health.message}</p>
            ) : null}
          </div>
          {activeWalkthrough?.status === 'ready' ? <CheckCircle size={26} weight="fill" /> : <WarningCircle size={26} weight="duotone" />}
        </div>
        <div
          className={styles.progressTrack}
          role="progressbar"
          aria-label="Walkthrough processing progress"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={Math.max(0, Math.min(progress, 100))}
        >
          <span style={{ width: `${Math.max(0, Math.min(progress, 100))}%` }} />
        </div>
      </div>

      {activeWalkthrough?.processing_job ? (
        <div className={styles.summaryCard} aria-label="Processing summary">
          <div className={styles.summaryHeader}>
            <div>
              <span>Processing summary</span>
              <strong>{qualityLabel(activeWalkthrough.processing_job.quality_estimate)} reconstruction estimate</strong>
            </div>
            <span className={styles.qualityBadge} data-quality={activeWalkthrough.processing_job.quality_estimate || 'unknown'}>
              {qualityLabel(activeWalkthrough.processing_job.quality_estimate)}
            </span>
          </div>
          {processingSummary.length > 0 ? (
            <dl className={styles.metricsGrid}>
              {processingSummary.map((item) => (
                <div key={item.label} data-tone={item.tone || 'neutral'}>
                  <dt>{item.label}</dt>
                  <dd>{item.value}</dd>
                </div>
              ))}
            </dl>
          ) : null}
          {activeWalkthrough.processing_job.quality_warnings?.length ? (
            <div className={styles.qualityNotes}>
              {activeWalkthrough.processing_job.quality_warnings.slice(0, 2).map((warning) => (
                <p key={warning}>{warning}</p>
              ))}
            </div>
          ) : null}
          {activeWalkthrough.processing_job.next_recommended_step ? (
            <p className={styles.nextStep}>{activeWalkthrough.processing_job.next_recommended_step}</p>
          ) : null}
        </div>
      ) : null}

      {error ? <div className={styles.errorBanner}>{error}</div> : null}

      <div className={styles.workflowActions}>
        <button type="button" className={styles.secondaryButton} disabled={!activeWalkthrough || busy !== null} onClick={openViewer}>
          <Sparkle size={18} weight="bold" />
          Open Viewer
        </button>
        <button type="button" className={styles.secondaryButton} disabled={!activeWalkthrough || !listingId || busy !== null} onClick={attachToListing}>
          <LinkSimple size={18} weight="bold" />
          Attach to Listing
        </button>
        <button type="button" className={styles.secondaryButton} disabled={!activeWalkthrough || busy !== null} onClick={() => generateCopy('listing')}>
          <CopySimple size={18} weight="bold" />
          Generate Listing Copy
        </button>
        <button type="button" className={styles.secondaryButton} disabled={!activeWalkthrough || busy !== null} onClick={() => generateCopy('social')}>
          <PaperPlaneTilt size={18} weight="bold" />
          Generate Social Caption
        </button>
        <button type="button" className={styles.secondaryButton} disabled={!activeWalkthrough || busy !== null} onClick={createShareLink}>
          <LinkSimple size={18} weight="bold" />
          Send Walkthrough Link
        </button>
        <button
          type="button"
          className={styles.secondaryButton}
          disabled={!activeVideoAsset}
          onClick={() => activeVideoAsset && downloadBlobFile(activeVideoAsset.file_url, activeVideoAsset.filename)}
        >
          <ArrowsClockwise size={18} weight="bold" />
          Download Original Video
        </button>
      </div>

      {activeSplatAsset ? (
        <div className={styles.readyStrip}>
          <Sparkle size={18} weight="fill" />
          <span>{activeSplatAsset.filename} attached as the walkthrough result.</span>
        </div>
      ) : null}

      {viewer ? <GaussianSplatViewer viewer={viewer} /> : null}

      {marketingCopy ? (
        <div className={styles.copyBox}>
          <span>{marketingCopy.channel}</span>
          <strong>{marketingCopy.subject}</strong>
          <p>{marketingCopy.body}</p>
        </div>
      ) : null}

      {shareUrl ? (
        <div className={styles.shareBox}>
          <LinkSimple size={18} weight="bold" />
          <span>{shareUrl}</span>
        </div>
      ) : null}

      {walkthroughs.length > 1 ? (
        <div className={styles.walkthroughList}>
          {walkthroughs.slice(0, 4).map((walkthrough) => (
            <button key={walkthrough.id} type="button" onClick={() => setActiveWalkthrough(walkthrough)}>
              <strong>{walkthrough.title}</strong>
              <span>{statusLabel(walkthrough.status)}</span>
            </button>
          ))}
        </div>
      ) : null}
    </section>
  );
}
