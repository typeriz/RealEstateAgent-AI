import '@testing-library/jest-dom';
import { fireEvent, render, screen } from '@testing-library/react';

import ChatComposer from './ChatComposer';

describe('ChatComposer', () => {
  it('shows a stop button while an assistant response is streaming', () => {
    const onStop = jest.fn();

    render(
      <ChatComposer
        value="Need an update"
        onChange={jest.fn()}
        onSend={jest.fn()}
        onStop={onStop}
        canStop
        attachments={[]}
        onRemoveAttachment={jest.fn()}
        onAddFiles={jest.fn()}
        loading
        uploading={false}
        error={null}
        templates={[]}
        onApplyTemplate={jest.fn()}
      />,
    );

    fireEvent.click(screen.getByRole('button', { name: /stop generation/i }));

    expect(onStop).toHaveBeenCalled();
    expect(screen.queryByRole('button', { name: /send/i })).not.toBeInTheDocument();
  });
});
