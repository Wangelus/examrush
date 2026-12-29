<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { UploadFilled } from '@element-plus/icons-vue'
import http from '@/api/http'
import { useAuthStore } from '@/stores/auth'
import { downloadJobPack } from '@/utils/download'

const authStore = useAuthStore()

const props = defineProps({
  subjects: { type: Array, required: true },
})

const emit = defineEmits(['imported', 'review-job'])

const TYPE_LABELS = {
  single: '单选',
  multi: '多选',
  judge: '判断',
  blank: '填空',
  subjective: '简答/计算',
}

const subTab = ref('workspace')
const statusInfo = ref(null)
const registry = ref(null)
const logs = ref([])
const loadingStatus = ref(false)

// 出题表单
const genForm = reactive({
  subject_id: null,
  source_group: 'AI 变式出题',
  count: 4,
  types: [],
  material_text: '',
  auto_publish: false,
})
const generating = ref(false)
const lastResult = ref(null)

// 视觉识题表单
const visionForm = reactive({
  subject_id: null,
  source_group: '',
  extra_note: '',
  page_start: 1,
  page_end: 2,
  auto_publish: false,
})
const visionFile = ref(null)
const visionLoading = ref(false)

// 网关配置表单
const cfgForm = reactive({
  mock_mode: false,
  api_key: '',
  base_url: '',
  provider_id: '',
  provider_name: '',
  protocol: 'openai_compat',
  text_model: '',
  vision_model: '',
  vision_api_key: '',
  daily_limit_per_user: 30,
  registry_update_url: '',
})
const probing = ref(false)
const savingCfg = ref(false)
const probeModels = ref([])

// 注册表远程更新状态
const updatingReg = ref(false)
const pendingUntrusted = ref([])

const availableModels = computed(() => {
  if (probeModels.value.length) return probeModels.value
  return statusInfo.value?.models || []
})

const visionModels = computed(() => availableModels.value.filter((m) => m.supports_vision))

watch(
  () => props.subjects,
  (list) => {
    if (list.length) {
      if (!genForm.subject_id) genForm.subject_id = list[0].id
      if (!visionForm.subject_id) visionForm.subject_id = list[0].id
    }
  },
  { immediate: true },
)

async function loadStatus() {
  loadingStatus.value = true
  try {
    const s = await http.get('/ai/status')
    statusInfo.value = s
    cfgForm.mock_mode = s.mock_mode
    cfgForm.base_url = s.base_url || ''
    cfgForm.provider_id = s.provider_id || ''
    cfgForm.provider_name = s.provider_name || ''
    cfgForm.protocol = s.protocol || 'openai_compat'
    cfgForm.text_model = s.text_model || ''
    cfgForm.vision_model = s.vision_model || ''
    cfgForm.daily_limit_per_user = s.daily_limit || 30
    cfgForm.registry_update_url = s.registry_update_url || ''
  } finally {
    loadingStatus.value = false
  }
}

async function loadRegistry() {
  registry.value = await http.get('/ai/registry')
}

async function loadLogs() {
  logs.value = await http.get('/ai/logs')
}

onMounted(() => {
  loadStatus()
  loadRegistry()
  loadLogs()
})

async function enableMockQuick() {
  await http.put('/ai/config', { mock_mode: true })
  ElMessage.success('已开启离线 Mock 演示模式，现在可直接体验 AI 出题与看图识题')
  loadStatus()
}

async function handleProbeKey() {
  if (!cfgForm.api_key.trim()) {
    ElMessage.warning('请先粘贴新的 API Key 再点击探测')
    return
  }
  probing.value = true
  try {
    const res = await http.post('/ai/config/probe', {
      api_key: cfgForm.api_key.trim(),
      base_url: cfgForm.base_url.trim(),
      provider_id: cfgForm.provider_id,
    })
    if (!res.ok) {
      ElMessage.warning(res.message)
      return
    }
    cfgForm.provider_id = res.provider_id
    cfgForm.provider_name = res.provider_name
    cfgForm.protocol = res.protocol
    cfgForm.base_url = res.base_url
    cfgForm.text_model = res.recommended_text_model
    cfgForm.vision_model = res.recommended_vision_model
    probeModels.value = res.models
    ElMessage.success(res.message)
  } finally {
    probing.value = false
  }
}

