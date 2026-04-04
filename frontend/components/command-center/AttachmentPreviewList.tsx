import {
  describeDraftAttachmentState,
  formatAttachmentSize,
  formatDraftAttachmentStatus,
  type DraftAttachment,
} from '@/lib/commandCenter';

import styles from './CommandCenter.module.css';

type Props = {
  attachments: DraftAttachment[];
  onRemove: (id: string) => void;
};

export default function AttachmentPreviewList({ attachments, onRemove }: Props) {
  if (!attachments.length) return null;

  return (
    <div
      className={styles.attachmentChips}
      role="list"
      aria-label="Staged attachments"
      data-testid="staged-attachments"
    >
      {attachments.map((attachment) => (
        <div
          key={attachment.id}
          className={styles.attachmentChip}
          role="listitem"
          data-testid="staged-attachment"
          data-file-name={attachment.file.name}
        >
          <div className={styles.attachmentChipText}>
            <span className={styles.attachmentChipTitle}>{attachment.file.name}</span>
            <span className={styles.attachmentChipMeta}>
              {attachment.kind.toUpperCase()} · {formatAttachmentSize(attachment.file.size)} · {formatDraftAttachmentStatus(attachment.status)}
            </span>
            <span className={styles.attachmentChipState}>{describeDraftAttachmentState(attachment)}</span>
          </div>
          <button
            type="button"
            className={styles.attachmentChipRemove}
            onClick={() => onRemove(attachment.id)}
            aria-label={`Remove ${attachment.file.name}`}
          >
            ×
          </button>
        </div>
      ))}
    </div>
  );
}
