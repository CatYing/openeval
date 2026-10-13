<script setup lang="ts">
import { RouterLink, RouterView } from "vue-router";
</script>

<template>
  <div class="shell">
    <aside class="sidebar" aria-label="主导航">
      <RouterLink class="brand" to="/"><span class="brand-mark">OE</span><span>OpenEval</span></RouterLink>
      <nav>
        <div class="nav-group">
          <p class="nav-label">评估集</p>
          <RouterLink class="nav-link" to="/datasets">全部评估集</RouterLink>
          <RouterLink class="nav-link" to="/datasets/import">引入评估集</RouterLink>
          <RouterLink class="nav-link" to="/datasets/manage">评估集管理</RouterLink>
        </div>
        <div class="nav-group">
          <p class="nav-label">榜单</p>
          <RouterLink class="nav-link" to="/leaderboards">全部榜单</RouterLink>
          <RouterLink class="nav-link" to="/leaderboards/create">创建榜单</RouterLink>
        </div>
        <div class="nav-group">
          <p class="nav-label">模型评估</p>
          <RouterLink class="nav-link" to="/evaluations">评估任务</RouterLink>
          <RouterLink class="nav-link" to="/evaluations/create">发起评估</RouterLink>
        </div>
        <div class="nav-group">
          <p class="nav-label">成绩管理</p>
          <RouterLink class="nav-link" to="/score-tasks">成绩任务</RouterLink>
          <RouterLink class="nav-link" to="/score-tasks/create">录入成绩</RouterLink>
        </div>
      </nav>
    </aside>
    <main class="content">
      <RouterView />
    </main>
  </div>
</template>
