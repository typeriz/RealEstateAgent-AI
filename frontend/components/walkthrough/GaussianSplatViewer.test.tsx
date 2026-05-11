import '@testing-library/jest-dom';
import { render, screen, waitFor } from '@testing-library/react';

import GaussianSplatViewer from './GaussianSplatViewer';

const fetchBlob = jest.fn();

jest.mock('@/lib/api', () => ({
  fetchBlob: (...args: unknown[]) => fetchBlob(...args),
}));

describe('GaussianSplatViewer', () => {
  beforeEach(() => {
    fetchBlob.mockResolvedValue(new Blob(['video'], { type: 'video/mp4' }));
    Object.defineProperty(window.URL, 'createObjectURL', {
      configurable: true,
      value: jest.fn(() => 'blob:walkthrough-video'),
    });
    Object.defineProperty(window.URL, 'revokeObjectURL', {
      configurable: true,
      value: jest.fn(),
    });
  });

  afterEach(() => {
    jest.clearAllMocks();
  });

  it('falls back to source video when the generated asset format is unsupported', async () => {
    render(
      <GaussianSplatViewer
        viewer={{
          status: 'ready',
          walkthrough: {
            id: 'walkthrough-1',
            title: 'Unsupported asset tour',
            status: 'ready',
          },
          viewer_asset: {
            asset_id: 'asset-1',
            managed_download_id: 'download-1',
            asset_format: 'obj',
            mime_type: 'application/octet-stream',
            url: '/api/walkthroughs/shared/token/assets/asset-1/file',
            filename: 'tour.obj',
          },
          fallback_video_url: '/api/walkthroughs/shared/token/assets/video/file',
          quality: {
            estimate: 'fair',
            next_recommended_step: 'Preview the walkthrough before sharing.',
          },
        }}
      />,
    );

    await waitFor(() => expect(fetchBlob).toHaveBeenCalledWith('/api/walkthroughs/shared/token/assets/video/file'));
    expect(await screen.findByText(/not supported by this browser viewer/i)).toBeInTheDocument();
    expect(screen.getByText(/quality estimate: fair/i)).toBeInTheDocument();
  });
});
