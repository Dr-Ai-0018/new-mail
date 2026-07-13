import { ref } from 'vue'
import * as emailApi from '@/api/emails'
import { useUiStore, type ComposePrefill } from '@/stores/ui'
import { useToast } from '@/composables/useToast'
import { i18n } from '@/i18n'

export type PendingStatus = 'counting' | 'cancelling' | 'sent'

export interface PendingSend {
  outboxId: string
  sendAtMs: number
  totalMs: number
  status: PendingStatus
  removeAtMs: number | null
  /** 撤回后回填撰写框用的本地快照(含附件,比后端 message 全) */
  snapshot: ComposePrefill
}

// 模块级单例:全局一份延迟发送队列
const pending = ref<PendingSend[]>([])
const nowMs = ref(Date.now())
let timer: ReturnType<typeof setInterval> | null = null

function stopTimer() {
  if (!timer) return
  clearInterval(timer)
  timer = null
}

function ensureTimer() {
  if (timer) return
  timer = setInterval(() => {
    nowMs.value = Date.now()
    for (const item of pending.value) {
      if (item.status === 'counting' && nowMs.value >= item.sendAtMs) {
        item.status = 'sent'
        item.removeAtMs = nowMs.value + 2500
      }
    }
    const expired = pending.value
      .filter((item) => item.status === 'sent' && item.removeAtMs !== null && nowMs.value >= item.removeAtMs)
      .map((item) => item.outboxId)
    for (const id of expired) remove(id)
    if (pending.value.length === 0) {
      stopTimer()
    }
  }, 100)
}

function remove(outboxId: string) {
  const idx = pending.value.findIndex((p) => p.outboxId === outboxId)
  if (idx >= 0) pending.value.splice(idx, 1)
  if (pending.value.length === 0) stopTimer()
}

function track(opts: { outboxId: string; sendAt: string; snapshot: ComposePrefill }) {
  const sendAtMs = new Date(opts.sendAt).getTime()
  const total = Math.max(1000, sendAtMs - Date.now())
  remove(opts.outboxId)
  pending.value.push({
    outboxId: opts.outboxId,
    sendAtMs,
    totalMs: total,
    status: 'counting',
    removeAtMs: null,
    snapshot: opts.snapshot,
  })
  nowMs.value = Date.now()
  ensureTimer()
}

async function cancel(outboxId: string) {
  const item = pending.value.find((p) => p.outboxId === outboxId)
  if (!item || item.status !== 'counting') return
  item.status = 'cancelling'
  const toast = useToast()
  const t = i18n.global.t
  try {
    await emailApi.cancelOutbox(outboxId)
    remove(outboxId)
    // 撤回成功:内容回填撰写框
    useUiStore().openComposeWith(item.snapshot)
    toast.info(t('undoSend.restored'))
  } catch (e: unknown) {
    const status = (e as { status?: number })?.status
    if (status === 409) {
      remove(outboxId)
      toast.error(t('undoSend.tooLate'))
    } else {
      nowMs.value = Date.now()
      if (nowMs.value < item.sendAtMs) {
        item.status = 'counting'
      } else {
        item.status = 'sent'
        item.removeAtMs = nowMs.value + 2500
      }
      ensureTimer()
      toast.error(t('undoSend.cancelFailed'))
    }
  }
}

function dispose() {
  stopTimer()
  pending.value.splice(0)
}

export function useUndoSend() {
  return { pending, nowMs, track, cancel, dispose }
}
