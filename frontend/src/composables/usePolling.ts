import { onBeforeUnmount, onMounted, watch, type Ref } from "vue";

// 当 active 为真时按固定间隔重复执行 task；组件卸载时停止
export function usePolling(task: () => Promise<void>, active: Ref<boolean>, intervalMs = 3000): void {
  let timer: ReturnType<typeof setInterval> | null = null;

  const stop = () => {
    if (timer !== null) {
      clearInterval(timer);
      timer = null;
    }
  };

  const start = () => {
    if (timer === null) {
      timer = setInterval(() => {
        void task();
      }, intervalMs);
    }
  };

  onMounted(() => {
    if (active.value) {
      start();
    }
  });
  watch(active, (value) => {
    if (value) {
      start();
    } else {
      stop();
    }
  });
  onBeforeUnmount(stop);
}
