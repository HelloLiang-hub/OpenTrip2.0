<template>
  <div class="ot-time-field">
    <label :for="inputId">{{ label }}</label>
    <button :id="inputId" type="button" class="time-control" aria-haspopup="dialog"
      :aria-expanded="opened" :aria-controls="inputId + '-dialog'" @click="open">
      <span>{{ value || '选择时间' }}</span><ClockCircleOutlined aria-hidden="true" />
    </button>
    <Teleport to="body">
      <dialog :id="inputId + '-dialog'" ref="dialog" class="ot-time-dialog" :aria-labelledby="inputId + '-title'"
        @close="opened = false" @click.self="dialog?.close()">
        <section class="time-body">
          <header><h2 :id="inputId + '-title'">{{ label }}</h2>
            <button type="button" aria-label="取消选择时间" @click="dialog?.close()"><CloseOutlined /></button>
          </header>
          <div class="time-columns">
            <label>小时 <select v-model="hour" autofocus>
              <option v-for="h in hours" :key="h" :value="h">{{ h }}</option>
            </select></label>
            <label>分钟 <select v-model="minute">
              <option v-for="m in minutes" :key="m" :value="m">{{ m }}</option>
            </select></label>
          </div>
          <div class="time-actions">
            <button type="button" @click="save('')">清除</button>
            <button type="button" class="time-confirm" @click="save(hour + ':' + minute)">确认时间</button>
          </div>
        </section>
      </dialog>
    </Teleport>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { ClockCircleOutlined, CloseOutlined } from '@ant-design/icons-vue'

defineProps<{ inputId: string; label: string }>()
const value = defineModel<string>({ default: '' })
const dialog = ref<HTMLDialogElement>()
const opened = ref(false)
const hour = ref('09'), minute = ref('00')
const hours = Array.from({length:24}, (_, i) => String(i).padStart(2,'0'))
const minutes = Array.from({length:60}, (_, i) => String(i).padStart(2,'0'))

// 只在确认时更新表单，取消不会改掉之前的时间。
function open() {
  const [h,m] = (value.value || '09:00').split(':')
  hour.value = h || '09'
  minute.value = m || '00'
  dialog.value?.showModal()
  opened.value = !!dialog.value?.open
}
function save(time: string) {
  value.value = time
  dialog.value?.close()
}
</script>

<style scoped>
.ot-time-field{display:grid;min-width:0;gap:5px}
.time-control,.ot-time-dialog select{
  box-sizing:border-box;width:100%;min-width:0;min-height:44px;
  border:1px solid #c9dae8;border-radius:8px;padding:6px 10px;
  background:#fcfeff;color:#19354f;font:400 16px/1.25 system-ui,sans-serif;
}
.time-control{display:flex;align-items:center;justify-content:space-between;gap:4px;cursor:pointer}
.time-control span:first-child{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.time-control .anticon{flex:none;color:#3a648a}
.ot-time-dialog{
  box-sizing:border-box;width:min(340px,calc(100% - 24px));max-width:100%;
  max-height:calc(100% - 24px);max-height:calc(100dvh - 24px);margin:auto;padding:0;overflow:auto;
  border:1px solid #cadae8;border-radius:16px;background:white;color:#19354f;box-shadow:0 14px 44px #19354f35;
}
.ot-time-dialog::backdrop{background:#142e4966}
.time-body{padding:14px;font-family:system-ui,sans-serif}
.time-body header,.time-actions{display:flex;align-items:center;justify-content:space-between;gap:8px}
.time-body h2{font-size:17px;margin:0}
.time-body button{min-width:44px;min-height:44px;border:1px solid #d8e5ec;border-radius:8px;background:#f7fafc;color:#19354f;font:inherit;padding:0 12px;cursor:pointer}
.time-columns{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin:12px 0}
.time-columns label{display:grid;min-width:0;gap:4px;font-size:14px}
.time-actions .time-confirm{background:#eaf4fc;border-color:#93bfd9;color:#245d92;font-weight:650}
</style>
