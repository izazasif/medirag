<script setup>
import { auth } from '../../api'
import AdminOverview from './AdminOverview.vue'
import DoctorOverview from './DoctorOverview.vue'
</script>

<template>
  <AdminOverview v-if="auth.user.type === 'admin'" />
  <DoctorOverview v-else />
</template>
