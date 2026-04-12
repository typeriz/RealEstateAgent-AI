import '@testing-library/jest-dom';
import { render, screen } from '@testing-library/react';

import ChatMessageList from './ChatMessageList';

jest.mock('./ChatMessage', () => ({ message }: { message: { content: string } }) => (
  <div>{message.content}</div>
));

jest.mock('./EmptyStatePrompts', () => () => <div>Empty state</div>);

describe('ChatMessageList', () => {
  it('renders a dedicated transcript scroll region', () => {
    render(
      <ChatMessageList
        messages={[{ id: '1', content: 'Transcript message' } as any]}
        messagesRef={{ current: null }}
      />,
    );

    const transcript = screen.getByRole('log', { name: 'Conversation transcript' });

    expect(transcript).toHaveClass('messageScroller');
    expect(transcript).toHaveAttribute('tabindex', '0');
    expect(transcript.firstElementChild).toHaveClass('messageScrollerInner');
  });

  it('renders transcript messages in chronological order', () => {
    render(
      <ChatMessageList
        messages={[
          { id: '1', content: 'Older message' } as any,
          { id: '2', content: 'Newer message' } as any,
        ]}
        messagesRef={{ current: null }}
      />,
    );

    const rendered = screen.getAllByText(/message$/i);
    expect(rendered[0]).toHaveTextContent('Older message');
    expect(rendered[1]).toHaveTextContent('Newer message');
  });

  it('shows the empty state when no messages exist', () => {
    render(<ChatMessageList messages={[]} messagesRef={{ current: null }} />);

    expect(screen.getByText('Empty state')).toBeInTheDocument();
  });
});
