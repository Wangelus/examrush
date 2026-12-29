<script setup>
import { useRoute } from 'vue-router'

const route = useRoute()
</script>

<template>
  <el-card shadow="never" class="placeholder-card">
    <el-empty :description="`${route.meta.title} · 即将开发`">
      <p class="stage-tip">{{ route.meta.stage }}</p>
      <el-button type="primary" @click="$router.push('/')">返回系统概览</el-button>
    </el-empty>
  </el-card>
</template>

<style scoped>
.placeholder-card {
  border-color: var(--er-border);
  border-radius: 10px;
}

.stage-tip {
  margin: 0 0 16px;
  color: var(--er-muted);
  font-size: 14px;
}
</style>
