<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import http from '@/api/http'
import QuestionCard from '@/components/student/QuestionCard.vue'

const props = defineProps({
  subjects: { type: Array, required: true },
  initialSubjectId: { type: Number, default: null },
})

const config = reactive({
  subject_id: null,
  question_count: 15,
  duration_minutes: 30,
  types: [],
})

const history = ref([])
const loadingHistory = ref(false)
const starting = ref(false)
const submitting = ref(false)

// 当前试卷状态：null(配置页) | ongoing(考试中) | submitted(成绩与复盘)
const activeExam = ref(null)
const examAnswers = reactive({})
const remainingSec = ref(0)
const startedAtMs = ref(0)
let timerId = null

watch(
  () => [props.initialSubjectId, props.subjects],
  () => {
    if (props.initialSubjectId) {
      config.subject_id = props.initialSubjectId
    } else if (!config.subject_id && props.subjects.length) {
      config.subject_id = props.subjects[0].id
    }
  },
  { immediate: true },
)

function stopTimer() {
  if (timerId) {
    clearInterval(timerId)
    timerId = null
  }
}

onBeforeUnmount(stopTimer)

async function loadHistory() {
  loadingHistory.value = true
  try {
    history.value = await http.get('/exams')
  } finally {
    loadingHistory.value = false
  }
}

onMounted(loadHistory)

const formattedTimer = computed(() => {
  const m = Math.floor(remainingSec.value / 60)
  const s = remainingSec.value % 60
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
})

const answeredCount = computed(() => {
  if (!activeExam.value) return 0
  return activeExam.value.questions.filter((item) => {
    const v = examAnswers[item.question.id]
    if (v === null || v === undefined || v === '') return false
    if (Array.isArray(v)) return v.some((x) => String(x).trim() !== '')
    return true
  }).length
})

async function handleStartExam() {
  if (!config.subject_id) {
    ElMessage.warning('请先选择科目')
    return
  }
  starting.value = true
  try {
    const detail = await http.post('/exams/start', {
      subject_id: config.subject_id,
      question_count: config.question_count,
      duration_minutes: config.duration_minutes,
      types: config.types,
    })
    activeExam.value = detail
    for (const k of Object.keys(examAnswers)) delete examAnswers[k]
    remainingSec.value = detail.duration_minutes * 60
    startedAtMs.value = Date.now()
    stopTimer()
    timerId = setInterval(() => {
      if (remainingSec.value > 0) {
        remainingSec.value--
      } else {
        stopTimer()
        ElMessage.warning('考试时间已到，系统正在自动交卷...')
        doSubmit()
      }
    }, 1000)
  } finally {
    starting.value = false
  }
}

async function doSubmit() {
  if (!activeExam.value || submitting.value) return
  stopTimer()
  submitting.value = true
  try {
    const durationSec = Math.max(1, Math.round((Date.now() - startedAtMs.value) / 1000))
    const payloadAnswers = {}
    for (const item of activeExam.value.questions) {
      const qid = item.question.id
      if (examAnswers[qid] !== undefined) {
        payloadAnswers[String(qid)] = examAnswers[qid]
      }
    }
    const graded = await http.post(`/exams/${activeExam.value.id}/submit`, {
      answers: payloadAnswers,
      duration_sec: durationSec,
    })
    activeExam.value = graded
    ElMessage.success(`交卷成功！当前得分 ${graded.score} 分`)
    loadHistory()
  } finally {
    submitting.value = false
  }
}

async function confirmSubmit() {
  if (!activeExam.value) return
  const unanswered = activeExam.value.questions.length - answeredCount.value
  const msg = unanswered > 0 ? `还有 ${unanswered} 题未作答，确定现在交卷并批改吗？` : '确定交卷并自动批改吗？'
  try {
    await ElMessageBox.confirm(msg, '交卷确认', { confirmButtonText: '确认交卷', cancelButtonText: '继续作答' })
  } catch {
    return
  }
  await doSubmit()
}

async function openHistoryExam(examId) {
  stopTimer()
  const detail = await http.get(`/exams/${examId}`)
  activeExam.value = detail
  for (const k of Object.keys(examAnswers)) delete examAnswers[k]
  for (const item of detail.questions) {
    examAnswers[item.question.id] = item.user_answer
  }
}

async function handleExamSelfEval(questionId, isCorrect) {
  if (!activeExam.value) return
  const updated = await http.post(`/exams/${activeExam.value.id}/self-eval`, {
    question_id: questionId,
    is_correct: isCorrect,
  })
  activeExam.value = updated
  loadHistory()
  ElMessage.success(`自评已保存，最新总分：${updated.score} 分`)
}

