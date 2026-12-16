<script setup lang='ts'>
import type { Component } from 'vue'
import './shared-ui.css'

export interface DockItem {
  id: string
  label: string
  icon: Component
  badge?: string | number
  badgeTone?: 'warn' | 'alert' | 'ok'
  active?: boolean
  disabled?: boolean
  title?: string
}

defineProps<{
  items: readonly DockItem[]
}>()

const emit = defineEmits<{
  select: [id: string]
}>()
</script>

<template>
  <nav class='corner-dock' aria-label='快捷菜单'>
    <button
      v-for='item in items'
      :key='item.id'
      type='button'
      class='corner-dock-btn'
      :class='{ active: item.active }'
      :disabled='item.disabled'
      :title='item.title || item.label'
      @click='emit("select", item.id)'
    >
      <span class='corner-dock-icon'>
        <component :is='item.icon' :size='22' :stroke-width='2.1'/>
      </span>
      <span class='corner-dock-label'>{{ item.label }}</span>
      <span
        v-if='item.badge !== undefined && item.badge !== "" && item.badge !== 0'
        class='corner-dock-badge'
        :class='item.badgeTone || "warn"'
      >
        {{ item.badge }}
      </span>
    </button>
  </nav>
</template>
