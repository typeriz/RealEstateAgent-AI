'use client';

import { useMemo, useRef, useState } from 'react';

import { validateCommandCenterFile } from '@/lib/commandCenter';

import AttachmentPreviewList from './AttachmentPreviewList';
import CameraCaptureModal from './CameraCaptureModal';
import styles from './CommandCenter.module.css';

type Props = {
  value: string;
  onChange: (value: string) => void;
  onSend: (override?: string) => void | Promise<void>;
  attachments: Parameters<typeof AttachmentPreviewList>[0]['attachments'];
  onRemoveAttachment: (id: string) => void;
  onAddFiles: (files: File[], source?: 'upload' | 'camera') => void;
  loading: boolean;
  uploading: boolean;
  error?: string | null;
  templates: Array<{ id: string; label: string; prompt: string }>;
  onApplyTemplate: (prompt: string) => void;
};

export default function ChatComposer({
  value,
  onChange,
  onSend,
  attachments,
  onRemoveAttachment,
  onAddFiles,
  loading,
  uploading,
  error,
  templates,
  onApplyTemplate,
}: Props) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const imageInputRef = useRef<HTMLInputElement | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const [cameraOpen, setCameraOpen] = useState(false);
  const cameraAvailable = useMemo(() => typeof navigator !== 'undefined' && !!navigator.mediaDevices?.getUserMedia, []);

  function handleFiles(files: FileList | null, source: 'upload' | 'camera' = 'upload') {
    if (!files?.length) return;
    const next = Array.from(files);
    const valid: File[] = [];
    const errors: string[] = [];
    next.forEach((file) => {
      const validation = validateCommandCenterFile(file);
      if (validation) {
        errors.push(`${file.name}: ${validation}`);
      } else {
        valid.push(file);
      }
    });
    if (errors.length) {
      window.alert(errors.join('\n'));
    }
    if (valid.length) {
      onAddFiles(valid, source);
    }
  }

  return (
    <>
      <div className={styles.composerShell}>
        <div
          className={`${styles.composerFrame} ${dragActive ? styles.composerDrag : ''}`}
          onDragOver={(event) => {
            event.preventDefault();
            setDragActive(true);
          }}
          onDragLeave={() => setDragActive(false)}
          onDrop={(event) => {
            event.preventDefault();
            setDragActive(false);
            handleFiles(event.dataTransfer.files);
          }}
        >
          <div className={styles.sectionLabel}>Message Composer</div>
          <div className={styles.templateRow}>
            {templates.map((template) => (
              <button key={template.id} type="button" className={styles.templateChip} onClick={() => onApplyTemplate(template.prompt)}>
                {template.label}
              </button>
            ))}
          </div>
          <AttachmentPreviewList attachments={attachments} onRemove={onRemoveAttachment} />
          {error ? <div className={styles.notice}>{error}</div> : null}
          <textarea
            className={styles.composerTextarea}
            value={value}
            onChange={(event) => onChange(event.target.value)}
            placeholder="Ask the assistant to draft, extract, summarize, compare, or create next steps from the material you upload."
            onKeyDown={(event) => {
              if ((event.metaKey || event.ctrlKey) && event.key === 'Enter') {
                event.preventDefault();
                onSend();
              }
            }}
          />
          <div className={styles.composerFooter}>
            <div className={styles.composerTools}>
              <button type="button" className={styles.toolButton} onClick={() => inputRef.current?.click()}>
                Attach PDF / Image
              </button>
              <button type="button" className={styles.toolButton} onClick={() => imageInputRef.current?.click()}>
                Add Image
              </button>
              <button type="button" className={styles.toolButton} onClick={() => setCameraOpen(true)} disabled={!cameraAvailable}>
                Camera
              </button>
            </div>
            <div className={styles.composerRight}>
              <span className={styles.composerMeta}>{uploading ? 'Processing attachments…' : 'Cmd/Ctrl + Enter to send'}</span>
              <button type="button" className={styles.primaryButton} onClick={() => onSend()} disabled={loading || uploading || (!value.trim() && !attachments.length)}>
                {loading ? 'Sending…' : 'Send'}
              </button>
            </div>
          </div>
          <input
            ref={inputRef}
            hidden
            type="file"
            accept=".pdf,application/pdf,image/*"
            multiple
            onChange={(event) => handleFiles(event.target.files)}
          />
          <input
            ref={imageInputRef}
            hidden
            type="file"
            accept="image/*"
            multiple
            onChange={(event) => handleFiles(event.target.files)}
          />
        </div>
      </div>

      <CameraCaptureModal
        open={cameraOpen}
        onClose={() => setCameraOpen(false)}
        onCapture={(file) => onAddFiles([file], 'camera')}
      />
    </>
  );
}
