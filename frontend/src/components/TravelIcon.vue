<script setup lang="ts">
defineProps<{ kind: 'walking' | 'transit' | 'driving' | 'sun' | 'rain' | 'cloud' | 'snow' }>()
</script>

<template>
  <svg class="travel-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none"
    stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">
    <path v-if="kind==='transit'" d="M5 14V6Q5 3 8 3H16Q19 3 19 6V14Q19 17 16 17H8Q5 17 5 14ZM5 11H19M12 4V11M8 14H8.2M16 14H15.8M9 17L5 21M15 17L19 21M8 19H16"/>
    <path v-else-if="kind==='driving'" d="M3 17V12L6 6Q6.5 5 8 5H16Q17.5 5 18 6L21 12V17ZM4 11H19M7 14H8M16 14H17M5 17V19M19 17V19M3 9H4M20 9H21"/>
    <path v-else-if="kind==='walking'" d="M15 4A1.6 1.6 0 1 1 11.8 4A1.6 1.6 0 1 1 15 4ZM5 13L7 9L12 7L16 12L20 13M12 7L10 14L15 17L17 22M10 14L8 19L4 21"/>
    <g v-else-if="kind==='sun'" stroke="#be701b">
      <circle cx="12" cy="12" r="4.5" fill="#ffdf94"/>
      <path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5"/>
    </g>
    <path v-else-if="kind==='snow'" d="M12 2v20M4 7l16 10M4 17L20 7M9 4l3 3 3-3M9 20l3-3 3 3"/>
    <g v-else :transform="kind==='rain' ? 'translate(0 -2)' : undefined">
      <path d="M6 17a4 4 0 0 1 0-8 6 6 0 0 1 11.6 0A4 4 0 1 1 18 17Z" fill="#e2eff9"/>
      <path v-if="kind==='rain'" d="M7 20l-1 2m6-2-1 3m6-3-1 2"/>
    </g>
  </svg>
</template>

<style scoped>
.travel-icon {width: 1.2em; height: 1.2em; flex: none; vertical-align: middle}
</style>