async function handleSaveConfig() {
  savingCfg.value = true
  try {
    const payload = {
      mock_mode: cfgForm.mock_mode,
      base_url: cfgForm.base_url.trim(),
      provider_id: cfgForm.provider_id,
      provider_name: cfgForm.provider_name,
      protocol: cfgForm.protocol,
      text_model: cfgForm.text_model,
      vision_model: cfgForm.vision_model,
      daily_limit_per_user: cfgForm.daily_limit_per_user,
      registry_update_url: cfgForm.registry_update_url.trim(),
    }
    // 只有输入了新 Key 才覆盖，防止误把已保存的 Key 清空
    if (cfgForm.api_key.trim()) payload.api_key = cfgForm.api_key.trim()
    if (cfgForm.vision_api_key.trim()) payload.vision_api_key = cfgForm.vision_api_key.trim()

    statusInfo.value = await http.put('/ai/config', payload)
    cfgForm.api_key = ''
    cfgForm.vision_api_key = ''
    ElMessage.success('AI 网关配置已安全保存')
  } finally {
    savingCfg.value = false
  }
}

async function handleClearKey() {
  statusInfo.value = await http.put('/ai/config', { api_key: '', vision_api_key: '', mock_mode: false })
  probeModels.value = []
  ElMessage.success('已清除服务端保存的 API Key（AI 功能自动降级）')
}

async function handleRefreshModels() {
  statusInfo.value = await http.post('/ai/models/refresh')
  probeModels.value = statusInfo.value.models || []
  ElMessage.success(`模型列表已刷新（共 ${probeModels.value.length} 个）`)
}

async function handleUpdateRegistry(allowUntrusted = false) {
  if (!cfgForm.registry_update_url.trim()) {
    ElMessage.warning('请先填写远程注册表 HTTPS 地址')
    return
  }
  updatingReg.value = true
  try {
    const res = await http.post('/ai/registry/update', {
      url: cfgForm.registry_update_url.trim(),
      allow_untrusted_domains: allowUntrusted,
    })
    if (res.requires_confirmation) {
      pendingUntrusted.value = res.untrusted_domains
      ElMessage.warning(res.message)
      return
    }
    pendingUntrusted.value = []
    ElMessage.success(res.message)
    loadRegistry()
    loadStatus()
  } finally {
    updatingReg.value = false
  }
}

async function handleRollbackRegistry() {
  const res = await http.post('/ai/registry/rollback')
  pendingUntrusted.value = []
  ElMessage.success(res.message)
  loadRegistry()
  loadStatus()
}

function fillSampleMaterial() {
  genForm.material_text = `操作系统复习重点：
1. 进程三种基本状态：就绪态、运行态、阻塞态。I/O 完成后进程由阻塞态转为就绪态。
2. 死锁四个必要条件：互斥、请求和保持、不可剥夺、循环等待。资源一次性分配破坏请求和保持条件。
3. 缓冲技术：在内存中设置缓冲区，主要目的为缓和 CPU 与 I/O 设备速度不匹配、减少 CPU 中断次数、提高并行性。`
}

async function handleGenerate() {
  const chosenSubject = genForm.subject_id
  if (chosenSubject === null || chosenSubject === undefined || String(chosenSubject).trim() === '') {
    ElMessage.warning('请选择已有科目，或输入新科目名称后回车')
    return
  }
  if (genForm.material_text.trim().length < 10) {
    ElMessage.warning('请输入至少 10 个字的学习资料')
    return
  }
  const isExistingId =
    typeof chosenSubject === 'number' && props.subjects.some((s) => s.id === chosenSubject)
  const payload = {
    source_group: genForm.source_group,
    count: genForm.count,
    types: genForm.types,
    material_text: genForm.material_text,
    auto_publish: false,
  }
  if (isExistingId) {
    payload.subject_id = chosenSubject
  } else {
    payload.subject_name = String(chosenSubject).trim()
  }

  generating.value = true
  try {
    const res = await http.post('/ai/generate', payload, { timeout: 90000 })
    lastResult.value = res
    genForm.subject_id = res.job.subject_id
    ElMessage.success(
      authStore.isAdmin
        ? `AI 已生成 ${res.imported_count} 道题目（已存入草稿待审核）`
        : `AI 已生成 ${res.imported_count} 道题目，可直接在线查看解析或导出离线刷题包`,
    )
    loadStatus()
    loadLogs()
    emit('imported')
  } finally {
    generating.value = false
  }
}

function handleVisionFileChange(f) {
  visionFile.value = f.raw
  if (!visionForm.source_group && f.name) {
    visionForm.source_group = f.name.replace(/\.[^.]+$/, '')
  }
}

