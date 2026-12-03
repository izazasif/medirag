<script setup>
import { useRoute } from 'vue-router'
const route = useRoute()
</script>

<template>
  <header class="topbar">
    <RouterLink to="/" class="brand">
      <span class="logo">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M10 4h4v6h6v4h-6v6h-4v-6H4v-4h6z" /></svg>
      </span>
      MediChat <em>AI</em>
    </RouterLink>
    <nav>
      <RouterLink to="/">Assistant</RouterLink>
      <RouterLink to="/admin">Admin</RouterLink>
    </nav>
  </header>
  <main :class="route.path === '/admin' ? 'narrow' : 'wide'"><RouterView /></main>
</template>
