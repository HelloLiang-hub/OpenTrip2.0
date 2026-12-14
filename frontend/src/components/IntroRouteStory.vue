<script setup lang="ts">
const stops = [
  { time: '08:00', title: '雪线步道', note: '沿山脊走到观景点，看晨光越过雪线。', art: 'snow', alt: '晨光落在雪山和山脊步道上' },
  { time: '12:30', title: '高原草甸', note: '沿小径走进草甸，在开阔处停下来野餐。', art: 'grass', alt: '阳光下的高原草甸和蜿蜒小径' },
  { time: '17:30', title: '海岸岬角', note: '沿海岸散步，到岬角看最后一束光落在海上。', art: 'sea', alt: '傍晚的海岸岬角与拍岸波浪' },
] as const
</script>

<template>
  <div class="story-shell ot-intro-wrap">
    <header class="story-heading">
      <p class="kicker">一日路书 · 3 站</p>
      <h2 id="intro-demo-heading">从雪线走到海岸。</h2>
    </header>

    <ol class="story-stops" aria-label="一日行程">
      <li v-for="stop in stops" :key="stop.time" class="story-stop">
        <img :src="'/art/intro-nature-' + stop.art + '.webp'" :alt="stop.alt"
          width="900" height="600" loading="lazy" decoding="async">
        <div class="stop-copy">
          <time :datetime="stop.time">{{ stop.time }}</time>
          <h3>{{ stop.title }}</h3>
          <p>{{ stop.note }}</p>
        </div>
      </li>
    </ol>

    <footer class="story-finish">
      <small>示例行程 · 生成风景，非实景</small>
      <RouterLink class="ot-start ot-start-secondary" :to="{ name: 'Landing' }">
        规划我的旅行 <span aria-hidden="true">↗</span>
      </RouterLink>
    </footer>
  </div>
</template>

<style scoped>
.story-shell {
  --story-ink:#eff6fb;
  --story-muted:#bbd0db;
  --story-line:#a7d2e632;
  --story-accent:#a8e4ff;
  color:var(--story-ink);
}
.story-heading .kicker {
  margin:0;color:var(--story-accent);font-size:13px;letter-spacing:.1em;font-weight:650;
}
.story-shell .story-heading h2 {
  margin:8px 0 0;color:var(--story-ink);font:750 clamp(30px,4.7vw,60px)/1.15 var(--serif);
}
.story-stops {
  display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:clamp(12px,2vw,26px);
  list-style:none;width:100%;margin:0;padding:0;
}
.story-stop {
  min-width:0;display:grid;grid-template-rows:auto 1fr;
  overflow:hidden;border:1px solid var(--story-line);border-radius:18px;
  background:#e4f5ff08;
}
.story-stop img {
  display:block;width:100%;height:auto;aspect-ratio:16/9;object-fit:cover;background:#153342;
}
.stop-copy {padding:clamp(13px,2vw,22px);min-width:0}
.stop-copy time {color:var(--story-accent);font-size:13px;font-weight:650;font-variant-numeric:tabular-nums;letter-spacing:.07em}
.stop-copy h3 {margin:5px 0 5px;color:var(--story-ink);font-size:clamp(18px,2vw,24px);line-height:1.25}
.stop-copy p {margin:0;color:var(--story-muted);font-size:14px;line-height:1.6}
.story-finish {
  display:flex;justify-content:space-between;align-items:center;gap:12px 16px;
  width:100%;flex-wrap:wrap;padding-top:4px;
}
.story-finish small {color:var(--story-muted);font-size:12px;line-height:1.5}
.story-finish a {min-height:44px;white-space:nowrap}
@media(max-width:680px) {
  /* 手机逐站阅读，缩略图和内容始终在同一行。 */
  .story-stops {grid-template-columns:minmax(0,1fr);gap:0;border:1px solid var(--story-line);border-radius:16px;background:#e4f5ff08}
  .story-stop {
    grid-template-columns:minmax(0,1fr) clamp(80px,25vw,118px);grid-template-rows:auto;
    align-items:center;gap:12px;padding:12px;border:0;border-radius:0;background:none;
  }
  .story-stop+.story-stop {border-top:1px solid var(--story-line)}
  .story-stop img {grid-column:2;grid-row:1;aspect-ratio:1/1;border-radius:8px}
  .stop-copy {grid-column:1;grid-row:1;padding:0}
  .stop-copy p {font-size:13px}
  .story-finish {padding-top:5px}
}
</style>
