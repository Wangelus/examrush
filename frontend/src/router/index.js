/**
 * Vue Router 前端路由
 *
 * 知识点：SPA（单页应用）
 * - 整个前端只有一个 index.html，切换页面时浏览器不会刷新整个网页
 * - 而是由 Vue Router 根据 URL 路径，把对应的 Vue 组件渲染到 <router-view /> 里
 * - 第②阶段我们会在这里加上"路由守卫"（beforeEach），没登录不能进刷题/后台页
 */
import { createRouter, createWebHistory } from 'vue-router'
import HomeView from '@/views/HomeView.vue'
import PlaceholderView from '@/views/PlaceholderView.vue'

const routes = [
  {
    path: '/',
    name: 'home',
    component: HomeView,
    meta: { title: '系统概览' },
  },
  {
    path: '/practice',
    name: 'practice',
    component: PlaceholderView,
    meta: { title: '学生刷题中心', stage: '第④阶段开发：顺序/随机练习、模拟考试、错题本' },
  },
  {
    path: '/admin',
    name: 'admin',
    component: PlaceholderView,
    meta: { title: '题库管理后台', stage: '第③阶段开发：题库管理、多格式资料导入、草稿审核' },
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

router.afterEach((to) => {
  document.title = to.meta?.title ? `${to.meta.title} - ExamRush` : 'ExamRush · 期末冲刺刷题系统'
})

export default router
