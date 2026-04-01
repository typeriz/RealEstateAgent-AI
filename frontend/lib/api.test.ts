import { TextDecoder, TextEncoder } from 'util';

import { fetchJson, streamJsonEvents } from './api';

describe('api error parsing', () => {
  const originalFetch = global.fetch;

  beforeEach(() => {
    Object.assign(global, { TextEncoder, TextDecoder });
    Object.defineProperty(window, 'localStorage', {
      value: {
        getItem: jest.fn(() => null),
      },
      configurable: true,
    });
  });

  afterEach(() => {
    global.fetch = originalFetch;
    jest.restoreAllMocks();
  });

  it('surfaces JSON detail errors as readable messages', async () => {
    global.fetch = jest.fn().mockResolvedValue({
      ok: false,
      status: 400,
      text: async () => '{"detail":"Enter a valid email address before sending."}',
    } as Response);

    await expect(fetchJson('/integrations/mail/drafts')).rejects.toThrow('Enter a valid email address before sending.');
  });

  it('flushes a final complete event even when the stream closes without a trailing separator', async () => {
    const chunks = [
      'event: status\ndata: {"text":"Analyzing context..."}\n\n',
      'event: complete\ndata: {"id":"final-message","content":"done"}',
    ];
    const reader = {
      read: jest
        .fn()
        .mockResolvedValueOnce({ done: false, value: new TextEncoder().encode(chunks[0]) })
        .mockResolvedValueOnce({ done: false, value: new TextEncoder().encode(chunks[1]) })
        .mockResolvedValueOnce({ done: true, value: undefined }),
    };

    global.fetch = jest.fn().mockResolvedValue({
      ok: true,
      body: { getReader: () => reader },
    } as Response);

    const onStatus = jest.fn();
    const onComplete = jest.fn();

    await streamJsonEvents('/assistant/test-stream', {}, { onStatus, onComplete });

    expect(onStatus).toHaveBeenCalledWith({ text: 'Analyzing context...' });
    expect(onComplete).toHaveBeenCalledWith({ id: 'final-message', content: 'done' });
  });

  it('throws when the assistant stream closes before a complete event arrives', async () => {
    const reader = {
      read: jest
        .fn()
        .mockResolvedValueOnce({ done: false, value: new TextEncoder().encode('event: status\ndata: {"text":"Analyzing context..."}\n\n') })
        .mockResolvedValueOnce({ done: true, value: undefined }),
    };

    global.fetch = jest.fn().mockResolvedValue({
      ok: true,
      body: { getReader: () => reader },
    } as Response);

    await expect(streamJsonEvents('/assistant/test-stream', {}, { onComplete: jest.fn() })).rejects.toThrow(
      'Assistant stream ended before completion.',
    );
  });
});
