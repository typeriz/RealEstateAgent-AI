'use client';

import { useEffect, useId, useRef, useState } from 'react';

import styles from './CommandCenter.module.css';

type Props = {
  open: boolean;
  onClose: () => void;
  onCapture: (file: File) => void;
};

export default function CameraCaptureModal({ open, onClose, onCapture }: Props) {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const cancelButtonRef = useRef<HTMLButtonElement | null>(null);
  const [error, setError] = useState<string | null>(null);
  const titleId = useId();
  const descriptionId = useId();

  useEffect(() => {
    async function startCamera() {
      if (!open) return;
      if (!navigator.mediaDevices?.getUserMedia) {
        setError('Camera capture is not supported on this device or browser.');
        return;
      }
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' }, audio: false });
        streamRef.current = stream;
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
        }
      } catch {
        setError('Camera access was denied or is unavailable.');
      }
    }

    startCamera();
    return () => {
      streamRef.current?.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    };
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    requestAnimationFrame(() => cancelButtonRef.current?.focus());
    return () => previousFocus?.focus();
  }, [open]);

  if (!open) return null;

  function handleCapture() {
    if (!videoRef.current) return;
    const canvas = document.createElement('canvas');
    canvas.width = videoRef.current.videoWidth;
    canvas.height = videoRef.current.videoHeight;
    const context = canvas.getContext('2d');
    if (!context) return;
    context.drawImage(videoRef.current, 0, 0, canvas.width, canvas.height);
    canvas.toBlob((blob) => {
      if (!blob) return;
      const file = new File([blob], `camera-capture-${Date.now()}.jpg`, { type: 'image/jpeg' });
      onCapture(file);
      onClose();
    }, 'image/jpeg', 0.92);
  }

  return (
    <div className={styles.cameraBackdrop} onClick={onClose}>
      <section
        className={styles.cameraModal}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={descriptionId}
        onClick={(event) => event.stopPropagation()}
      >
        <div>
          <div className={styles.eyebrow}>Camera Capture</div>
          <h2 id={titleId} className={styles.threadTitle}>Add a listing photo, packet snapshot, or field note</h2>
          <div id={descriptionId} className={styles.helperText}>The captured photo will be added to the composer like any other image attachment.</div>
        </div>
        <div className={styles.cameraFrame}>
          {error ? <div className={styles.notice}>{error}</div> : <video ref={videoRef} autoPlay playsInline muted />}
        </div>
        <div className={styles.cameraActions}>
          <button ref={cancelButtonRef} type="button" className={styles.secondaryButton} onClick={onClose}>Cancel</button>
          <button type="button" className={styles.primaryButton} onClick={handleCapture} disabled={!!error}>Capture Photo</button>
        </div>
      </section>
    </div>
  );
}
