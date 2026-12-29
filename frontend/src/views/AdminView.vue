<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import http from '@/api/http'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const activeTab = ref('users')
const users = ref([])
const loading = ref(false)

async function loadUsers() {
  loading.value = true
  try {
    users.value = await http.get('/auth/users')
  } finally {
    loading.value = false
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

onMounted(loadUsers)
</script>

<template>
  <div class="admin-page">
    <div class="page-head">
      <div>
        <h1>题库与系统管理后台</h1>
        <p>仅管理员（<code>role = admin</code>）可访问，前后端双重权限校验。</p>
      </div>
      <el-button @click="loadUsers" :loading="loading">刷新列表</el-button>
    </div>

    <el-card shadow="never" class="admin-card">
      <el-tabs v-model="activeTab">
        <el-tab-pane label="用户与角色管理" name="users">
          <el-table :data="users" v-loading="loading" stripe>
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

        <el-tab-pane label="题库与资料导入（第③阶段）" name="subjects">
          <el-empty description="第③阶段将在这里上线：科目管理、题目 CRUD、docx/md/PDF 规则导入与草稿审核" />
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
