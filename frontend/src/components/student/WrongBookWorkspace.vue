<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import http from '@/api/http'
import { useAuthStore } from '@/stores/auth'
import { renderMarkdown } from '@/utils/markdown'
import { downloadCustomPack } from '@/utils/download'
import QuestionCard from '@/components/student/QuestionCard.vue'

const props = defineProps({
  subjects: { type: Array, required: true },
})

const authStore = useAuthStore()

const TYPE_LABELS = {
  single: '单选',
  multi: '多选',
  judge: '判断',
  blank: '填空',
  subjective: '简答/计算',
}

// 管理员双视角切换：mine（我的错题本） | global（全站总错题库）
const viewTab = ref('mine')

// -------- 视角 1：我的错题本 --------
const filters = reactive({
  subject_id: null,
  scope: 'active', // active / due / all
})
const loading = ref(false)
const summary = ref({ total: 0, active_count: 0, due_count: 0, mastered_count: 0, items: [] })

const retryingId = ref(null)
const retryAnswer = ref(null)
const retryResult = ref(null)
const checking = ref(false)

async function loadWrongBook() {
  loading.value = true
  try {
    const params = {}
    if (filters.subject_id) params.subject_id = filters.subject_id
    if (filters.scope === 'due') params.only_due = true
    if (filters.scope === 'all') params.include_mastered = true
    summary.value = await http.get('/wrongbook', { params })
  } finally {
    loading.value = false
  }
}

// -------- 视角 2：全站总错题库（仅管理员） --------
const globalFilters = reactive({
  subject_id: null,
  include_admin: false,
})
const loadingGlobal = ref(false)
const globalData = ref({
  total_questions: 0,
  total_wrong_events: 0,
  affected_users: 0,
  include_admin: false,
  items: [],
})
const expandedGlobalId = ref(null)

async function loadGlobalWrongBook() {
  if (!authStore.isAdmin) return
  loadingGlobal.value = true
  try {
    const params = { include_admin: globalFilters.include_admin }
    if (globalFilters.subject_id) params.subject_id = globalFilters.subject_id
    globalData.value = await http.get('/wrongbook/all', { params })
  } finally {
    loadingGlobal.value = false
  }
}

function handleViewChange(tabName) {
  if (tabName === 'global') {
    loadGlobalWrongBook()
  } else {
    loadWrongBook()
  }
}

onMounted(() => {
  loadWrongBook()
  if (authStore.isAdmin) {
    loadGlobalWrongBook()
  }
})

function startRetry(item) {
  if (retryingId.value === item.question_id) {
    retryingId.value = null
    return
  }
  retryingId.value = item.question_id
  retryAnswer.value = null
  retryResult.value = null
}

function toCardQuestion(q) {
  return {
    ...q,
    blank_count: q.type === 'blank' && Array.isArray(q.answer) ? q.answer.length : 1,
    is_favorited: false,
  }
}

async function handleRetryCheck(questionId) {
  checking.value = true
  try {
    retryResult.value = await http.post('/practice/check', {
      question_id: questionId,
      user_answer: retryAnswer.value,
    })
    loadWrongBook()
  } finally {
    checking.value = false
  }
}

async function handleRetrySelfEval(questionId, isCorrect) {
  retryResult.value = await http.post('/practice/self-eval', {
    question_id: questionId,
    is_correct: isCorrect,
  })
  loadWrongBook()
}

async function handleMarkMastered(questionId) {
  await http.post(`/wrongbook/${questionId}/master`)
  ElMessage.success('已标为掌握并移出待复习列表')
  if (retryingId.value === questionId) retryingId.value = null
  loadWrongBook()
}

async function handleRemove(questionId) {
  await http.delete(`/wrongbook/${questionId}`)
  ElMessage.success('已从错题本移除')
  loadWrongBook()
}

function formatDate(dt) {
  if (!dt) return '—'
  return String(dt).replace('T', ' ').slice(0, 16)
}