async function handleVisionImport() {
  const chosenSubject = visionForm.subject_id
  if (chosenSubject === null || chosenSubject === undefined || String(chosenSubject).trim() === '') {
    ElMessage.warning('请选择已有科目，或输入新科目名称后回车')
    return
  }
  if (!visionFile.value) {
    ElMessage.warning('请先选择图片或扫描版 PDF')
    return
  }
  const isExistingId =
    typeof chosenSubject === 'number' && props.subjects.some((s) => s.id === chosenSubject)

  visionLoading.value = true
  try {
    const fd = new FormData()
    if (isExistingId) {
      fd.append('subject_id', String(chosenSubject))
    } else {
      fd.append('subject_name', String(chosenSubject).trim())
    }
    fd.append('source_group', visionForm.source_group.trim())
    fd.append('extra_note', visionForm.extra_note.trim())
    fd.append('page_start', String(visionForm.page_start))
    fd.append('page_end', String(visionForm.page_end))
    fd.append('auto_publish', 'false')
    fd.append('file', visionFile.value)

    const res = await http.post('/ai/vision-import', fd, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 120000,
    })
    lastResult.value = res
    visionForm.subject_id = res.job.subject_id
    ElMessage.success(`视觉识别完成：提取 ${res.imported_count} 道题目，可立即查看或导出离线刷题包`)
    loadStatus()
    loadLogs()
    emit('imported')
  } finally {
    visionLoading.value = false
  }
}

function formatAnswerText(ans) {
  if (Array.isArray(ans)) {
    return ans.map((x) => (Array.isArray(x) ? x.join(' / ') : String(x))).join('，')
  }
  if (typeof ans === 'boolean') return ans ? '正确' : '错误'
  return ans == null ? '—' : String(ans)
}
</script>

