<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import http from '@/api/http'
import QuestionCard from '@/components/student/QuestionCard.vue'

const props = defineProps({
  subjects: { type: Array, required: true },
  initialSubjectId: { type: Number, default: null },
})

const filters = reactive({
  subject_id: null,
  mode: 'sequential',
  type: '',
  source_group: '',
  only_favorited: false,
})

const loading = ref(false)
const checking = ref(false)
const questions = ref([])
const sourceGroups = ref([])
const currentIndex = ref(0)

// 本地记录每道题的作答与判分结果（按 question.id 索引）
const answers = reactive({})
const results = reactive({})

const currentQuestion = computed(() => questions.value[currentIndex.value] || null)

const stats = computed(() => {
  let done = 0
  let correct = 0
  let wrong = 0
  for (const q of questions.value) {
    const r = results[q.id]
    if (r) {
      done++
      if (r.is_correct === true) correct++
      else if (r.is_correct === false) wrong++
    }
  }
  return { total: questions.value.length, done, correct, wrong }
})

async function loadQuestions() {
  if (!filters.subject_id) return
  loading.value = true
  try {
    const params = {
      subject_id: filters.subject_id,
      mode: filters.mode,
      only_favorited: filters.only_favorited,
    }
    if (filters.type) params.type = filters.type
    if (filters.source_group) params.source_group = filters.source_group

    const data = await http.get('/practice/questions', { params })
    questions.value = data.items
    sourceGroups.value = data.source_groups
    currentIndex.value = 0
    for (const k of Object.keys(answers)) delete answers[k]
    for (const k of Object.keys(results)) delete results[k]
  } finally {
    loading.value = false
  }
}

watch(
  () => [props.initialSubjectId, props.subjects],
  () => {
    if (props.initialSubjectId && filters.subject_id !== props.initialSubjectId) {
      filters.subject_id = props.initialSubjectId
      loadQuestions()
    } else if (!filters.subject_id && props.subjects.length) {
      filters.subject_id = props.subjects[0].id
      loadQuestions()
    }
  },
  { immediate: true },
)

async function handleCheck() {
  const q = currentQuestion.value
  if (!q) return
  checking.value = true
  try {
    const res = await http.post('/practice/check', {
      question_id: q.id,
      user_answer: answers[q.id] ?? null,
    })
    results[q.id] = res
  } finally {
    checking.value = false
  }
}

async function handleSelfEval(isCorrect) {
  const q = currentQuestion.value
  if (!q) return
  const res = await http.post('/practice/self-eval', {
    question_id: q.id,
    is_correct: isCorrect,
  })
  results[q.id] = res
  ElMessage.success(isCorrect ? '已记录为掌握' : '已加入错题本')
}

async function handleToggleFavorite(q) {
  const res = await http.post(`/practice/favorites/${q.id}`)
  q.is_favorited = res.favorited
  ElMessage.success(res.favorited ? '已加入收藏夹' : '已取消收藏')
}

function navPillClass(q, idx) {
  const classes = []
  if (idx === currentIndex.value) classes.push('is-current')
  const r = results[q.id]
  if (r) {
    if (r.is_correct === true) classes.push('is-ok')
    else if (r.is_correct === false) classes.push('is-err')
    else classes.push('is-pending')
  }
  return classes
}
</script>

