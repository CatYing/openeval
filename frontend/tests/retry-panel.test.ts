import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import RetryPanel from "../src/components/RetryPanel.vue";

describe("RetryPanel", () => {
  it("emits an empty payload when reusing credentials without a batch size", async () => {
    const wrapper = mount(RetryPanel, { props: { title: "重试子任务", description: "说明" } });
    expect(wrapper.find(".button.primary").text()).toBe("确认重试");
    await wrapper.find(".button.primary").trigger("click");
    expect(wrapper.emitted("confirm")![0]![0]).toEqual({});
  });

  it("validates and emits the batch size, with replaced credentials when chosen", async () => {
    const wrapper = mount(RetryPanel, { props: { title: "断点续评", description: "说明", confirmLabel: "确认续评" } });
    expect(wrapper.find(".button.primary").text()).toBe("确认续评");
    await wrapper.find("#retry-batch-size").setValue("0");
    await wrapper.find(".button.primary").trigger("click");
    expect(wrapper.find("[role=alert]").text()).toContain("1 到 64");
    expect(wrapper.emitted("confirm")).toBeUndefined();

    await wrapper.find("#retry-batch-size").setValue("2");
    await wrapper.find(".button.primary").trigger("click");
    expect(wrapper.emitted("confirm")![0]![0]).toEqual({ eval_batch_size: 2 });

    await wrapper.find("input[value=replace]").setValue(true);
    await wrapper.find("#retry-api-key").setValue("new-key");
    await wrapper.find(".button.primary").trigger("click");
    expect(wrapper.emitted("confirm")![1]![0]).toEqual({ eval_batch_size: 2, api_key: "new-key", extra_headers: [] });
  });
});
