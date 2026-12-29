<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import http from '@/api/http'

const props = defineProps({
  subjects: { type: Array, required: true },
  initialFilter: { type: Object, default: () => ({}) },
})

const emit = defineEmits(['changed'])

const TYPE_LABELS = {
  single: '单选',
  multi: '多选',
  judge: '判断',
  blank: '填空',
  subjective: '简答/计算',
}

const filters = reactive({
  subject_id: null,
  status: '',
  type: '',
  keyword: '',
  import_job_id: null,
})

const page = ref(1)
const pageSize = ref(15)
const total = ref(0)
const items = ref([])
const loading = ref(false)
const selectedIds = ref([])

// 新建/编辑弹窗状态
const drawerVisible = ref(false)
const saving = ref(false)
const editingId = ref(null)
const form = reactive({
  subject_id: null,
  type: 'single',
  chapter: '',
  stem: '',
  optionsText: 'A. \nB. \nC. \nD. ',
  answerText: '',
  hint: '',
  explanation: '',
  difficulty: 2,
  source_group: '',
  source_badge: '',
  status: 'published',
})

const subjectMap = computed(() => {
  const m = {}
  for (const s of props.subjects) m[s.id] = s.name
  return m
})

async function loadQuestions() {
  loading.value = true
  try {
    const params = { page: page.value, page_size: pageSize.value }
    if (filters.subject_id) params.subject_id = filters.subject_id
    if (filters.status) params.status = filters.status
    if (filters.type) params.type = filters.type
    if (filters.keyword.trim()) params.keyword = filters.keyword.trim()
    if (filters.import_job_id) params.import_job_id = filters.import_job_id

    const data = await http.get('/questions', { params })
    items.value = data.items
    total.value = data.total
  } finally {
    loading.value = false
  }
}

watch(
  () => props.initialFilter,
  (val) => {
    if (!val) return
    if ('subjectId' in val) filters.subject_id = val.subjectId ?? null
    if ('status' in val) filters.status = val.status ?? ''
    if ('importJobId' in val) filters.import_job_id = val.importJobId ?? null
    page.value = 1
    loadQuestions()
  },
  { deep: true },
)

onMounted(loadQuestions)

function handleSearch() {
  filters.import_job_id = null
  page.value = 1
  loadQuestions()
}

function clearImportJobFilter() {
  filters.import_job_id = null
  page.value = 1
  loadQuestions()
}

function handleSelectionChange(rows) {
  selectedIds.value = rows.map((r) => r.id)
}

function formatAnswerDisplay(q) {
  const a = q.answer
  if (a === null || a === undefined || a === '') return '（未填）'
  if (q.type === 'judge') return a === true ? '正确 (√)' : a === false ? '错误 (×)' : String(a)
  if (Array.isArray(a)) {
    if (q.type === 'blank') return a.map((slot) => (Array.isArray(slot) ? slot[0] : slot)).join('；')
    return a.join('')
  }
  return String(a)
}

function openCreate() {
  if (!props.subjects.length) {
    ElMessage.warning('请先在「题库管理」中创建一个科目')
    return
  }
  editingId.value = null
  form.subject_id = filters.subject_id || props.subjects[0].id
  form.type = 'single'
  form.chapter = ''
  form.stem = ''
  form.optionsText = 'A. \nB. \nC. \nD. '
  form.answerText = 'A'
  form.hint = ''
  form.explanation = ''
  form.difficulty = 2
  form.source_group = '手工录入'
  form.source_badge = ''
  form.status = 'published'
  drawerVisible.value = true
}

function openEdit(row) {
  editingId.value = row.id
  form.subject_id = row.subject_id
  form.type = row.type
  form.chapter = row.chapter || ''
  form.stem = row.stem
  form.optionsText = (row.options || []).join('\n')
  if (row.type === 'judge') {
    form.answerText = row.answer === true ? 'true' : row.answer === false ? 'false' : String(row.answer ?? '')
  } else if (row.type === 'multi' && Array.isArray(row.answer)) {
    form.answerText = row.answer.join('')
  } else if (row.type === 'blank' && Array.isArray(row.answer)) {
    form.answerText = row.answer.map((slot) => (Array.isArray(slot) ? slot.join('/') : slot)).join('；')
  } else {
    form.answerText = row.answer == null ? '' : String(row.answer)
  }
  form.hint = row.hint || ''
  form.explanation = row.explanation || ''
  form.difficulty = row.difficulty || 2
  form.source_group = row.source_group || ''
  form.source_badge = row.source_badge || ''
  form.status = row.status
  drawerVisible.value = true
}

