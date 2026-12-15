<script setup lang="ts">
defineProps<{ kind: 'checklist' | 'expenses' }>()
</script>

<template>
  <svg viewBox="0 0 180 112" fill="none" aria-hidden="true" focusable="false">
    <!-- 两幅单色小插画沿用路书的邮票、航线和纸张元素。 -->
    <path d="M8 85c26 10 41-14 60-9 19 5 21 24 45 19 18-4 30-17 57-22" stroke="#73a3bf" stroke-dasharray="2 5" stroke-linecap="round"/>
    <circle cx="117" cy="48" r="42" fill="#dfedf5"/>
    <path d="M24 31h10m-5-5v10m124 5h10m-5-5v10" stroke="#6496b4" stroke-linecap="round"/>
    <g v-if="kind === 'checklist'">
      <rect x="56" y="24" width="75" height="76" rx="9" transform="rotate(-8 56 24)" fill="#d3e6f2" stroke="#719db6"/>
      <rect x="63" y="16" width="76" height="79" rx="9" transform="rotate(5 63 16)" fill="#fff" stroke="#719db6"/>
      <rect x="87" y="14" width="31" height="11" rx="5" transform="rotate(5 87 14)" fill="#a8cde2" stroke="#719db6"/>
      <path d="m75 42 4 4 7-8m-12 19 4 4 7-8m8-11 31 3m-32 12 30 3m-31 12 25 2" stroke="#397795" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>
      <rect x="73" y="68" width="9" height="9" rx="2" transform="rotate(5 73 68)" stroke="#719db6"/>
    </g>
    <g v-else>
      <rect x="49" y="53" width="83" height="43" rx="7" transform="rotate(7 49 53)" fill="#a8cde2" stroke="#719db6"/>
      <path d="m62 17 65 9-9 63-7-5-6 4-6-5-6 3-5-5-7 4-4-5-7 4-5-6-7 3z" fill="#fff" stroke="#719db6" stroke-linejoin="round"/>
      <path d="m77 43 31 4m-33 7 25 3m-26 8 15 2" stroke="#397795" stroke-width="1.6" stroke-linecap="round"/>
      <circle cx="132" cy="72" r="18" fill="#e8f3f9" stroke="#719db6"/>
      <path d="m127 65 5 7 5-7m-5 7v8m-5-8h10m-10 4h10" stroke="#397795" stroke-width="1.5" stroke-linecap="round"/>
    </g>
  </svg>
</template>
