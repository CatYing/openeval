<script setup lang="ts">
import { RouterLink, RouterView } from "vue-router";
</script>

<template>
  <div class="shell">
    <aside class="sidebar" aria-label="主导航">
      <RouterLink class="brand" to="/"><span class="brand-mark">OE</span><span>OpenEval</span></RouterLink>
      <nav>
        <RouterLink class="nav-link" to="/datasets">评估集</RouterLink>
        <RouterLink class="nav-link" to="/leaderboards">榜单</RouterLink>
        <RouterLink class="nav-link" to="/evaluations">评估任务</RouterLink>
        <RouterLink class="nav-link" to="/score-tasks">成绩录入</RouterLink>
      </nav>
    </aside>
    <main class="content">
      <RouterView />
    </main>
  </div>
</template>
