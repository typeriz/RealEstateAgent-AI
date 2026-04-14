import '@testing-library/jest-dom';
import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import DownloadsPage from './page';

const mockFetchJson = jest.fn();
const mockFetchBlob = jest.fn();
const mockSendJson = jest.fn();
const mockSendFormData = jest.fn();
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
  sendFormData: (...args: unknown[]) => mockSendFormData(...args),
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
      document_id: null,
      tc_ingest_status: 'not_requested',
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
      document_id: null,
      tc_ingest_status: 'not_requested',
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
      document_id: null,
      tc_ingest_status: 'not_requested',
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
      document_id: null,
      tc_ingest_status: 'not_requested',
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
      document_id: null,
      tc_ingest_status: 'not_requested',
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
    mockSendFormData.mockReset();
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
      if (path.startsWith('/leads?')) {
        return Promise.resolve([
          { id: 41, name: 'Mia Thompson', stage: 'offer' },
        ]);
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

  it('uploads files from the downloads shelf and refreshes into the new TC-ready state', async () => {
    const user = userEvent.setup();
    const uploadedItem = {
      id: 'upload-1',
      filename: 'tc-intake.pdf',
      mime_type: 'application/pdf',
      file_size: 2400,
      category: 'pdf',
      source_label: 'manual_upload',
      assistant_accessible: true,
      document_id: 'doc-1',
      tc_ingest_status: 'ready',
      related_entity_type: 'lead',
      related_entity_id: 41,
      tags: ['purchase_agreement'],
      metadata_url: '/api/downloads/upload-1',
      file_url: '/api/downloads/upload-1/file',
      app_url: '/downloads?download=upload-1',
      created_at: '2026-03-31T20:00:00Z',
    };
    mockSendFormData.mockResolvedValue({ items: [uploadedItem] });
    mockFetchJson.mockImplementation((path: string) => {
      if (path.startsWith('/downloads?')) {
        return Promise.resolve({ items: [uploadedItem, ...downloadsResponse.items] });
      }
      if (path.startsWith('/leads?')) {
        return Promise.resolve([{ id: 41, name: 'Mia Thompson', stage: 'offer' }]);
      }
      return Promise.reject(new Error(`Unexpected fetchJson path: ${path}`));
    });

    render(<DownloadsPage />);

    await screen.findByRole('button', { name: /Upload Files/i });
    await user.click(screen.getByRole('button', { name: /Upload Files/i }));
    expect(screen.getByText(/Upload files into Downloads/i)).toBeInTheDocument();

    await user.type(screen.getByLabelText(/Search leads/i), 'Mia');
    expect(await screen.findByRole('button', { name: /Mia Thompson/i })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /Mia Thompson/i }));
    await user.click(screen.getByLabelText(/Make available to TC/i));

    const input = screen.getByLabelText(/Choose files/i) as HTMLInputElement;
    const file = new File(['pdf-body'], 'tc-intake.pdf', { type: 'application/pdf' });
    await user.upload(input, file);
    await user.click(screen.getByRole('button', { name: /^Upload$/i }));

    await waitFor(() => expect(mockSendFormData).toHaveBeenCalledWith('/downloads/upload', expect.any(FormData)));
    expect(await screen.findByRole('heading', { name: 'tc-intake.pdf' })).toBeInTheDocument();
    expect(screen.getByText(/TC-ready document linked to lead/i)).toBeInTheDocument();
    expect(mockNotifySuccess).toHaveBeenCalledWith(expect.stringMatching(/uploaded/i));
  });

  it('links an existing download to a lead for TC without re-uploading', async () => {
    const user = userEvent.setup();
    mockSendJson.mockResolvedValue({
      ...downloadsResponse.items[0],
      related_entity_type: 'lead',
      related_entity_id: 41,
      document_id: 'doc-linked-1',
      tc_ingest_status: 'ready',
    });

    render(<DownloadsPage />);

    await screen.findByRole('button', { name: /dummy-disclosure-package\.pdf/i });
    await user.click(screen.getByRole('button', { name: /Link to Lead \/ TC/i }));
    await user.type(screen.getByLabelText(/Search leads/i), 'Mia');
    await user.click(await screen.findByRole('button', { name: /Mia Thompson/i }));
    await user.click(screen.getByLabelText(/Make available to TC/i));
    await user.click(screen.getByRole('button', { name: /^Link File$/i }));

    await waitFor(() =>
      expect(mockSendJson).toHaveBeenCalledWith('/downloads/pdf-1/link', {
        related_entity_type: 'lead',
        related_entity_id: 41,
        ingest_for_tc: true,
      }),
    );
    expect(mockNotifySuccess).toHaveBeenCalledWith(expect.stringMatching(/linked/i));
  });
});