function formatAnswer(q) {
  const a = q.answer
  if (a === null || a === undefined || a === '') return '（暂无）'
  if (q.type === 'judge') return a === true ? '正确 (√)' : '错误 (×)'
  if (Array.isArray(a)) {
    if (q.type === 'blank') return a.map((slot) => (Array.isArray(slot) ? slot.join(' / ') : slot)).join('；')
    return a.join('')
  }
  return String(a)
}

function toggleGlobalExpand(qid) {
  expandedGlobalId.value = expandedGlobalId.value === qid ? null : qid
}

function exportWrong(format) {
  const subj = props.subjects.find((s) => s.id === filters.subject_id)
  downloadCustomPack({
    scope: 'wrongbook',
    format,
    subject_id: filters.subject_id,
    only_due: filters.scope === 'due',
    filenameHint: `${subj?.name || '全部科目'}-我的错题冲刺本`,
  })
}

defineExpose({
  loadWrongBook: () => {
    loadWrongBook()
    if (authStore.isAdmin) loadGlobalWrongBook()
  },
})
</script>

<template>
  <div class="wrong-ws">
    <!-- 仅管理员显示双分页视角切换 -->
    <el-tabs v-if="authStore.isAdmin" v-model="viewTab" type="card" class="role-tabs" @tab-change="handleViewChange">
      <el-tab-pane label="我的错题本" name="mine" />
      <el-tab-pane :label="`全站总错题库（管理员 · ${globalData.total_questions} 题）`" name="global" />
    </el-tabs>

    <!-- 视角 1：我的错题本 -->
    <template v-if="!authStore.isAdmin || viewTab === 'mine'">
      <div class="summary-grid">
        <div class="sum-card">
          <div class="sum-label">未掌握错题</div>
          <div class="sum-val warn">{{ summary.active_count }}</div>
        </div>
        <div class="sum-card">
          <div class="sum-label">今日待复习（艾宾浩斯）</div>
          <div class="sum-val danger">{{ summary.due_count }}</div>
        </div>
        <div class="sum-card">
          <div class="sum-label">累计已掌握</div>
          <div class="sum-val ok">{{ summary.mastered_count }}</div>
        </div>
        <div class="sum-card">
          <div class="sum-label">复习间隔规则</div>
          <div class="sum-rule">1 → 2 → 4 → 7 → 15 天</div>
        </div>
      </div>

      <div class="filter-bar">
        <el-select v-model="filters.subject_id" filterable clearable placeholder="全部科目" style="width: 190px" @change="loadWrongBook">
          <el-option v-for="s in props.subjects" :key="s.id" :label="s.name" :value="s.id" />
        </el-select>

        <el-radio-group v-model="filters.scope" @change="loadWrongBook">
          <el-radio-button value="active">未掌握</el-radio-button>
          <el-radio-button value="due">今日待复习</el-radio-button>
          <el-radio-button value="all">含已掌握</el-radio-button>
        </el-radio-group>

        <el-button @click="loadWrongBook" :loading="loading">刷新</el-button>
        <el-button
          type="primary"
          plain
          size="small"
          :disabled="summary.active_count === 0"
          @click="exportWrong('html')"
        >
          导出错题 HTML
        </el-button>
        <el-button
          plain
          size="small"
          :disabled="summary.active_count === 0"
          @click="exportWrong('md')"
        >
          导出错题 MD
        </el-button>
      </div>

      <div v-loading="loading" class="wrong-list">
        <template v-if="summary.items.length">
          <div v-for="(item, idx) in summary.items" :key="item.id" class="wrong-item">
            <div class="wrong-meta">
              <div class="meta-left">
                <el-tag size="small" effect="plain">{{ item.subject_name }}</el-tag>
                <el-tag type="danger" size="small" effect="light">错 {{ item.wrong_count }} 次</el-tag>
                <el-tag v-if="item.mastered" type="success" size="small">已掌握</el-tag>
                <el-tag v-else-if="item.is_due" type="warning" size="small">今日待复习</el-tag>
                <span v-else class="next-time">阶段 {{ item.stage }}/5 · 下次复习：{{ formatDate(item.next_review_at) }}</span>
              </div>

              <div class="meta-actions">
                <el-button type="primary" size="small" plain @click="startRetry(item)">
                  {{ retryingId === item.question_id ? '收起重做' : '原地重做' }}
                </el-button>
                <el-button
                  v-if="!item.mastered"
                  type="success"
                  size="small"
                  link
                  @click="handleMarkMastered(item.question_id)"
                >
                  标为已掌握
                </el-button>
                <el-button type="danger" size="small" link @click="handleRemove(item.question_id)">移除</el-button>
              </div>
            </div>

            <div v-if="retryingId !== item.question_id" class="wrong-preview">
              {{ item.question.stem }}
            </div>

            <div v-else class="retry-wrap">
              <QuestionCard
                :question="toCardQuestion(item.question)"
                :index="idx + 1"
                mode="practice"
                v-model="retryAnswer"
                :result="retryResult"
                :checking="checking"
                @check="handleRetryCheck(item.question_id)"
                @self-eval="(ok) => handleRetrySelfEval(item.question_id, ok)"
              />
            </div>
          </div>
        </template>

        <el-empty v-else description="暂无符合条件的错题记录，继续保持！" />
      </div>
    </template>

    <!-- 视角 2：全站总错题库（仅管理员，按题目聚合 + 学生伪号脱敏） -->
    <template v-else>
      <div class="summary-grid">
        <div class="sum-card">
          <div class="sum-label">全站高频易错题数</div>
          <div class="sum-val warn">{{ globalData.total_questions }}</div>
        </div>
        <div class="sum-card">
          <div class="sum-label">累计出错总人次</div>
          <div class="sum-val danger">{{ globalData.total_wrong_events }}</div>
        </div>
        <div class="sum-card">
          <div class="sum-label">涉及答题人数</div>
          <div class="sum-val primary">{{ globalData.affected_users }}</div>
        </div>
        <div class="sum-card">
          <div class="sum-label">隐私保护机制</div>
          <div class="sum-rule">伪号脱敏（S002 / S005）</div>
        </div>
      </div>

      <div class="filter-bar">
        <el-select
          v-model="globalFilters.subject_id"
          clearable
          placeholder="全部科目"
          style="width: 190px"
          @change="loadGlobalWrongBook"
        >
          <el-option v-for="s in props.subjects" :key="s.id" :label="s.name" :value="s.id" />
        </el-select>

        <el-checkbox v-model="globalFilters.include_admin" @change="loadGlobalWrongBook">
          包含管理员测试记录（默认仅统计学生）
        </el-checkbox>

        <el-button @click="loadGlobalWrongBook" :loading="loadingGlobal">刷新统计</el-button>
      </div>

      <div v-loading="loadingGlobal" class="wrong-list">
        <template v-if="globalData.items.length">
          <div v-for="(item, idx) in globalData.items" :key="item.question_id" class="wrong-item">
            <div class="wrong-meta">
              <div class="meta-left">
                <span class="rank-badge">#{{ idx + 1 }}</span>
                <el-tag size="small" effect="plain">{{ item.subject_name }}</el-tag>
                <el-tag size="small" type="info" effect="plain">
                  {{ TYPE_LABELS[item.question.type] || item.question.type }}
                </el-tag>
                <el-tag type="danger" size="small" effect="dark">
                  {{ item.wrong_user_count }} 人出错 · 累计 {{ item.total_wrong_count }} 次
                </el-tag>
                <el-tag v-if="item.active_user_count > 0" type="warning" size="small" effect="plain">
                  仍有 {{ item.active_user_count }} 人未掌握
                </el-tag>
              </div>

              <div class="meta-actions">
                <el-button type="primary" size="small" plain @click="toggleGlobalExpand(item.question_id)">
                  {{ expandedGlobalId === item.question_id ? '收起详情' : '查看题目与出错伪号' }}
                </el-button>
              </div>
            </div>

            <div class="wrong-preview">{{ item.question.stem }}</div>

            <!-- 展开：脱敏学生伪号列表 + 完整题干/参考答案/解析 -->
            <div v-if="expandedGlobalId === item.question_id" class="global-detail">
              <div class="detail-section">
                <div class="detail-label">出错用户明细（已脱敏伪号，按错次降序）</div>
                <div class="pseudo-list">
                  <el-tag
                    v-for="stu in item.students"
                    :key="stu.code"
                    :type="stu.mastered ? 'success' : stu.role === 'admin' ? 'warning' : 'danger'"
                    effect="light"
                    size="small"
                  >
                    {{ stu.code }} · 错 {{ stu.wrong_count }} 次 ·
                    {{ stu.mastered ? '已掌握' : `阶段 ${stu.stage}/5` }}
                  </el-tag>
                </div>
              </div>

              <div class="detail-section">
                <div class="detail-label">完整题干</div>
                <div class="detail-md" v-html="renderMarkdown(item.question.stem)" />
                <ul v-if="item.question.options?.length" class="detail-opts">
                  <li v-for="(opt, oidx) in item.question.options" :key="oidx">{{ opt }}</li>
                </ul>
              </div>

              <div class="detail-section">
                <div class="detail-label">标准答案</div>
                <div class="detail-ans">{{ formatAnswer(item.question) }}</div>
              </div>

              <div v-if="item.question.explanation" class="detail-section">
                <div class="detail-label">详细解析</div>
                <div class="detail-md" v-html="renderMarkdown(item.question.explanation)" />
              </div>
            </div>
          </div>
        </template>

        <el-empty
          v-else
          :description="
            globalFilters.include_admin
              ? '全站暂时还没有任何错题记录'
              : '暂无学生错题记录（如需查看管理员自己的测试错题，可勾选上方「包含管理员测试记录」）'
          "
        />
      </div>
    </template>
  </div>
