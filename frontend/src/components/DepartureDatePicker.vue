<template>
  <div class="ot-departure-field">
    <label :id="inputId + '-label'" :for="inputId">{{ label }}</label>
    <button :id="inputId" type="button" class="ot-date-control" :class="{ 'is-empty': !date }"
      :aria-labelledby="inputId + '-label ' + inputId + '-value'" aria-haspopup="dialog" :aria-controls="inputId + '-calendar'" :disabled="disabled"
      :aria-expanded="opened" @click="openCalendar">
      <span :id="inputId + '-value'">{{ date ? dayjs(date).format('YYYY/MM/DD') : '请选择日期' }}</span>
      <CalendarOutlined aria-hidden="true" />
    </button>
    <dialog :id="inputId + '-calendar'" ref="dialog" :aria-labelledby="inputId + '-calendar-title'"
      @close="closeCalendar" @click.self="dialog?.close()">
      <section class="calendar-body">
        <div class="calendar-heading">
          <h2 :id="inputId + '-calendar-title'">选择{{ label }}</h2>
          <button type="button" aria-label="关闭日历" @click="dialog?.close()"><CloseOutlined /></button>
        </div>
        <div class="calendar-month">
          <button type="button" aria-label="上个月" @click="stepMonth(-1)"><LeftOutlined /></button>
          <span aria-live="polite">{{ month.format('YYYY年M月') }}</span>
          <button type="button" aria-label="下个月" @click="stepMonth(1)"><RightOutlined /></button>
        </div>
        <div class="calendar-grid">
          <span v-for="weekday in weekdays" :key="weekday" class="calendar-weekday" aria-hidden="true">{{ weekday }}</span>
          <span v-for="blank in month.day()" :key="'blank-' + blank" aria-hidden="true"></span>
          <button v-for="day in month.daysInMonth()" :key="day" type="button"
            :class="{ 'is-selected': dayValue(day) === date }" :aria-pressed="dayValue(day) === date"
            :aria-label="month.date(day).format('YYYY年M月D日')" @click="selectDate(dayValue(day))">{{ day }}</button>
        </div>
        <button type="button" class="calendar-today" @click="selectDate(dayjs().format('YYYY-MM-DD'))">选择今天</button>
      </section>
    </dialog>
  </div>
</template>

<script setup lang="ts">
import { CalendarOutlined, CloseOutlined, LeftOutlined, RightOutlined } from '@ant-design/icons-vue'
import dayjs from 'dayjs'
import { ref } from 'vue'

withDefaults(defineProps<{inputId?: string; label?: string; disabled?: boolean}>(), {
  inputId: 'departure-date', label: '出发日期',
})
const date = defineModel<string>({ required: true })
const dialog = ref<HTMLDialogElement | null>(null)
const opened = ref(false)
const month = ref(dayjs().startOf('month'))
const weekdays = ['日', '一', '二', '三', '四', '五', '六']

// 每次打开时定位到已选日期所在月份；首次显示当前月份。
function openCalendar() {
  month.value = dayjs(date.value || undefined).startOf('month')
  dialog.value?.showModal()
  opened.value = Boolean(dialog.value?.open)
}

function closeCalendar() {
  opened.value = false
}

function stepMonth(delta: number) {
  month.value = month.value.add(delta, 'month')
}

function dayValue(day: number) {
  return month.value.date(day).format('YYYY-MM-DD')
}

function selectDate(value: string) {
  date.value = value
  dialog.value?.close()
}
</script>

<style scoped>
.ot-date-control {
  box-sizing: border-box; display:flex; align-items:center; justify-content:space-between; gap:5px;
  width:100%; min-width:0; height:var(--trip-field-height,48px); min-height:var(--trip-field-height,48px);
  margin:0; padding:0 10px; border:1px solid var(--form-border,#c9dae8); border-radius:8px;
  background:#fcfeff; color:var(--form-ink,#19354f); cursor:pointer;
  font:400 16px/1.25 var(--sans,system-ui); font-variant-numeric:tabular-nums; text-align:start;
}
.ot-date-control.is-empty {color:#526b82}
.ot-date-control span:first-child {min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap}
.ot-date-control .anticon {flex:none; color:#3a648a}
dialog {
  box-sizing:border-box; width:min(360px,calc(100% - 24px)); max-width:100%;
  max-height:calc(100% - 24px); max-height:calc(100dvh - 24px);
  margin:auto; padding:0; overflow:auto; overscroll-behavior:contain;
  border:1px solid #cadae8; border-radius:16px; background:#fff; color:#19354f;
  box-shadow:0 14px 44px #19354f35;
}
dialog::backdrop {background:#142e4966}
.calendar-body {padding:12px}
.calendar-heading,.calendar-month {display:flex; align-items:center; justify-content:space-between; gap:4px}
.calendar-heading h2 {margin:0; font-size:17px}
.calendar-month {margin-block:3px 8px; font-weight:650}
.calendar-grid {display:grid; grid-template-columns:repeat(7,minmax(0,1fr)); gap:2px; text-align:center}
.calendar-weekday {font-size:13px; line-height:24px; color:#49647c}
.calendar-body button {
  display:grid; place-items:center; min-width:0; min-height:40px; padding:0 4px;
  border:1px solid transparent; border-radius:8px; background:#f7fafc; color:#19354f; font:inherit;
  cursor:pointer;
}
.calendar-heading button,.calendar-month button,.calendar-body .calendar-today {min-width:44px; min-height:44px}
.calendar-body button:hover,.calendar-body button.is-selected {border-color:#93bfd9; background:#eaf4fc}
.calendar-body button:focus-visible {outline:2px solid #245d92; outline-offset:-2px}
.calendar-body .calendar-today {width:100%; margin-top:9px; color:#245d92; font-weight:650}
</style>
