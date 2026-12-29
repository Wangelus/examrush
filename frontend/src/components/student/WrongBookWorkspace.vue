<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import http from '@/api/http'
import QuestionCard from '@/components/student/QuestionCard.vue'

const props = defineProps({
  subjects: { type: Array, required: true },
})

const filters = reactive({
  subject_id: null,
  scope: 'active', // active / due / all
})

const loading = ref(false)
const summary = ref({ total: 0, active_count: 0, due_count: 0, mastered_count: 0, items: [] })

// 原地重做状态：按 question_id 存放正在重做的作答与结果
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

onMounted(loadWrongBook)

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

defineExpose({ loadWrongBook })
</script>

<template>
  <div class="wrong-ws">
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
      <el-select v-model="filters.subject_id" clearable placeholder="全部科目" style="width: 190px" @change="loadWrongBook">
        <el-option v-for="s in props.subjects" :key="s.id" :label="s.name" :value="s.id" />
      </el-select>

      <el-radio-group v-model="filters.scope" @change="loadWrongBook">
        <el-radio-button value="active">未掌握</el-radio-button>
        <el-radio-button value="due">今日待复习</el-radio-button>
        <el-radio-button value="all">含已掌握</el-radio-button>
      </el-radio-group>

      <el-button @click="loadWrongBook" :loading="loading">刷新</el-button>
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
  </div>
</template>

<style scoped>
.wrong-ws {
  display: flex;
  flex-direction: column;
  gap: 16px;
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
  gap: 10px;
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
</style>
