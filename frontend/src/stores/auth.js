/**
 * 认证状态管理（Pinia）
 *
 * 知识点：前端如何保持登录状态？
 * - 登录成功后把 JWT 存到 localStorage（刷新浏览器不会丢）
 * - 刷新页面时，路由守卫调用 fetchMe()，拿着本地 Token 问后端 `/api/auth/me` 确认身份
 * - 退出登录时清空内存 user 和 localStorage
 */
import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import http, { TOKEN_KEY } from '@/api/http'

export const useAuthStore = defineStore('auth', () => {
  const token = ref(localStorage.getItem(TOKEN_KEY) || '')
  const user = ref(null)
  const initialized = ref(false)

  const isLoggedIn = computed(() => Boolean(token.value && user.value))
  const isAdmin = computed(() => user.value?.role === 'admin')

  function setSession(accessToken, userInfo) {
    token.value = accessToken
    user.value = userInfo
    initialized.value = true
    localStorage.setItem(TOKEN_KEY, accessToken)
  }

  function logout() {
    token.value = ''
    user.value = null
    initialized.value = true
    localStorage.removeItem(TOKEN_KEY)
  }

  async function login(username, password) {
    const data = await http.post('/auth/login', { username, password })
    setSession(data.access_token, data.user)
    return data.user
  }

  async function register(username, password, nickname) {
    const data = await http.post('/auth/register', { username, password, nickname })
    setSession(data.access_token, data.user)
    return data.user
  }

  async function fetchMe() {
    if (!token.value) {
      initialized.value = true
      return null
    }
    try {
      const me = await http.get('/auth/me', { silent: true })
      user.value = me
      initialized.value = true
      return me
    } catch {
      logout()
      return null
    }
  }

  return {
    token,
    user,
    initialized,
    isLoggedIn,
    isAdmin,
    login,
    register,
    fetchMe,
    logout,
  }
})
