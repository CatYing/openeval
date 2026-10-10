<script setup lang="ts">
withDefaults(
  defineProps<{
    actionLabel: string;
    targetName: string;
    targetId: string;
    subject?: string;
    danger?: boolean;
    busy?: boolean;
  }>(),
  { subject: "引入任务" },
);
const emit = defineEmits<{ confirm: []; dismiss: [] }>();
</script>

<template>
  <section class="section card card-body" aria-live="polite">
    <div class="section-head">
      <div>
        <h2>{{ actionLabel }}{{ subject }}</h2>
        <p><strong>{{ targetName }}</strong> · {{ targetId }}</p>
      </div>
      <div class="inline-actions">
        <button class="button" type="button" :disabled="busy" @click="emit('dismiss')">返回</button>
        <button class="button" :class="danger ? 'danger' : 'primary'" type="button" :disabled="busy" @click="emit('confirm')">
          确认{{ actionLabel }}
        </button>
      </div>
    </div>
  </section>
</template>
