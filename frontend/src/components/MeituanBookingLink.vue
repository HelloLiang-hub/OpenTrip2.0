<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{ url?: string | null; hotelName: string }>()
const domains = new Set(['dpurl.cn', 'www.meituan.com', 'hotel.meituan.com', 'www.dianping.com', 'm.dianping.com'])
const href = computed(() => {
  if (!props.url) return null
  try {
    const url = new URL(props.url)
    // 只打开酒店供应方给出的 HTTPS 链接，不拼接猜测的酒店地址。
    if (url.protocol !== 'https:' || !domains.has(url.host) || url.username || url.password) return null
    if (!/^\/[A-Za-z0-9._/-]{2,190}$/.test(url.pathname) || url.pathname.includes('..')) return null
    return url.origin + url.pathname
  } catch {
    return null
  }
})
</script>

<template>
  <a v-if="href" class="ot-meituan-book" :href="href" target="_blank" rel="noopener noreferrer"
    :aria-label="'美团预定：' + hotelName + '（新窗口）'">
    美团预定
  </a>
</template>

<style scoped>
.ot-meituan-book{display:inline-flex;align-items:center;gap:.2rem;min-height:28px;max-width:100%;font-size:.75rem;font-weight:600;padding:0 5px;color:#285d84;text-decoration:none;white-space:nowrap}
.ot-meituan-book:hover{text-decoration:underline}
.ot-meituan-book:focus-visible{outline:2px solid currentColor;outline-offset:2px;border-radius:3px}
</style>
