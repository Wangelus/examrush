/**
 * 统一 HTTP 请求封装（Axios）
 *
 * 知识点：为什么要封装 Axios，而不是到处直接 fetch？
 * 1. 统一前缀（baseURL: '/api'）和超时时间
 * 2. 请求拦截器：第②阶段登录做好后，这里自动给每个请求带上 JWT Token
 * 3. 响应拦截器：统一拆包 data、统一弹出错误提示，避免每个页面写一堆 try/catch
 */
import axios from 'axios'
import { ElMessage } from 'element-plus'

const http = axios.create({
  baseURL: '/api',
  timeout: 15000,
})

// 请求拦截器
http.interceptors.request.use((config) => {
  const token = localStorage.getItem('examrush_token')
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// 响应拦截器
http.interceptors.response.use(
  (response) => response.data,
  (error) => {
    const msg = error.response?.data?.detail || error.message || '网络请求失败'
    ElMessage.error(msg)
    return Promise.reject(error)
  },
)

export default http