</template>

<style scoped>
.wrong-ws {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.role-tabs :deep(.el-tabs__header) {
  margin-bottom: 0;
}

.summary-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
  gap: 12px;
}

.sum-card {
  background: var(--er-bg);
  border: 1px solid var(--er-border);
  border-radius: 8px;
  padding: 14px 16px;
}

.sum-label {
  font-size: 12px;
  color: var(--er-muted);
  margin-bottom: 4px;
}

.sum-val {
  font-size: 24px;
  font-weight: 700;
}

.sum-val.warn {
  color: var(--er-warn);
}

.sum-val.danger {
  color: var(--er-danger);
}

.sum-val.ok {
  color: var(--er-success);
}

.sum-val.primary {
  color: var(--er-primary);
}

.sum-rule {
  font-size: 14px;
  font-weight: 600;
  color: var(--er-primary);
  padding-top: 6px;
}

.filter-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
}

.wrong-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.wrong-item {
  background: var(--er-card);
  border: 1px solid var(--er-border);
  border-radius: 10px;
  padding: 14px 18px;
}

.wrong-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 8px;
}

.meta-left {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.rank-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 28px;
  height: 22px;
  padding: 0 6px;
  border-radius: 4px;
  background: var(--er-primary);
  color: #fff;
  font-size: 12px;
  font-weight: 700;
}

.next-time {
  font-size: 12px;
  color: var(--er-muted);
}

.meta-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.wrong-preview {
  font-size: 14px;
  color: var(--er-text);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.retry-wrap {
  margin-top: 10px;
}

.global-detail {
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px dashed var(--er-border);
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.detail-label {
  font-size: 12px;
  font-weight: 700;
  color: var(--er-muted);
  margin-bottom: 6px;
}

.pseudo-list {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.detail-opts {
  margin: 6px 0 0;
  padding-left: 20px;
  font-size: 13px;
  color: var(--er-text);
}

.detail-ans {
  font-size: 14px;
  font-weight: 700;
  color: var(--er-primary);
}

.detail-md :deep(.md-p) {
  margin: 0 0 4px;
  font-size: 14px;
}

.detail-md :deep(.md-table) {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
  margin: 6px 0;
}

.detail-md :deep(.md-table th),
.detail-md :deep(.md-table td) {
  border: 1px solid var(--er-border);
  padding: 5px 8px;
}
</style>
