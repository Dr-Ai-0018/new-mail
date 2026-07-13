import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'

vi.mock('@/api/emails', () => ({ cancelOutbox: vi.fn() }))
vi.mock('@/composables/useToast', () => ({
  useToast: () => ({ info: vi.fn(), error: vi.fn() }),
}))

import * as emailApi from '@/api/emails'
import { useUndoSend } from '../useUndoSend'
import { useUiStore } from '@/stores/ui'

describe('useUndoSend', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-07-12T12:00:00Z'))
    setActivePinia(createPinia())
    useUndoSend().dispose()
  })

  afterEach(() => {
    useUndoSend().dispose()
    vi.useRealTimers()
  })

  it('uses one cleanup-safe timer for sent-state expiry', () => {
    const undo = useUndoSend()
    undo.track({
      outboxId: 'out-1',
      sendAt: new Date(Date.now() + 1000).toISOString(),
      snapshot: { to: 'one@example.com' },
    })

    expect(vi.getTimerCount()).toBe(1)
    vi.advanceTimersByTime(1000)
    expect(undo.pending.value[0]?.status).toBe('sent')
    vi.advanceTimersByTime(2500)
    expect(undo.pending.value).toHaveLength(0)
    expect(vi.getTimerCount()).toBe(0)
  })

  it('keeps a send visible and retryable after a transient cancel failure', async () => {
    vi.mocked(emailApi.cancelOutbox).mockRejectedValueOnce({ status: 500 })
    const undo = useUndoSend()
    undo.track({
      outboxId: 'out-2',
      sendAt: new Date(Date.now() + 5000).toISOString(),
      snapshot: { to: 'two@example.com' },
    })

    await undo.cancel('out-2')

    expect(undo.pending.value[0]?.status).toBe('counting')
  })

  it('restores the complete local snapshot after a successful cancel', async () => {
    vi.mocked(emailApi.cancelOutbox).mockResolvedValueOnce({
      status: 'cancelled',
      outboxId: 'out-3',
      message: { to: [], cc: [], bcc: [], subject: '', textBody: '', htmlBody: '' },
    })
    const undo = useUndoSend()
    const snapshot = {
      to: 'three@example.com',
      subject: 'Restore me',
      body: '<p>Body</p>',
      attachments: [{ blobId: 'blob-1', name: 'a.txt', type: 'text/plain', size: 3 }],
    }
    undo.track({
      outboxId: 'out-3',
      sendAt: new Date(Date.now() + 5000).toISOString(),
      snapshot,
    })

    await undo.cancel('out-3')

    expect(undo.pending.value).toHaveLength(0)
    expect(useUiStore().composePrefill).toEqual(snapshot)
    expect(useUiStore().composeOpen).toBe(true)
  })
})
