import '@testing-library/jest-dom';
import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import DownloadsPage from './page';

const mockFetchJson = jest.fn();
const mockFetchBlob = jest.fn();
const mockSendJson = jest.fn();
const mockDownloadBlobFile = jest.fn();
const mockOpenBlobFile = jest.fn();
const mockReplace = jest.fn();
const mockPush = jest.fn();
const mockNotifyError = jest.fn();
const mockNotifySuccess = jest.fn();

jest.mock('next/navigation', () => ({
  useRouter: () => ({ replace: mockReplace, push: mockPush }),
}));

jest.mock('@/lib/api', () => ({
  fetchJson: (...args: unknown[]) => mockFetchJson(...args),
  fetchBlob: (...args: unknown[]) => mockFetchBlob(...args),
  sendJson: (...args: unknown[]) => mockSendJson(...args),
  downloadBlobFile: (...args: unknown[]) => mockDownloadBlobFile(...args),
  openBlobFile: (...args: unknown[]) => mockOpenBlobFile(...args),
}));

jest.mock('@/hooks/useToastStack', () => ({
  useToastStack: () => ({
    toasts: [],
    dismissToast: jest.fn(),
    notifyError: mockNotifyError,
    notifySuccess: mockNotifySuccess,
  }),
}));

jest.mock('@/components/ui/ToastStack', () => function ToastStack() { return null; });

const downloadsResponse = {
  items: [
    {
      id: 'pdf-1',
      filename: 'dummy-disclosure-package.pdf',
      mime_type: 'application/pdf',
      file_size: 1328,
      category: 'pdf',
      source_label: 'test_fixture',
      assistant_accessible: true,
      metadata_url: '/api/downloads/pdf-1',
      file_url: '/api/downloads/pdf-1/file',
      app_url: '/downloads?download=pdf-1',
      created_at: '2026-03-31T20:00:00Z',
    },
    {
      id: 'text-1',
      filename: 'dummy-deal-missing-items.md',
      mime_type: 'text/markdown',
      file_size: 556,
      category: 'document',
      source_label: 'test_fixture',
      assistant_accessible: true,
      metadata_url: '/api/downloads/text-1',
      file_url: '/api/downloads/text-1/file',
      app_url: '/downloads?download=text-1',
      created_at: '2026-03-31T20:00:00Z',
    },
    {
      id: 'csv-1',
      filename: 'dummy-buyer-follow-up-plan.csv',
      mime_type: 'text/csv',
      file_size: 390,
      category: 'csv',
      source_label: 'test_fixture',
      assistant_accessible: true,
      metadata_url: '/api/downloads/csv-1',
      file_url: '/api/downloads/csv-1/file',
      app_url: '/downloads?download=csv-1',
      created_at: '2026-03-31T20:00:00Z',
    },
    {
      id: 'image-1',
      filename: 'listing-front.jpg',
      mime_type: 'image/jpeg',
      file_size: 2048,
      category: 'image',
      source_label: 'listing_media',
      assistant_accessible: true,
      metadata_url: '/api/downloads/image-1',
      file_url: '/api/downloads/image-1/file',
      app_url: '/downloads?download=image-1',
      created_at: '2026-03-31T20:00:00Z',
    },
    {
      id: 'xls-1',
      filename: 'mortgage-options.xls',
      mime_type: 'application/vnd.ms-excel',
      file_size: 13013,
      category: 'spreadsheet',
      source_label: 'finance_export',
      assistant_accessible: true,
      metadata_url: '/api/downloads/xls-1',
      file_url: '/api/downloads/xls-1/file',
      app_url: '/downloads?download=xls-1',
      created_at: '2026-03-31T20:00:00Z',
    },
  ],
};

