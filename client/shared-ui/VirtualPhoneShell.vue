<script setup lang='ts'>
import type { Component } from 'vue'
import { X } from 'lucide-vue-next'
import './shared-ui.css'

export interface PhoneTabItem {
  id: string
  label: string
  icon: Component
  badge?: number
}

defineProps<{
  clockText: string
  islandText: string
  rightStatus: string
  appTitle: string
  appSub?: string
  tabs: readonly PhoneTabItem[]
  activeTab: string
}>()

const emit = defineEmits<{
  close: []
  'update:activeTab': [tabId: string]
}>()
</script>

<template>
  <div class='shared-phone-backdrop' @click.self='emit("close")'>
    <div class='shared-phone-frame' role='dialog' :aria-label='appTitle'>
      <div class='shared-phone-screen'>
        <div class='shared-phone-status'>
          <span>{{ clockText }}</span>
          <span class='shared-phone-island'>{{ islandText }}</span>
          <span>{{ rightStatus }}</span>
        </div>

        <div class='shared-phone-header'>
          <div>
            <h3>{{ appTitle }}</h3>
            <small v-if='appSub'>{{ appSub }}</small>
          </div>
          <button type='button' class='shared-phone-close' aria-label='收起手机' @click='emit("close")'>
            <X :size='18'/>
          </button>
        </div>

        <div class='shared-phone-body'>
          <slot/>
        </div>

        <nav class='shared-phone-tabs' aria-label='手机底部导航'>
          <button
            v-for='t in tabs'
            :key='t.id'
            type='button'
            :class='{ active: activeTab === t.id }'
            @click='emit("update:activeTab", t.id)'
          >
            <component :is='t.icon' :size='19'/>
            <span>{{ t.label }}</span>
            <em v-if='t.badge && t.badge > 0' class='shared-tab-badge'>{{ t.badge }}</em>
          </button>
        </nav>
      </div>
    </div>
  </div>
</template>
