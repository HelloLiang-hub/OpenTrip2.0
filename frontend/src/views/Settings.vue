<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import OpenTripHeader from '@/components/OpenTripHeader.vue'
import { getBackendRuntimeSettings, updateBackendRuntimeSettings } from '@/services/api'

const inputs = [
  { key: 'openai_model', label: '模型名称', secret: false },
  { key: 'openai_base_url', label: '兼容 OpenAI 的服务地址', secret: false },
  { key: 'openai_api_key', label: '模型 API Key', secret: true },
  { key: 'vite_amap_web_key', label: '高德 Web 服务 Key（酒店、天气、算路）', secret: true },
  { key: 'vite_amap_web_js_key', label: '高德 JS Key（浏览器底图）', secret: false },
  { key: 'tavily_api_key', label: 'Tavily API Key', secret: true },
] as const
const values = reactive({ openai_model: '', openai_base_url: '', openai_api_key: '', vite_amap_web_key: '', vite_amap_web_js_key: '', tavily_api_key: '' })
const activeSecrets = reactive({ openai_api_key: false, vite_amap_web_key: false, tavily_api_key: false })
const secretKeys = ['openai_api_key', 'vite_amap_web_key', 'tavily_api_key'] as const
const initialValues = { ...values }
const groups = [
  { title: '模型服务', items: inputs.slice(0, 3) },
  { title: '高德地图', items: inputs.slice(3, 5) },
  { title: '攻略检索', items: inputs.slice(5), note: '未配置小红书 Cookie 时，使用 Tavily Basic 搜索攻略。' },
]
const sourceLabels: Record<string, string> = { xiaohongshu: '小红书', tavily: 'Tavily Basic' }
const researchSource = ref('')
const status = ref('')
const statusTone = ref<'success' | 'error'>('success')
const ready = ref(false)
const busy = ref(false)

async function refresh() {
  status.value = ''
  try {
    const result = await getBackendRuntimeSettings()
    values.openai_model = result.openai_model
    values.openai_base_url = result.openai_base_url
    values.vite_amap_web_js_key = result.vite_amap_web_js_key
    for (const key of secretKeys) {
      activeSecrets[key] = !!result[key]
      values[key] = ''
    }
    researchSource.value = result.travel_research_source || ''
    Object.assign(initialValues, values)
    ready.value = true
  } catch {
    statusTone.value = 'error'
    status.value = '读取配置失败，请检查后端是否已启动。'
  }
}
async function save() {
  busy.value = true
  status.value = ''
  try {
    const result = await updateBackendRuntimeSettings(Object.fromEntries(inputs.filter(({key, secret}) => secret ? values[key].trim() : values[key].trim() !== initialValues[key]).map(({key}) => [key, values[key].trim()])))
    for (const key of secretKeys) {
      activeSecrets[key] = !!result[key]
      values[key] = ''
    }
    researchSource.value = result.travel_research_source || ''
    Object.assign(initialValues, values)
    statusTone.value = 'success'
    status.value = '配置已保存，立即生效。'
  } catch {
    statusTone.value = 'error'
    status.value = '保存未成功，请检查配置和后端连接。'
  } finally {
    busy.value = false
  }
}
onMounted(refresh)
</script>

<template>
  <div class="ot ot-results"><OpenTripHeader />
    <main class="ot-main ot-settings-page"><section class="ot-dialog ot-settings" aria-labelledby="ot-settings-title">
      <header class="ot-sheet-head ot-settings-heading">
        <div><h1 id="ot-settings-title">运行配置</h1></div>
        <img src="/art/config-stamp.svg" width="142" height="92" alt="">
        <RouterLink class="ot-lite" to="/">返回规划</RouterLink>
      </header>
      <p class="ot-settings-notice">配置影响整个实例，请仅在私有部署中使用。</p>
      <form @submit.prevent="save">
        <fieldset :disabled="!ready || busy" class="ot-settings-fields">
          <section v-for="group in groups" :key="group.title" class="ot-settings-group">
            <h2>{{ group.title }}</h2>
            <label v-for="{key,label,secret} in group.items" :key="key" class="ot-field">
              <span>{{ label }}<small v-if="secret" class="ot-key-status">{{ activeSecrets[key] ? '已配置' : '未配置' }}</small></span>
              <input v-model="values[key]" :type="secret ? 'password' : key === 'openai_base_url' ? 'url' : 'text'" :placeholder="secret && activeSecrets[key] ? '留空保持不变' : ''" :autocomplete="secret ? 'new-password' : 'off'">
            </label>
            <p v-if="group.note" class="ot-config-note">
              <template v-if="ready"><strong>小红书检索：{{ researchSource === 'xiaohongshu' ? '已启用' : '未启用' }}</strong><br>
                当前来源：{{ sourceLabels[researchSource] || '未配置' }}。{{ group.note }}</template>
              <template v-else>{{ statusTone === 'error' ? '暂时无法读取检索状态。' : '正在读取检索状态…' }}</template>
            </p>
          </section>
          <footer class="ot-settings-actions"><p class="ot-config-note">底图安全密钥仍通过前端环境变量配置。</p><button class="ot-primary" type="submit">{{ busy ? '保存中…' : '保存配置' }}</button></footer>
        </fieldset>
      </form>
      <p v-if="status" role="status" class="ot-settings-status" :data-tone="statusTone">{{ status }}
        <button v-if="!ready" class="ot-link" type="button" @click="refresh">重新读取</button>
      </p>
    </section></main>
  </div>
</template>