describe('DownloadsPage', () => {
  beforeEach(() => {
    mockFetchJson.mockReset();
    mockFetchBlob.mockReset();
    mockSendJson.mockReset();
    mockDownloadBlobFile.mockReset();
    mockOpenBlobFile.mockReset();
    mockReplace.mockReset();
    mockPush.mockReset();
    mockNotifyError.mockReset();
    mockNotifySuccess.mockReset();
    mockOpenBlobFile.mockResolvedValue('opened');
    mockDownloadBlobFile.mockResolvedValue(undefined);
    window.history.replaceState({}, '', '/downloads');

    mockFetchJson.mockImplementation((path: string) => {
      if (path.startsWith('/downloads?')) {
        return Promise.resolve(downloadsResponse);
      }
      return Promise.reject(new Error(`Unexpected fetchJson path: ${path}`));
    });

    Object.defineProperty(window.URL, 'createObjectURL', {
      writable: true,
      value: jest.fn(() => 'blob:preview-url'),
    });
    Object.defineProperty(window.URL, 'revokeObjectURL', {
      writable: true,
      value: jest.fn(),
    });
  });

  it('shows a PDF preview in the detail pane', async () => {
    mockFetchBlob.mockResolvedValue({ type: 'application/pdf' });
    const user = userEvent.setup();

    render(<DownloadsPage />);

    await screen.findByRole('button', { name: /dummy-disclosure-package\.pdf/i });
    await user.click(screen.getByRole('button', { name: 'Preview' }));

    await waitFor(() => expect(mockFetchBlob).toHaveBeenCalledWith('/api/downloads/pdf-1/file?disposition=inline'));
    expect(await screen.findByTitle('dummy-disclosure-package.pdf preview')).toBeInTheDocument();
  });

  it('shows markdown file contents inline', async () => {
    mockFetchBlob.mockResolvedValue({
      type: 'text/markdown',
      text: async () => '# Escrow Notes\nRepair request still pending.',
    });
    const user = userEvent.setup();

    render(<DownloadsPage />);

    await screen.findByRole('button', { name: /dummy-disclosure-package\.pdf/i });
    await user.click(screen.getByRole('button', { name: /dummy-deal-missing-items\.md/i }));
    await user.click(screen.getByRole('button', { name: 'Preview' }));

    expect(await screen.findByText(/Escrow Notes/i)).toBeInTheDocument();
    expect(screen.getByText(/Repair request still pending\./i)).toBeInTheDocument();
  });

  it('opens a preview immediately when a file row is selected', async () => {
    mockFetchBlob.mockResolvedValue({
      type: 'text/csv',
      text: async () => 'buyer_name,stage,last_contact\nMia Thompson,preapproval,2026-03-27',
    });
    const user = userEvent.setup();

    render(<DownloadsPage />);

    await screen.findByRole('button', { name: /dummy-disclosure-package\.pdf/i });
    await user.click(screen.getByRole('button', { name: /dummy-buyer-follow-up-plan\.csv/i }));

    expect(await screen.findByRole('columnheader', { name: 'buyer_name' })).toBeInTheDocument();
    expect(screen.getByText('Mia Thompson')).toBeInTheDocument();
    expect(mockReplace).not.toHaveBeenCalled();
    expect(window.location.search).toBe('?download=csv-1&preview=1');
  });

  it('renders CSV previews as a table', async () => {
    mockFetchBlob.mockResolvedValue(
      {
        type: 'text/csv',
        text: async () => 'buyer_name,stage,last_contact\nMia Thompson,preapproval,2026-03-27',
      },
    );
    const user = userEvent.setup();

    render(<DownloadsPage />);

    await screen.findByRole('button', { name: /dummy-disclosure-package\.pdf/i });
    await user.click(screen.getByRole('button', { name: /dummy-buyer-follow-up-plan\.csv/i }));
    await user.click(screen.getByRole('button', { name: 'Preview' }));

    expect(await screen.findByRole('columnheader', { name: 'buyer_name' })).toBeInTheDocument();
    expect(screen.getByText('Mia Thompson')).toBeInTheDocument();
  });

  it('shows image previews inline', async () => {
    mockFetchBlob.mockResolvedValue({ type: 'image/jpeg' });
    const user = userEvent.setup();

    render(<DownloadsPage />);

    await screen.findByRole('button', { name: /dummy-disclosure-package\.pdf/i });
    await user.click(screen.getByRole('button', { name: /listing-front\.jpg/i }));
    await user.click(screen.getByRole('button', { name: 'Preview' }));

    expect(await screen.findByAltText('listing-front.jpg preview')).toBeInTheDocument();
  });

  it('shows inline preview errors and preserves fallback actions', async () => {
    mockFetchBlob.mockRejectedValue(new Error('Preview load failed'));
    const user = userEvent.setup();

    render(<DownloadsPage />);

    await screen.findByRole('button', { name: /dummy-disclosure-package\.pdf/i });
    await user.click(screen.getByRole('button', { name: 'Preview' }));

    expect(await screen.findByText(/Preview unavailable: Preview load failed/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Open in New Tab' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Download' })).toBeInTheDocument();
    expect(mockNotifyError).toHaveBeenCalledWith('Preview load failed');
  });

  it('shows unsupported-file fallback without loading a preview blob', async () => {
    const user = userEvent.setup();

    render(<DownloadsPage />);

    await screen.findByRole('button', { name: /dummy-disclosure-package\.pdf/i });
    await user.click(screen.getByRole('button', { name: /mortgage-options\.xls/i }));
    await user.click(screen.getByRole('button', { name: 'Preview' }));

    expect(screen.getByText(/Preview not available for this file type/i)).toBeInTheDocument();
    expect(mockFetchBlob).not.toHaveBeenCalled();
  });

  it('keeps external open available as a separate action', async () => {
    const user = userEvent.setup();

    render(<DownloadsPage />);

    await screen.findByRole('button', { name: /dummy-disclosure-package\.pdf/i });
    await user.click(screen.getByRole('button', { name: 'Open in New Tab' }));

    expect(mockOpenBlobFile).toHaveBeenCalledWith('/api/downloads/pdf-1/file?disposition=inline', 'dummy-disclosure-package.pdf');
  });

  it('preserves preview mode in the URL when switching between selected files', async () => {
    window.history.replaceState({}, '', '/downloads?download=image-1&preview=1');
    mockFetchBlob.mockResolvedValue({
      type: 'text/markdown',
      text: async () => '# Escrow Notes\nRepair request still pending.',
    });
    const user = userEvent.setup();

    render(<DownloadsPage />);

    await screen.findByRole('button', { name: /dummy-deal-missing-items\.md/i });
    await user.click(screen.getByRole('button', { name: /dummy-deal-missing-items\.md/i }));

    expect(await screen.findByText(/Escrow Notes/i)).toBeInTheDocument();
    expect(window.location.search).toBe('?download=text-1&preview=1');
    expect(mockReplace).not.toHaveBeenCalled();
  });

  it('auto-opens a preview when the page is deep-linked with preview=1', async () => {
    window.history.replaceState({}, '', '/downloads?download=image-1&preview=1');
    mockFetchBlob.mockResolvedValue({ type: 'image/jpeg' });

    render(<DownloadsPage />);

    expect(await screen.findByAltText('listing-front.jpg preview')).toBeInTheDocument();
    expect(mockFetchBlob).toHaveBeenCalledWith('/api/downloads/image-1/file?disposition=inline');
  });

  it('updates selection from browser history changes without Next navigation', async () => {
    mockFetchBlob.mockResolvedValue({
      type: 'text/csv',
      text: async () => 'buyer_name,stage,last_contact\nMia Thompson,preapproval,2026-03-27',
    });
    const user = userEvent.setup();

    render(<DownloadsPage />);

    await screen.findByRole('button', { name: /dummy-disclosure-package\.pdf/i });
    await user.click(screen.getByRole('button', { name: /dummy-buyer-follow-up-plan\.csv/i }));
    expect(screen.getByRole('heading', { name: 'dummy-buyer-follow-up-plan.csv' })).toBeInTheDocument();

    await act(async () => {
      window.history.pushState({}, '', '/downloads?download=text-1');
      window.dispatchEvent(new PopStateEvent('popstate'));
    });

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'dummy-deal-missing-items.md' })).toBeInTheDocument();
    });
    expect(mockReplace).not.toHaveBeenCalled();
  });

  it('opens assistant context for the selected artifact reuse action', async () => {
    const dispatchSpy = jest.spyOn(window, 'dispatchEvent');
    const user = userEvent.setup();

    render(<DownloadsPage />);

    await screen.findByRole('button', { name: /dummy-disclosure-package\.pdf/i });
    await user.click(screen.getByRole('button', { name: 'Ask Assistant to Review' }));

    expect(dispatchSpy).toHaveBeenCalledWith(
      expect.objectContaining({
        type: 'assistant:set-context',
        detail: expect.objectContaining({
          open: true,
          prompt: 'Review managed download pdf-1',
          context: expect.objectContaining({ route: '/downloads', downloadId: 'pdf-1', filename: 'dummy-disclosure-package.pdf' }),
        }),
      }),
    );

    dispatchSpy.mockRestore();
  });
});
