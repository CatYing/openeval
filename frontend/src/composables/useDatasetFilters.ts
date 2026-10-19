import { computed, ref, type Ref } from "vue";
import type { DatasetSummary } from "../api/types";
import { primaryCapabilityOf, secondaryCapabilitiesOf } from "../capabilities";

export type DatasetWithCapability = DatasetSummary & { primary: string; secondaries: string[] };

// 评估集选择处的通用筛选：搜索、评测对象、一级能力、次级能力、自定义 Tag，选项带联动计数
export function useDatasetFilters(datasets: Ref<DatasetSummary[]>) {
  const query = ref("");
  const tag = ref("");
  const subject = ref("");
  const primary = ref("");
  const secondary = ref("");

  const enriched = computed<DatasetWithCapability[]>(() =>
    datasets.value.map((item) => {
      const capability = primaryCapabilityOf(item.benchmark_name, item.tags);
      return {
        ...item,
        primary: capability,
        secondaries: secondaryCapabilitiesOf(item.benchmark_name, item.tags, capability),
      };
    }),
  );

  function matchesQuery(item: DatasetWithCapability): boolean {
    const needle = query.value.trim().toLowerCase();
    return (
      !needle ||
      item.pretty_name.toLowerCase().includes(needle) ||
      item.benchmark_name.toLowerCase().includes(needle) ||
      item.tags.some((name) => name.toLowerCase().includes(needle))
    );
  }

  function matchesTag(item: DatasetWithCapability): boolean {
    return !tag.value || item.tags.includes(tag.value);
  }

  function matchesSubject(item: DatasetWithCapability): boolean {
    return subject.value === "" || item.category === subject.value;
  }

  function matchesPrimary(item: DatasetWithCapability): boolean {
    return primary.value === "" || item.primary === primary.value;
  }

  function matchesSecondary(item: DatasetWithCapability): boolean {
    return secondary.value === "" || item.secondaries.includes(secondary.value);
  }

  const filtered = computed(() =>
    enriched.value.filter(
      (item) =>
        matchesQuery(item) && matchesTag(item) && matchesSubject(item) && matchesPrimary(item) && matchesSecondary(item),
    ),
  );

  // 每个筛选项的数量按其余筛选条件计算，选中的条件本身不参与
  function baseFor(exclude: "tag" | "subject" | "primary" | "secondary"): DatasetWithCapability[] {
    return enriched.value.filter(
      (item) =>
        matchesQuery(item) &&
        (exclude === "tag" || matchesTag(item)) &&
        (exclude === "subject" || matchesSubject(item)) &&
        (exclude === "primary" || matchesPrimary(item)) &&
        (exclude === "secondary" || matchesSecondary(item)),
    );
  }

  const tagOptions = computed(() => {
    const counts = new Map<string, number>();
    for (const item of baseFor("tag")) {
      for (const name of item.tags) {
        counts.set(name, (counts.get(name) ?? 0) + 1);
      }
    }
    return [...new Set(enriched.value.flatMap((item) => item.tags))]
      .map((name) => ({ name, count: counts.get(name) ?? 0 }))
      .filter((option) => option.count > 0 || option.name === tag.value)
      .sort((a, b) => b.count - a.count || a.name.localeCompare(b.name));
  });

  const subjectOptions = computed(() => {
    const counts = new Map<string, number>();
    for (const item of baseFor("subject")) {
      if (item.category) {
        counts.set(item.category, (counts.get(item.category) ?? 0) + 1);
      }
    }
    const present = new Set(
      enriched.value.map((item) => item.category).filter((value): value is string => Boolean(value)),
    );
    return [...present]
      .map((value) => ({ value, count: counts.get(value) ?? 0 }))
      .filter((option) => option.count > 0 || option.value === subject.value)
      .sort((a, b) => b.count - a.count);
  });

  const primaryOptions = computed(() => {
    const counts = new Map<string, number>();
    for (const item of baseFor("primary")) {
      if (item.primary) {
        counts.set(item.primary, (counts.get(item.primary) ?? 0) + 1);
      }
    }
    const present = new Set(enriched.value.map((item) => item.primary).filter(Boolean));
    return [...present]
      .map((value) => ({ value, count: counts.get(value) ?? 0 }))
      .filter((option) => option.count > 0 || option.value === primary.value)
      .sort((a, b) => b.count - a.count);
  });

  const secondaryOptions = computed(() => {
    const counts = new Map<string, number>();
    for (const item of baseFor("secondary")) {
      for (const value of item.secondaries) {
        counts.set(value, (counts.get(value) ?? 0) + 1);
      }
    }
    const present = new Set(enriched.value.flatMap((item) => item.secondaries));
    return [...present]
      .map((value) => ({ value, count: counts.get(value) ?? 0 }))
      .filter((option) => option.count > 0 || option.value === secondary.value)
      .sort((a, b) => b.count - a.count);
  });

  const hasActiveFilters = computed(
    () =>
      Boolean(query.value.trim()) || Boolean(tag.value) || Boolean(subject.value) || Boolean(primary.value) || Boolean(secondary.value),
  );

  function resetFilters(): void {
    query.value = "";
    tag.value = "";
    subject.value = "";
    primary.value = "";
    secondary.value = "";
  }

  return {
    query,
    tag,
    subject,
    primary,
    secondary,
    enriched,
    filtered,
    tagOptions,
    subjectOptions,
    primaryOptions,
    secondaryOptions,
    hasActiveFilters,
    resetFilters,
  };
}