function buildPayload() {
  const options =
    form.type === 'single' || form.type === 'multi'
      ? form.optionsText
          .split('\n')
          .map((s) => s.trim())
          .filter(Boolean)
      : []

  let answer = form.answerText.trim()
  if (form.type === 'single') {
    answer = answer.toUpperCase()
  } else if (form.type === 'multi') {
    answer = answer
      .toUpperCase()
      .replace(/[^A-H]/g, '')
      .split('')
  } else if (form.type === 'judge') {
    answer = ['true', '对', '正确', '√', '1'].includes(answer.toLowerCase())
  } else if (form.type === 'blank') {
    answer = answer
      ? answer.split(/[;；]/).map((slot) =>
          slot
            .split('/')
            .map((v) => v.trim())
            .filter(Boolean),
        )
      : []
  }

  return {
    subject_id: form.subject_id,
    type: form.type,
    chapter: form.chapter.trim(),
    stem: form.stem.trim(),
    options,
    answer,
    hint: form.hint.trim(),
    explanation: form.explanation.trim(),
    difficulty: form.difficulty,
    source_group: form.source_group.trim(),
    source_badge: form.source_badge.trim(),
    status: form.status,
  }
}

async function handleSave() {
  if (!form.subject_id || !form.stem.trim()) {
    ElMessage.warning('请填写所属科目和题干')
    return
  }
  saving.value = true
  try {
    const payload = buildPayload()
    if (editingId.value) {
      await http.put(`/questions/${editingId.value}`, payload)
      ElMessage.success('题目已更新')
    } else {
      await http.post('/questions', payload)
      ElMessage.success('题目已创建')
    }
    drawerVisible.value = false
    loadQuestions()
    emit('changed')
  } finally {
    saving.value = false
  }
}

async function handleDelete(row) {
  try {
    await ElMessageBox.confirm('确定删除这道题目吗？', '确认删除', { type: 'warning' })
  } catch {
    return
  }
  await http.delete(`/questions/${row.id}`)
  ElMessage.success('题目已删除')
  loadQuestions()
  emit('changed')
}

async function batchPublishSelected() {
  if (!selectedIds.value.length) return
  const res = await http.post('/questions/batch-publish', { ids: selectedIds.value })
  ElMessage.success(`成功发布 ${res.published} 道草稿题目`)
  loadQuestions()
  emit('changed')
}

async function publishCurrentJob() {
  if (!filters.import_job_id) return
  const res = await http.post('/questions/batch-publish', { import_job_id: filters.import_job_id })
  ElMessage.success(`本次导入的 ${res.published} 道草稿已全部发布`)
  filters.status = ''
  loadQuestions()
  emit('changed')
}

async function batchDeleteSelected() {
  if (!selectedIds.value.length) return
  try {
    await ElMessageBox.confirm(`确定删除选中的 ${selectedIds.value.length} 道题目吗？`, '批量删除', {
      type: 'warning',
    })
  } catch {
    return
  }
  const res = await http.post('/questions/batch-delete', { ids: selectedIds.value })
  ElMessage.success(`已删除 ${res.deleted} 道题目`)
  loadQuestions()
  emit('changed')
}

defineExpose({ loadQuestions })
</script>

