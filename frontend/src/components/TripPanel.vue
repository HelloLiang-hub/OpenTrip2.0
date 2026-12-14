<script setup lang="ts">
defineProps<{ kind: 'budget' | 'itinerary' | 'graph' | 'weather'; kicker?: string; title: string; subtitle?: string; asideTitle?: string; asideBody?: string }>()
</script>

<template>
  <div class="ot-x-panel" :class="'ot-ed-panel-' + kind">
    <section class="ot-sheet ot-x-content">
      <header class="ot-x-panelhead"><div v-if="kicker" class="ot-x-kicker">{{ kicker }}</div><h2>{{ title }}</h2><p v-if="subtitle">{{ subtitle }}</p></header>
      <slot />
    </section>
    <aside v-if="asideTitle || asideBody" class="ot-ed-panel-note">
      <div class="ot-x-asidecopy"><h3>{{ asideTitle }}</h3><p>{{ asideBody }}</p><slot name="aside" /></div>
    </aside>
  </div>
</template>
