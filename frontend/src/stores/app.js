/**
 * Pinia 状态管理（全局共享数据）
 *
 * 知识点：组件局部状态 vs 全局状态
 * - 只在当前页面用的数据（如弹窗开关）放组件自己的 ref() 里
 * - 多个页面都要用的数据（如当前登录用户、系统健康状态）放 Pinia Store 里
 */
import { defineStore } from 'pinia'
import { ref } from 'vue'
import http from '@/api/http'

export const useAppStore = defineStore('app', () => {
  const health = ref(null)
  const loadingHealth = ref(false)
  const healthError = ref('')

  async function checkHealth() {
    loadingHealth.value = true
    healthError.value = ''
    try {
      health.value = await http.get('/health')
    } catch (err) {
      health.value = null
      healthError.value = err.message || '无法连接后端服务'
    } finally {
      loadingHealth.value = false
    }
  }

  return { health, loadingHealth, healthError, checkHealth }
})
