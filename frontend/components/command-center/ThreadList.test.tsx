import '@testing-library/jest-dom';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import ThreadList from './ThreadList';
import styles from './CommandCenter.module.css';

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
  it('keeps selection controls hidden until selection mode is enabled', async () => {
    const user = userEvent.setup();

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
        onRename={jest.fn().mockResolvedValue(undefined)}
        onDelete={jest.fn().mockResolvedValue(undefined)}
        onClose={jest.fn()}
      />,
    );

    expect(screen.queryByLabelText('Select Mortgage options for Willow Lane')).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Select' }));

    expect(screen.getByLabelText('Select Mortgage options for Willow Lane')).toBeInTheDocument();
    expect(screen.getByLabelText('Select Client follow-up draft')).toBeInTheDocument();
  });

  it('uses labeled search and rename fields', async () => {
    const user = userEvent.setup();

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
        onRename={jest.fn().mockResolvedValue(undefined)}
        onDelete={jest.fn().mockResolvedValue(undefined)}
        onClose={jest.fn()}
      />,
    );

    expect(screen.getByLabelText('Search threads')).toHaveAttribute('name', 'thread_search');

    await user.click(screen.getByRole('button', { name: /Thread options for Mortgage options for Willow Lane/i }));
    await user.click(screen.getByRole('button', { name: 'Rename' }));

    expect(screen.getByLabelText('Thread title')).toHaveAttribute('name', 'thread_title');
  });

  it('opens the active thread menu and supports rename', async () => {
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

    await user.click(screen.getByRole('button', { name: /Thread options for Mortgage options for Willow Lane/i }));

    expect(screen.getByText('Thread details')).toBeInTheDocument();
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

  it('deletes a thread from the active menu', async () => {
    const user = userEvent.setup();
    const onDelete = jest.fn().mockResolvedValue(undefined);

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
        onRename={jest.fn().mockResolvedValue(undefined)}
        onDelete={onDelete}
        onClose={jest.fn()}
      />,
    );

    await user.click(screen.getByRole('button', { name: /Thread options for Mortgage options for Willow Lane/i }));
    await user.click(screen.getByRole('button', { name: 'Delete' }));

    expect(onDelete).toHaveBeenCalledWith('session-1');
  });

  it('opens a different thread from the inbox row', async () => {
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

    await user.click(screen.getByRole('button', { name: 'Client follow-up draft' }));

    expect(onOpen).toHaveBeenCalledWith('session-2');
  });

  it('keeps the active row content aligned with title, summary, and options in the same card', () => {
    const { container } = render(
      <ThreadList
        open
        sessions={sessions}
        pinnedIds={['session-1']}
        threadLabels={{}}
        onLabelsChange={jest.fn()}
        onTogglePinned={jest.fn()}
        activeSessionId="session-1"
        onOpen={jest.fn()}
        onNewChat={jest.fn()}
        onRename={jest.fn().mockResolvedValue(undefined)}
        onDelete={jest.fn().mockResolvedValue(undefined)}
        onClose={jest.fn()}
      />,
    );

    const activeRow = container.querySelector(`.${styles.threadButtonActive}`);
    const content = activeRow?.querySelector(`.${styles.threadContent}`);

    expect(activeRow).not.toBeNull();
    expect(content).not.toBeNull();
    expect(screen.getByText('Mortgage options for Willow Lane')).toBeInTheDocument();
    expect(screen.getByText('Compared fixed and ARM scenarios.')).toBeInTheDocument();
    expect(activeRow?.querySelector(`.${styles.threadPinnedBadge}`)).not.toBeNull();
    expect(screen.getByRole('button', { name: /Thread options for Mortgage options for Willow Lane/i })).toBeInTheDocument();
  });

  it('keeps the visible title and summary stable when the active row menu opens', async () => {
    const user = userEvent.setup();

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
        onRename={jest.fn().mockResolvedValue(undefined)}
        onDelete={jest.fn().mockResolvedValue(undefined)}
        onClose={jest.fn()}
      />,
    );

    await user.click(screen.getByRole('button', { name: /Thread options for Mortgage options for Willow Lane/i }));

    expect(screen.getByRole('button', { name: 'Pin' })).toBeInTheDocument();
    expect(screen.getAllByText('Mortgage options for Willow Lane')).toHaveLength(1);
    expect(screen.getByText('Compared fixed and ARM scenarios.')).toBeInTheDocument();
  });

  it('does not render invalid dates for malformed session timestamps', () => {
    render(
      <ThreadList
        open
        sessions={[
          {
            id: 'session-bad-date',
            title: 'Broken timestamp thread',
            summary: 'Should still render cleanly.',
            route: '/command-center',
            created_at: '',
            updated_at: 'not-a-date',
          },
        ]}
        pinnedIds={[]}
        threadLabels={{}}
        onLabelsChange={jest.fn()}
        onTogglePinned={jest.fn()}
        activeSessionId="session-bad-date"
        onOpen={jest.fn()}
        onNewChat={jest.fn()}
        onRename={jest.fn().mockResolvedValue(undefined)}
        onDelete={jest.fn().mockResolvedValue(undefined)}
        onClose={jest.fn()}
      />,
    );

    expect(screen.queryByText('Invalid Date')).not.toBeInTheDocument();
    expect(screen.getByText('Broken timestamp thread')).toBeInTheDocument();
  });
});
