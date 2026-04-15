'use client';

import { useEffect, useMemo, useRef, useState } from 'react';

import { summarizeDraftAttachments, validateCommandCenterFile } from '@/lib/commandCenter';

import AttachmentMenu from './AttachmentMenu';
import AttachmentPreviewList from './AttachmentPreviewList';
import CameraCaptureModal from './CameraCaptureModal';
import styles from './CommandCenter.module.css';
import CommandPalette, { COMMANDS } from './CommandPalette';
import ActionTray from './ActionTray';

type Props = {
  value: string;
  onChange: (value: string) => void;
  onSend: (override?: string) => void | Promise<void>;
  onStop: () => void | Promise<void>;
  canStop: boolean;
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
  onStop,
  canStop,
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
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const attachButtonRef = useRef<HTMLButtonElement | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const [cameraOpen, setCameraOpen] = useState(false);
  const [showPalette, setShowPalette] = useState(false);
  const [paletteIndex, setPaletteIndex] = useState(0);
  const [menuOpen, setMenuOpen] = useState(false);
  const [listening, setListening] = useState(false);
  const recognitionRef = useRef<any>(null);
  const attachmentSummary = useMemo(() => summarizeDraftAttachments(attachments), [attachments]);

  const consumeVoiceAutostart = () => {
    if (typeof window === 'undefined') return false;
    if (window.sessionStorage.getItem('command-center:voice-autostart') !== 'true') {
      return false;
    }
    window.sessionStorage.removeItem('command-center:voice-autostart');
    return true;
  };

  const startListening = () => {
    if (!recognitionRef.current) {
      alert('Speech recognition is not supported in this browser.');
      return;
    }
    if (listening) return;
    try {
      recognitionRef.current.start();
      setListening(true);
      textareaRef.current?.focus();
    } catch (err) {
      console.error('Failed to start listening:', err);
    }
  };

  const stopListening = () => {
    if (!recognitionRef.current || !listening) return;
    recognitionRef.current.stop();
    setListening(false);
  };

  useEffect(() => {
    if (typeof window !== 'undefined') {
      const SpeechRecognition = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
      if (SpeechRecognition) {
        const recognition = new SpeechRecognition();
        recognition.continuous = true;
        recognition.interimResults = true;
        recognition.lang = 'en-US';

        recognition.onresult = (event: any) => {
          let transcript = '';
          for (let i = event.resultIndex; i < event.results.length; i++) {
            transcript += event.results[i][0].transcript;
          }
          if (transcript) {
            onChange(value + (value && !value.endsWith(' ') ? ' ' : '') + transcript);
          }
        };

        recognition.onerror = (event: any) => {
          console.error('Speech recognition error:', event.error);
          setListening(false);
        };

        recognition.onend = () => {
          setListening(false);
        };

        recognitionRef.current = recognition;
        if (consumeVoiceAutostart()) {
          window.setTimeout(() => {
            startListening();
          }, 80);
        }
      }
    }
  }, [value, onChange]);

  const toggleListening = () => {
    if (listening) {
      stopListening();
    } else {
      startListening();
    }
  };

  useEffect(() => {
    const handleVoiceStart = () => {
      startListening();
    };
    window.addEventListener('command-center:start-voice', handleVoiceStart as EventListener);
    return () => {
      window.removeEventListener('command-center:start-voice', handleVoiceStart as EventListener);
    };
  }, [listening]);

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
          className={`${styles.compactComposer} ${dragActive ? styles.composerDrag : ''}`}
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
          {attachments.length > 0 ? (
            <div className={styles.attachmentStatusBanner} role="status">
              <strong>{attachmentSummary.headline}</strong>
              <span>{attachmentSummary.detail}</span>
            </div>
          ) : null}
          {attachments.length > 0 && (
            <AttachmentPreviewList attachments={attachments} onRemove={onRemoveAttachment} />
          )}
          {error ? <div className={styles.notice}>{error}</div> : null}
          
            {showPalette && (
              <CommandPalette 
                selectedIndex={paletteIndex} 
                onSelect={(prompt) => {
                  onChange(prompt);
                  setShowPalette(false);
                }} 
                onClose={() => setShowPalette(false)} 
              />
            )}
            <div className={styles.compactInputShell}>
              <textarea
                ref={textareaRef}
                className={styles.compactTextarea}
              value={value}
              onChange={(event) => {
                const val = event.target.value;
                onChange(val);
                if (val === '/') {
                  setShowPalette(true);
                  setPaletteIndex(0);
                } else if (showPalette && !val.startsWith('/')) {
                  setShowPalette(false);
                }
              }}
              placeholder={listening ? "Listening..." : "Ask anything, @ to mention, / for workflows"}
                onKeyDown={(event) => {
                  if (showPalette) {
                    if (event.key === 'ArrowDown') {
                      event.preventDefault();
                      setPaletteIndex((prev) => (prev + 1) % COMMANDS.length);
                    } else if (event.key === 'ArrowUp') {
                      event.preventDefault();
                      setPaletteIndex((prev) => (prev - 1 + COMMANDS.length) % COMMANDS.length);
                    } else if (event.key === 'Enter') {
                      event.preventDefault();
                      onChange(COMMANDS[paletteIndex].prompt);
                      setShowPalette(false);
                    } else if (event.key === 'Escape') {
                      setShowPalette(false);
                    }
                    return;
                  }

                  if (event.key === 'Enter') {
                    if (!event.shiftKey) {
                      event.preventDefault();
                      const canSend = !canStop && !loading && !uploading && (value.trim() || attachments.length > 0);
                      if (canSend) {
                        onSend();
                      }
                    }
                    // Shift+Enter falls through to default textarea behavior (new line)
                  }
                }}
              />
            </div>
          
          <div className={styles.compactFooter}>
            <div className={styles.compactFooterLeft}>
              <button 
                ref={attachButtonRef}
                type="button" 
                className={styles.compactIconButton} 
                onClick={() => setMenuOpen(!menuOpen)}
                title="Attach"
              >
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M12 5v14m-7-7h14"/></svg>
              </button>
              
              <button 
                type="button" 
                className={styles.compactChip}
                onClick={() => {
                  onChange('/');
                  setShowPalette(true);
                  setPaletteIndex(0);
                  textareaRef.current?.focus();
                }}
              >
                 / Commands
              </button>
            </div>
            
            <div className={styles.compactFooterRight}>
              <span className={styles.compactHint}>
                {uploading
                  ? 'Processing files...'
                  : attachments.length > 0
                    ? attachmentSummary.hasDocuments
                      ? 'Documents stay linked to this thread after upload.'
                      : 'Attachments stay linked to this thread after upload.'
                    : ''}
              </span>
              <button 
                type="button" 
                className={`${styles.compactIconButton} ${listening ? styles.micPulse : ''}`} 
                onClick={toggleListening}
                title={listening ? "Stop listening" : "Voice input"}
              >
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2m7 11v-4"/></svg>
              </button>
              {canStop ? (
                <button
                  type="button"
                  className={`${styles.compactIconButton} ${styles.compactStopButton}`}
                  onClick={() => onStop()}
                  aria-label="Stop generation"
                  title="Stop generation"
                >
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
                    <rect x="6" y="6" width="12" height="12" rx="2" />
                  </svg>
                </button>
              ) : (
                <button 
                  type="button" 
                  className={`${styles.compactIconButton} ${styles.compactSendButton}`} 
                  onClick={() => onSend()} 
                  disabled={loading || uploading || (!value.trim() && !attachments.length)}
                  title="Send"
                >
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12h14m-7-7 7 7-7 7"/></svg>
                </button>
              )}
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
        </div>
      </div>

      {menuOpen && (
        <AttachmentMenu 
          anchorRef={attachButtonRef} 
          onClose={() => setMenuOpen(false)} 
          onUpload={() => inputRef.current?.click()}
          onCamera={() => setCameraOpen(true)}
        />
      )}

      <CameraCaptureModal
        open={cameraOpen}
        onClose={() => setCameraOpen(false)}
        onCapture={(file) => onAddFiles([file], 'camera')}
      />
    </>
  );
}
