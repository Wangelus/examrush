/**
 * 统一 HTTP 请求封装（Axios）
 *
 * 知识点：
 * 1. 请求拦截器：自动从 localStorage 读取 JWT，放进 Authorization: Bearer <token>
 * 2. 响应拦截器：统一拆包 data、弹出错误提示；遇到 401（Token 失效）自动清理本地登录态
 */
import axios from 'axios'
import { ElMessage } from 'element-plus'

export const TOKEN_KEY = 'examrush_token'

const http = axios.create({
  baseURL: '/api',
  timeout: 15000,
})

http.interceptors.request.use((config) => {
  const token = localStorage.getItem(TOKEN_KEY)
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

http.interceptors.response.use(
  (response) => response.data,
  (error) => {
    const status = error.response?.status
    const url = error.config?.url || ''
    const detail = error.response?.data?.detail

    // 如果不是登录/注册接口本身报 401，说明本地保存的 Token 已过期或失效
    if (status === 401 && !url.includes('/auth/login') && !url.includes('/auth/register')) {
      localStorage.removeItem(TOKEN_KEY)
    }

    // 允许静默请求（如页面初次启动检查 /auth/me）跳过弹窗
    if (!error.config?.silent) {
      const msg = Array.isArray(detail)
        ? detail.map((d) => d.msg).join('；')
        : detail || error.message || '网络请求失败'
      ElMessage.error(msg)
    }
    return Promise.reject(error)
  },
)

export default http
