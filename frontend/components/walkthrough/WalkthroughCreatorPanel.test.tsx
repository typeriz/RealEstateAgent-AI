import '@testing-library/jest-dom';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import WalkthroughCreatorPanel from './WalkthroughCreatorPanel';

const fetchJson = jest.fn();
const sendJson = jest.fn();
const sendFormData = jest.fn();

jest.mock('@/lib/api', () => ({
  fetchJson: (...args: unknown[]) => fetchJson(...args),
  sendJson: (...args: unknown[]) => sendJson(...args),
  sendFormData: (...args: unknown[]) => sendFormData(...args),
  downloadBlobFile: jest.fn(),
}));

jest.mock('./GaussianSplatViewer', () => function GaussianSplatViewer() {
  return <div>Gaussian viewer placeholder</div>;
});

describe('WalkthroughCreatorPanel', () => {
  beforeEach(() => {
    fetchJson.mockImplementation((path: string) => {
      if (path === '/walkthroughs/config') {
        return Promise.resolve({
          enabled: true,
          processing_enabled: false,
          manual_splat_upload_enabled: true,
          max_video_size_mb: 250,
          frame_interval_seconds: 2,
          max_frames: 300,
          processor: 'none',
        });
      }
      if (path.startsWith('/walkthroughs?')) {
        return Promise.resolve({ items: [] });
      }
      return Promise.resolve({});
    });
  });

  afterEach(() => {
    jest.clearAllMocks();
  });

  it('shows honest not-configured processing state after video upload submission', async () => {
    sendJson.mockResolvedValueOnce({
      id: 'walkthrough-1',
      title: 'Test walkthrough',
      status: 'draft',
      assets: [],
    });
    sendFormData.mockResolvedValueOnce({
      id: 'walkthrough-1',
      title: 'Test walkthrough',
      status: 'uploaded',
      source_video_file_id: 'download-1',
      assets: [{ id: 'asset-1', asset_type: 'video', file_url: '/api/downloads/download-1/file', filename: 'tour.mp4' }],
    });
    fetchJson.mockImplementation((path: string, init?: RequestInit) => {
      if (path === '/walkthroughs/config') {
        return Promise.resolve({
          enabled: true,
          processing_enabled: false,
          manual_splat_upload_enabled: true,
          max_video_size_mb: 250,
          frame_interval_seconds: 2,
          max_frames: 300,
          processor: 'none',
        });
      }
      if (path.startsWith('/walkthroughs?')) {
        return Promise.resolve({ items: [] });
      }
      if (path === '/walkthroughs/walkthrough-1/process' && init?.method === 'POST') {
        return Promise.resolve({
          id: 'walkthrough-1',
          title: 'Test walkthrough',
          status: 'processor_not_configured',
          processing_job: {
            id: 'job-1',
            status: 'processor_not_configured',
            error_code: 'processing_disabled',
            error_message: 'Walkthrough processing is disabled.',
            progress_percent: 0,
          },
          assets: [{ id: 'asset-1', asset_type: 'video', file_url: '/api/downloads/download-1/file', filename: 'tour.mp4' }],
        });
      }
      return Promise.resolve({});
    });
    const user = userEvent.setup();
    render(<WalkthroughCreatorPanel listingId={42} propertyAddress="123 Canyon Dr" />);

    const input = screen.getByLabelText(/upload walkthrough video/i);
    await user.upload(input, new File(['video-bytes'], 'tour.mp4', { type: 'video/mp4' }));
    await user.click(await screen.findByRole('button', { name: /submit for processing/i }));

    expect((await screen.findAllByText(/processor not configured/i)).length).toBeGreaterThan(0);
    expect(screen.getByText(/video was saved/i)).toBeInTheDocument();
  });

  it('rejects unsupported video formats before upload', async () => {
    const user = userEvent.setup();
    render(<WalkthroughCreatorPanel />);

    const input = screen.getByLabelText(/upload walkthrough video/i);
    fireEvent.change(input, {
      target: { files: [new File(['bad'], 'floorplan.txt', { type: 'text/plain' })] },
    });

    await waitFor(() => {
      expect(screen.getByText(/mp4, webm, or mov/i)).toBeInTheDocument();
    });
    expect(sendJson).not.toHaveBeenCalled();
    expect(sendFormData).not.toHaveBeenCalled();
  });

  it('shows capture guidance and processing quality summary for ready walkthroughs', async () => {
    fetchJson.mockImplementation((path: string) => {
      if (path === '/walkthroughs/config') {
        return Promise.resolve({
          enabled: true,
          processing_enabled: true,
          manual_splat_upload_enabled: true,
          max_video_size_mb: 250,
          frame_interval_seconds: 2,
          max_frames: 300,
          processor: 'local',
        });
      }
      if (path.startsWith('/walkthroughs?')) {
        return Promise.resolve({
          items: [
            {
              id: 'walkthrough-ready',
              title: 'Ready tour',
              status: 'ready',
              assets: [],
              processing_job: {
                id: 'job-ready',
                status: 'ready',
                processor_type: 'opensplat',
                progress_percent: 100,
                frame_count: 42,
                metrics: {
                  extracted_frame_count: 42,
                  colmap_registered_images: 31,
                  colmap_sparse_points: 1245,
                  splat_output_size_bytes: 4800000,
                  viewer_asset_format: 'ply',
                  processing_duration_seconds: 84,
                },
                quality_estimate: 'fair',
                quality_warnings: ['Generated, but reconstruction quality may be low.'],
                next_recommended_step: 'Preview the walkthrough before sharing.',
              },
            },
          ],
        });
      }
      return Promise.resolve({});
    });

    render(<WalkthroughCreatorPanel />);

    expect(await screen.findByText(/capture recipe/i)).toBeInTheDocument();
    expect(screen.getByText(/overlap each room/i)).toBeInTheDocument();
    expect(screen.getByText(/processing summary/i)).toBeInTheDocument();
    expect(screen.getByText(/images registered/i)).toBeInTheDocument();
    expect(screen.getByText('31')).toBeInTheDocument();
    expect(screen.getByText(/sparse points/i)).toBeInTheDocument();
    expect(screen.getByText('1,245')).toBeInTheDocument();
    expect(screen.getByText(/quality estimate/i)).toBeInTheDocument();
    expect(screen.getAllByText(/fair/i).length).toBeGreaterThan(0);
    expect(screen.getByText(/preview the walkthrough before sharing/i)).toBeInTheDocument();
  });
});
