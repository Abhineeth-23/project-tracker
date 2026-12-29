<template>
  <div class="min-h-screen bg-slate-50 text-slate-800 font-sans antialiased selection:bg-[#4db03c]/20 selection:text-emerald-950">
    <router-view></router-view>
  </div>
</template>

<script setup>
import { onMounted, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from './stores/auth'

const router = useRouter()
const authStore = useAuthStore()

const onSessionExpired = () => {
  if (!authStore.user) return
  authStore.logout()
  authStore.authError = 'Your session has expired. Please log in again.'
  router.push('/login')
}

onMounted(() => window.addEventListener('session-expired', onSessionExpired))
onUnmounted(() => window.removeEventListener('session-expired', onSessionExpired))
</script>
