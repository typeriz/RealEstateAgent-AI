import '@testing-library/jest-dom';
import { render, screen } from '@testing-library/react';
import { axe } from 'jest-axe';

import ListingDetail from './ListingDetail';

const listing = {
  address: { full: '123 Main St' },
  listPrice: 1250000,
  status: 'Active',
  photos: ['https://example.com/1.jpg', 'https://example.com/2.jpg'],
  bedrooms: 3,
  bathrooms: 2,
  property: { area: 1800 },
  listDate: '2026-04-10T00:00:00.000Z',
  remarks: 'Bright and renovated.',
  agent: { firstName: 'Jane', lastName: 'Doe' },
  office: { name: 'Example Realty' },
} as any;

const axeOptions = {
  rules: {
    region: { enabled: false },
  },
};

describe('ListingDetail', () => {
  it('labels photo picker controls for screen readers', () => {
    render(<ListingDetail listing={listing} onClose={jest.fn()} />);

    expect(screen.getByRole('button', { name: 'View photo 1 of 2' })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByRole('button', { name: 'View photo 2 of 2' })).toHaveAttribute('aria-pressed', 'false');
  });

  it('has no obvious accessibility violations', async () => {
    const { container } = render(<ListingDetail listing={listing} onClose={jest.fn()} />);

    expect(await axe(container, axeOptions)).toHaveNoViolations();
  });
});
