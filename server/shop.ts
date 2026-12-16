/**
 * 首页商店服务端权威引擎：管理购车、买房、装备购置与出勤/居住切换。
 * 严禁欠款购物，所有扣款与资产写入同次原子持久化。
 */
import type { Game } from '../shared/game'
import { defaultPlayerAssets, shopItemById } from '../shared/shop'
import type { PlayerAssets, ShopAction } from '../shared/shop'

export interface ShopAdvanceResult {
  ok: boolean
  game: Game
  duplicate?: boolean
  error?: string
  notice?: string
}

/** 惰性补齐旧存档的 assets 结构，确保向后兼容 */
export function ensurePlayerAssets(g: Game): PlayerAssets {
  if (!g.assets) {
    g.assets = defaultPlayerAssets()
  }
  const base = defaultPlayerAssets()
  for (const starterId of base.ownedIds) {
    if (!g.assets.ownedIds.includes(starterId)) {
      g.assets.ownedIds.push(starterId)
    }
  }
  if (!g.assets.equippedScooterId) g.assets.equippedScooterId = base.equippedScooterId
  if (!g.assets.equippedCarId) g.assets.equippedCarId = base.equippedCarId
  if (!g.assets.equippedHouseId) g.assets.equippedHouseId = base.equippedHouseId
  if (!Array.isArray(g.assets.processedOpIds)) g.assets.processedOpIds = []
  return g.assets
}

export function advanceShop(g: Game, action: ShopAction, opId: string): ShopAdvanceResult {
  if (g.phase !== 'home') {
    return { ok: false, game: g, error: '请先回到主页大厅后再逛商店或切换资产。' }
  }
  const assets = ensurePlayerAssets(g)

  // 幂等去重：连点或重放不重复扣款
  if (opId && assets.processedOpIds.includes(opId)) {
    return { ok: true, game: g, duplicate: true }
  }
  const markOp = () => {
    if (!opId) return
    assets.processedOpIds.push(opId)
    if (assets.processedOpIds.length > 32) assets.processedOpIds.shift()
  }

  const item = shopItemById(action.itemId)
  if (!item) {
    return { ok: false, game: g, error: '未找到该商品，请刷新页面后重试。' }
  }

  if (action.type === 'buy') {
    if (assets.ownedIds.includes(item.id)) {
      return { ok: false, game: g, error: `你已经拥有「${item.name}」，无需重复购买。` }
    }
    if (g.cash < item.price) {
      return {
        ok: false,
        game: g,
        error: `现金不足：购买「${item.name}」需要 ¥${item.price}，当前现金 ¥${g.cash}（还差 ¥${item.price - g.cash}，不支持欠款购买）。`,
      }
    }

    // 扣减现金并记单列购物账本流水（绝不占用今日班次）
    g.cash -= item.price
    assets.ownedIds.push(item.id)
    if (item.category === 'scooter') assets.equippedScooterId = item.id
    else if (item.category === 'car') assets.equippedCarId = item.id
    else if (item.category === 'house') assets.equippedHouseId = item.id

    g.ledger.push({
      day: g.day,
      slot: g.slot,
      kind: 'shop_buy',
      label: `商店购置 · ${item.name}`,
      amount: -item.price,
      note: item.tagline,
    })
    markOp()
    return {
      ok: true,
      game: g,
      notice: `购买成功！「${item.name}」已存入我的资产${item.category !== 'gear' ? '并自动设为当前启用' : ''}。`,
    }
  }

  if (action.type === 'equip') {
    if (!assets.ownedIds.includes(item.id)) {
      return { ok: false, game: g, error: `尚未拥有「${item.name}」，请先在商店购买。` }
    }
    if (item.category === 'scooter') assets.equippedScooterId = item.id
    else if (item.category === 'car') assets.equippedCarId = item.id
    else if (item.category === 'house') assets.equippedHouseId = item.id
    else return { ok: false, game: g, error: '生活与职业装备购买后自动随身生效，无需切换。' }

    markOp()
    return {
      ok: true,
      game: g,
      notice: `已切换为「${item.name}」。`,
    }
  }

  return { ok: false, game: g, error: '不支持的商店操作。' }
}
