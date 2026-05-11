'use client';

import { ArrowsOutSimple, VideoCamera } from '@phosphor-icons/react';
import { useEffect, useRef, useState } from 'react';

import { fetchBlob } from '@/lib/api';
import type { WalkthroughViewerResponse } from '@/types/walkthroughs';

import styles from './GaussianSplatViewer.module.css';

type GaussianSplatViewerProps = {
  viewer: WalkthroughViewerResponse;
};

export default function GaussianSplatViewer({ viewer }: GaussianSplatViewerProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const viewerRef = useRef<{ stop?: () => void; dispose?: () => void } | null>(null);
  const objectUrlRef = useRef<string | null>(null);
  const [state, setState] = useState<'idle' | 'loading' | 'ready' | 'fallback' | 'error'>('idle');
  const [message, setMessage] = useState<string | null>(viewer.message ?? null);
  const [videoUrl, setVideoUrl] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;

    async function loadSplat() {
      if (!viewer.viewer_asset || !containerRef.current) {
        setState(viewer.fallback_video_url ? 'fallback' : 'error');
        setMessage(viewer.message || 'No supported Gaussian Splat asset is attached yet.');
        return;
      }
      if (typeof window === 'undefined' || !window.WebGLRenderingContext) {
        setState('fallback');
        setMessage('This browser cannot render the 3D walkthrough. Showing the source video instead.');
        return;
      }

      setState('loading');
      setMessage(null);
      try {
        const blob = await fetchBlob(viewer.viewer_asset.url);
        if (cancelled) return;
        const objectUrl = window.URL.createObjectURL(blob);
        objectUrlRef.current = objectUrl;
        const GaussianSplats3D = await import('@mkkellogg/gaussian-splats-3d');
        if (cancelled || !containerRef.current) return;
        const splatViewer = new GaussianSplats3D.Viewer({
          rootElement: containerRef.current,
          sharedMemoryForWorkers: false,
          cameraUp: [0, 1, 0],
          initialCameraPosition: [0, 1, 4],
          initialCameraLookAt: [0, 0, 0],
        });
        viewerRef.current = splatViewer;
        await splatViewer.addSplatScene(objectUrl, {
          format: viewer.viewer_asset.asset_format,
          showLoadingUI: false,
        });
        if (cancelled) return;
        splatViewer.start();
        setState('ready');
      } catch (error) {
        if (cancelled) return;
        setState(viewer.fallback_video_url ? 'fallback' : 'error');
        setMessage(error instanceof Error ? error.message : 'The 3D walkthrough could not be loaded.');
      }
    }

    loadSplat();

    return () => {
      cancelled = true;
      try {
        viewerRef.current?.stop?.();
        viewerRef.current?.dispose?.();
      } catch {
        // Viewer cleanup should never break page navigation.
      }
      viewerRef.current = null;
      if (objectUrlRef.current) {
        window.URL.revokeObjectURL(objectUrlRef.current);
        objectUrlRef.current = null;
      }
    };
  }, [viewer]);

  useEffect(() => {
    let cancelled = false;
    async function loadFallbackVideo() {
      if (state !== 'fallback' || !viewer.fallback_video_url) {
        setVideoUrl(null);
        return;
      }
      try {
        const blob = await fetchBlob(viewer.fallback_video_url);
        if (cancelled) return;
        const objectUrl = window.URL.createObjectURL(blob);
        setVideoUrl(objectUrl);
      } catch {
        if (!cancelled) setVideoUrl(null);
      }
    }
    loadFallbackVideo();
    return () => {
      cancelled = true;
      setVideoUrl((current) => {
        if (current) window.URL.revokeObjectURL(current);
        return null;
      });
    };
  }, [state, viewer.fallback_video_url]);

  function enterFullscreen() {
    containerRef.current?.requestFullscreen?.();
  }

  return (
    <div className={styles.viewerShell}>
      <div className={styles.viewerTopbar}>
        <div>
          <span className={styles.kicker}>3D Walkthrough</span>
          <strong>{viewer.walkthrough.title}</strong>
        </div>
        <button type="button" className={styles.iconButton} onClick={enterFullscreen} aria-label="Open walkthrough fullscreen">
          <ArrowsOutSimple size={18} weight="bold" />
        </button>
      </div>

      <div className={styles.viewport} ref={containerRef}>
        {state === 'loading' ? <div className={styles.state}>Loading splat asset...</div> : null}
        {state === 'fallback' && videoUrl ? (
          <video className={styles.fallbackVideo} src={videoUrl} controls playsInline />
        ) : null}
        {state === 'fallback' && !videoUrl ? (
          <div className={styles.state}>
            <VideoCamera size={24} />
            <span>{message || 'The 3D viewer is unavailable and no fallback video could be loaded.'}</span>
          </div>
        ) : null}
        {state === 'error' ? <div className={styles.state}>{message || 'The walkthrough viewer could not load.'}</div> : null}
      </div>

      {message && state !== 'error' ? <p className={styles.viewerNote}>{message}</p> : null}
    </div>
  );
}
