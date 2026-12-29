<script setup>
import { onMounted, ref } from 'vue'
import http from '@/api/http'
import { downloadOfflineHtml } from '@/utils/download'
import PracticeWorkspace from '@/components/student/PracticeWorkspace.vue'
import ExamWorkspace from '@/components/student/ExamWorkspace.vue'
import WrongBookWorkspace from '@/components/student/WrongBookWorkspace.vue'

const activeTab = ref('plaza')
const subjects = ref([])
const loadingSubjects = ref(false)
const selectedSubjectId = ref(null)
const wrongBookRef = ref()

async function loadSubjects() {
  loadingSubjects.value = true
  try {
    subjects.value = await http.get('/subjects')
  } finally {
    loadingSubjects.value = false
  }
}

onMounted(loadSubjects)

function enterPractice(subjectId) {
  selectedSubjectId.value = subjectId
  activeTab.value = 'practice'
}

function enterExam(subjectId) {
  selectedSubjectId.value = subjectId
  activeTab.value = 'exam'
}

function handleTabChange(name) {
  if (name === 'wrongbook') {
    wrongBookRef.value?.loadWrongBook()
  }
}
</script>

<template>
  <div class="student-page">
    <div class="page-head">
      <div>
        <h1>刷题中心</h1>
        <p>逐题即时纠错练习、倒计时模拟考试，与艾宾浩斯遗忘曲线错题闭环。</p>
      </div>
      <el-button @click="loadSubjects" :loading="loadingSubjects">刷新题库</el-button>
    </div>

    <el-card shadow="never" class="student-card">
      <el-tabs v-model="activeTab" @tab-change="handleTabChange">
        <el-tab-pane label="题库广场" name="plaza">
          <div v-loading="loadingSubjects">
            <div v-if="subjects.length" class="subject-grid">
              <div v-for="s in subjects" :key="s.id" class="subject-card">
                <div class="subj-top">
                  <h3>{{ s.name }}</h3>
                  <el-tag type="success" effect="light" size="small">{{ s.published_count }} 题可刷</el-tag>
                </div>
                <p class="subj-desc">{{ s.description || '暂无简介，点击下方按钮立即开始刷题冲刺。' }}</p>
                <div class="subj-actions">
                  <el-button type="primary" size="small" :disabled="s.published_count === 0" @click="enterPractice(s.id)">
                    开始练习
                  </el-button>
                  <el-button size="small" :disabled="s.published_count === 0" @click="enterExam(s.id)">
                    模拟考试
                  </el-button>
                  <el-button
                    size="small"
                    plain
                    :disabled="s.published_count === 0"
                    @click="downloadOfflineHtml(s.id, s.name)"
                  >
                    离线 HTML
                  </el-button>
                </div>
              </div>
            </div>
            <el-empty v-else description="暂时还没有已发布的题库，请先由管理员导入并发布题目" />
          </div>
        </el-tab-pane>

        <el-tab-pane label="练习模式（即时纠错）" name="practice">
          <PracticeWorkspace :subjects="subjects" :initial-subject-id="selectedSubjectId" />
        </el-tab-pane>

        <el-tab-pane label="模拟考试（倒计时批改）" name="exam">
          <ExamWorkspace :subjects="subjects" :initial-subject-id="selectedSubjectId" />
        </el-tab-pane>

        <el-tab-pane label="错题本（间隔复习）" name="wrongbook">
          <WrongBookWorkspace ref="wrongBookRef" :subjects="subjects" />
        </el-tab-pane>
      </el-tabs>
    </el-card>
  </div>
</template>

<style scoped>
.student-page {
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.page-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.page-head h1 {
  margin: 0 0 4px;
  font-size: 22px;
  color: var(--er-primary);
}

.page-head p {
  margin: 0;
  font-size: 13px;
  color: var(--er-muted);
}

.student-card {
  border-color: var(--er-border);
  border-radius: 10px;
}

.subject-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 16px;
}

.subject-card {
  background: var(--er-bg);
  border: 1px solid var(--er-border);
  border-radius: 10px;
  padding: 18px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.subj-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.subj-top h3 {
  margin: 0;
  font-size: 16px;
  color: var(--er-primary);
}

.subj-desc {
  margin: 0;
  font-size: 13px;
  color: var(--er-muted);
  flex: 1;
}

.subj-actions {
  display: flex;
  gap: 8px;
  padding-top: 6px;
}
</style>
