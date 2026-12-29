/**
 * Vue Router 前端路由 + 全局前置守卫
 *
 * 知识点：为什么前后端都要做权限拦截？
 * - 前端路由守卫：优化体验（没登录自动跳登录页、学生不显示后台入口）
 * - 后端 Depends(require_admin)：真正的安全防线（防止有人绕过页面直接用 curl/Postman 调接口）
 */
import { createRouter, createWebHistory } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '@/stores/auth'
import HomeView from '@/views/HomeView.vue'
import LoginView from '@/views/LoginView.vue'
import AdminView from '@/views/AdminView.vue'
import PracticeView from '@/views/PracticeView.vue'
import StatsView from '@/views/StatsView.vue'
import CommunityView from '@/views/CommunityView.vue'
import AIView from '@/views/AIView.vue'

const routes = [
  {
    path: '/',
    name: 'home',
    component: HomeView,
    meta: { title: '系统概览' },
  },
  {
    path: '/login',
    name: 'login',
    component: LoginView,
    meta: { title: '登录与注册', guestOnly: true },
  },
  {
    path: '/practice',
    name: 'practice',
    component: PracticeView,
    meta: {
      title: '刷题中心',
      requiresAuth: true,
    },
  },
  {
    path: '/stats',
    name: 'stats',
    component: StatsView,
    meta: {
      title: '学习统计看板',
      requiresAuth: true,
    },
  },
  {
    path: '/community',
    name: 'community',
    component: CommunityView,
    meta: {
      title: '社区资料与众审',
      requiresAuth: true,
    },
  },
  {
    path: '/ai',
    name: 'ai',
    component: AIView,
    meta: {
      title: 'AI 刷题助手',
      requiresAuth: true,
    },
  },
  {
    path: '/admin',
    name: 'admin',
    component: AdminView,
    meta: {
      title: '题库管理后台',
      requiresAuth: true,
      requiresAdmin: true,
    },
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

router.beforeEach(async (to) => {
  const authStore = useAuthStore()

  // 刷新浏览器后首次进入路由：如果本地存有 Token，先向后端核实一次身份
  if (!authStore.initialized) {
    await authStore.fetchMe()
  }

  // 1. 需要登录但未登录 → 跳转登录页，并记住原本想去的地址
  if (to.meta.requiresAuth && !authStore.isLoggedIn) {
    ElMessage.warning('请先登录')
    return { path: '/login', query: { redirect: to.fullPath } }
  }

  // 2. 需要管理员权限但当前是学生 → 拦截并回首页
  if (to.meta.requiresAdmin && !authStore.isAdmin) {
    ElMessage.error('无权限访问管理后台（仅管理员可进入）')
    return { path: '/' }
  }

  // 3. 已登录用户访问登录页 → 直接送去对应首页
  if (to.meta.guestOnly && authStore.isLoggedIn) {
    return { path: authStore.isAdmin ? '/admin' : '/practice' }
  }

  return true
})

router.afterEach((to) => {
  document.title = to.meta?.title ? `${to.meta.title} - ExamRush` : 'ExamRush · 期末冲刺刷题系统'
})

export default router
