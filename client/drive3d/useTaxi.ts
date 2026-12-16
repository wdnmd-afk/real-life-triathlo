/**
 * 电脑端网约车玩法状态请求封装：管理 POST /api/taxi、幂等 opId 与 409 乐观锁同步。
 */
import { ref } from 'vue'
import type { ShallowRef } from 'vue'
import type { Game } from '../../shared/game'
import type { TaxiAction, TaxiRideOrder } from '../../shared/taxi'

export interface TaxiApiResponse {
  ok: boolean
  game?: Game
  error?: string
  notice?: string
  verifyOk?: boolean
  completedOrder?: TaxiRideOrder
  licenseSuspendedNow?: boolean
}

let localTaxiOpSeq = 0

export function useTaxi(
  game: ShallowRef<Game | undefined>,
  applyGame: (next: Game) => void,
) {
  const pending = ref(false)
  const lastError = ref('')

  async function sendTaxi(
    action: TaxiAction,
    opts?: { silentBusy?: boolean },
  ): Promise<TaxiApiResponse> {
    if (!game.value) return { ok: false, error: '存档尚未加载完成' }
    if (pending.value && opts?.silentBusy) {
      return { ok: false, error: 'busy' }
    }
    pending.value = true
    const opId = `txop-${Date.now()}-${++localTaxiOpSeq}`
    try {
      const response = await fetch('/api/taxi', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          version: game.value.version,
          opId,
          action,
        }),
      })
      const data = (await response.json().catch(() => ({}))) as Omit<TaxiApiResponse, 'ok'>
      if (data.game) {
        applyGame(data.game)
      }
      if (response.status === 409) {
        lastError.value = data.error || '网约车状态已同步，请重试。'
        return { ok: false, ...data }
      }
      if (!response.ok) {
        lastError.value = data.error || '当前无法执行该操作。'
        return { ok: false, ...data }
      }
      lastError.value = ''
      return { ok: true, ...data }
    } catch {
      lastError.value = '网络连接中断，请稍后重试。'
      return { ok: false, error: lastError.value }
    } finally {
      pending.value = false
    }
  }

  return { pending, lastError, sendTaxi }
}