<template>
  <div class="question-manager">
    <div class="filter-bar">
      <el-select v-model="filters.subject_id" filterable clearable placeholder="全部科目" style="width: 180px" @change="handleSearch">
        <el-option v-for="s in props.subjects" :key="s.id" :label="s.name" :value="s.id" />
      </el-select>

      <el-select v-model="filters.status" clearable placeholder="全部状态" style="width: 130px" @change="handleSearch">
        <el-option label="已发布" value="published" />
        <el-option label="待审核草稿" value="draft" />
      </el-select>

      <el-select v-model="filters.type" clearable placeholder="全部题型" style="width: 130px" @change="handleSearch">
        <el-option v-for="(label, key) in TYPE_LABELS" :key="key" :label="label" :value="key" />
      </el-select>

      <el-input
        v-model="filters.keyword"
        placeholder="搜索题干或解析关键词"
        clearable
        style="width: 220px"
        @keyup.enter="handleSearch"
        @clear="handleSearch"
      />
      <el-button @click="handleSearch">筛选</el-button>

      <div class="spacer" />

      <el-button type="primary" @click="openCreate">新建题目</el-button>
    </div>

    <el-alert
      v-if="filters.import_job_id"
      type="info"
      :closable="false"
      class="job-banner"
    >
      <template #title>
        <div class="job-banner-inner">
          <span>正在审核导入任务 #{{ filters.import_job_id }} 的题目（共 {{ total }} 道）</span>
          <div>
            <el-button type="success" size="small" @click="publishCurrentJob">一键发布本次全部草稿</el-button>
            <el-button size="small" @click="clearImportJobFilter">退出任务筛选</el-button>
          </div>
        </div>
      </template>
    </el-alert>

    <div v-if="selectedIds.length" class="batch-bar">
      <span>已选 {{ selectedIds.length }} 题：</span>
      <el-button type="success" size="small" @click="batchPublishSelected">批量发布草稿</el-button>
      <el-button type="danger" size="small" plain @click="batchDeleteSelected">批量删除</el-button>
    </div>

    <el-table :data="items" v-loading="loading" stripe @selection-change="handleSelectionChange">
      <el-table-column type="selection" width="44" />
      <el-table-column prop="id" label="ID" width="66" />
      <el-table-column label="题型" width="94">
        <template #default="{ row }">
          <el-tag size="small" effect="plain">{{ TYPE_LABELS[row.type] || row.type }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="题干" min-width="260" show-overflow-tooltip>
        <template #default="{ row }">
          <div class="stem-cell">{{ row.stem }}</div>
        </template>
      </el-table-column>
      <el-table-column label="答案" width="120" show-overflow-tooltip>
        <template #default="{ row }">{{ formatAnswerDisplay(row) }}</template>
      </el-table-column>
      <el-table-column label="科目 / 题源" min-width="150" show-overflow-tooltip>
        <template #default="{ row }">
          <div>{{ subjectMap[row.subject_id] || `#${row.subject_id}` }}</div>
          <div class="sub-meta">{{ row.source_badge || row.source_group || '—' }}</div>
        </template>
      </el-table-column>
      <el-table-column label="状态" width="90">
        <template #default="{ row }">
          <el-tag :type="row.status === 'published' ? 'success' : 'warning'" size="small">
            {{ row.status === 'published' ? '已发布' : '草稿' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="130">
        <template #default="{ row }">
          <el-button link type="primary" size="small" @click="openEdit(row)">审核/编辑</el-button>
          <el-button link type="danger" size="small" @click="handleDelete(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <div class="pagination-wrap">
      <el-pagination
        v-model:current-page="page"
        v-model:page-size="pageSize"
        :total="total"
        :page-sizes="[15, 30, 50]"
        layout="total, sizes, prev, pager, next"
        @current-change="loadQuestions"
        @size-change="loadQuestions"
      />
    </div>

    <el-drawer v-model="drawerVisible" :title="editingId ? '编辑 / 审核题目' : '新建题目'" size="540px">
      <el-form label-position="top">
        <el-row :gutter="12">
          <el-col :span="12">
            <el-form-item label="所属科目" required>
              <el-select v-model="form.subject_id" filterable style="width: 100%">
                <el-option v-for="s in props.subjects" :key="s.id" :label="s.name" :value="s.id" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="题型" required>
              <el-select v-model="form.type" style="width: 100%">
                <el-option v-for="(label, key) in TYPE_LABELS" :key="key" :label="label" :value="key" />
              </el-select>
            </el-form-item>
          </el-col>
        </el-row>

        <el-form-item label="题干（支持 Markdown 表格）" required>
          <el-input v-model="form.stem" type="textarea" :rows="4" />
        </el-form-item>

        <el-form-item v-if="form.type === 'single' || form.type === 'multi'" label="选项（每行一个，如 A. 内容）">
          <el-input v-model="form.optionsText" type="textarea" :rows="4" />
        </el-form-item>

        <el-form-item label="标准答案">
          <el-radio-group v-if="form.type === 'judge'" v-model="form.answerText">
            <el-radio value="true">正确 (√)</el-radio>
            <el-radio value="false">错误 (×)</el-radio>
          </el-radio-group>
          <el-input
            v-else
            v-model="form.answerText"
            :type="form.type === 'subjective' ? 'textarea' : 'text'"
            :rows="3"
            :placeholder="
              form.type === 'single'
                ? '如：B'
                : form.type === 'multi'
                  ? '如：ACD'
                  : form.type === 'blank'
                    ? '多个空用中文分号；分隔，同一空等价答案用 / 分隔'
                    : '填写参考答案与采分点'
            "
          />
        </el-form-item>

        <el-form-item label="详细解析">
          <el-input v-model="form.explanation" type="textarea" :rows="4" />
        </el-form-item>

        <el-form-item label="思路点拨（可选，不剧透答案）">
          <el-input v-model="form.hint" />
        </el-form-item>

        <el-row :gutter="12">
          <el-col :span="12">
            <el-form-item label="题源分组">
              <el-input v-model="form.source_group" placeholder="如：操作系统单元测试" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="精细题源徽章">
              <el-input v-model="form.source_badge" placeholder="如：单元测试 · 第12题" />
            </el-form-item>
          </el-col>
        </el-row>

        <el-row :gutter="12">
          <el-col :span="12">
            <el-form-item label="发布状态">
              <el-radio-group v-model="form.status">
                <el-radio value="published">已发布</el-radio>
                <el-radio value="draft">草稿</el-radio>
              </el-radio-group>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="难度">
              <el-rate v-model="form.difficulty" :max="3" />
            </el-form-item>
          </el-col>
        </el-row>
      </el-form>

      <template #footer>
        <el-button @click="drawerVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="handleSave">保存</el-button>
      </template>
    </el-drawer>
  </div>
</template>

<style scoped>
.filter-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-bottom: 14px;
}

.spacer {
  flex: 1;
}

.job-banner {
  margin-bottom: 12px;
}

.job-banner-inner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.batch-bar {
  display: flex;
  align-items: center;
  gap: 10px;
  background: var(--er-primary-soft);
  padding: 8px 14px;
  border-radius: 6px;
  margin-bottom: 12px;
  font-size: 13px;
}

.stem-cell {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.sub-meta {
  font-size: 12px;
  color: var(--er-muted);
}

.pagination-wrap {
  display: flex;
  justify-content: flex-end;
  margin-top: 16px;
}
</style>
