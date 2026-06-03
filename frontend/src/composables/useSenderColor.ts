import { computed } from 'vue'

function hashString(str: string): number {
  let hash = 0
  for (let i = 0; i < str.length; i++) {
    hash = ((hash << 5) - hash + str.charCodeAt(i)) | 0
  }
  return Math.abs(hash)
}

export function senderHue(email: string): number {
  return hashString(email.toLowerCase()) % 360
}

export function senderColor(email: string, saturation = 65, lightness = 58): string {
  return `hsl(${senderHue(email)}, ${saturation}%, ${lightness}%)`
}

export function senderColorSoft(email: string, alpha = 0.12): string {
  const h = senderHue(email)
  return `hsla(${h}, 70%, 60%, ${alpha})`
}

export function useSenderColor(emailGetter: () => string) {
  const hue = computed(() => senderHue(emailGetter()))
  const color = computed(() => senderColor(emailGetter()))
  const soft = computed(() => senderColorSoft(emailGetter()))
  const gradient = computed(() => {
    const h = hue.value
    return `radial-gradient(ellipse at 30% 20%, hsla(${h}, 50%, 60%, 0.06) 0%, transparent 70%)`
  })

  return { hue, color, soft, gradient }
}
