import {
  describeDraftAttachmentState,
  describeCommandCenterUploadError,
  formatDraftAttachmentStatus,
  summarizeDraftAttachments,
} from './commandCenter';

describe('command center upload messaging', () => {
  it('turns server connectivity failures into actionable upload copy', () => {
    expect(
      describeCommandCenterUploadError(
        'contract.pdf',
        new Error('Unable to reach the server. Check that the backend is running, then retry.'),
      ),
    ).toBe(
      'contract.pdf could not be uploaded because the assistant service is unavailable. Check the backend connection and retry.',
    );
  });

  it('preserves backend detail messages for failed uploads', () => {
    expect(
      describeCommandCenterUploadError(
        'packet.pdf',
        new Error("We couldn't save this upload for analysis. Please retry the upload."),
      ),
    ).toBe(
      "packet.pdf could not be uploaded: We couldn't save this upload for analysis. Please retry the upload.",
    );
  });

  it('turns oversized uploads into size-specific guidance', () => {
    expect(
      describeCommandCenterUploadError(
        'packet.pdf',
        { message: 'Request failed with 413', status: 413 } as Error & { status: number },
      ),
    ).toBe('packet.pdf could not be uploaded because it exceeds the 15 MB limit.');
  });

  it('formats failed attachment state with a human-readable label', () => {
    expect(formatDraftAttachmentStatus('error')).toBe('upload failed');
    expect(formatDraftAttachmentStatus('uploaded')).toBe('ready');
  });

  it('summarizes staged attachment readiness for the composer', () => {
    const summary = summarizeDraftAttachments([
      {
        id: 'a1',
        file: new File(['pdf'], 'contract.pdf', { type: 'application/pdf' }),
        kind: 'pdf',
        source: 'upload',
        status: 'uploaded',
      },
      {
        id: 'a2',
        file: new File(['img'], 'front.jpg', { type: 'image/jpeg' }),
        kind: 'image',
        source: 'upload',
        status: 'error',
        error: 'front.jpg could not be uploaded because the assistant service is unavailable. Check the backend connection and retry.',
      },
    ]);

    expect(summary.headline).toBe('1 attachment needs attention');
    expect(summary.detail).toBe('1 ready in this thread · 1 failed');
    expect(summary.hasDocuments).toBe(true);
  });

  it('describes uploaded pdfs as ready for follow-through', () => {
    expect(
      describeDraftAttachmentState({
        id: 'a1',
        file: new File(['pdf'], 'contract.pdf', { type: 'application/pdf' }),
        kind: 'pdf',
        source: 'upload',
        status: 'uploaded',
      }),
    ).toContain('ready for summary, deadline extraction, and task creation');
  });
});
