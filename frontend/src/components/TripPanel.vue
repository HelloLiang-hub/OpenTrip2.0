<script setup lang="ts">
import TripToolArt from './TripToolArt.vue'
defineProps<{ kind: 'checklist' | 'expenses'; title: string; subtitle?: string }>()
</script>

<template>
  <div class="ot-x-panel" :class="'ot-ed-panel-' + kind">
    <section class="ot-sheet ot-x-content">
      <header class="ot-x-panelhead trip-tool-head">
        <div>
          <div class="trip-tool-kicker">{{ kind === 'checklist' ? 'BEFORE YOU GO' : 'TRIP LEDGER' }}</div>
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
  padding:clamp(14px,3vw,26px);
  margin:0 0 clamp(14px,2.6vw,23px);
  border:1px solid #d9e8f0;border-radius:15px;
  background:linear-gradient(112deg,#f7fafb 20%,#edf5f9);
}
.trip-tool-kicker {color:#386783;font-size:10px;font-weight:700;letter-spacing:.15em}
.trip-tool-art {width:clamp(64px,19vw,150px);height:auto;display:block}
.ot .trip-tool-head p {margin:6px 0 0;font-size:13px}
@media(max-width:500px) {
  .ot .ot-roadbook .trip-tool-head {gap:8px;padding:12px;border-radius:12px}
}
</style>
