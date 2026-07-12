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
  /** 撤回后回填撰写框用的本地快照(含附件,比后端 message 全) */
  snapshot: ComposePrefill
}

// 模块级单例:全局一份延迟发送队列
const pending = ref<PendingSend[]>([])
const nowMs = ref(Date.now())
let timer: ReturnType<typeof setInterval> | null = null

function ensureTimer() {
  if (timer) return
  timer = setInterval(() => {
    nowMs.value = Date.now()
    for (const item of pending.value) {
      if (item.status === 'counting' && nowMs.value >= item.sendAtMs) {
        item.status = 'sent'
        // 已发出状态展示 2.5s 后自动消失
        const id = item.outboxId
        setTimeout(() => remove(id), 2500)
      }
    }
    if (pending.value.length === 0 && timer) {
      clearInterval(timer)
      timer = null
    }
  }, 100)
}

function remove(outboxId: string) {
  const idx = pending.value.findIndex((p) => p.outboxId === outboxId)
  if (idx >= 0) pending.value.splice(idx, 1)
}

function track(opts: { outboxId: string; sendAt: string; snapshot: ComposePrefill }) {
  const sendAtMs = new Date(opts.sendAt).getTime()
  const total = Math.max(1000, sendAtMs - Date.now())
  pending.value.push({
    outboxId: opts.outboxId,
    sendAtMs,
    totalMs: total,
    status: 'counting',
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
    remove(outboxId)
    if (status === 409) {
      toast.error(t('undoSend.tooLate'))
    } else {
      toast.error(t('undoSend.cancelFailed'))
    }
  }
}

export function useUndoSend() {
  return { pending, nowMs, track, cancel }
}
