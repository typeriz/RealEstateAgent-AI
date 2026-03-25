import type { AssistantAttachment } from '@/types/dashboard';

export const MAX_COMMAND_CENTER_FILE_SIZE = 15 * 1024 * 1024;
export const ACCEPTED_IMAGE_TYPES = ['image/jpeg', 'image/png', 'image/webp', 'image/gif'];
export const ACCEPTED_PDF_TYPES = ['application/pdf'];

export type DraftAttachment = {
  id: string;
  file: File;
  kind: 'pdf' | 'image';
  source: 'upload' | 'camera';
  previewUrl?: string;
  status: 'queued' | 'uploading' | 'uploaded' | 'error';
  error?: string;
  remote?: AssistantAttachment;
};

export function formatAttachmentSize(size: number) {
  if (size >= 1024 * 1024) {
    return `${(size / (1024 * 1024)).toFixed(1)} MB`;
  }
  if (size >= 1024) {
    return `${Math.round(size / 1024)} KB`;
  }
  return `${size} B`;
}

export function isImageType(contentType: string) {
  return ACCEPTED_IMAGE_TYPES.includes(contentType.toLowerCase());
}

export function validateCommandCenterFile(file: File) {
  const type = (file.type || '').toLowerCase();
  if (![...ACCEPTED_IMAGE_TYPES, ...ACCEPTED_PDF_TYPES].includes(type)) {
    return 'Only PDF, JPG, PNG, WEBP, and GIF files are supported.';
  }
  if (file.size > MAX_COMMAND_CENTER_FILE_SIZE) {
    return 'Attachments must be 15 MB or smaller.';
  }
  return null;
}

export function createDraftAttachment(file: File, source: 'upload' | 'camera' = 'upload'): DraftAttachment {
  const kind = file.type.toLowerCase() === 'application/pdf' ? 'pdf' : 'image';
  return {
    id: `${Date.now()}-${Math.random().toString(16).slice(2)}`,
    file,
    kind,
    source,
    previewUrl: kind === 'image' ? URL.createObjectURL(file) : undefined,
    status: 'queued',
  };
}