<template>
  <div class="practice-ws">
    <div class="filter-bar">
      <el-select v-model="filters.subject_id" placeholder="选择科目" style="width: 190px" @change="loadQuestions">
        <el-option v-for="s in props.subjects" :key="s.id" :label="`${s.name} (${s.published_count})`" :value="s.id" />
      </el-select>

      <el-radio-group v-model="filters.mode" @change="loadQuestions">
        <el-radio-button value="sequential">顺序刷题</el-radio-button>
        <el-radio-button value="random">随机乱序</el-radio-button>
      </el-radio-group>

      <el-select v-model="filters.type" clearable placeholder="全部题型" style="width: 120px" @change="loadQuestions">
        <el-option label="单选题" value="single" />
        <el-option label="多选题" value="multi" />
        <el-option label="判断题" value="judge" />
        <el-option label="填空题" value="blank" />
        <el-option label="简答/计算" value="subjective" />
      </el-select>

      <el-select
        v-if="sourceGroups.length"
        v-model="filters.source_group"
        clearable
        placeholder="全部题源"
        style="width: 150px"
        @change="loadQuestions"
      >
        <el-option v-for="sg in sourceGroups" :key="sg" :label="sg" :value="sg" />
      </el-select>

      <el-checkbox v-model="filters.only_favorited" @change="loadQuestions">只看收藏</el-checkbox>
    </div>

    <div v-if="stats.total" class="progress-bar">
      <span>进度：<strong>{{ stats.done }} / {{ stats.total }}</strong></span>
      <span class="stat-ok">对 {{ stats.correct }}</span>
      <span class="stat-err">错 {{ stats.wrong }}</span>
    </div>

    <div v-loading="loading" class="practice-body">
      <template v-if="currentQuestion">
        <QuestionCard
          :question="currentQuestion"
          :index="currentIndex + 1"
          mode="practice"
          v-model="answers[currentQuestion.id]"
          :result="results[currentQuestion.id] || null"
          :checking="checking"
          @check="handleCheck"
          @self-eval="handleSelfEval"
          @toggle-favorite="handleToggleFavorite"
        />

        <div class="nav-actions">
          <el-button :disabled="currentIndex <= 0" @click="currentIndex--">上一题</el-button>
          <span class="page-indicator">{{ currentIndex + 1 }} / {{ questions.length }}</span>
          <el-button type="primary" :disabled="currentIndex >= questions.length - 1" @click="currentIndex++">
            下一题
          </el-button>
        </div>

        <div class="pill-sheet">
          <div class="sheet-title">快速跳题卡</div>
          <div class="pills">
            <button
              v-for="(q, idx) in questions"
              :key="q.id"
              type="button"
              class="pill"
              :class="navPillClass(q, idx)"
              @click="currentIndex = idx"
            >
              {{ idx + 1 }}
            </button>
          </div>
        </div>
      </template>

      <el-empty v-else description="当前筛选条件下暂无已发布题目，请切换科目或在管理后台导入并发布题目" />
    </div>
  </div>
</template>

<style scoped>
.practice-ws {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.filter-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}

.progress-bar {
  display: flex;
  align-items: center;
  gap: 16px;
  font-size: 13px;
  padding: 8px 14px;
  background: var(--er-bg);
  border: 1px solid var(--er-border);
  border-radius: 8px;
}

.stat-ok {
  color: var(--er-success);
  font-weight: 600;
}

.stat-err {
  color: var(--er-danger);
  font-weight: 600;
}

.nav-actions {
  margin-top: 16px;
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.page-indicator {
  font-size: 13px;
  color: var(--er-muted);
}

.pill-sheet {
  margin-top: 18px;
  background: var(--er-card);
  border: 1px solid var(--er-border);
  border-radius: 10px;
  padding: 14px 16px;
}

.sheet-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--er-muted);
  margin-bottom: 10px;
}

.pills {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.pill {
  width: 32px;
  height: 32px;
  border-radius: 6px;
  border: 1px solid var(--er-border);
  background: var(--er-bg);
  font-size: 12px;
  cursor: pointer;
}

.pill.is-current {
  border-color: var(--er-primary);
  box-shadow: 0 0 0 2px rgba(43, 76, 126, 0.2);
  font-weight: 700;
}

.pill.is-ok {
  background: #ebf7f0;
  border-color: var(--er-success);
  color: var(--er-success);
}

.pill.is-err {
  background: #fdf2f2;
  border-color: var(--er-danger);
  color: var(--er-danger);
}

.pill.is-pending {
  background: #fff4ed;
  border-color: var(--er-warn);
  color: var(--er-warn);
}
</style>
