/**
 * 电脑浏览器端统一按键配置中心（支持自定义改键、冲突检测、恢复默认与 localStorage 持久化）。
 */
import { reactive } from 'vue'

export type KeyActionId =
  | 'drive_gas'
  | 'drive_brake'
  | 'drive_left'
  | 'drive_right'
  | 'drive_handbrake'
  | 'drive_boost'
  | 'drive_turn_left'
  | 'drive_turn_right'
  | 'drive_hazard'
  | 'rider_helmet'
  | 'rider_phone'
  | 'rider_map'
  | 'interact_confirm'
  | 'drive_camera'
  | 'drive_hitbox'
  | 'drive_reset'
  | 'drive_citymap'

export type KeyGroup = 'drive' | 'rider' | 'system'

export interface KeyBindingMeta {
  id: KeyActionId
  group: KeyGroup
  label: string
  hint: string
  defaultCode: string
}

export const KEY_GROUP_LABEL: Record<KeyGroup, string> = {
  drive: '驾驶与骑行操控',
  rider: '外卖快捷操作',
  system: '视角与系统功能',
}

export const KEY_BINDING_DEFS: readonly KeyBindingMeta[] = [
  { id: 'drive_gas', group: 'drive', label: '油门 / 加速', hint: '按住持续前进（同步支持 ↑）', defaultCode: 'KeyW' },
  { id: 'drive_brake', group: 'drive', label: '刹车 / 倒车', hint: '减速或停稳后倒车（同步支持 ↓）', defaultCode: 'KeyS' },
  { id: 'drive_left', group: 'drive', label: '向左转向', hint: '车辆与电动车左转（同步支持 ←）', defaultCode: 'KeyA' },
  { id: 'drive_right', group: 'drive', label: '向右转向', hint: '车辆与电动车右转（同步支持 →）', defaultCode: 'KeyD' },
  { id: 'drive_handbrake', group: 'drive', label: '手刹急刹', hint: '紧急刹停车辆', defaultCode: 'Space' },
  { id: 'drive_boost', group: 'drive', label: '深踩油门（强加速）', hint: '按住 Shift + 油门爆发推背感与更高极速（注意电子眼限速）', defaultCode: 'ShiftLeft' },
  { id: 'drive_turn_left', group: 'drive', label: '左转向灯', hint: '左转或向左变道前开启，规范打灯可获安全加分', defaultCode: 'KeyQ' },
  { id: 'drive_turn_right', group: 'drive', label: '右转向灯', hint: '右转、向右变道或靠边停靠前开启，规范打灯可获安全加分', defaultCode: 'KeyE' },
  { id: 'drive_hazard', group: 'drive', label: '双闪警示灯', hint: '靠边临停、遇塞车或紧急情况时主动开关双闪', defaultCode: 'KeyF' },

  { id: 'rider_helmet', group: 'rider', label: '佩戴 / 摘下头盔', hint: '停稳电动车时快速切换头盔（方案 B）', defaultCode: 'KeyH' },
  { id: 'rider_phone', group: 'rider', label: '打开虚拟手机', hint: '打开或关闭屏幕中央骑手 iPhone', defaultCode: 'KeyP' },
  { id: 'rider_map', group: 'rider', label: '外卖全城总览', hint: '切换骑手跟随视角与 3.2km 全城地图', defaultCode: 'KeyM' },
  { id: 'interact_confirm', group: 'rider', label: '到站交接 / 上下客', hint: '到达目标停稳后确认取餐、交付或上下客', defaultCode: 'Enter' },

  { id: 'drive_camera', group: 'system', label: '切换驾驶视角', hint: '第三人称 / 第一人称驾驶舱 / 俯视', defaultCode: 'KeyV' },
  { id: 'drive_citymap', group: 'system', label: '打开广州全城大地图', hint: '网约车模式查看全城折线导航与 POI', defaultCode: 'KeyN' },
  { id: 'drive_hitbox', group: 'system', label: '3D 碰撞测试面板', hint: '开关 OBB 碰撞线框与车道区实时调试', defaultCode: 'KeyC' },
  { id: 'drive_reset', group: 'system', label: '车辆回正复位', hint: '复位至最近合法车道中心', defaultCode: 'KeyR' },
]

export type KeyBindingsMap = Record<KeyActionId, string>

const STORAGE_KEY = 'rlt_pc_keybindings_v1'

export function defaultKeybindings(): KeyBindingsMap {
  const map = {} as KeyBindingsMap
  for (const def of KEY_BINDING_DEFS) {
    map[def.id] = def.defaultCode
  }
  return map
}

function loadBindings(): KeyBindingsMap {
  const base = defaultKeybindings()
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY)
    if (!raw) return base
    const parsed = JSON.parse(raw) as Partial<Record<KeyActionId, unknown>>
    for (const def of KEY_BINDING_DEFS) {
      const val = parsed[def.id]
      if (typeof val === 'string' && val.length > 0 && val.length <= 24) {
        base[def.id] = val
      }
    }
  } catch {
    // 隐私模式或禁用站点存储时安全回落默认键位
  }
  return base
}

function saveBindings(map: KeyBindingsMap) {
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(map))
  } catch {
    // 忽略存储不可用错误，保证游戏继续运行
  }
}

const bindingsState = reactive<KeyBindingsMap>(loadBindings())

/** 将 KeyboardEvent.code 格式化为简洁可读的键帽文字 */
export function formatKeyCode(code: string): string {
  if (code.startsWith('Key')) return code.slice(3)
  if (code.startsWith('Digit')) return code.slice(5)
  switch (code) {
    case 'Space': return 'SPACE'
    case 'Enter': return 'ENTER'
    case 'Tab': return 'TAB'
    case 'ShiftLeft':
    case 'ShiftRight': return 'SHIFT'
    case 'ControlLeft':
    case 'ControlRight': return 'CTRL'
    case 'AltLeft':
    case 'AltRight': return 'ALT'
    case 'ArrowUp': return '↑'
    case 'ArrowDown': return '↓'
    case 'ArrowLeft': return '←'
    case 'ArrowRight': return '→'
    case 'Backquote': return '`'
    case 'Minus': return '-'
    case 'Equal': return '='
    case 'BracketLeft': return '['
    case 'BracketRight': return ']'
    default: return code.toUpperCase()
  }
}

export function useKeybindings() {
  /**
   * 为指定动作绑定新键码；若与另一动作冲突则自动交换键位并返回被交换的动作名称，避免出现失灵键。
   */
  function rebind(id: KeyActionId, code: string): { swappedWith?: string } {
    const prev = bindingsState[id]
    if (prev === code) return {}
    const conflict = KEY_BINDING_DEFS.find(d => d.id !== id && bindingsState[d.id] === code)
    bindingsState[id] = code
    if (conflict) {
      bindingsState[conflict.id] = prev
      saveBindings(bindingsState)
      return { swappedWith: conflict.label }
    }
    saveBindings(bindingsState)
    return {}
  }

  function resetAll() {
    const defaults = defaultKeybindings()
    for (const def of KEY_BINDING_DEFS) {
      bindingsState[def.id] = defaults[def.id]
    }
    saveBindings(bindingsState)
  }

  return {
    bindings: bindingsState,
    rebind,
    resetAll,
    formatKeyCode,
  }
}
