<script setup>
import { avatarUrl } from '../../api'
import { initials } from '../util'
defineProps({ user: Object, prefix: { type: String, default: '' }, sub: String })
</script>

<template>
  <span class="person">
    <img v-if="avatarUrl(user)" :src="avatarUrl(user)" alt="" class="av" />
    <span v-else class="av">{{ initials(user.name) }}</span>
    <span class="meta">
      <strong>{{ prefix }}{{ user.name }}</strong>
      <small v-if="sub">{{ sub }}</small>
    </span>
  </span>
</template>
