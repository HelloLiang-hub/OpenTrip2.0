<script setup lang="ts">
import TripToolArt from './TripToolArt.vue'
defineProps<{ kind: 'checklist' | 'expenses'; title: string; subtitle?: string }>()
</script>

<template>
  <div class="ot-x-panel" :class="'ot-ed-panel-' + kind">
    <section class="ot-sheet ot-x-content">
      <header class="ot-x-panelhead trip-tool-head">
        <div>
          <h2>{{ title }}</h2>
          <p v-if="subtitle">{{ subtitle }}</p>
        </div>
        <TripToolArt class="trip-tool-art" :kind="kind" />
      </header>
      <slot />
    </section>
  </div>
</template>

<style scoped>
.ot .ot-roadbook .trip-tool-head {
  display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:center;gap:10px 22px;
  padding:0;
  margin:0 0 clamp(14px,2.6vw,23px);
  border:0; background:none;
}
.trip-tool-art {width:clamp(64px,19vw,150px);height:auto;display:block}
.ot .trip-tool-head p {margin:6px 0 0;font-size:13px}
@media(max-width:500px) {
  .ot .ot-roadbook .trip-tool-head {gap:8px}
}
</style>
