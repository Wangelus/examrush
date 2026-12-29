<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import http from '@/api/http'
import { useAuthStore } from '@/stores/auth'
import SubjectManager from '@/components/admin/SubjectManager.vue'
import QuestionManager from '@/components/admin/QuestionManager.vue'
import ImportCenter from '@/components/admin/ImportCenter.vue'
import AICenter from '@/components/admin/AICenter.vue'

const authStore = useAuthStore()
const activeTab = ref('subjects')

const subjects = ref([])
const loadingSubjects = ref(false)
const questionFilter = ref({})
const importSubjectId = ref(null)
const questionManagerRef = ref()

const users = ref([])
const loadingUsers = ref(false)

async function loadSubjects() {
  loadingSubjects.value = true
  try {
    subjects.value = await http.get('/subjects')
  } finally {
    loadingSubjects.value = false
  }
}

async function loadUsers() {
  loadingUsers.value = true
  try {
    users.value = await http.get('/auth/users')
  } finally {
    loadingUsers.value = false
  }
}

async function toggleRole(row) {
  const nextRole = row.role === 'admin' ? 'student' : 'admin'
  const updated = await http.patch(`/auth/users/${row.id}`, { role: nextRole })
  Object.assign(row, updated)
  ElMessage.success(`已将 ${row.username} 调整为${nextRole === 'admin' ? '管理员' : '学生'}`)
}

async function toggleActive(row) {
  const updated = await http.patch(`/auth/users/${row.id}`, { is_active: !row.is_active })
  Object.assign(row, updated)
  ElMessage.success(`已${updated.is_active ? '启用' : '禁用'}账号 ${row.username}`)
}

function openQuestions(filter) {
  questionFilter.value = { ...filter, _t: Date.now() }
  activeTab.value = 'questions'
}

function openImport(subjectId) {
  importSubjectId.value = subjectId
  activeTab.value = 'import'
}

function handleImported() {
  loadSubjects()
  questionManagerRef.value?.loadQuestions()
}

function handleReviewJob({ subjectId, importJobId }) {
  questionFilter.value = { subjectId, importJobId, status: '', _t: Date.now() }
  activeTab.value = 'questions'
}

onMounted(() => {
  loadSubjects()
  loadUsers()
})
</script>

<template>
  <div class="admin-page">
    <div class="page-head">
      <div>
        <h1>题库与系统管理后台</h1>
        <p>管理科目题库、审核发布草稿题目、批量导入复习资料及维护用户角色。</p>
      </div>
      <el-button @click="loadSubjects" :loading="loadingSubjects">刷新数据</el-button>
    </div>

    <el-card shadow="never" class="admin-card">
      <el-tabs v-model="activeTab">
        <el-tab-pane label="题库（科目）管理" name="subjects">
          <SubjectManager
            :subjects="subjects"
            :loading="loadingSubjects"
            @refresh="loadSubjects"
            @open-questions="openQuestions"
            @open-import="openImport"
          />
        </el-tab-pane>

        <el-tab-pane label="题目管理与审核" name="questions">
          <QuestionManager
            ref="questionManagerRef"
            :subjects="subjects"
            :initial-filter="questionFilter"
            @changed="loadSubjects"
          />
        </el-tab-pane>

        <el-tab-pane label="多格式资料导入" name="import">
          <ImportCenter
            :subjects="subjects"
            :default-subject-id="importSubjectId"
            @imported="handleImported"
            @review-job="handleReviewJob"
          />
        </el-tab-pane>

        <el-tab-pane label="AI 出题与网关设置" name="ai">
          <AICenter
            :subjects="subjects"
            @imported="handleImported"
            @review-job="handleReviewJob"
          />
        </el-tab-pane>

        <el-tab-pane label="用户与角色管理" name="users">
          <el-table :data="users" v-loading="loadingUsers" stripe>
            <el-table-column prop="id" label="ID" width="70" />
            <el-table-column prop="username" label="用户名" min-width="130" />
            <el-table-column prop="nickname" label="昵称" min-width="120" />
            <el-table-column label="角色" width="110">
              <template #default="{ row }">
                <el-tag :type="row.role === 'admin' ? 'warning' : 'info'" effect="light">
                  {{ row.role === 'admin' ? '管理员' : '学生' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="90">
              <template #default="{ row }">
                <el-tag :type="row.is_active ? 'success' : 'danger'" effect="plain">
                  {{ row.is_active ? '正常' : '已禁用' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="210">
              <template #default="{ row }">
                <template v-if="row.id !== authStore.user?.id">
                  <el-button link type="primary" size="small" @click="toggleRole(row)">
                    {{ row.role === 'admin' ? '设为学生' : '设为管理员' }}
                  </el-button>
                  <el-button
                    link
                    :type="row.is_active ? 'danger' : 'success'"
                    size="small"
                    @click="toggleActive(row)"
                  >
                    {{ row.is_active ? '禁用' : '启用' }}
                  </el-button>
                </template>
                <span v-else class="self-tag">当前登录账号</span>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </el-card>
  </div>
</template>

<style scoped>
.admin-page {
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

.admin-card {
  border-color: var(--er-border);
  border-radius: 10px;
}

.self-tag {
  font-size: 12px;
  color: var(--er-muted);
}
</style>
