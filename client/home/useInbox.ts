/**
 * 首页信息中心前端请求封装：管理 POST /api/inbox、幂等 opId 与 409 版本冲突同步。
 */
import { ref } from 'vue'
import type { ShallowRef } from 'vue'
import type { Game } from '../../shared/game'
import type { InboxAction } from '../../shared/inbox'

interface InboxApiResponse {
  game?: Game
  error?: string
  notice?: string
}

let inboxOpSeq = 0

export function useInbox(
  game: ShallowRef<Game | undefined>,
  applyGame: (next: Game) => void,
) {
  const inboxBusy = ref(false)
  const inboxMsg = ref('')
  const inboxTone = ref<'ok' | 'warn' | 'error'>('ok')

  async function sendInbox(action: InboxAction): Promise<boolean> {
    if (!game.value || inboxBusy.value) return false
    inboxBusy.value = true
    const opId = `inbox-${Date.now()}-${++inboxOpSeq}`
    try {
      const response = await fetch('/api/inbox', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          version: game.value.version,
          opId,
          action,
        }),
      })
      const data = (await response.json().catch(() => ({}))) as InboxApiResponse
      if (data.game) {
        applyGame(data.game)
      }
      if (response.status === 409) {
        inboxMsg.value = data.error || '消息状态已更新，请核对后再试。'
        inboxTone.value = 'warn'
        return false
      }
      if (!response.ok) {
        inboxMsg.value = data.error || '操作失败，请稍后重试。'
        inboxTone.value = 'error'
        return false
      }
      if (data.notice) {
        inboxMsg.value = data.notice
        inboxTone.value = 'ok'
      }
      return true
    } catch {
      inboxMsg.value = '网络异常，未能提交信息中心请求。'
      inboxTone.value = 'error'
      return false
    } finally {
      inboxBusy.value = false
    }
  }

  return { inboxBusy, inboxMsg, inboxTone, sendInbox }
}
