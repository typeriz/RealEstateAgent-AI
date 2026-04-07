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

export type DraftAttachmentSummary = {
  total: number;
  queued: number;
  uploading: number;
  uploaded: number;
  failed: number;
  hasDocuments: boolean;
  headline: string;
  detail: string;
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

export function describeCommandCenterUploadError(fileName: string, error: unknown) {
  const rawMessage = typeof error === 'object' && error && 'message' in error
    ? String((error as { message?: unknown }).message || '').trim()
    : error instanceof Error
      ? error.message.trim()
      : '';
  const status = typeof error === 'object' && error && 'status' in error ? Number((error as { status?: unknown }).status) : null;
  if (!rawMessage) {
    return `${fileName} could not be uploaded. Please retry.`;
  }
  if (status === 413 || /15 mb or smaller|payload too large/i.test(rawMessage)) {
    return `${fileName} could not be uploaded because it exceeds the 15 MB limit.`;
  }
  if (status === 415 || /only pdf|unsupported media type|file type/i.test(rawMessage)) {
    return `${fileName} could not be uploaded because this file type is not supported here. Use PDF, JPG, PNG, WEBP, or GIF.`;
  }
  if (status === 400 || status === 422) {
    return `${fileName} could not be uploaded: ${rawMessage}`;
  }
  if (/unable to reach the server/i.test(rawMessage)) {
    return `${fileName} could not be uploaded because the assistant service is unavailable. Check the backend connection and retry.`;
  }
  if (/request failed with 5\d\d/i.test(rawMessage)) {
    return `${fileName} could not be uploaded because the server failed while processing it. Please retry the upload.`;
  }
  return `${fileName} could not be uploaded: ${rawMessage}`;
}

export function formatDraftAttachmentStatus(status: DraftAttachment['status']) {
  switch (status) {
    case 'queued':
      return 'queued';
    case 'uploading':
      return 'uploading';
    case 'uploaded':
      return 'ready';
    case 'error':
      return 'upload failed';
    default:
      return status;
  }
}

export function describeDraftAttachmentState(attachment: DraftAttachment) {
  if (attachment.status === 'error') {
    return attachment.error || `${attachment.file.name} needs attention before it can be analyzed.`;
  }
  if (attachment.status === 'uploading') {
    return 'Uploading now. Keep this thread open until the file is ready.';
  }
  if (attachment.status === 'uploaded') {
    return attachment.kind === 'pdf'
      ? 'Uploaded and ready for summary, deadline extraction, and task creation in this thread.'
      : 'Uploaded and ready for image review, marketing copy, and listing support in this thread.';
  }
  return attachment.kind === 'pdf'
    ? 'Will upload when you send. The assistant can then classify it, pull key dates, and suggest follow-up actions.'
    : 'Will upload when you send. The assistant can then review the image and generate listing support.';
}

export function summarizeDraftAttachments(attachments: DraftAttachment[]): DraftAttachmentSummary {
  const summary = attachments.reduce(
    (counts: Omit<DraftAttachmentSummary, 'headline' | 'detail'>, attachment) => {
      counts.total += 1;
      counts.hasDocuments = counts.hasDocuments || attachment.kind === 'pdf';
      if (attachment.status === 'queued') counts.queued += 1;
      if (attachment.status === 'uploading') counts.uploading += 1;
      if (attachment.status === 'uploaded') counts.uploaded += 1;
      if (attachment.status === 'error') counts.failed += 1;
      return counts;
    },
    {
      total: 0,
      queued: 0,
      uploading: 0,
      uploaded: 0,
      failed: 0,
      hasDocuments: false,
    } satisfies Omit<DraftAttachmentSummary, 'headline' | 'detail'>,
  );

  let headline = `${summary.total} attachment${summary.total === 1 ? '' : 's'} staged`;
  if (summary.uploading) {
    headline = `Uploading ${summary.uploading} attachment${summary.uploading === 1 ? '' : 's'}`;
  } else if (summary.failed) {
    headline = `${summary.failed} attachment${summary.failed === 1 ? ' needs' : ' need'} attention`;
  } else if (summary.uploaded === summary.total) {
    headline = `${summary.total} attachment${summary.total === 1 ? '' : 's'} ready`;
  }

  const detailParts: string[] = [];
  if (summary.queued) detailParts.push(`${summary.queued} waiting to upload on send`);
  if (summary.uploaded) detailParts.push(`${summary.uploaded} ready in this thread`);
  if (summary.failed) detailParts.push(`${summary.failed} failed`);
  const detail = detailParts.length
    ? detailParts.join(' · ')
    : summary.hasDocuments
      ? 'PDFs stay tied to this thread for summary, key dates, and follow-up actions.'
      : 'Attachments stay tied to this thread after upload.';

  return {
    ...summary,
    headline,
    detail,
  };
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
