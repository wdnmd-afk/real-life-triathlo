import { ref, shallowRef } from 'vue'
import type { Game, Action } from '../shared/game'

export function useGame() {
  const game = shallowRef<Game>()
  const busy = ref(false)
  const error = ref('')

  async function send(action?: Action) {
    if (busy.value) return
    busy.value = true
    error.value = ''
    try {
      const response = await fetch('/api/game', action ? {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ version: game.value?.version, action }),
      } : {})
      // 切换标签页或断线后，以已保存的版本为准，不自动重放动作。
      if (!response.ok && response.status !== 409) throw new Error('存档不可用')
      game.value = await response.json()
      if (response.status === 409) error.value = '进度有变化，已取回最新存档。'
    } catch {
      error.value = '没能确认进度，请重新读取存档。'
    } finally {
      busy.value = false
    }
  }
  function applyGame(next: Game) {
    game.value = next
    error.value = ''
  }

  return { game, busy, error, send, applyGame }
}
