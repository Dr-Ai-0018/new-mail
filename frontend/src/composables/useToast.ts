import { ref } from 'vue'

export type ToastType = 'success' | 'error' | 'info'

export interface ToastItem {
  id: number
  type: ToastType
  message: string
}

// 模块级单例：全局共享一份 toast 队列
const toasts = ref<ToastItem[]>([])
let seq = 0

const DEFAULT_DURATION = 3000

function dismiss(id: number) {
  const idx = toasts.value.findIndex((t) => t.id === id)
  if (idx >= 0) toasts.value.splice(idx, 1)
}

function show(message: string, type: ToastType = 'info', duration = DEFAULT_DURATION): number {
  const id = ++seq
  toasts.value.push({ id, type, message })
  if (duration > 0) {
    setTimeout(() => dismiss(id), duration)
  }
  return id
}

export function useToast() {
  return {
    toasts,
    success: (message: string) => show(message, 'success'),
    error: (message: string) => show(message, 'error'),
    info: (message: string) => show(message, 'info'),
    dismiss,
  }
}
