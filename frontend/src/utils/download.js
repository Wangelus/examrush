/**
 * 带 JWT 鉴权的文件下载工具。
 *
 * 知识点：为什么不能直接用 <a href="/api/export/..."> 下载受保护接口？
 * - 浏览器普通链接跳转不会自动附带 `Authorization: Bearer <token>` 请求头；
 * - 必须通过 Axios 请求二进制流（responseType: 'blob'），再用 URL.createObjectURL 触发浏览器保存。
 */
import axios from 'axios'
import { ElMessage } from 'element-plus'
import { TOKEN_KEY } from '@/api/http'

export async function downloadOfflineHtml(subjectId, subjectName) {
  const token = localStorage.getItem(TOKEN_KEY)
  try {
    const resp = await axios.get(`/api/export/subjects/${subjectId}/offline-html`, {
      responseType: 'blob',
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      timeout: 30000,
    })
    const url = URL.createObjectURL(resp.data)
    const a = document.createElement('a')
    a.href = url
    a.download = `${subjectName || `subject-${subjectId}`}-离线刷题包.html`
    document.body.appendChild(a)
    a.click()
    a.remove()
    URL.revokeObjectURL(url)
    ElMessage.success(`已导出《${subjectName}》100% 离线刷题包，双击或发到手机即可断网刷题`)
  } catch (err) {
    let msg = '导出离线刷题包失败'
    if (err.response?.data instanceof Blob) {
      try {
        const txt = await err.response.data.text()
        const obj = JSON.parse(txt)
        if (obj.detail) msg = obj.detail
      } catch {
        // ignore
      }
    }
    ElMessage.error(msg)
  }
}

export async function downloadCommunityMd(materialId, title) {
  const token = localStorage.getItem(TOKEN_KEY)
  try {
    const resp = await axios.get(`/api/community/materials/${materialId}/download-md`, {
      responseType: 'blob',
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      timeout: 30000,
    })
    const url = URL.createObjectURL(resp.data)
    const a = document.createElement('a')
    a.href = url
    a.download = `${title || `material-${materialId}`}.md`
    document.body.appendChild(a)
    a.click()
    a.remove()
    URL.revokeObjectURL(url)
    ElMessage.success('已下载 Markdown 资料文件')
  } catch {
    ElMessage.error('下载 Markdown 失败')
  }
}

export async function downloadCustomPack(options) {
  const { scope, format = 'html', filenameHint = 'ExamRush导出', ...rest } = options
  const token = localStorage.getItem(TOKEN_KEY)
  const params = { scope, format }
  for (const [k, v] of Object.entries(rest)) {
    if (v !== null && v !== undefined && v !== '') params[k] = v
  }
  try {
    const resp = await axios.get('/api/export/custom', {
      params,
      responseType: 'blob',
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      timeout: 30000,
    })
    const url = URL.createObjectURL(resp.data)
    const a = document.createElement('a')
    a.href = url
    a.download = `${filenameHint}.${format === 'md' ? 'md' : 'html'}`
    document.body.appendChild(a)
    a.click()
    a.remove()
    URL.revokeObjectURL(url)
    ElMessage.success(`已导出 ${a.download}`)
  } catch (err) {
    let msg = '导出失败，当前条件下可能暂无题目'
    if (err.response?.data instanceof Blob) {
      try {
        const obj = JSON.parse(await err.response.data.text())
        if (obj.detail) msg = obj.detail
      } catch {
        // ignore
      }
    }
    ElMessage.error(msg)
  }
}

export async function downloadJobPack(jobId, format = 'html', filenameHint = 'AI生成刷题包') {
  const token = localStorage.getItem(TOKEN_KEY)
  try {
    const resp = await axios.get(`/api/export/jobs/${jobId}`, {
      params: { format },
      responseType: 'blob',
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      timeout: 30000,
    })
    const url = URL.createObjectURL(resp.data)
    const a = document.createElement('a')
    a.href = url
    a.download = `${filenameHint}.${format === 'md' ? 'md' : 'html'}`
    document.body.appendChild(a)
    a.click()
    a.remove()
    URL.revokeObjectURL(url)
    ElMessage.success(`已导出 ${a.download}`)
  } catch (err) {
    let msg = '导出 AI 题集失败'
    if (err.response?.data instanceof Blob) {
      try {
        const obj = JSON.parse(await err.response.data.text())
        if (obj.detail) msg = obj.detail
      } catch {
        // ignore
      }
    }
    ElMessage.error(msg)
  }
}
