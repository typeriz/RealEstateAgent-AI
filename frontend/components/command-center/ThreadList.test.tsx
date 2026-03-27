import '@testing-library/jest-dom';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import ThreadList from './ThreadList';

const sessions = [
  {
    id: 'session-1',
    title: 'Mortgage options for Willow Lane',
    summary: 'Compared fixed and ARM scenarios.',
    route: '/finance',
    created_at: '2026-03-26T18:00:00.000Z',
    updated_at: '2026-03-27T17:30:00.000Z',
  },
  {
    id: 'session-2',
    title: 'Client follow-up draft',
    summary: 'Prepared a listing outreach note.',
    route: '/mail',
    created_at: '2026-03-25T18:00:00.000Z',
    updated_at: '2026-03-27T12:00:00.000Z',
  },
];

describe('ThreadList', () => {
  it('opens the active thread menu as a compact bubble and supports rename', async () => {
    const user = userEvent.setup();
    const onRename = jest.fn().mockResolvedValue(undefined);

    render(
      <ThreadList
        open
        sessions={sessions}
        pinnedIds={[]}
        threadLabels={{}}
        onLabelsChange={jest.fn()}
        onTogglePinned={jest.fn()}
        activeSessionId="session-1"
        onOpen={jest.fn()}
        onNewChat={jest.fn()}
        onRename={onRename}
        onDelete={jest.fn().mockResolvedValue(undefined)}
        onClose={jest.fn()}
      />,
    );

    await user.click(screen.getByText('Mortgage options for Willow Lane'));

    expect(screen.getByText(/Updated /i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Pin' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Rename' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Delete' })).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Rename' }));
    const input = screen.getByDisplayValue('Mortgage options for Willow Lane');
    await user.clear(input);
    await user.type(input, 'Updated mortgage comparison');
    await user.click(screen.getByRole('button', { name: 'Save' }));

    expect(onRename).toHaveBeenCalledWith('session-1', 'Updated mortgage comparison');
  });

  it('opens a different thread when its row is clicked and keeps actions tucked away', async () => {
    const user = userEvent.setup();
    const onOpen = jest.fn();

    render(
      <ThreadList
        open
        sessions={sessions}
        pinnedIds={[]}
        threadLabels={{}}
        onLabelsChange={jest.fn()}
        onTogglePinned={jest.fn()}
        activeSessionId="session-1"
        onOpen={onOpen}
        onNewChat={jest.fn()}
        onRename={jest.fn().mockResolvedValue(undefined)}
        onDelete={jest.fn().mockResolvedValue(undefined)}
        onClose={jest.fn()}
      />,
    );

    await user.click(screen.getByText('Client follow-up draft'));

    expect(onOpen).toHaveBeenCalledWith('session-2');
    expect(screen.queryByRole('button', { name: 'Rename' })).not.toBeInTheDocument();
  });
});
