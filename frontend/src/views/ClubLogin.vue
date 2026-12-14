<script setup lang="ts">
import { UserOutlined, LockOutlined, MailOutlined, LoadingOutlined } from '@ant-design/icons-vue'
import { nextTick, ref } from 'vue'
import { useRouter } from 'vue-router'
import { club, clubApi, syncClub } from '@/services/club'

const router = useRouter()
const register = ref(false), username = ref(''), password = ref(''), invite = ref('')
const busy = ref(false), error = ref(''), showPassword = ref(false)
const heading = ref<HTMLHeadingElement>()
const alertBox = ref<HTMLElement>()

async function switchMode() {
  if (busy.value) return
  register.value = !register.value
  error.value = ''; password.value = ''; invite.value = ''; showPassword.value = false
  await nextTick()
  heading.value?.focus()
}

async function submit() {
  if (busy.value) return
  error.value = ''; busy.value = true
  try {
    await syncClub()
    if (!club.enabled) { await router.replace('/'); return }
    await clubApi(register.value ? '/auth/register' : '/auth/login', 'POST', {
      username: username.value.trim(), password: password.value,
      ...(register.value ? { invite: invite.value.trim() } : {})
    })
    password.value = ''; invite.value = ''; showPassword.value = false
    await syncClub()
    await router.replace('/')
  } catch (e) {
    error.value = e instanceof Error ? e.message : '暂时无法登录，请稍后再试。'
    await nextTick()
    alertBox.value?.focus()
  } finally { busy.value = false }
}
</script>

<template>
  <div class="arrival-page">
    <header class="arrival-bar">
      <RouterLink to="/intro" class="arrival-brand" aria-label="OpenTrip 旅行路书产品介绍">
        <img src="/art/opentrip-wordmark.svg" width="150" height="37" alt="OpenTrip">
        <span>旅行路书</span>
      </RouterLink>
      <RouterLink to="/intro" class="arrival-about">了解 OpenTrip <span aria-hidden="true">↗</span></RouterLink>
    </header>

    <main class="arrival" aria-labelledby="club-login-title">
      <section class="arrival-cover" aria-label="旅行路书封面">
        <picture class="arrival-picture">
          <source media="(max-width: 700px)" srcset="/art/arrival-lake-phone.jpg">
          <img src="/art/arrival-lake.jpg" alt="" width="1536" height="1024" fetchpriority="high" decoding="async">
        </picture>
        <div class="arrival-cover-caption">
          <span class="arrival-cover-rule" aria-hidden="true"></span>
          <p>下一程，<br>从这里出发。</p>
        </div>
      </section>

      <section class="arrival-form-side" aria-labelledby="club-login-title">
        <div :key="register ? 1 : 0" class="arrival-form-inner">
          <div class="arrival-intro">
            <p class="arrival-invite"><span aria-hidden="true"></span> 亲友内测</p>
            <h1 id="club-login-title" ref="heading" tabindex="-1">{{ register ? '创建你的账号' : '登录 OpenTrip' }}</h1>
            <p>{{ register ? '输入管理员给你的邀请码，开始规划。' : '继续规划下一程，或回看你的旅行路书。' }}</p>
          </div>
          <form class="arrival-form" :aria-busy="busy" @submit.prevent="submit">
            <label v-if="register" for="arrival-invite-code">邀请码
              <span class="arrival-input"><MailOutlined /><input id="arrival-invite-code" v-model="invite" required maxlength="80" autocomplete="off" autocapitalize="none" spellcheck="false" placeholder="粘贴邀请码" :disabled="busy"></span>
            </label>
            <label for="arrival-user">用户名
              <span class="arrival-input"><UserOutlined /><input id="arrival-user" v-model="username" required minlength="3" maxlength="32" pattern="[A-Za-z0-9_.\-]+" autocapitalize="none" spellcheck="false" autocomplete="username" :placeholder="register?'3–32 位英文、数字或符号':'输入用户名'" :disabled="busy"></span>
            </label>
            <div class="arrival-field">
              <label for="arrival-password">密码</label>
              <div class="arrival-password-row arrival-input"><LockOutlined />
                <input id="arrival-password" v-model="password" required :type="showPassword?'text':'password'" :minlength="register?12:undefined" maxlength="128" :autocomplete="register?'new-password':'current-password'" :placeholder="register?'至少 12 个字符':'输入密码'" :disabled="busy" autocapitalize="none" spellcheck="false">
                <button type="button" class="arrival-reveal" :aria-label="showPassword?'隐藏密码':'显示密码'" :aria-pressed="showPassword" :disabled="busy" @click="showPassword=!showPassword">
                  <svg viewBox="0 0 24 24" width="18" height="18" fill="none" aria-hidden="true"><path d="M2.8 12s3.5-5.4 9.2-5.4 9.2 5.4 9.2 5.4-3.5 5.4-9.2 5.4S2.8 12 2.8 12Z" stroke="currentColor" stroke-width="1.6"/><circle cx="12" cy="12" r="2.3" stroke="currentColor" stroke-width="1.6"/><path v-if="showPassword" d="m4.4 4.9 15.2 14.2" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>
                </button>
              </div>
            </div>
            <p v-if="register" class="arrival-privacy">其他普通用户看不到你的路书。管理员可以在后台只读查看行程正文，查看会留下记录。</p>
            <p v-if="error" ref="alertBox" role="alert" tabindex="-1" class="arrival-error">{{ error }}</p>
            <button class="arrival-submit" type="submit" :disabled="busy">
              <span>{{ busy ? '请稍候…' : register ? '创建账号' : '登录' }}</span>
              <LoadingOutlined v-if="busy" /><svg v-else viewBox="0 0 20 20" width="18" height="18" fill="none" aria-hidden="true"><path d="M3.5 10h12m-5-5 5 5-5 5" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>
            </button>
          </form>
          <div class="arrival-switch">
            <span>{{ register?'已有账号？':'第一次来？' }}</span>
            <button type="button" :disabled="busy" @click="switchMode">{{ register?'去登录':'用邀请码加入' }}</button>
          </div>
        </div>
      </section>
    </main>
  </div>
</template>

<style src="./club-login.css"></style>
