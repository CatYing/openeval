document.addEventListener("DOMContentLoaded", () => {
  const panelReturnFocus = new WeakMap();

  const showExclusivePanel = (selector, dataName, value) => {
    document.querySelectorAll(selector).forEach((panel) => {
      const visible = panel.dataset[dataName] === value;
      panel.hidden = !visible;
      panel.querySelectorAll("[data-required-when-visible]").forEach((field) => {
        field.required = visible;
        if (!visible) field.setCustomValidity("");
      });
    });
  };

  const showMessage = (element, role = "status") => {
    if (!element) return;
    element.hidden = false;
    element.setAttribute("role", role);
    element.setAttribute("aria-live", role === "alert" ? "assertive" : "polite");
    element.scrollIntoView({ behavior: "smooth", block: "nearest" });
  };

  const validateBaseUrl = (field) => {
    if (!field) return true;
    field.setCustomValidity("");
    if (!field.value.trim()) return field.checkValidity();
    let parsed;
    try {
      parsed = new URL(field.value);
    } catch {
      field.setCustomValidity("请填写有效的 http 或 https 地址");
      return false;
    }
    const pathname = parsed.pathname.replace(/\/+$/, "");
    const valid = ["http:", "https:"].includes(parsed.protocol)
      && !parsed.username
      && !parsed.password
      && !parsed.search
      && !parsed.hash
      && pathname === "/v1";
    if (!valid) {
      field.setCustomValidity("请填写 http 或 https 的 /v1 根地址，且不要包含用户信息、查询参数或 fragment");
    }
    return valid;
  };

  const validateHeaders = (form) => {
    const seenNames = new Set();
    const reservedNames = new Set(["host", "content-length", "connection"]);
    let valid = true;
    form.querySelectorAll(".header-row").forEach((row) => {
      const [nameField, valueField] = row.querySelectorAll("input");
      nameField.setCustomValidity("");
      valueField.setCustomValidity("");
      if (row.closest("[hidden]")) return;
      const name = nameField.value.trim();
      const value = valueField.value.trim();
      if ((name && !value) || (!name && value)) {
        const field = name ? valueField : nameField;
        field.setCustomValidity("Header 名称和值需要同时填写");
        valid = false;
        return;
      }
      if (!name) return;
      const normalizedName = name.toLowerCase();
      if (reservedNames.has(normalizedName)) {
        nameField.setCustomValidity("该 Header 由系统管理");
        valid = false;
        return;
      }
      if (seenNames.has(normalizedName)) {
        nameField.setCustomValidity("Header 名称不能重复");
        valid = false;
        return;
      }
      seenNames.add(normalizedName);
    });
    return valid;
  };

  const validateJsonObject = (field) => {
    if (!field) return true;
    field.setCustomValidity("");
    if (!field.value.trim()) return true;
    try {
      const value = JSON.parse(field.value);
      if (!value || Array.isArray(value) || typeof value !== "object") {
        field.setCustomValidity("请填写 JSON 对象");
      }
    } catch {
      field.setCustomValidity("JSON 格式无效");
    }
    return field.checkValidity();
  };

  const reportFirstInvalid = (fields) => {
    const invalidField = fields.find((field) => field && !field.checkValidity());
    if (!invalidField) return true;
    const details = invalidField.closest("details");
    if (details) details.open = true;
    invalidField.reportValidity();
    invalidField.focus();
    return false;
  };

  const validateConnection = (form) => {
    const modelId = form.querySelector("[data-model-id]");
    const baseUrl = form.querySelector("[data-base-url]");
    const jsonFields = Array.from(form.querySelectorAll("[data-connection-json]"));
    validateBaseUrl(baseUrl);
    validateHeaders(form);
    jsonFields.forEach(validateJsonObject);
    return reportFirstInvalid([
      modelId,
      baseUrl,
      ...form.querySelectorAll(".header-row input"),
      ...jsonFields
    ]);
  };

  const updateSelectionState = (form) => {
    const selector = form.dataset.requireSelection;
    if (!selector) return;
    const container = form.querySelector(selector);
    const items = Array.from(container.querySelectorAll("[data-selected-item]"));
    form.querySelectorAll("[data-selection-count]").forEach((counter) => {
      counter.textContent = String(items.length);
    });
    container.querySelectorAll("[data-remove-row]").forEach((button) => {
      if (form.dataset.keepOneSelection === "true") {
        button.disabled = items.length <= 1;
      }
    });
    if (items.length > 0) {
      const error = form.querySelector("[data-selection-error]");
      if (error) error.hidden = true;
    }
  };

  const createLeaderboardRow = (candidate) => {
    const versions = JSON.parse(candidate.dataset.versions);
    const row = document.createElement("div");
    row.className = "selected-row";
    row.dataset.selectedItem = "";
    row.dataset.datasetId = candidate.dataset.datasetId;

    const identity = document.createElement("div");
    const name = document.createElement("strong");
    name.textContent = candidate.dataset.datasetName;
    const description = document.createElement("small");
    description.textContent = versions[0].description || `${candidate.dataset.description} · ${versions[0].case_count} 个用例`;
    identity.append(name, description);

    const versionSelect = document.createElement("select");
    versionSelect.name = "dataset_version_ids";
    versionSelect.required = true;
    versionSelect.dataset.leaderboardVersion = "";
    versionSelect.setAttribute("aria-label", `${candidate.dataset.datasetName} 版本`);
    versions.forEach((version) => {
      const option = document.createElement("option");
      option.value = version.id;
      option.textContent = `${version.label} · ${version.case_count} 个用例`;
      option.dataset.versionLabel = version.label;
      option.dataset.description = version.description || `${candidate.dataset.description} · ${version.case_count} 个用例`;
      option.dataset.method = version.method || candidate.dataset.method;
      option.dataset.overrideKind = version.override_kind || candidate.dataset.overrideKind || "evalscope";
      option.dataset.overrideFields = (version.override_fields || candidate.dataset.overrideFields || "").toString();
      if (version.default_max_tokens) option.dataset.defaultMaxTokens = String(version.default_max_tokens);
      versionSelect.append(option);
    });

    const method = document.createElement("span");
    method.className = "status success";
    method.textContent = versions[0].method || candidate.dataset.method;

    const remove = document.createElement("button");
    remove.className = "button small";
    remove.type = "button";
    remove.dataset.removeRow = "";
    remove.dataset.removeTarget = ".selected-row";
    remove.textContent = "移除";

    row.append(identity, versionSelect, method, remove);
    return row;
  };

  const populateEvaluationOverrides = (container, overrideKind = "evalscope", defaultMaxTokens = "", overrideFields = "") => {
    const template = document.querySelector(`#evaluation-overrides-${overrideKind}-template`);
    if (!template || !container) return;
    container.replaceChildren(template.content.cloneNode(true));
    if (defaultMaxTokens) container.querySelector('[name="max_tokens"]').value = defaultMaxTokens;
    const allowedFields = new Set(overrideFields.split(",").filter(Boolean));
    if (allowedFields.size > 0) {
      container.querySelectorAll("[data-override-field]").forEach((field) => {
        field.hidden = !allowedFields.has(field.dataset.overrideField);
      });
    }
  };

  const syncLeaderboardVersion = (select) => {
    const row = select.closest(".selected-row");
    const option = select.selectedOptions[0];
    const description = row?.querySelector("small");
    const method = row?.querySelector(".status");
    if (description) description.textContent = option.dataset.description;
    if (method) method.textContent = option.dataset.method;
  };

  const syncEvaluationVersion = (select) => {
    const group = select.closest("[data-selected-item]");
    const option = select.selectedOptions[0];
    const row = select.closest(".selected-row");
    const summary = group.querySelector("details summary");
    const name = group.querySelector("strong").textContent;
    row.querySelector("small").textContent = option.dataset.description;
    row.querySelector(".status").textContent = option.dataset.method;
    summary.textContent = `${name} ${option.dataset.versionLabel} 专属覆盖值`;
    populateEvaluationOverrides(
      group.querySelector("[data-evaluation-overrides]"),
      option.dataset.overrideKind,
      option.dataset.defaultMaxTokens,
      option.dataset.overrideFields
    );
  };

  const syncAdapterMetadata = (select) => {
    if (!select) return;
    const option = select.selectedOptions[0];
    const form = select.closest("form");
    if (!option || !form) return;
    const split = form.querySelector("[data-method-split]");
    const metric = form.querySelector("[data-method-metric]");
    if (split && option.dataset.evalSplit) split.value = option.dataset.evalSplit;
    if (metric && option.dataset.primaryMetric) metric.value = option.dataset.primaryMetric;
    const visibleFields = new Set((option.dataset.configFields || "").split(",").filter(Boolean));
    form.querySelectorAll("[data-adapter-config-field]").forEach((field) => {
      field.hidden = visibleFields.size > 0 && !visibleFields.has(field.dataset.adapterConfigField);
    });
  };

  const syncAttemptLog = (select) => {
    const panel = select.closest("[role=tabpanel]");
    const option = select.selectedOptions[0];
    const status = panel.querySelector("[data-attempt-status]");
    const logView = panel.querySelector("[data-attempt-log]");
    const template = document.querySelector(option.dataset.logTemplate);
    status.textContent = option.dataset.statusLabel;
    logView.textContent = template.content.textContent.trim();
  };

  const createEvaluationSelection = (candidate) => {
    const group = document.createElement("div");
    group.className = "selected-group";
    group.dataset.selectedItem = "";
    group.dataset.datasetId = candidate.dataset.datasetId;
    group.style.marginTop = "14px";

    const row = createLeaderboardRow(candidate);
    row.removeAttribute("data-selected-item");
    row.querySelector("select").removeAttribute("data-leaderboard-version");
    row.querySelector("select").dataset.evaluationVersion = "";
    row.querySelector(".status").textContent = candidate.dataset.method;
    row.querySelector("[data-remove-row]").dataset.removeTarget = ".selected-group";

    const details = document.createElement("details");
    details.className = "panel";
    details.style.marginTop = "8px";
    const summary = document.createElement("summary");
    summary.textContent = `${candidate.dataset.datasetName} 专属覆盖值`;
    const content = document.createElement("div");
    content.className = "panel-content";
    content.dataset.evaluationOverrides = "";
    details.append(summary, content);

    group.append(row, details);
    syncEvaluationVersion(row.querySelector("select"));
    return group;
  };

  const syncMethodVersion = (row, restoreActive = false) => {
    const methodStatus = document.querySelector("[data-method-status]");
    if (!methodStatus) return;
    const statusMap = {
      configured: ["success", "当前配置可用"],
      pending: ["pending", "待配置"],
      validating: ["running", "正在校验"],
      validation_failed: ["failed", "校验失败"]
    };
    methodStatus.className = `status ${statusMap[row.dataset.methodStatus][0]}`;
    methodStatus.textContent = statusMap[row.dataset.methodStatus][1];
    document.querySelector("[data-method-revision-input]").value = row.dataset.methodRevision;

    const methodForm = document.querySelector("[data-method-form]");
    methodForm.dataset.methodCurrentVersion = row.dataset.versionLabel;
    const useCandidate = !restoreActive
      && ["failed", "running"].includes(row.dataset.candidateStatus)
      && Boolean(row.dataset.candidateMethodType);
    const config = useCandidate ? {
      type: row.dataset.candidateMethodType,
      adapter: row.dataset.candidateMethodAdapter,
      metric: row.dataset.candidateMethodMetric,
      fewShot: row.dataset.candidateMethodFewShot,
      system: row.dataset.candidateMethodSystem,
      prompt: row.dataset.candidateMethodPrompt,
      adapterConfig: row.dataset.candidateMethodAdapterConfig,
      similarityAlgorithm: row.dataset.candidateSimilarityAlgorithm,
      similarityInputMode: row.dataset.candidateSimilarityInputMode,
      similarityPrompt: row.dataset.candidateSimilarityPrompt,
      referenceFields: row.dataset.candidateReferenceFields,
      algorithmConfig: row.dataset.candidateAlgorithmConfig,
      unicodeNormalization: row.dataset.candidateUnicodeNormalization,
      normalizations: row.dataset.candidateNormalizations
    } : {
      type: row.dataset.methodType,
      adapter: row.dataset.methodAdapter,
      metric: row.dataset.methodMetric,
      fewShot: row.dataset.methodFewShot,
      system: row.dataset.methodSystem,
      prompt: row.dataset.methodPrompt,
      adapterConfig: row.dataset.methodAdapterConfig,
      similarityAlgorithm: row.dataset.similarityAlgorithm,
      similarityInputMode: row.dataset.similarityInputMode,
      similarityPrompt: row.dataset.similarityPrompt,
      referenceFields: row.dataset.referenceFields,
      algorithmConfig: row.dataset.algorithmConfig,
      unicodeNormalization: row.dataset.unicodeNormalization,
      normalizations: row.dataset.normalizations
    };
    const methodChoice = methodForm.querySelector("[data-method-choice]");
    methodChoice.value = config.type || "evalscope";
    showExclusivePanel("[data-method-panel]", "methodPanel", methodChoice.value);
    const fieldValues = {
      "[data-method-adapter]": config.adapter || "",
      "[data-method-split]": row.dataset.versionSplit,
      "[data-method-metric]": config.metric || "",
      "[data-method-few-shot]": config.fewShot || "0",
      "[data-method-system]": config.system || "",
      "[data-method-prompt]": config.prompt || "",
      "[data-method-adapter-config]": config.adapterConfig || "",
      "[data-method-similarity-algorithm]": config.similarityAlgorithm || "normalized_exact_match",
      "[data-method-similarity-input-mode]": config.similarityInputMode || "template",
      "[data-method-similarity-prompt]": config.similarityPrompt || "",
      "[data-method-reference-fields]": config.referenceFields || "",
      "[data-method-algorithm-config]": config.algorithmConfig || "",
      "[data-method-unicode-normalization]": config.unicodeNormalization || "NFKC"
    };
    Object.entries(fieldValues).forEach(([selector, value]) => {
      const field = methodForm.querySelector(selector);
      if (field) field.value = value;
    });
    const normalizationValue = config.normalizations === undefined
      ? "trim,collapse_whitespace,lowercase"
      : config.normalizations;
    const normalizations = new Set(normalizationValue.split(",").filter(Boolean));
    methodForm.querySelectorAll("[data-method-normalization]").forEach((field) => {
      field.checked = normalizations.has(field.dataset.methodNormalization);
    });
    syncAdapterMetadata(methodChoice.value === "evalscope" ? methodForm.querySelector("[data-method-adapter]") : null);
    const locked = row.dataset.candidateStatus === "running";
    methodForm.querySelectorAll("input, select, textarea, button").forEach((control) => {
      control.disabled = locked;
    });
    const lockedNotice = document.querySelector("[data-method-locked]");
    if (lockedNotice) lockedNotice.hidden = !locked;

    const candidateStatus = document.querySelector("[data-candidate-status]");
    const candidateMap = {
      running: ["running", "新配置校验中"],
      failed: ["failed", "新配置校验失败"]
    };
    const candidate = candidateMap[row.dataset.candidateStatus];
    candidateStatus.hidden = !candidate;
    if (candidate) {
      candidateStatus.className = `status ${candidate[0]}`;
      candidateStatus.textContent = candidate[1];
    }
    document.querySelector("[data-validation-errors]").hidden = row.dataset.candidateStatus !== "failed";
  };

  document.querySelectorAll("[data-leaderboard-version]").forEach(syncLeaderboardVersion);
  document.querySelectorAll("[data-evaluation-version]").forEach(syncEvaluationVersion);
  document.querySelectorAll("[data-attempt-select]").forEach(syncAttemptLog);
  const initialMethodRow = document.querySelector("[data-version-row]");
  if (initialMethodRow && document.querySelector("[data-method-form]")) syncMethodVersion(initialMethodRow);

  document.querySelectorAll("[data-tabs]").forEach((group) => {
    const buttons = Array.from(group.querySelectorAll("[data-tab-target]"));
    const panels = Array.from(document.querySelectorAll(`[data-tab-group="${group.dataset.tabs}"]`));

    buttons.forEach((button) => {
      button.addEventListener("click", () => {
        buttons.forEach((item) => {
          item.setAttribute("aria-selected", String(item === button));
          item.tabIndex = item === button ? 0 : -1;
        });
        panels.forEach((panel) => {
          panel.hidden = panel.dataset.tabPanel !== button.dataset.tabTarget;
        });
      });
    });

    group.addEventListener("keydown", (event) => {
      const currentIndex = buttons.indexOf(document.activeElement);
      if (currentIndex < 0) {
        return;
      }
      const keys = ["ArrowLeft", "ArrowRight", "Home", "End"];
      if (!keys.includes(event.key)) {
        return;
      }
      event.preventDefault();
      let nextIndex = currentIndex;
      if (event.key === "ArrowLeft") nextIndex = (currentIndex - 1 + buttons.length) % buttons.length;
      if (event.key === "ArrowRight") nextIndex = (currentIndex + 1) % buttons.length;
      if (event.key === "Home") nextIndex = 0;
      if (event.key === "End") nextIndex = buttons.length - 1;
      buttons[nextIndex].focus();
      buttons[nextIndex].click();
    });
  });

  document.querySelectorAll("[data-source-choice]").forEach((choice) => {
    choice.addEventListener("change", () => {
      showExclusivePanel("[data-source-panel]", "sourcePanel", choice.value);
    });
  });

  document.querySelectorAll('[data-source-panel="huggingface"], [data-source-panel="modelscope"]').forEach((panel) => {
    const commitField = panel.querySelector("[data-resolved-commit]");
    const subsetField = panel.querySelector("select");
    const inspection = panel.querySelector(".notice");
    panel.querySelectorAll("input:not([readonly])").forEach((field) => {
      field.addEventListener("input", () => {
        commitField.value = "";
        subsetField.disabled = true;
        inspection.hidden = true;
      });
    });
  });

  document.querySelectorAll("[data-dataset-choice]").forEach((choice) => {
    choice.addEventListener("change", () => {
      showExclusivePanel("[data-dataset-panel]", "datasetPanel", choice.value);
    });
  });

  document.querySelectorAll("[data-method-choice]").forEach((choice) => {
    choice.addEventListener("change", () => {
      showExclusivePanel("[data-method-panel]", "methodPanel", choice.value);
    });
  });

  document.querySelectorAll("[data-method-adapter]").forEach((select) => {
    select.addEventListener("change", () => syncAdapterMetadata(select));
  });

  document.querySelectorAll("[data-credential-choice]").forEach((choice) => {
    choice.addEventListener("change", () => {
      showExclusivePanel("[data-credential-panel]", "credentialPanel", choice.value);
    });
  });

  document.querySelectorAll("[data-add-header]").forEach((button) => {
    button.addEventListener("click", () => {
      const list = document.querySelector(button.dataset.addHeader);
      const rowNumber = Number(list.dataset.nextHeader || list.querySelectorAll(".header-row").length + 1);
      list.dataset.nextHeader = String(rowNumber + 1);
      const valueId = `header-value-${rowNumber}`;
      const row = document.createElement("div");
      row.className = "header-row";
      row.setAttribute("role", "group");
      row.setAttribute("aria-label", `鉴权 Header ${rowNumber}`);
      row.innerHTML = `<input aria-label="Header ${rowNumber} 名称" placeholder="X-Api-Key"><input id="${valueId}" aria-label="Header ${rowNumber} 值" type="password" placeholder="填写鉴权值"><div class="inline-actions"><button class="button small" type="button" data-reveal="#${valueId}">显示</button><button class="button small" type="button" data-remove-row>移除</button></div>`;
      list.append(row);
      const connectionNotice = button.closest("form")?.querySelector("#connection-notice");
      if (connectionNotice) connectionNotice.hidden = true;
    });
  });

  document.querySelectorAll("[data-leaderboard-candidate]").forEach((candidate) => {
    candidate.addEventListener("change", () => {
      const form = candidate.closest("form");
      const container = form.querySelector(form.dataset.requireSelection);
      const current = container.querySelector(`[data-dataset-id="${candidate.dataset.datasetId}"]`);
      if (candidate.checked && !current) {
        container.append(createLeaderboardRow(candidate));
      }
      if (!candidate.checked && current) {
        const itemCount = container.querySelectorAll("[data-selected-item]").length;
        if (form.dataset.keepOneSelection === "true" && itemCount <= 1) {
          candidate.checked = true;
          updateSelectionState(form);
          showMessage(form.querySelector("[data-selection-error]"), "alert");
          return;
        } else {
          current.remove();
        }
      }
      updateSelectionState(form);
    });
  });

  document.addEventListener("change", (event) => {
    if (event.target.matches("[data-leaderboard-version]")) {
      syncLeaderboardVersion(event.target);
    }
    if (event.target.matches("[data-evaluation-version]")) {
      syncEvaluationVersion(event.target);
    }
    if (event.target.matches("[data-attempt-select]")) {
      syncAttemptLog(event.target);
    }
  });

  document.querySelectorAll("form[data-require-selection]").forEach(updateSelectionState);

  document.addEventListener("click", (event) => {
    const addEvaluationDatasets = event.target.closest("[data-add-evaluation-datasets]");
    if (addEvaluationDatasets) {
      const form = addEvaluationDatasets.closest("form");
      const picker = document.querySelector(addEvaluationDatasets.dataset.addEvaluationDatasets);
      const container = form.querySelector(form.dataset.requireSelection);
      const candidates = Array.from(picker.querySelectorAll("[data-evaluation-dataset-option]:checked:not(:disabled)"));
      if (candidates.length === 0) {
        showMessage(picker.querySelector("[data-picker-error]"), "alert");
        return;
      }
      let firstAdded = null;
      candidates.forEach((candidate) => {
        const current = container.querySelector(`[data-dataset-id="${candidate.dataset.datasetId}"]`);
        if (!current) {
          const selection = createEvaluationSelection(candidate);
          container.append(selection);
          firstAdded ||= selection;
        }
        candidate.checked = true;
        candidate.disabled = true;
      });
      picker.hidden = true;
      picker.querySelector("[data-picker-error]").hidden = true;
      updateSelectionState(form);
      (firstAdded?.querySelector("select") || form.querySelector("[data-add-dataset]"))?.focus();
    }

    const selectVersion = event.target.closest("[data-select-version]");
    if (selectVersion) {
      event.preventDefault();
      const row = selectVersion.closest("[data-version-row]");
      const version = row.dataset.versionLabel;
      const split = row.dataset.versionSplit;
      const caseCount = row.dataset.caseCount;
      document.querySelectorAll("[data-current-version]").forEach((item) => {
        item.textContent = version;
      });
      document.querySelectorAll("[data-current-split]").forEach((item) => {
        item.textContent = split;
      });
      document.querySelectorAll("[data-current-count]").forEach((item) => {
        item.textContent = caseCount;
      });
      const splitOption = document.querySelector("[data-current-split-option]");
      if (splitOption) splitOption.textContent = `${split} · ${caseCount}`;
      const caseRange = document.querySelector("[data-case-range]");
      if (caseRange) caseRange.textContent = `第 1–20 项，共 ${caseCount} 项`;

      const caseTemplate = Array.from(document.querySelectorAll("[data-case-template]"))
        .find((template) => template.dataset.caseTemplate === version);
      const caseTable = document.querySelector("[data-case-table]");
      if (caseTemplate && caseTable) {
        caseTable.replaceChildren(caseTemplate.content.cloneNode(true));
      }

      syncMethodVersion(row);
      document.querySelector(selectVersion.getAttribute("href")).scrollIntoView({ behavior: "smooth", block: "start" });
    }

    const resetMethodButton = event.target.closest("[data-reset-method]");
    if (resetMethodButton) {
      const methodForm = resetMethodButton.closest("form");
      const row = Array.from(document.querySelectorAll("[data-version-row]"))
        .find((item) => item.dataset.versionLabel === methodForm.dataset.methodCurrentVersion);
      if (row) syncMethodVersion(row, true);
    }

    const openTabLink = event.target.closest("[data-open-tab]");
    if (openTabLink) {
      event.preventDefault();
      const tab = document.querySelector(`[data-tab-target="${openTabLink.dataset.openTab}"]`);
      tab.click();
      document.querySelector(openTabLink.getAttribute("href")).scrollIntoView({ behavior: "smooth", block: "start" });
    }

    const removeButton = event.target.closest("[data-remove-row]");
    if (removeButton) {
      const buttons = Array.from(document.querySelectorAll("[data-remove-row]"));
      const index = buttons.indexOf(removeButton);
      const nextFocus = buttons[index + 1] || buttons[index - 1] || document.querySelector("[data-add-header]");
      const target = removeButton.dataset.removeTarget
        ? removeButton.closest(removeButton.dataset.removeTarget)
        : removeButton.closest(".header-row, .selected-group, .selected-row");
      const form = removeButton.closest("form");
      const datasetId = target?.dataset.datasetId;
      const removedHeader = target?.classList.contains("header-row");
      target?.remove();
      if (datasetId && form) {
        const candidate = form.querySelector(`[data-dataset-id="${datasetId}"][data-leaderboard-candidate], [data-dataset-id="${datasetId}"][data-evaluation-dataset-option]`);
        if (candidate) {
          candidate.checked = false;
          candidate.disabled = false;
        }
      }
      if (form) updateSelectionState(form);
      if (removedHeader) {
        const connectionNotice = form?.querySelector("#connection-notice");
        if (connectionNotice) connectionNotice.hidden = true;
      }
      nextFocus?.focus();
    }

    const revealButton = event.target.closest("[data-reveal]");
    if (revealButton) {
      const input = document.querySelector(revealButton.dataset.reveal);
      const revealing = input.type === "password";
      input.type = revealing ? "text" : "password";
      revealButton.textContent = revealing ? "隐藏" : "显示";
    }

    const taskActionButton = event.target.closest("[data-task-action]");
    if (taskActionButton) {
      const panel = document.querySelector(taskActionButton.dataset.showNotice);
      panelReturnFocus.set(panel, taskActionButton);
      document.querySelectorAll("[data-task-action-panel]").forEach((actionPanel) => {
        actionPanel.hidden = actionPanel !== panel;
        const actionNotice = actionPanel.dataset.notice
          ? document.querySelector(actionPanel.dataset.notice)
          : null;
        if (actionNotice) actionNotice.hidden = true;
      });
      if (panel.hasAttribute("data-reset-on-task-action")) {
        panel.reset();
        const headerList = panel.querySelector(".header-list");
        const headerRows = Array.from(headerList.querySelectorAll(".header-row"));
        headerRows.slice(1).forEach((row) => row.remove());
        headerRows[0].querySelectorAll("input").forEach((field) => {
          field.value = "";
          field.setCustomValidity("");
          if (field.type === "text" && field.id) field.type = "password";
        });
        headerRows[0].querySelector("[data-reveal]").textContent = "显示";
        headerList.dataset.nextHeader = "2";
        showExclusivePanel("[data-credential-panel]", "credentialPanel", "reuse");
      }
      panel.querySelectorAll("[data-action-task-name]").forEach((item) => {
        item.textContent = taskActionButton.dataset.taskName;
      });
      panel.querySelectorAll("[data-action-task-id]").forEach((item) => {
        item.textContent = taskActionButton.dataset.taskDisplayId || taskActionButton.dataset.taskId;
      });
      panel.querySelectorAll("[data-action-label]").forEach((item) => {
        item.textContent = taskActionButton.dataset.actionLabel || "";
      });
      const taskIdInput = panel.querySelector("[data-action-task-id-input]");
      if (taskIdInput) taskIdInput.value = taskActionButton.dataset.taskId;
      const actionTypeInput = panel.querySelector("[data-action-type-input]");
      if (actionTypeInput) actionTypeInput.value = taskActionButton.dataset.actionType;
      const previousNotice = panel.dataset.notice ? document.querySelector(panel.dataset.notice) : null;
      if (previousNotice) previousNotice.hidden = true;
      const submitButton = panel.querySelector("[data-action-submit]");
      if (submitButton && taskActionButton.dataset.actionLabel) {
        submitButton.textContent = `确认${taskActionButton.dataset.actionLabel}`;
        submitButton.classList.toggle("danger", taskActionButton.dataset.actionType === "cancel");
        submitButton.classList.toggle("primary", taskActionButton.dataset.actionType !== "cancel");
      }
    }

    const noticeButton = event.target.closest("[data-show-notice]");
    if (noticeButton) {
      if (noticeButton.hasAttribute("data-test-connection") && !validateConnection(noticeButton.closest("form"))) {
        return;
      }
      if (noticeButton.dataset.requireValue) {
        const requiredField = document.querySelector(noticeButton.dataset.requireValue);
        if (!requiredField.value.trim()) {
          requiredField.setCustomValidity("请填写数据集 ID 后检查来源");
          requiredField.reportValidity();
          requiredField.focus();
          return;
        }
        requiredField.setCustomValidity("");
      }
      const notice = document.querySelector(noticeButton.dataset.showNotice);
      notice.hidden = false;
      if (noticeButton.dataset.enable) {
        document.querySelector(noticeButton.dataset.enable).disabled = false;
      }
      if (noticeButton.dataset.fill) {
        document.querySelector(noticeButton.dataset.fill).value = noticeButton.dataset.fillValue;
        const sourceValidation = noticeButton.closest("form")?.querySelector("[data-source-validation]");
        if (sourceValidation) {
          sourceValidation.hidden = true;
        }
      }
      if (notice.matches(".notice")) {
        notice.setAttribute("role", "status");
        notice.setAttribute("aria-live", "polite");
      } else {
        notice.querySelector("input:not([type=hidden]), select, button")?.focus();
      }
      notice.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }

    const dismissButton = event.target.closest("[data-dismiss-notice]");
    const reloadLeaderboardButton = event.target.closest("[data-reload-leaderboard]");
    if (reloadLeaderboardButton) {
      const form = document.querySelector("#edit-name")?.closest("form");
      form.reset();
      form.querySelector("#edit-name").value = form.dataset.latestName;
      form.querySelector("#edit-description").value = form.dataset.latestDescription;
      const container = form.querySelector(form.dataset.requireSelection);
      container.replaceChildren();
      const latestDatasets = new Map(
        JSON.parse(form.dataset.latestDatasets).map((item) => [item.dataset_key, item.version_id])
      );
      form.querySelectorAll("[data-leaderboard-candidate]").forEach((candidate) => {
        const versionId = latestDatasets.get(candidate.dataset.datasetId);
        candidate.checked = Boolean(versionId);
        if (candidate.checked) {
          const row = createLeaderboardRow(candidate);
          const select = row.querySelector("select");
          select.value = versionId;
          syncLeaderboardVersion(select);
          container.append(row);
        }
      });
      form.querySelector('[name="expected_revision"]').value = form.dataset.latestRevision;
      document.querySelector("[data-leaderboard-revision]").textContent = form.dataset.latestRevision;
      document.querySelectorAll("[data-delete-revision]").forEach((field) => {
        field.value = form.dataset.latestRevision;
      });
      updateSelectionState(form);
      showMessage(document.querySelector("#edit-reloaded"));
    }
    if (dismissButton) {
      const panel = document.querySelector(dismissButton.dataset.dismissNotice);
      panel.hidden = true;
      const returnFocus = panelReturnFocus.get(panel);
      if (returnFocus) {
        returnFocus.focus();
        panelReturnFocus.delete(panel);
      }
    }
  });

  document.querySelectorAll("form[data-demo-form]").forEach((form) => {
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      if (form.matches("[data-evaluation-form]") && !validateConnection(form)) {
        return;
      }
      const jsonFields = Array.from(form.querySelectorAll("[data-json-object]"));
      jsonFields.forEach(validateJsonObject);
      if (!reportFirstInvalid(jsonFields)) return;
      if (form.matches("[data-validate-headers]") && !validateHeaders(form)) {
        reportFirstInvalid(Array.from(form.querySelectorAll(".header-row input")));
        return;
      }
      if (form.dataset.requireSelection) {
        const container = form.querySelector(form.dataset.requireSelection);
        if (!container.querySelector("[data-selected-item]")) {
          showMessage(form.querySelector("[data-selection-error]"), "alert");
          form.querySelector("[data-add-dataset], [data-leaderboard-candidate]")?.focus();
          return;
        }
      }
      const visibleCommit = form.querySelector("[data-source-panel]:not([hidden]) [data-resolved-commit]");
      if (visibleCommit && !visibleCommit.value) {
        const sourceValidation = form.querySelector("[data-source-validation]");
        sourceValidation.hidden = false;
        sourceValidation.setAttribute("role", "alert");
        sourceValidation.scrollIntoView({ behavior: "smooth", block: "nearest" });
        form.querySelector("[data-source-panel]:not([hidden]) [data-require-value]")?.focus();
        return;
      }
      const notice = document.querySelector(form.dataset.notice);
      showMessage(notice);
    });
  });

  document.querySelectorAll("[data-check-all]").forEach((control) => {
    control.addEventListener("change", () => {
      document.querySelectorAll(control.dataset.checkAll).forEach((checkbox) => {
        checkbox.checked = control.checked;
      });
    });
  });

  document.addEventListener("input", (event) => {
    if (event.target.matches("[data-base-url], [data-json-object], .header-row input")) {
      event.target.setCustomValidity("");
    }
    if (event.target.matches("[data-model-id], [data-base-url], [data-connection-json], .header-row input")) {
      const connectionNotice = event.target.closest("form")?.querySelector("#connection-notice");
      if (connectionNotice) connectionNotice.hidden = true;
    }
  });
});
