import { createApp } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import 'ant-design-vue/dist/reset.css'
import './styles/opentrip.css'
import './styles/roadbook.css'
import './styles/editorial.css'
import './styles/glass.css'
import './styles/landscape.css'
import './styles/web-controls.css'
import './styles/responsive-polish.css'
import './styles/mobile-layout.css'
import './styles/surfaces.css'
import './styles/club.css'
import './styles/journey.css'
import { club, syncClub } from '@/services/club'
import App from './App.vue'
import { i18n } from './i18n'

const router = createRouter({
  history: createWebHistory(),
  scrollBehavior(to) { return to.hash ? { el: to.hash } : { top: 0 } },
  routes: [
    { path: '/intro', name: 'Intro', component: () => import('./views/Intro.vue') },
    { path: '/login', component: () => import('./views/ClubLogin.vue') },
    { path: '/admin', component: () => import('./views/ClubAdmin.vue') },
    { path: '/settings', component: () => import('./views/Settings.vue') },
    {
      path: '/',
      name: 'Landing',
      // 懒加载：结果页会带上 echarts / html2canvas / swiper / 地图 SDK。
      // 首页首屏不应该为这些结果页依赖付出加载成本。
      component: () => import('./views/Landing.vue')
    },
    {
      path: '/result',
      name: 'Result',
      component: () => import('./views/Result.vue')
    }
  ]
})

router.beforeEach(async to=>{
  if(!club.ready || to.path==='/admin'){
    try{await syncClub()}catch{return to.path==='/login'||to.path==='/intro'?true:'/login'}
  }
  if(!club.enabled) return to.path==='/admin'||to.path==='/login'?'/':true
  if(!club.user) return to.path==='/login'||to.path==='/intro'?true:'/login'
  if(to.path==='/login') return '/'
  if(to.path==='/settings') return club.user.role==='admin'?'/admin':'/'
  if(to.path==='/admin'&&club.user.role!=='admin') return '/'
  return true
})
router.afterEach((to, _from, failure) => {
  if (!failure) {
    document.querySelector('meta[name="theme-color"]')
      ?.setAttribute('content', to.name === 'Intro' ? '#132c42' : '#eef5fa')
  }
})

const app = createApp(App)

app.use(router)
app.use(i18n)

app.mount('#app')

