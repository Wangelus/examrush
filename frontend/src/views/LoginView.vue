<script setup>
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const route = useRoute()
const authStore = useAuthStore()

const activeTab = ref('login')
const submitting = ref(false)
const loginFormRef = ref()
const registerFormRef = ref()

const loginForm = reactive({
  username: '',
  password: '',
})

const registerForm = reactive({
  username: '',
  nickname: '',
  password: '',
  confirmPassword: '',
})

const loginRules = {
  username: [{ required: true, message: '请输入用户名', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }],
}

const registerRules = {
  username: [
    { required: true, message: '请输入用户名', trigger: 'blur' },
    { min: 3, max: 30, message: '长度为 3 到 30 位', trigger: 'blur' },
    { pattern: /^[a-zA-Z0-9_]+$/, message: '仅支持字母、数字和下划线', trigger: 'blur' },
  ],
  password: [
    { required: true, message: '请输入密码', trigger: 'blur' },
    { min: 6, max: 64, message: '密码至少 6 位', trigger: 'blur' },
  ],
  confirmPassword: [
    { required: true, message: '请再次输入密码', trigger: 'blur' },
    {
      validator: (_, value, callback) => {
        if (value !== registerForm.password) {
          callback(new Error('两次输入的密码不一致'))
        } else {
          callback()
        }
      },
      trigger: 'blur',
    },
  ],
}

function redirectAfterAuth(user) {
  const redirect = route.query.redirect
  if (typeof redirect === 'string' && redirect.startsWith('/')) {
    router.replace(redirect)
    return
  }
  router.replace(user.role === 'admin' ? '/admin' : '/practice')
}

async function handleLogin() {
  const valid = await loginFormRef.value.validate().catch(() => false)
  if (!valid) return
  submitting.value = true
  try {
    const user = await authStore.login(loginForm.username.trim(), loginForm.password)
    ElMessage.success(`欢迎回来，${user.nickname || user.username}`)
    redirectAfterAuth(user)
  } finally {
    submitting.value = false
  }
}

async function handleRegister() {
  const valid = await registerFormRef.value.validate().catch(() => false)
  if (!valid) return
  submitting.value = true
  try {
    const user = await authStore.register(
      registerForm.username.trim(),
      registerForm.password,
      registerForm.nickname.trim(),
    )
    ElMessage.success('注册成功，已自动登录')
    redirectAfterAuth(user)
  } finally {
    submitting.value = false
  }
}

function fillDemoAdmin() {
  activeTab.value = 'login'
  loginForm.username = 'admin'
  loginForm.password = 'admin123'
}
</script>

<template>
  <div class="auth-page">
    <el-card class="auth-card" shadow="never">
      <div class="auth-header">
        <div class="auth-badge">ExamRush</div>
        <h1>登录与注册</h1>
        <p>学生注册后可在线刷题与记录错题；管理员可维护题库与导入资料。</p>
      </div>

      <el-tabs v-model="activeTab" stretch>
        <el-tab-pane label="账号登录" name="login">
          <el-form
            ref="loginFormRef"
            :model="loginForm"
            :rules="loginRules"
            label-position="top"
            @keyup.enter="handleLogin"
          >
            <el-form-item label="用户名" prop="username">
              <el-input v-model="loginForm.username" placeholder="请输入用户名" autocomplete="username" />
            </el-form-item>
            <el-form-item label="密码" prop="password">
              <el-input
                v-model="loginForm.password"
                type="password"
                show-password
                placeholder="请输入密码"
                autocomplete="current-password"
              />
            </el-form-item>
            <el-button type="primary" class="full-btn" :loading="submitting" @click="handleLogin">
              登 录
            </el-button>
          </el-form>
        </el-tab-pane>

        <el-tab-pane label="学生注册" name="register">
          <el-form
            ref="registerFormRef"
            :model="registerForm"
            :rules="registerRules"
            label-position="top"
            @keyup.enter="handleRegister"
          >
            <el-form-item label="用户名" prop="username">
              <el-input v-model="registerForm.username" placeholder="3~30位字母、数字或下划线" />
            </el-form-item>
            <el-form-item label="昵称（可选）" prop="nickname">
              <el-input v-model="registerForm.nickname" placeholder="如：王同学" />
            </el-form-item>
            <el-form-item label="密码" prop="password">
              <el-input v-model="registerForm.password" type="password" show-password placeholder="至少 6 位" />
            </el-form-item>
            <el-form-item label="确认密码" prop="confirmPassword">
              <el-input
                v-model="registerForm.confirmPassword"
                type="password"
                show-password
                placeholder="请再次输入密码"
              />
            </el-form-item>
            <el-button type="primary" class="full-btn" :loading="submitting" @click="handleRegister">
              注册并登录
            </el-button>
          </el-form>
        </el-tab-pane>
      </el-tabs>

      <div class="demo-tip">
        <span>演示管理员账号：<code>admin / admin123</code></span>
        <el-button link type="primary" size="small" @click="fillDemoAdmin">一键填入</el-button>
      </div>
    </el-card>
  </div>
</template>

<style scoped>
.auth-page {
  display: flex;
  justify-content: center;
  padding: 24px 0;
}

.auth-card {
  width: 100%;
  max-width: 440px;
  border-color: var(--er-border);
  border-radius: 12px;
  padding: 8px 6px;
}

.auth-header {
  text-align: center;
  margin-bottom: 18px;
}

.auth-badge {
  display: inline-block;
  font-size: 12px;
  font-weight: 700;
  color: var(--er-primary);
  background: var(--er-primary-soft);
  padding: 2px 10px;
  border-radius: 999px;
  margin-bottom: 8px;
}

.auth-header h1 {
  margin: 0 0 6px;
  font-size: 22px;
  color: var(--er-primary);
}

.auth-header p {
  margin: 0;
  font-size: 13px;
  color: var(--er-muted);
}

.full-btn {
  width: 100%;
  margin-top: 6px;
}

.demo-tip {
  margin-top: 18px;
  padding-top: 14px;
  border-top: 1px dashed var(--er-border);
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 13px;
  color: var(--er-muted);
}
</style>
