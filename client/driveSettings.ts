/**
 * 电脑端车辆驾驶手感设置中心（支持方向盘灵敏度与自动回正速度实时调节，持久化到 localStorage）。
 */
import { reactive } from 'vue'

export interface DriveSettings {
  /** 本机驾驶外观，外卖和网约车共用，不参与班次和结算。 */
  character: 'male' | 'female'
  /** 方向盘转向灵敏度倍率（0.5 ~ 2.0，默认 1.25 轻快跟手） */
  steerSensitivity: number
  /** 松开转向键后的方向盘自动回正速度倍率（0.6 ~ 1.8，默认 1.15） */
  steerReturnSpeed: number
}

export const STEER_PRESETS: readonly { label: string; sens: number; ret: number; desc: string }[] = [
  { label: '沉稳', sens: 0.8, ret: 0.9, desc: '偏稳重，适合直线巡航' },
  { label: '标准', sens: 1.0, ret: 1.05, desc: '均衡舒适，接近家用 SUV' },
  { label: '轻快', sens: 1.25, ret: 1.15, desc: '推荐默认，城市变道轻松顺手' },
  { label: '灵敏', sens: 1.65, ret: 1.35, desc: '指哪打哪，窄路掉头与急避极快' },
]

const STORAGE_KEY = 'rlt_pc_drive_settings_v1'

function clamp(v: number, min: number, max: number) {
  return Math.max(min, Math.min(max, v))
}

export function defaultDriveSettings(): DriveSettings {
  return {
    character: 'male',
    steerSensitivity: 1.25,
    steerReturnSpeed: 1.15,
  }
}

function loadDriveSettings(): DriveSettings {
  const base = defaultDriveSettings()
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY)
    if (!raw) return base
    const parsed = JSON.parse(raw) as Partial<DriveSettings>
    if (parsed.character === 'male' || parsed.character === 'female') base.character = parsed.character
    if (typeof parsed.steerSensitivity === 'number' && Number.isFinite(parsed.steerSensitivity)) {
      base.steerSensitivity = clamp(Number(parsed.steerSensitivity.toFixed(2)), 0.5, 2.0)
    }
    if (typeof parsed.steerReturnSpeed === 'number' && Number.isFinite(parsed.steerReturnSpeed)) {
      base.steerReturnSpeed = clamp(Number(parsed.steerReturnSpeed.toFixed(2)), 0.6, 1.8)
    }
  } catch {
    // 忽略存储不可用错误
  }
  return base
}

function saveDriveSettings(s: DriveSettings) {
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(s))
  } catch {
    // 忽略存储不可用错误
  }
}

export const driveSettingsState = reactive<DriveSettings>(loadDriveSettings())

export function useDriveSettings() {
  function setCharacter(character: DriveSettings['character']) {
    driveSettingsState.character = character
    saveDriveSettings(driveSettingsState)
  }

  function setSteerSensitivity(val: number) {
    driveSettingsState.steerSensitivity = clamp(Number(val.toFixed(2)), 0.5, 2.0)
    saveDriveSettings(driveSettingsState)
  }

  function setSteerReturnSpeed(val: number) {
    driveSettingsState.steerReturnSpeed = clamp(Number(val.toFixed(2)), 0.6, 1.8)
    saveDriveSettings(driveSettingsState)
  }

  function applyPreset(sens: number, ret: number) {
    driveSettingsState.steerSensitivity = clamp(Number(sens.toFixed(2)), 0.5, 2.0)
    driveSettingsState.steerReturnSpeed = clamp(Number(ret.toFixed(2)), 0.6, 1.8)
    saveDriveSettings(driveSettingsState)
  }

  function resetDriveSettings() {
    const d = defaultDriveSettings()
    driveSettingsState.steerSensitivity = d.steerSensitivity
    driveSettingsState.steerReturnSpeed = d.steerReturnSpeed
    saveDriveSettings(driveSettingsState)
  }

  return {
    settings: driveSettingsState,
    setCharacter,
    setSteerSensitivity,
    setSteerReturnSpeed,
    applyPreset,
    resetDriveSettings,
  }
}
