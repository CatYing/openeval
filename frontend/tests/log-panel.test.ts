import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import LogPanel from "../src/components/LogPanel.vue";
import type { LogLine } from "../src/components/LogPanel.vue";

// 每次读取返回一条新的日志，记录被调用的次数
function makeSource() {
  const calls: number[] = [];
  let sequence = 0;
  const loadLogs = async (after: number): Promise<{ items: LogLine[] }> => {
    calls.push(after);
    sequence += 1;
    return { items: [{ sequence, occurred_at: "2026-09-20T01:00:00Z", level: "info", message: `第 ${sequence} 行` }] };
  };
  return { calls, loadLogs };
}

describe("LogPanel", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("appends lines on each tick and pauses while the mouse stays over the logs", async () => {
    const source = makeSource();
    const wrapper = mount(LogPanel, { props: { loadLogs: source.loadLogs, active: true } });
    await flushPromises();
    expect(wrapper.text()).toContain("第 1 行");
    expect(source.calls).toEqual([0]);

    await vi.advanceTimersByTimeAsync(3000);
    expect(source.calls).toEqual([0, 1]);
    expect(wrapper.text()).toContain("第 2 行");

    await wrapper.find(".log-view").trigger("mouseenter");
    expect(wrapper.find("[data-log-paused]").exists()).toBe(true);
    await vi.advanceTimersByTimeAsync(9000);
    expect(source.calls).toEqual([0, 1]);

    await wrapper.find(".log-view").trigger("mouseleave");
    await flushPromises();
    expect(wrapper.find("[data-log-paused]").exists()).toBe(false);
    expect(source.calls).toEqual([0, 1, 2]);
    expect(wrapper.text()).toContain("第 3 行");
  });

  it("does not poll or show the pause hint when inactive", async () => {
    const source = makeSource();
    const wrapper = mount(LogPanel, { props: { loadLogs: source.loadLogs, active: false } });
    await flushPromises();
    await wrapper.find(".log-view").trigger("mouseenter");
    expect(wrapper.find("[data-log-paused]").exists()).toBe(false);
    await vi.advanceTimersByTimeAsync(6000);
    expect(source.calls).toEqual([0]);
  });
});
