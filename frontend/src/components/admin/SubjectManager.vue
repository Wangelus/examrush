<script setup>
import { reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import http from '@/api/http'
import { downloadOfflineHtml } from '@/utils/download'

const props = defineProps({
  subjects: { type: Array, required: true },
  loading: { type: Boolean, default: false },
})

const emit = defineEmits(['refresh', 'open-questions', 'open-import'])

const dialogVisible = ref(false)
const saving = ref(false)
const editingId = ref(null)

const form = reactive({
  name: '',
  description: '',
})

function openCreate() {
  editingId.value = null
  form.name = ''
  form.description = ''
  dialogVisible.value = true
}

function openEdit(row) {
  editingId.value = row.id
  form.name = row.name
  form.description = row.description
  dialogVisible.value = true
}

async function handleSave() {
  if (!form.name.trim()) {
    ElMessage.warning('请输入题库名称')
    return
  }
  saving.value = true
  try {
    if (editingId.value) {
      await http.put(`/subjects/${editingId.value}`, {
        name: form.name.trim(),
        description: form.description.trim(),
      })
      ElMessage.success('题库已更新')
    } else {
      await http.post('/subjects', {
        name: form.name.trim(),
        description: form.description.trim(),
      })
      ElMessage.success('题库创建成功')
    }
    dialogVisible.value = false
    emit('refresh')
  } finally {
    saving.value = false
  }
}

async function handleDelete(row) {
  try {
    await ElMessageBox.confirm(
      `确定删除题库「${row.name}」吗？该题库下的所有题目将被一并删除！`,
      '危险操作确认',
      { type: 'warning', confirmButtonText: '确认删除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  await http.delete(`/subjects/${row.id}`)
  ElMessage.success('题库已删除')
  emit('refresh')
}

async function publishAllDrafts(row) {
  const res = await http.post('/questions/batch-publish', { subject_id: row.id })
  ElMessage.success(`已发布 ${res.published} 道草稿题目`)
  emit('refresh')
}
</script>

<template>
  <div class="subject-manager">
    <div class="toolbar">
      <div class="tip">每个科目对应一个独立题库（例如《计算机操作系统》《Web 应用系统开发》）。</div>
      <el-button type="primary" @click="openCreate">新建科目题库</el-button>
    </div>

    <el-table :data="props.subjects" v-loading="props.loading" stripe>
      <el-table-column prop="id" label="ID" width="70" />
      <el-table-column prop="name" label="科目名称" min-width="180" />
      <el-table-column prop="description" label="简介" min-width="220" show-overflow-tooltip />
      <el-table-column label="已发布题目" width="115" align="center">
        <template #default="{ row }">
          <el-tag type="success" effect="light">{{ row.published_count }} 题</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="待审核草稿" width="115" align="center">
        <template #default="{ row }">
          <el-tag :type="row.draft_count > 0 ? 'warning' : 'info'" effect="plain">
            {{ row.draft_count }} 题
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="300">
        <template #default="{ row }">
          <el-button link type="primary" size="small" @click="emit('open-questions', { subjectId: row.id })">
            题目管理
          </el-button>
          <el-button link type="primary" size="small" @click="emit('open-import', row.id)">
            导入资料
          </el-button>
          <el-button
            v-if="row.published_count > 0"
            link
            type="primary"
            size="small"
            @click="downloadOfflineHtml(row.id, row.name)"
          >
            导出离线包
          </el-button>
          <el-button
            v-if="row.draft_count > 0"
            link
            type="success"
            size="small"
            @click="publishAllDrafts(row)"
          >
            发布草稿
          </el-button>
          <el-button link size="small" @click="openEdit(row)">编辑</el-button>
          <el-button link type="danger" size="small" @click="handleDelete(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dialogVisible" :title="editingId ? '编辑科目题库' : '新建科目题库'" width="460px">
      <el-form label-position="top">
        <el-form-item label="科目名称" required>
          <el-input v-model="form.name" placeholder="例如：计算机操作系统" />
        </el-form-item>
        <el-form-item label="科目说明">
          <el-input
            v-model="form.description"
            type="textarea"
            :rows="3"
            placeholder="例如：2026 期末复习资料与单元测试汇总"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="handleSave">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 14px;
}

.tip {
  font-size: 13px;
  color: var(--er-muted);
}
</style>
