/**
 * 电脑端外卖玩法状态请求封装：管理 POST /api/delivery、幂等 opId 与 409 冲突同步。
 */
import { ref } from 'vue'
import type { ShallowRef } from 'vue'
import type { DeliveryAction } from '../../shared/delivery'
import type { Game } from '../../shared/game'

interface DeliveryApiResponse {
  game?: Game
  error?: string
}

let localOpSeq = 0

export function useDelivery(
  game: ShallowRef<Game | undefined>,
  applyGame: (next: Game) => void,
) {
  const pending = ref(false)
  const toast = ref('')
  const toastTone = ref<'info' | 'warn' | 'error'>('info')

  function showToast(msg: string, tone: 'info' | 'warn' | 'error' = 'info') {
    toast.value = msg
    toastTone.value = tone
  }

  async function sendDelivery(action: DeliveryAction, opts?: { silentBusy?: boolean }): Promise<boolean> {
    if (!game.value) return false
    // 高频时钟同步或坐标同步在有用户请求进行中时直接让位，避免阻塞点击交互
    if (pending.value && opts?.silentBusy) return false
    pending.value = true
    const opId = `op-${Date.now()}-${++localOpSeq}`
    try {
      const response = await fetch('/api/delivery', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          version: game.value.version,
          opId,
          action,
        }),
      })
      const data = (await response.json().catch(() => ({}))) as DeliveryApiResponse
      if (data.game) {
        applyGame(data.game)
      }
      if (response.status === 409) {
        showToast(data.error || '进度有变化，已同步最新存档。', 'warn')
        return false
      }
      if (!response.ok) {
        showToast(data.error || '当前无法执行此操作。', 'error')
        return false
      }
      if (!opts?.silentBusy) {
        toast.value = ''
      }
      return true
    } catch {
      showToast('网络中断，请稍后重试或刷新读取进度。', 'error')
      return false
    } finally {
      pending.value = false
    }
  }

  return { pending, toast, toastTone, showToast, sendDelivery }
}
