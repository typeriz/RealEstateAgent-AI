import '@testing-library/jest-dom';
import { fireEvent, render, screen } from '@testing-library/react';

import DownloadsPanel, { type DownloadPreviewState, type ManagedDownloadItem } from './DownloadsPanel';

const items: ManagedDownloadItem[] = [
  {
    id: 'd1',
    filename: 'mortgage-options.xls',
    mime_type: 'application/vnd.ms-excel',
    file_size: 1200,
    category: 'spreadsheet',
    source_label: 'finance_export',
    assistant_accessible: true,
    metadata_url: '/api/downloads/d1',
    file_url: '/api/downloads/d1/file',
    app_url: '/downloads?download=d1',
    created_at: new Date().toISOString(),
  },
  {
    id: 'd2',
    filename: 'summary.pdf',
    mime_type: 'application/pdf',
    file_size: 4200,
    category: 'pdf',
    source_label: 'document_analysis',
    assistant_accessible: true,
    metadata_url: '/api/downloads/d2',
    file_url: '/api/downloads/d2/file',
    app_url: '/downloads?download=d2',
    created_at: new Date().toISOString(),
  },
  {
    id: 'd3',
    filename: 'notes.md',
    mime_type: 'text/markdown',
    file_size: 980,
    category: 'document',
    source_label: 'test_fixture',
    assistant_accessible: true,
    metadata_url: '/api/downloads/d3',
    file_url: '/api/downloads/d3/file',
    app_url: '/downloads?download=d3',
    created_at: new Date().toISOString(),
  },
];

const emptyPreview: DownloadPreviewState = {
  itemId: null,
  kind: null,
  status: 'idle',
  blobUrl: null,
  textContent: null,
  csvRows: null,
  error: null,
};

describe('DownloadsPanel', () => {
  it('renders multiple managed files and detail actions', () => {
    render(
      <DownloadsPanel
        items={items}
        selectedId="d1"
        search=""
        category="all"
        sort="newest"
        preview={emptyPreview}
        onSearchChange={jest.fn()}
        onCategoryChange={jest.fn()}
        onSortChange={jest.fn()}
        onSelect={jest.fn()}
        onPreview={jest.fn()}
        onOpenExternal={jest.fn()}
        onDownload={jest.fn()}
        onAttach={jest.fn()}
        onCopyLink={jest.fn()}
        onDelete={jest.fn()}
      />,
    );

    expect(screen.getAllByText('mortgage-options.xls').length).toBeGreaterThan(0);
    expect(screen.getByText('summary.pdf')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Preview' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Open in New Tab' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Attach to Email' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'document' })).toBeInTheDocument();
  });

  it('calls onSelect when a file row is clicked', () => {
    const onSelect = jest.fn();
    render(
      <DownloadsPanel
        items={items}
        selectedId="d1"
        search=""
        category="all"
        sort="newest"
        preview={emptyPreview}
        onSearchChange={jest.fn()}
        onCategoryChange={jest.fn()}
        onSortChange={jest.fn()}
        onSelect={onSelect}
        onPreview={jest.fn()}
        onOpenExternal={jest.fn()}
        onDownload={jest.fn()}
        onAttach={jest.fn()}
        onCopyLink={jest.fn()}
        onDelete={jest.fn()}
      />,
    );

    fireEvent.click(screen.getByRole('button', { name: /summary\.pdf/i }));
    expect(onSelect).toHaveBeenCalledWith('d2', expect.objectContaining({ id: 'd2', filename: 'summary.pdf' }));
  });

  it('renders text preview content for the selected file', () => {
    render(
      <DownloadsPanel
        items={items}
        selectedId="d3"
        search=""
        category="all"
        sort="newest"
        preview={{
          itemId: 'd3',
          kind: 'text',
          status: 'ready',
          blobUrl: null,
          textContent: '# Notes\nFollow up tomorrow.',
          csvRows: null,
          error: null,
        }}
        onSearchChange={jest.fn()}
        onCategoryChange={jest.fn()}
        onSortChange={jest.fn()}
        onSelect={jest.fn()}
        onPreview={jest.fn()}
        onOpenExternal={jest.fn()}
        onDownload={jest.fn()}
        onAttach={jest.fn()}
        onCopyLink={jest.fn()}
        onDelete={jest.fn()}
      />,
    );

    expect(screen.getByText('File Preview')).toBeInTheDocument();
    expect(screen.getByText(/# Notes/)).toBeInTheDocument();
    expect(screen.getByText(/Follow up tomorrow\./)).toBeInTheDocument();
  });

  it('renders an unsupported preview fallback for binary files', () => {
    render(
      <DownloadsPanel
        items={items}
        selectedId="d1"
        search=""
        category="all"
        sort="newest"
        preview={{
          itemId: 'd1',
          kind: 'unsupported',
          status: 'unsupported',
          blobUrl: null,
          textContent: null,
          csvRows: null,
          error: null,
        }}
        onSearchChange={jest.fn()}
        onCategoryChange={jest.fn()}
        onSortChange={jest.fn()}
        onSelect={jest.fn()}
        onPreview={jest.fn()}
        onOpenExternal={jest.fn()}
        onDownload={jest.fn()}
        onAttach={jest.fn()}
        onCopyLink={jest.fn()}
        onDelete={jest.fn()}
      />,
    );

    expect(screen.getByText(/Preview not available for this file type/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Open in New Tab' })).toBeInTheDocument();
  });
});
