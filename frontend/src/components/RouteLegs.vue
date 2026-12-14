<script setup lang="ts">
import type { RouteLeg } from '@/types'
defineProps<{ legs?: RouteLeg[] }>()
const modeName = { walking:'步行', transit:'公交 / 地铁', driving:'驾车' }
const distance = (m: number) => m >= 1000 ? `${(m/1000).toFixed(1)} 公里` : `${m} 米`
</script>
<template>
  <div class="ot-legs">
    <h3>交通分段</h3>
    <p v-if="!legs?.length">暂无已核验路线。</p>
    <article v-for="(leg, i) in legs" :key="i">
      <strong>{{ leg.origin }} → {{ leg.destination }}</strong>
      <p>{{ modeName[leg.mode] || leg.mode }}<template v-if="leg.status === 'verified'"> · 高德估算<span v-if="leg.duration_s != null"> {{ Math.ceil(leg.duration_s/60) }} 分钟</span><span v-if="leg.distance_m != null"> · {{ distance(leg.distance_m) }}</span></template><template v-else> · 暂未取得路线</template></p>
      <p v-if="leg.schedule_conflict" class="ot-route-warning">建议安排偏紧，给这段路多留一点时间。</p>
      <ul v-if="leg.steps.length">
        <li v-for="(step, n) in leg.steps" :key="n">{{ step.label }}<span v-if="step.departure || step.arrival"> · {{ step.departure }} → {{ step.arrival }}</span></li>
      </ul>
    </article>
  </div>
</template>
