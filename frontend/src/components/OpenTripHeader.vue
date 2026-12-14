<script setup lang="ts">
import { HistoryOutlined, SettingOutlined, MenuOutlined, CloseOutlined, CompassOutlined, DashboardOutlined, LogoutOutlined, LoginOutlined } from '@ant-design/icons-vue'
import { onMounted, onUnmounted, ref, watch } from 'vue'
import { club, signOut } from '@/services/club'
import { useRoute } from 'vue-router'
const route = useRoute()
const expanded = ref(false)
const toggle = ref<HTMLButtonElement>()
const header = ref<HTMLElement>()

// 触屏点击页面空白处也关闭菜单，不依赖浏览器是否转移焦点。
function closeOutside(event: PointerEvent) {
  if (expanded.value && event.target instanceof Node && !header.value?.contains(event.target)) expanded.value = false
}
function closeFromKeyboard() {
  if (!expanded.value) return
  expanded.value = false
  toggle.value?.focus()
}
onMounted(() => document.addEventListener('pointerdown', closeOutside))
onUnmounted(() => document.removeEventListener('pointerdown', closeOutside))
function leaveHeader(event: FocusEvent) {
  // Safari 触摸菜单链接时可能先失焦、再触发点击，不能把空焦点当成离开菜单。
  const next = event.relatedTarget
  if (next instanceof Node && !header.value?.contains(next)) expanded.value = false
}
watch(() => route.fullPath, () => expanded.value = false)
defineProps<{ overScenery?: boolean }>()
</script>

<template>
  <header ref="header" class="ot-header" @keydown.esc="closeFromKeyboard" @focusout="leaveHeader">
    <div class="ot-headInner">
      <RouterLink class="ot-logo" to="/" aria-label="OpenTrip 旅行路书首页">
        <img class="ot-wordmark" :src="overScenery ? '/art/opentrip-wordmark-light.svg' : '/art/opentrip-wordmark.svg'" alt="" width="262" height="64">
      </RouterLink>
      <button class="trip-menu" type="button" ref="toggle" :aria-expanded="expanded" aria-controls="trip-navigation" aria-label="站点菜单" @click="expanded = !expanded">
        <CloseOutlined v-if="expanded" /><MenuOutlined v-else />
      </button>
      <nav id="trip-navigation" :class="{ expanded }" @click="expanded = false" class="ot-head-end" aria-label="站点导航">
        <RouterLink class="ot-lite" to="/intro"><CompassOutlined class="trip-menu-icon" />产品介绍</RouterLink>
        <RouterLink v-if="!club.enabled || club.user" class="ot-lite" to="/#history" :aria-current="route.hash === '#history' ? 'page' : 'false'"><HistoryOutlined />历史行程</RouterLink>
        <RouterLink v-if="!club.enabled" class="ot-lite" to="/settings"><SettingOutlined />运行配置</RouterLink>
        <RouterLink v-else-if="club.user?.role==='admin'" class="ot-lite" to="/admin"><DashboardOutlined class="trip-menu-icon" />管理后台</RouterLink>
        <button v-if="club.enabled&&club.user" type="button" class="ot-lite" @click="signOut"><LogoutOutlined class="trip-menu-icon" />退出</button>
        <RouterLink v-else-if="club.enabled&&route.path!=='/login'" class="ot-lite" to="/login"><LoginOutlined class="trip-menu-icon" />登录</RouterLink>
      </nav>
    </div>
  </header>
</template>

<style scoped>
.trip-menu-icon { display: none; }
@media (max-width: 690px) {
  .ot:is(.ot-planning,.ot-results,.ot-intro) .ot-header .ot-headInner { position: relative; }
  .ot:is(.ot-planning,.ot-results,.ot-intro) .ot-header .ot-head-end.expanded {
    inset-inline: auto 0;
    top: calc(50% + 24px);
    width: min(164px, calc(100vw - 28px));
    min-width: 0;
    /* 不沿用桌面菜单的右对齐网格：每行撑满一列、从同一条左边线起排。 */
    grid-template-columns: minmax(0, 1fr);
    justify-items: stretch;
    justify-content: stretch;
    gap: 0;
    margin: 0;
    padding: 4px;
    border: 1px solid #dce8ee;
    border-radius: 11px;
    background: #fcfdff;
    box-shadow: 0 7px 20px #173f581b;
  }
  .ot:is(.ot-planning,.ot-results,.ot-intro) .ot-header .ot-head-end.expanded > .ot-lite {
    display: flex; align-items: center; justify-content: flex-start; justify-self: stretch;
    width: 100%; min-width: 0; min-height: 44px; margin: 0; padding: 0 10px; gap: 9px;
    border: 0; border-radius: 7px; background: transparent; color: #244863; box-shadow: none;
    font-size: 14px; line-height: 1.35; font-weight: 550; text-align: start; text-decoration: none;
  }
  .ot-header .ot-head-end.expanded .trip-menu-icon { display: inline-flex; }
  .ot-header .ot-head-end.expanded .anticon { flex: 0 0 16px; width: 16px; color: #426781; }
  .ot:is(.ot-planning,.ot-results,.ot-intro) .ot-header .ot-head-end.expanded > .ot-lite:is(:hover,:focus-visible,[aria-current=page]) {
    background: #edf6fc; color: #1e567a; text-decoration: none;
  }
  .ot.ot-intro .ot-header .ot-head-end.expanded {
    background: #102c40; border-color: #ffffff40; box-shadow: 0 7px 20px #0719254d;
  }
  .ot.ot-intro .ot-header .ot-head-end.expanded > .ot-lite,
  .ot.ot-intro .ot-header .ot-head-end.expanded .anticon { color: #f2f8fc; }
  .ot.ot-intro .ot-header .ot-head-end.expanded > .ot-lite:is(:hover,:focus-visible,[aria-current=page]) {
    background: #eef7fc20; color: #fff;
  }
}
</style>
