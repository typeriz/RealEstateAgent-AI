import '@testing-library/jest-dom';
import { fireEvent, render, screen } from '@testing-library/react';

import DownloadsPanel, { type ManagedDownloadItem } from './DownloadsPanel';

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
];

describe('DownloadsPanel', () => {
  it('renders multiple managed files and detail actions', () => {
    render(
      <DownloadsPanel
        items={items}
        selectedId="d1"
        search=""
        category="all"
        sort="newest"
        onSearchChange={jest.fn()}
        onCategoryChange={jest.fn()}
        onSortChange={jest.fn()}
        onSelect={jest.fn()}
        onOpen={jest.fn()}
        onDownload={jest.fn()}
        onAttach={jest.fn()}
        onCopyLink={jest.fn()}
        onDelete={jest.fn()}
      />,
    );

    expect(screen.getAllByText('mortgage-options.xls').length).toBeGreaterThan(0);
    expect(screen.getByText('summary.pdf')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Attach to Email' })).toBeInTheDocument();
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
        onSearchChange={jest.fn()}
        onCategoryChange={jest.fn()}
        onSortChange={jest.fn()}
        onSelect={onSelect}
        onOpen={jest.fn()}
        onDownload={jest.fn()}
        onAttach={jest.fn()}
        onCopyLink={jest.fn()}
        onDelete={jest.fn()}
      />,
    );

    fireEvent.click(screen.getByRole('button', { name: /summary\.pdf/i }));
    expect(onSelect).toHaveBeenCalledWith('d2');
  });
});
