import { render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import App from '../App';
import { subscribeToDataEvents } from '../services/api';

describe('Phase 9 SSE Client & Sync Monitor UI Removal', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('does not render any Sync Monitor navigation or route in App', () => {
    render(<App />);
    expect(screen.queryByRole('button', { name: /Sync Monitor/i })).not.toBeInTheDocument();
    expect(screen.queryByText(/Synchronization Monitor/i)).not.toBeInTheDocument();
  });

  it('handles SSE subscription, dataset updates, and reconnection recovery', () => {
    const listeners: Record<string, Array<(e?: MessageEvent) => void>> = {};
    const mockSource = {
      addEventListener: vi.fn((type: string, cb: (e?: MessageEvent) => void) => {
        listeners[type] = listeners[type] || [];
        listeners[type].push(cb);
      }),
      onerror: null as null | (() => void),
      close: vi.fn(),
    };
    const origEventSource = globalThis.EventSource;
    (globalThis as unknown as { EventSource: unknown }).EventSource = vi.fn(() => mockSource);

    const onUpdate = vi.fn();
    const onStatus = vi.fn();
    const unsub = subscribeToDataEvents(onUpdate, onStatus);

    listeners['connected']?.[0]?.();
    expect(onStatus).toHaveBeenCalledWith(true);

    listeners['map_updated']?.[0]?.({ data: JSON.stringify({ data: { dataset_version: 4 } }) } as MessageEvent);
    expect(onUpdate).toHaveBeenCalledWith('map_updated', { dataset_version: 4 });

    // Simulate connection loss then reconnection
    mockSource.onerror?.();
    expect(onStatus).toHaveBeenCalledWith(false);
    listeners['connected']?.[0]?.();
    expect(onUpdate).toHaveBeenCalledWith('reconnected_recovery', { recovered: true });

    unsub();
    expect(mockSource.close).toHaveBeenCalled();
    (globalThis as unknown as { EventSource: unknown }).EventSource = origEventSource;
  });
});
