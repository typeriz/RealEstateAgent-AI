import '@testing-library/jest-dom';
import { render, screen, within } from '@testing-library/react';

import AttachmentPreviewList from './AttachmentPreviewList';

describe('AttachmentPreviewList', () => {
  it('renders staged attachments as an accessible list with stable targeting attributes', () => {
    render(
      <AttachmentPreviewList
        attachments={[
          {
            id: 'att-1',
            file: new File(['pdf'], 'sample-offer.pdf', { type: 'application/pdf' }),
            kind: 'pdf',
            source: 'upload',
            status: 'queued',
          },
        ]}
        onRemove={jest.fn()}
      />,
    );

    const list = screen.getByRole('list', { name: 'Staged attachments' });
    expect(list).toHaveAttribute('data-testid', 'staged-attachments');

    const item = within(list).getByRole('listitem');
    expect(item).toHaveAttribute('data-testid', 'staged-attachment');
    expect(item).toHaveAttribute('data-file-name', 'sample-offer.pdf');
    expect(item).toHaveTextContent('sample-offer.pdf');
    expect(item).toHaveTextContent(/queued/i);
  });
});
