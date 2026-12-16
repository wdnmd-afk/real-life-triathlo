/**
 * 首页商店前端请求封装：管理 POST /api/shop、幂等 opId 与 409 版本冲突同步。
 */
import { ref } from 'vue'
import type { ShallowRef } from 'vue'
import type { Game } from '../../shared/game'
import type { ShopAction } from '../../shared/shop'

interface ShopApiResponse {
  game?: Game
  error?: string
  notice?: string
}

let shopOpSeq = 0

export function useShop(
  game: ShallowRef<Game | undefined>,
  applyGame: (next: Game) => void,
) {
  const shopBusy = ref(false)
  const shopMsg = ref('')
  const shopMsgTone = ref<'ok' | 'warn' | 'error'>('ok')

  async function sendShop(action: ShopAction): Promise<boolean> {
    if (!game.value || shopBusy.value) return false
    shopBusy.value = true
    const opId = `shop-${Date.now()}-${++shopOpSeq}`
    try {
      const response = await fetch('/api/shop', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          version: game.value.version,
          opId,
          action,
        }),
      })
      const data = (await response.json().catch(() => ({}))) as ShopApiResponse
      if (data.game) {
        applyGame(data.game)
      }
      if (response.status === 409) {
        shopMsg.value = data.error || '存档余额已更新，请核对后再操作。'
        shopMsgTone.value = 'warn'
        return false
      }
      if (!response.ok) {
        shopMsg.value = data.error || '购买或切换失败，请稍后重试。'
        shopMsgTone.value = 'error'
        return false
      }
      shopMsg.value = data.notice || '操作已保存。'
      shopMsgTone.value = 'ok'
      return true
    } catch {
      shopMsg.value = '网络异常，未能完成商店操作。'
      shopMsgTone.value = 'error'
      return false
    } finally {
      shopBusy.value = false
    }
  }

  return { shopBusy, shopMsg, shopMsgTone, sendShop }
}