<template>
  <div class="ai-center">
    <!-- 顶部状态与能力徽章条 -->
    <div v-if="statusInfo" class="status-banner" :class="`mode-${statusInfo.mode}`">
      <div class="status-left">
        <el-tag type="primary" effect="plain">个人自备 Key · 自费 Token</el-tag>
        <el-tag v-if="statusInfo.mode === 'live'" type="success" effect="dark">在线模式</el-tag>
        <el-tag v-else-if="statusInfo.mode === 'mock'" type="warning" effect="dark">离线 Mock 演示</el-tag>
        <el-tag v-else type="info">未配置个人 Key</el-tag>

        <span class="provider-label">
          当前通道：<strong>{{ statusInfo.provider_name }}</strong>
          <template v-if="statusInfo.masked_api_key">（{{ statusInfo.masked_api_key }}）</template>
        </span>

        <span class="cap-badges">
          <el-tag size="small" :type="statusInfo.capabilities.text ? 'success' : 'info'" effect="plain">
            文本 {{ statusInfo.capabilities.text ? '✓' : '✗' }}
          </el-tag>
          <el-tag size="small" :type="statusInfo.capabilities.vision ? 'success' : 'info'" effect="plain">
            看图 {{ statusInfo.capabilities.vision ? '✓' : '✗' }}
          </el-tag>
          <el-tag size="small" :type="statusInfo.capabilities.json_mode ? 'success' : 'info'" effect="plain">
            JSON {{ statusInfo.capabilities.json_mode ? '✓' : '降级提取' }}
          </el-tag>
        </span>
      </div>

      <div class="status-right">
        <span class="quota-text">今日个人限额：{{ statusInfo.used_today }} / {{ statusInfo.daily_limit }}</span>
        <el-button v-if="statusInfo.mode === 'disabled'" type="primary" plain size="small" @click="subTab = 'config'">
          去填我的 Key
        </el-button>
        <el-button v-if="statusInfo.mode === 'disabled'" type="warning" size="small" @click="enableMockQuick">
          一键开启 Mock 体验
        </el-button>
      </div>
    </div>

    <el-tabs v-model="subTab" type="border-card" class="ai-tabs">
      <!-- 子页 1：AI 出题 & 看图识题 -->
      <el-tab-pane label="AI 变式出题 & 看图识题" name="workspace">
        <el-row :gutter="18">
          <el-col :xs="24" :md="12">
            <div class="panel-box">
              <h3>① 根据学习资料生成变式题</h3>
              <el-form label-position="top">
                <el-row :gutter="10">
                  <el-col :span="14">
                    <el-form-item label="目标科目（可搜可新建）">
                      <el-select
                        v-model="genForm.subject_id"
                        filterable
                        allow-create
                        default-first-option
                        clearable
                        placeholder="搜索或填新科目名回车"
                        style="width: 100%"
                      >
                        <el-option v-for="s in props.subjects" :key="s.id" :label="s.name" :value="s.id" />
                      </el-select>
                    </el-form-item>
                  </el-col>
                  <el-col :span="10">
                    <el-form-item label="生成题数">
                      <el-input-number v-model="genForm.count" :min="1" :max="15" style="width: 100%" />
                    </el-form-item>
                  </el-col>
                </el-row>

                <el-form-item label="粘贴复习笔记 / 章节摘要（已内置防提示词注入隔离）">
                  <el-input
                    v-model="genForm.material_text"
                    type="textarea"
                    :rows="6"
                    placeholder="粘贴一段教材内容或期末重点总结..."
                  />
                </el-form-item>

                <div class="panel-actions">
                  <el-button
                    type="primary"
                    :loading="generating"
                    :disabled="!statusInfo?.capabilities?.text"
                    @click="handleGenerate"
                  >
                    AI 生成变式题
                  </el-button>
                  <el-button @click="fillSampleMaterial">填入示例笔记</el-button>
                </div>
              </el-form>
            </div>
          </el-col>

          <el-col :xs="24" :md="12">
            <div class="panel-box">
              <h3>② 图片 / 扫描 PDF 视觉识题</h3>
              <el-form label-position="top">
                <el-row :gutter="10">
                  <el-col :span="12">
                    <el-form-item label="目标科目（可搜可新建）">
                      <el-select
                        v-model="visionForm.subject_id"
                        filterable
                        allow-create
                        default-first-option
                        clearable
                        placeholder="搜索或填新科目名回车"
                        style="width: 100%"
                      >
                        <el-option v-for="s in props.subjects" :key="s.id" :label="s.name" :value="s.id" />
                      </el-select>
                    </el-form-item>
                  </el-col>
                  <el-col :span="12">
                    <el-form-item label="题源分组名">
                      <el-input v-model="visionForm.source_group" placeholder="如：微信复习截图" />
                    </el-form-item>
                  </el-col>
                </el-row>

                <el-upload
                  drag
                  :auto-upload="false"
                  :limit="1"
                  accept=".jpg,.jpeg,.png,.webp,.pdf"
                  :on-change="handleVisionFileChange"
                  :on-remove="() => (visionFile = null)"
                >
                  <el-icon class="el-icon--upload"><UploadFilled /></el-icon>
                  <div class="el-upload__text">拖入微信题目截图或扫描版 PDF，或 <em>点击上传</em></div>
                </el-upload>

                <div v-if="visionFile?.name?.toLowerCase().endsWith('.pdf')" class="pdf-pages">
                  <span>扫描 PDF 截取页码（单次最多 5 页）：</span>
                  <el-input-number v-model="visionForm.page_start" :min="1" size="small" style="width: 90px" />
                  <span>至</span>
                  <el-input-number v-model="visionForm.page_end" :min="visionForm.page_start" size="small" style="width: 90px" />
                </div>

                <div class="panel-actions">
                  <el-button
                    type="primary"
                    :loading="visionLoading"
                    :disabled="!statusInfo?.capabilities?.vision"
                    @click="handleVisionImport"
                  >
                    AI 看图抽题
                  </el-button>
                </div>
              </el-form>
            </div>
          </el-col>
        </el-row>

        <el-card v-if="lastResult" shadow="never" class="result-card">
          <template #header>
            <div class="result-head">
              <span>
                本次 AI 产出 <strong>{{ lastResult.imported_count }}</strong> 题（{{ lastResult.job.message }}）
              </span>
              <div class="result-actions">
                <el-button
                  v-if="lastResult.imported_count > 0"
                  type="success"
                  size="small"
                  @click="downloadJobPack(lastResult.job.id, 'html', `${lastResult.job.subject_name || 'AI'}-刷题包`)"
                >
                  导出离线刷题 HTML
                </el-button>
                <el-button
                  v-if="lastResult.imported_count > 0"
                  size="small"
                  @click="downloadJobPack(lastResult.job.id, 'md', `${lastResult.job.subject_name || 'AI'}-笔记`)"
                >
                  导出 Markdown
                </el-button>
                <el-button
                  v-if="authStore.isAdmin && lastResult.imported_count > 0"
                  type="primary"
                  size="small"
                  @click="emit('review-job', { subjectId: lastResult.job.subject_id, importJobId: lastResult.job.id })"
                >
                  去审核并发布草稿
                </el-button>
              </div>
            </div>
          </template>
          <el-table :data="lastResult.preview" size="small" stripe>
            <el-table-column type="expand">
              <template #default="{ row }">
                <div class="expand-qa">
                  <div v-if="row.options?.length" class="expand-opts">
                    <div v-for="(opt, i) in row.options" :key="i">{{ opt }}</div>
                  </div>
                  <div><strong>参考答案：</strong>{{ formatAnswerText(row.answer) }}</div>
                  <div v-if="row.explanation"><strong>解析：</strong>{{ row.explanation }}</div>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="题型" width="90">
              <template #default="{ row }">{{ TYPE_LABELS[row.type] || row.type }}</template>
            </el-table-column>
            <el-table-column prop="stem" label="题干预览（点左侧箭头展开答案与解析）" show-overflow-tooltip />
            <el-table-column prop="explanation" label="解析预览" show-overflow-tooltip />
          </el-table>
        </el-card>
      </el-tab-pane>

      <!-- 子页 2：个人 BYOK API Key 设置 -->
      <el-tab-pane label="我的 API Key 设置（自费 Token）" name="config">
        <el-alert
          type="info"
          show-icon
          :closable="false"
          style="margin-bottom: 14px"
          title="BYOK 个人自费模式：API Key 按登录账号独立隔离保存在后端，仅由你本人调用并计费，其他同学与管理员均无法读取或消耗你的额度。"
        />
        <el-form label-width="135px" class="cfg-form">
          <el-form-item label="离线 Mock 演示">
            <el-switch v-model="cfgForm.mock_mode" active-text="开启（免 Key 演示/测试）" inactive-text="关闭（走个人真实 API）" />
          </el-form-item>

          <el-form-item label="我的主 API Key">
            <div class="inline-row">
              <el-input
                v-model="cfgForm.api_key"
                type="password"
                show-password
                :placeholder="statusInfo?.masked_api_key ? `已保存 ${statusInfo.masked_api_key}，留空保持不变` : '粘贴你自己的 DeepSeek / 通义 / Claude / Gemini 等 Key'"
                style="max-width: 380px"
              />
              <el-button type="primary" plain :loading="probing" @click="handleProbeKey">
                自动识别厂商并拉取模型
              </el-button>
              <el-button v-if="statusInfo?.masked_api_key" type="danger" link @click="handleClearKey">
                清除我的 Key
              </el-button>
            </div>
            <div class="hint-text">密钥仅保存在你个人专属的服务端隔离配置文件中，前端永远只显示脱敏掩码；自动探测优先匹配 DeepSeek。</div>
          </el-form-item>

          <el-form-item label="Base URL（可选）">
            <el-input v-model="cfgForm.base_url" placeholder="留空自动识别，如 https://api.deepseek.com/v1" style="max-width: 440px" />
          </el-form-item>

          <el-form-item label="文本出题模型">
            <div class="inline-row">
              <el-select v-model="cfgForm.text_model" filterable allow-create placeholder="自动选择或手动输入" style="width: 280px">
                <el-option v-for="m in availableModels" :key="m.id" :label="m.id" :value="m.id" />
              </el-select>
              <el-button size="small" @click="handleRefreshModels">刷新 /models 列表</el-button>
            </div>
          </el-form-item>

          <el-form-item label="看图视觉模型">
            <el-select v-model="cfgForm.vision_model" clearable filterable allow-create placeholder="仅显示支持看图的模型" style="width: 280px">
              <el-option v-for="m in visionModels" :key="m.id" :label="`${m.id} (看图)`" :value="m.id" />
            </el-select>
          </el-form-item>

          <el-form-item label="备用看图 Key">
            <el-input
              v-model="cfgForm.vision_api_key"
              type="password"
              show-password
              :placeholder="statusInfo?.masked_vision_api_key ? `已保存 ${statusInfo.masked_vision_api_key}` : '可选：当主厂商无看图模型时自动降级使用'"
              style="max-width: 380px"
            />
          </el-form-item>

          <el-form-item label="个人每日限额">
            <el-input-number v-model="cfgForm.daily_limit_per_user" :min="1" :max="500" />
            <span class="hint-inline">次 / 天（防止误操作刷爆个人账单）</span>
          </el-form-item>

          <el-form-item>
            <el-button type="primary" :loading="savingCfg" @click="handleSaveConfig">保存我的网关配置</el-button>
          </el-form-item>
        </el-form>

        <template v-if="authStore.isAdmin">
          <el-divider />
          <div class="registry-box">
            <div class="reg-head">
              <h3>全局厂商注册表热更新（仅管理员 · 当前版本：<code>{{ registry?.version || '—' }}</code>，共 {{ registry?.providers?.length || 0 }} 家）</h3>
              <el-button size="small" @click="handleRollbackRegistry">一键回滚</el-button>
            </div>
            <div class="inline-row">
              <el-input
                v-model="cfgForm.registry_update_url"
                placeholder="输入远程 providers.json 的 https:// 地址（如 GitHub Raw 链接）"
                style="max-width: 480px"
              />
              <el-button type="primary" plain :loading="updatingReg" @click="handleUpdateRegistry(false)">
                检查并安全更新
              </el-button>
            </div>
            <el-alert
              v-if="pendingUntrusted.length"
              type="warning"
              show-icon
              :closable="false"
              style="margin-top: 10px"
              :title="`安全拦截：远程配置包含白名单外域名 ${pendingUntrusted.join('、')}`"
            >
              <el-button type="warning" size="small" @click="handleUpdateRegistry(true)">
                我已核实这些域名安全，确认更新
              </el-button>
            </el-alert>
          </div>
        </template>
        <div v-else class="hint-text" style="margin-top: 8px">
          当前已内置支持 {{ registry?.providers?.length || 0 }} 家主流大模型厂商协议（注册表版本 {{ registry?.version || '—' }}）。
        </div>
      </el-tab-pane>

      <!-- 子页 3：个人 Token 账单 / 管理员全站审计日志 -->
      <el-tab-pane :label="authStore.isAdmin ? '全站 AI 审计日志' : '我的 Token 消费记录'" name="logs">
        <div style="margin-bottom: 10px; text-align: right">
          <el-button size="small" @click="loadLogs">刷新日志</el-button>
        </div>
        <el-table :data="logs" size="small" stripe>
          <el-table-column prop="id" label="ID" width="60" />
          <el-table-column prop="username" label="操作人" width="100" />
          <el-table-column prop="action" label="动作" width="90" />
          <el-table-column prop="provider" label="厂商" width="140" show-overflow-tooltip />
          <el-table-column prop="model" label="模型" min-width="150" show-overflow-tooltip />
          <el-table-column label="Token (入/出)" width="120">
            <template #default="{ row }">{{ row.prompt_tokens }} / {{ row.completion_tokens }}</template>
          </el-table-column>
          <el-table-column label="结果" width="80">
            <template #default="{ row }">
              <el-tag :type="row.success ? 'success' : 'danger'" size="small">
                {{ row.success ? '成功' : '失败' }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="error" label="错误信息（已脱敏）" min-width="180" show-overflow-tooltip />
        </el-table>
      </el-tab-pane>
    </el-tabs>
  </div>
</template>

<style scoped>
.ai-center {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.status-banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px;
  padding: 12px 16px;
  border-radius: 8px;
  border: 1px solid var(--er-border);
  background: var(--er-bg);
}

.status-left,
.status-right,
.cap-badges {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.provider-label,
.quota-text {
  font-size: 13px;
  color: var(--er-text);
}

.ai-tabs {
  border-radius: 8px;
  box-shadow: none;
}

.panel-box {
  background: var(--er-bg);
  border: 1px solid var(--er-border);
  border-radius: 8px;
  padding: 16px;
  height: 100%;
}

.panel-box h3 {
  margin: 0 0 12px;
  font-size: 15px;
  color: var(--er-primary);
}

.panel-actions {
  margin-top: 12px;
  display: flex;
  gap: 10px;
}

.pdf-pages {
  margin-top: 10px;
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
}

.result-card {
  margin-top: 16px;
  border-color: var(--er-border);
  background: var(--er-bg);
}

.result-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
}

.result-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.expand-qa {
  padding: 8px 14px;
  font-size: 13px;
  line-height: 1.7;
  color: var(--er-text);
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.expand-opts {
  color: var(--er-muted);
}

.inline-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  width: 100%;
}

.hint-text {
  font-size: 12px;
  color: var(--er-muted);
  margin-top: 4px;
}

.hint-inline {
  margin-left: 10px;
  font-size: 12px;
  color: var(--er-muted);
}

.registry-box {
  padding: 4px 0;
}

.reg-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}

.reg-head h3 {
  margin: 0;
  font-size: 15px;
}
</style>
