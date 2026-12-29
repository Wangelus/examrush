<script setup>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import http from '@/api/http'
import AICenter from '@/components/admin/AICenter.vue'

const router = useRouter()
const subjects = ref([])

async function loadSubjects() {
  subjects.value = await http.get('/subjects')
}

function handleReviewJob() {
  router.push('/admin')
}

onMounted(() => {
  loadSubjects()
})
</script>

<template>
  <div class="ai-page">
    <div class="page-head">
      <div>
        <h1>AI 刷题助手（个人自备 API Key · 自费 Token）</h1>
        <p>
          每位用户独立配置自己的 DeepSeek / 通义千问 / Gemini / Claude 等 API Key，Token 费用完全由个人账户承担，密钥按账号隔离存储、绝不与他人共享。
        </p>
      </div>
    </div>

    <el-card shadow="never" class="ai-page-card">
      <AICenter
        :subjects="subjects"
        @imported="loadSubjects"
        @review-job="handleReviewJob"
      />
    </el-card>
  </div>
</template>

<style scoped>
.ai-page {
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.page-head h1 {
  margin: 0 0 6px;
  font-size: 22px;
  color: var(--er-primary);
}

.page-head p {
  margin: 0;
  font-size: 13px;
  color: var(--er-muted);
}

.ai-page-card {
  border-color: var(--er-border);
  border-radius: 10px;
}
</style>
