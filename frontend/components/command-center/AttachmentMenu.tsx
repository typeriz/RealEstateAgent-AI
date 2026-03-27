'use client';

import { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import styles from './CommandCenter.module.css';

type Props = {
  anchorRef: React.RefObject<HTMLElement | null>;
  onClose: () => void;
  onUpload: () => void;
  onCamera: () => void;
};

export default function AttachmentMenu({ anchorRef, onClose, onUpload, onCamera }: Props) {
  const menuRef = useRef<HTMLDivElement>(null);
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
    function handleClickOutside(event: MouseEvent) {
      if (
        menuRef.current && !menuRef.current.contains(event.target as Node) && 
        anchorRef.current && !anchorRef.current.contains(event.target as Node)
      ) {
        onClose();
      }
    }
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, [anchorRef, onClose]);

  if (!mounted) return null;

  const rect = anchorRef.current?.getBoundingClientRect();
  const style: React.CSSProperties = {
    position: 'fixed',
    bottom: rect ? (window.innerHeight - rect.top + 12) : 80,
    left: rect ? rect.left : 20,
    zIndex: 9999,
  };

  return createPortal(
    <div ref={menuRef} className={styles.attachmentMenu} style={style}>
      <button type="button" className={styles.attachmentMenuItem} onClick={() => { onUpload(); onClose(); }}>
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg>
        <span>Upload file</span>
      </button>
      <button type="button" className={styles.attachmentMenuItem} onClick={() => { onCamera(); onClose(); }}>
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M23 19a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4l2-3h6l2 3h4a2 2 0 0 1 2 2z"/><circle cx="12" cy="13" r="4"/></svg>
        <span>Take photo</span>
      </button>
    </div>,
    document.body
  );
}