async function handleToggleFavorite(q) {
  const res = await http.post(`/practice/favorites/${q.id}`)
  q.is_favorited = res.favorited
}

function exitExam() {
  stopTimer()
  activeExam.value = null
}

function scrollToQuestion(qid) {
  document.getElementById(`exam-q-${qid}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}
</script>

<template>
  <div class="exam-ws">
    <!-- 状态 1：组卷配置 + 历史考试 -->
    <template v-if="!activeExam">
      <el-card shadow="never" class="setup-card">
        <template #header>
          <strong>随机组卷 · 模拟考试</strong>
        </template>

        <el-form label-width="96px" class="setup-form">
          <el-form-item label="选择科目">
            <el-select v-model="config.subject_id" filterable placeholder="选择科目" style="width: 260px">
              <el-option v-for="s in props.subjects" :key="s.id" :label="`${s.name} (${s.published_count} 题)`" :value="s.id" />
            </el-select>
          </el-form-item>

          <el-form-item label="抽题数量">
            <el-input-number v-model="config.question_count" :min="1" :max="100" />
            <span class="field-hint">不足时自动抽取该科目全部已发布题目</span>
          </el-form-item>

          <el-form-item label="考试时长">
            <el-input-number v-model="config.duration_minutes" :min="5" :max="180" :step="5" />
            <span class="field-hint">分钟（倒计时结束自动交卷）</span>
          </el-form-item>

          <el-form-item label="限定题型">
            <el-checkbox-group v-model="config.types">
              <el-checkbox value="single">单选</el-checkbox>
              <el-checkbox value="multi">多选</el-checkbox>
              <el-checkbox value="judge">判断</el-checkbox>
              <el-checkbox value="blank">填空</el-checkbox>
              <el-checkbox value="subjective">简答/计算</el-checkbox>
            </el-checkbox-group>
            <span class="field-hint">不勾选默认混合抽取全部题型</span>
          </el-form-item>

          <el-form-item>
            <el-button type="primary" :loading="starting" @click="handleStartExam">
              生成试卷并开始考试
            </el-button>
          </el-form-item>
        </el-form>
      </el-card>

      <div class="history-section">
        <h3>历史模拟考试记录</h3>
        <el-table :data="history" v-loading="loadingHistory" stripe>
          <el-table-column prop="id" label="场次#" width="76" />
          <el-table-column prop="subject_name" label="科目" min-width="160" />
          <el-table-column prop="question_count" label="题量" width="80" align="center" />
          <el-table-column label="成绩" width="100" align="center">
            <template #default="{ row }">
              <strong v-if="row.status === 'submitted'" :class="row.score >= 60 ? 'score-pass' : 'score-fail'">
                {{ row.score }} 分
              </strong>
              <el-tag v-else type="warning" size="small">未交卷</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="用时" width="100">
            <template #default="{ row }">{{ Math.floor(row.duration_sec / 60) }}分{{ row.duration_sec % 60 }}秒</template>
          </el-table-column>
          <el-table-column label="操作" width="110">
            <template #default="{ row }">
              <el-button link type="primary" size="small" @click="openHistoryExam(row.id)">
                {{ row.status === 'submitted' ? '查看复盘' : '查看' }}
              </el-button>
            </template>
          </el-table-column>
        </el-table>
      </div>
    </template>

    <!-- 状态 2 & 3：考试作答 / 交卷成绩复盘 -->
    <template v-else>
      <div class="exam-topbar">
        <div>
          <h2>{{ activeExam.subject_name }} · 模拟试卷 #{{ activeExam.id }}</h2>
          <p v-if="activeExam.status === 'ongoing'" class="exam-sub">
            已答 {{ answeredCount }} / {{ activeExam.questions.length }} 题 · 交卷后统一自动批改
          </p>
          <p v-else class="exam-sub">
            得分 <strong>{{ activeExam.score }}</strong> / {{ activeExam.total_score }} 分 ·
            答对 {{ activeExam.correct_count }} 题 · 答错 {{ activeExam.wrong_count }} 题
            <span v-if="activeExam.pending_self_eval_count > 0" class="pending-tip">
              · 还有 {{ activeExam.pending_self_eval_count }} 道主观题待自评
            </span>
          </p>
        </div>

        <div class="topbar-right">
          <div v-if="activeExam.status === 'ongoing'" class="timer-pill" :class="{ 'is-urgent': remainingSec < 180 }">
            剩余 {{ formattedTimer }}
          </div>
          <el-button
            v-if="activeExam.status === 'ongoing'"
            type="primary"
            :loading="submitting"
            @click="confirmSubmit"
          >
            交卷并自动批改
          </el-button>
          <el-button @click="exitExam">返回列表</el-button>
        </div>
      </div>

      <div class="exam-layout">
        <div class="exam-questions">
          <div v-for="(item, idx) in activeExam.questions" :key="item.question.id" :id="`exam-q-${item.question.id}`">
            <QuestionCard
              :question="item.question"
              :index="idx + 1"
              :mode="activeExam.status === 'submitted' ? 'review' : 'exam'"
              v-model="examAnswers[item.question.id]"
              :result="
                activeExam.status === 'submitted'
                  ? {
                      is_correct: item.is_correct,
                      needs_self_eval: item.needs_self_eval,
                      correct_answer: item.correct_answer,
                      explanation: item.explanation,
                    }
                  : null
              "
              @self-eval="(ok) => handleExamSelfEval(item.question.id, ok)"
              @toggle-favorite="handleToggleFavorite"
            />
          </div>
        </div>

        <aside class="exam-sheet">
          <div class="sheet-card">
            <div class="sheet-title">答题卡</div>
            <div class="sheet-grid">
              <button
                v-for="(item, idx) in activeExam.questions"
                :key="item.question.id"
                type="button"
                class="sheet-btn"
                :class="{
                  'is-answered': activeExam.status === 'ongoing' && examAnswers[item.question.id] != null && examAnswers[item.question.id] !== '',
                  'is-ok': activeExam.status === 'submitted' && item.is_correct === true,
                  'is-err': activeExam.status === 'submitted' && item.is_correct === false,
                  'is-pending': activeExam.status === 'submitted' && item.is_correct === null,
                }"
                @click="scrollToQuestion(item.question.id)"
              >
                {{ idx + 1 }}
              </button>
            </div>
          </div>
        </aside>
      </div>
    </template>
  </div>
</template>

<style scoped>
.exam-ws {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.setup-card {
  border-color: var(--er-border);
  border-radius: 10px;
}

.field-hint {
  margin-left: 12px;
  font-size: 12px;
  color: var(--er-muted);
}

.history-section h3 {
  margin: 0 0 10px;
  font-size: 16px;
}

.score-pass {
  color: var(--er-success);
}

.score-fail {
  color: var(--er-danger);
}

.exam-topbar {
  background: var(--er-card);
  border: 1px solid var(--er-border);
  border-radius: 10px;
  padding: 16px 20px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px;
}

.exam-topbar h2 {
  margin: 0 0 4px;
  font-size: 18px;
  color: var(--er-primary);
}

.exam-sub {
  margin: 0;
  font-size: 13px;
  color: var(--er-muted);
}

.pending-tip {
  color: var(--er-warn);
  font-weight: 600;
}

.topbar-right {
  display: flex;
  align-items: center;
  gap: 10px;
}

.timer-pill {
  padding: 6px 12px;
  border-radius: 6px;
  background: var(--er-primary-soft);
  color: var(--er-primary);
  font-weight: 700;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
}

.timer-pill.is-urgent {
  background: #fdf2f2;
  color: var(--er-danger);
}

.exam-layout {
  display: grid;
  grid-template-columns: 1fr 220px;
  gap: 18px;
  align-items: start;
}

@media (max-width: 860px) {
  .exam-layout {
    grid-template-columns: 1fr;
  }
}

.exam-questions {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.sheet-card {
  position: sticky;
  top: 76px;
  background: var(--er-card);
  border: 1px solid var(--er-border);
  border-radius: 10px;
  padding: 14px;
}

.sheet-title {
  font-size: 13px;
  font-weight: 700;
  color: var(--er-muted);
  margin-bottom: 10px;
}

.sheet-grid {
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  gap: 6px;
}

.sheet-btn {
  height: 32px;
  border-radius: 6px;
  border: 1px solid var(--er-border);
  background: var(--er-bg);
  font-size: 12px;
  cursor: pointer;
}

.sheet-btn.is-answered {
  background: var(--er-primary-soft);
  border-color: var(--er-primary);
  color: var(--er-primary);
  font-weight: 700;
}

.sheet-btn.is-ok {
  background: #ebf7f0;
  border-color: var(--er-success);
  color: var(--er-success);
}

.sheet-btn.is-err {
  background: #fdf2f2;
  border-color: var(--er-danger);
  color: var(--er-danger);
}

.sheet-btn.is-pending {
  background: #fff4ed;
  border-color: var(--er-warn);
  color: var(--er-warn);
}
</style>
