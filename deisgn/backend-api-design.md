# CloudCore Compass 后端接口设计

## 1. 通用规则

### 1.1 服务范围

- API 根路径为 `/api/v1`。
- 所有页面和下载接口均允许匿名访问，不设置登录、角色或所有者校验。
- 所有人都可以引入评估集、配置评估方法、发起评估、取消任务、重试任务、查看日志、下载数据与结果、创建榜单、编辑榜单和删除榜单。
- “用户上传来源”仅表示数据来源类型。完成引入的数据、原文件、标准化文件、日志和评估产物均公开。
- 后端使用 FastAPI、Pydantic v2、SQLAlchemy 2、Alembic 与 PostgreSQL。前端使用 Vue 3、TypeScript、Vite、Vue Router 与 Pinia。
- 数据库时间统一保存 UTC，API 使用 RFC 3339 字符串，例如 `2026-09-17T08:30:00Z`。
- 主键使用 UUID 字符串。页面地址可以使用稳定的 `slug`，接口内部关联始终使用 UUID。评估任务与子任务另外返回便于页面展示和搜索的 `display_id`。
- 金额、百分比之外的数值不使用格式化字符串。所有评估得分均为 `0` 至 `100` 的数值，数值越高表示表现越好。

### 1.2 通用请求规则

- 创建类接口接收 `Idempotency-Key` 请求头。相同 key 与相同请求体返回首次创建结果；相同 key 与不同请求体返回 `409 idempotency_key_reused`。
- JSON 请求使用 `application/json`。
- 文件通过对象存储直传接口上传，API 服务不转发文件内容。
- 列表接口使用 cursor 分页，参数为 `cursor` 与 `limit`。`limit` 默认 `20`，最大 `100`。
- 引入日志与评估日志需要连续读取较多记录，`limit` 默认 `500`，最大 `5000`。
- 用例表格与逐用例结果使用页码分页，参数为 `page` 与 `page_size`，并返回准确总数和总页数。
- 列表搜索参数统一命名为 `query`，状态筛选参数使用对应的状态字段名。
- 排序参数使用 `sort`，字段前的 `-` 表示倒序，例如 `sort=-updated_at`。
- 可更新资源通过 `revision` 做并发校验。请求中的 `expected_revision` 与当前值不一致时返回 `409 revision_conflict`。

### 1.3 通用返回结构

单个资源直接返回资源对象。cursor 列表返回：

```json
{
  "items": [],
  "next_cursor": null,
  "has_more": false
}
```

页码列表返回：

```json
{
  "items": [],
  "page": 1,
  "page_size": 20,
  "total_items": 0,
  "total_pages": 0
}
```

错误返回：

```json
{
  "error": {
    "code": "revision_conflict",
    "message": "资源已经更新，请重新读取后保存。",
    "field_errors": [],
    "details": {},
    "request_id": "req_01J..."
  }
}
```

常用 HTTP 状态码：

- `200`：读取或同步更新成功。
- `201`：资源创建成功。
- `202`：后台任务已经进入队列。
- `204`：操作成功且没有返回内容。
- `400`：请求格式或组合不合法。
- `404`：资源不存在。
- `409`：名称冲突、内容重复、活动评估冲突或 revision 冲突。
- `410`：榜单已经删除。
- `422`：字段校验失败或数据结构与评估方法不兼容。
- `503`：依赖服务暂时不可用。

### 1.4 SSE 规则

- 任务详情、评估日志和引入日志使用 Server-Sent Events。
- 每条持久事件都包含严格递增的 `id`。经过 `attempt_id` 等条件筛选的事件流允许编号存在间隔，游标保存最近发送的持久事件编号。客户端重新连接时发送 `Last-Event-ID`，服务端从下一条符合条件的持久事件继续发送。
- 每 `15` 秒发送一次 `heartbeat`。`heartbeat` 复用当前最后确认的持久事件编号，尚无持久事件时使用 `0`；它不占用新编号、不写入业务事件表，也不改变业务状态。
- 单个 API 进程最多同时维持 `SSE_MAX_CONNECTIONS` 条 SSE 连接，默认值为 `1000`。连接名额在响应开始前登记，达到上限时返回 `503 dependency_unavailable`；连接结束后立即释放名额。
- 服务端保存全部日志和状态事件，因此页面关闭后重新进入仍可读取全部内容。
- 状态事件端点支持 `after` 参数；日志端点支持 `cursor` 参数。请求头中的 `Last-Event-ID` 优先。
- 通用事件格式：

```text
id: 1842
event: task.updated
data: {"event_id":"1842","event":"task.updated","occurred_at":"2026-09-17T08:30:00Z","task_id":"...","data":{"status":"running","updated_at":"2026-09-17T08:30:00Z"}}
```

`data` 中保存 OpenAPI 对应的事件对象，包含 `event_id`、`event`、`occurred_at` 与业务字段。SSE 帧的 `id`、`event` 必须与对象中的 `event_id`、`event` 相同。TypeScript 使用 `SseStream<T>` 表示该响应及解析后的事件类型。

### 1.5 名称与公开规则

- 评估集名称在全站忽略大小写后唯一。
- 同一评估集内的 `version_label` 唯一，不允许覆盖已经存在的版本。
- 评估集版本完成引入后，数据内容与来源字段不可修改。
- 榜单名称在全站忽略大小写后唯一。删除后的名称继续保留。
- 榜单 `slug` 在创建时生成，修改名称时保持不变。
- 评估任务名称可以重复，`task_id` 是唯一标识。
- `model_id` 由发起者填写，是榜单展示和模型合并的唯一标识。不同 endpoint 使用同一个 `model_id` 时，结果归入同一个模型。
- Tag 去除首尾空白后忽略大小写去重。每个评估集最多 `20` 个 Tag，每个 Tag 最多 `32` 个字符。

## 2. 首页

首页展示最近更新的三个评估任务、三个评估集和三个榜单。三个区域独立请求，任一区域失败不会阻断其他区域。

用户可以刷新三个区域，点击评估任务进入任务详情，点击评估集进入评估集详情，点击榜单进入榜单详情。

### 2.1 平台概况

`GET /api/v1/dashboard-summary`

返回字段：

- `dataset_count`、`dataset_version_count`
- `leaderboard_count`、`ranked_model_count`
- `running_task_count`、`running_processed_cases`
- `today_succeeded_count`、`today_partially_succeeded_count`

“今日”按照站点配置时区计算，响应同时返回 `timezone` 与 `date`。运行任务数包含 `running` 与 `cancelling`，等待调度任务不计入该值。

### 2.2 最近评估任务

`GET /api/v1/evaluation-tasks?sort=-updated_at&limit=3`

页面数据：

- `task_id`、`display_id`、`name`、`model_id`。
- `status`、`progress`、`updated_at`。
- `dataset_version_count`。
- `scores`：每个评估集版本的名称、版本、状态与得分。
- `average_score: number | null`：全部子任务成功时返回数值，其余情况返回 `null`。

用户点击任务名称或卡片后进入评估任务详情页。

### 2.3 最近评估集

`GET /api/v1/datasets?sort=-latest_imported_at&limit=3`

页面数据：

- `dataset_id`、`slug`、`name`、`description`、`tags`。
- `version_count`、`version_preview`。
- `latest_version_id`、`latest_version_label`、`latest_imported_at`。
- `updated_at`。

排序时间取最近成功引入版本的 `imported_at`。点击卡片进入评估集详情页。

### 2.4 最近榜单

`GET /api/v1/leaderboards?sort=-ranking_activity_at&limit=3`

页面数据：

- `leaderboard_id`、`slug`、`name`、`description`。
- `dataset_version_count`、`ranked_model_count`。
- `dataset_preview` 与 `remaining_dataset_count`。
- `ranking_activity_at`。

`ranking_activity_at` 取榜单配置更新时间与榜单所含评估集版本最新成功结果时间中的较新值。点击卡片进入榜单详情页。

## 3. 全部评估集页面

用户可以搜索名称、简介与 Tag，按照 Tag、来源和评估方法状态筛选，继续读取下一页，并点击卡片进入详情。

### 3.1 读取评估集列表

`GET /api/v1/datasets`

查询参数：

- `cursor?: string`
- `limit?: integer`
- `query?: string`：匹配名称、简介与 Tag。
- `tag?: string[]`
- `source_type?: upload | huggingface | modelscope`
- `evaluation_method_status?: pending | validating | configured | validation_failed`：返回至少一个版本处于该状态的评估集。
- `sort?: -latest_imported_at | name | -name`

返回项字段：

- `dataset_id: string`
- `slug: string`
- `name: string`
- `description: string`
- `tags: string[]`
- `version_count: integer`
- `version_preview: Array<{ version_id, version_label }>`：最多返回可在卡片中展示的前五项。
- `remaining_version_count: integer`
- `latest_version_id: string`
- `latest_version_label: string`
- `latest_imported_at: string`
- `updated_at: string`
- `source_types: string[]`

卡片只显示一行简介。版本显示不全时，前端显示预览版本与剩余版本数量，卡片链接的可访问名称包含总版本数。Tag 使用可换行的圆角标签。点击卡片进入详情页。

### 3.2 读取 Tag 建议

`GET /api/v1/dataset-tags?query=&limit=`

返回 `items: Array<{ value, dataset_count }>`。引入新评估集和编辑评估集基本信息时使用该接口提供输入建议，用户仍可直接输入新 Tag。

## 4. 引入评估集页面

页面包含“引入”和“引入任务”两个 Tab。页面首次进入时读取已有评估集选项和最近引入任务。

用户可以上传文件、检查远程来源、创建新评估集版本、切换任务 Tab、筛选任务、展开日志、取消运行任务、重试失败任务，并从成功任务进入对应版本。

### 4.1 读取已有评估集选项

`GET /api/v1/datasets/options?query=&cursor=&limit=`

返回项字段：

- `dataset_id`
- `name`
- `slug`
- `subset_key`
- `latest_version_label`

新版本只能加入一个已有评估集。其 `subset_key` 必须与该评估集保持一致。

### 4.2 创建文件上传会话

`POST /api/v1/uploads`

请求字段：

- `file_name: string`
- `content_type: string`
- `size_bytes: integer`
- `source_kind: dataset_original`
- `sha256?: string`：客户端已经计算时提交。

返回 `201`：

- `upload_id`
- `storage_key`
- `upload_mode: single | multipart`
- `put_url?: string`
- `multipart?: { upload_token, part_size, parts[] }`
- `expires_at`

文件大小不设置业务上限。对象存储适配器决定单次上传与 multipart 上传方式。

上传会话使用 `uploads/{upload_id}/source` 固定对象键。数据库先保存上传会话与幂等响应，multipart provider 初始化通过领取标识和租期串行执行，对象存储请求不占用数据库事务。调用中断后，再次使用相同 `Idempotency-Key` 会继续初始化并采用固定对象键下已有的 provider 会话。

### 4.3 获取 multipart 分片地址

`POST /api/v1/uploads/{upload_id}/parts`

请求字段：

- `part_numbers: integer[]`

返回字段：

- `parts: Array<{ part_number, put_url, expires_at }>`

### 4.4 完成文件上传

`POST /api/v1/uploads/{upload_id}/complete`

请求字段：

- `parts?: Array<{ part_number, etag }>`
- `sha256?: string`

返回字段：

- `upload_id`
- `status: ready`
- `file_name`
- `size_bytes`
- `source_sha256`

### 4.5 检查远程来源

`POST /api/v1/dataset-sources/inspect`

请求字段：

- `source_type: huggingface | modelscope`
- `dataset_repo: string`
- `requested_revision?: string`

返回字段：

- `dataset_repo`
- `requested_revision`
- `resolved_commit`
- `configs: Array<{ config_name, subsets: Array<{ subset_key, display_name, splits: Array<{ name, estimated_case_count, schema_preview }> }> }>`
- `license?: { name, url }`
- `source_url`

只有一个 config 或 subset 时页面自动选择。存在多个选项时，用户选择一个 subset。成功版本保存该 subset 的全部 split。远程 revision 可以留空，后端仍需解析并保存不可变 commit。

### 4.6 创建引入任务

`POST /api/v1/dataset-imports`

请求头需要 `Idempotency-Key`。

通用请求字段：

- `target.type: new_dataset | existing_dataset`
- `target.dataset_id?: string`
- `target.name?: string`
- `target.description?: string`
- `target.tags?: string[]`
- `version_label: string`
- `source.source_type: upload | huggingface | modelscope`

上传来源附加字段：

- `source.upload_id: string`

远程来源附加字段：

- `source.dataset_repo: string`
- `source.requested_revision?: string`
- `source.resolved_commit: string`
- `source.config_name?: string`
- `source.subset_key: string`

新评估集的 `name`、`description` 与 `tags` 必填。已有评估集的新版本继承当前简介与 Tag，请求不接收对这些字段的更新。

返回 `202`：

- `import_id`
- `status: queued`
- `dataset_id?: string`：新评估集在事务创建完成后立即返回。
- `version_label`
- `created_at`

创建时执行以下同步校验：

- 新评估集名称是否唯一。
- 版本名称是否唯一。
- 远程 commit 与 subset 是否仍和检查结果一致。
- 上传是否已经完成。
- 新版本的 `subset_key` 是否与已有评估集一致。

### 4.7 读取引入任务列表

`GET /api/v1/dataset-imports`

查询参数：

- `cursor`、`limit`
- `status?: queued | running | succeeded | failed | cancelled`
- `evaluation_method_status?: pending | validating | configured | validation_failed`
- `query?: string`
- `sort?: -created_at | created_at`

返回项字段：

- `import_id`
- `dataset_id`
- `dataset_name`
- `version_id?: string`
- `version_label`
- `source_type`
- `status`
- `stage`
- `progress?: { processed, total, unit }`
- `evaluation_method_status?: pending | validating | configured | validation_failed`
- `method_validation_status?: idle | queued | running | succeeded | failed`
- `error?: { code, message, retryable }`
- `created_at`、`started_at?`、`updated_at`、`completed_at?`
- `can_cancel`、`can_retry`

列表显示规则：

- `status=succeeded` 且 `evaluation_method_status=pending` 时显示“待配置评估方法”。
- `status=succeeded` 且方法正在校验时显示“正在校验评估方法”。
- 引入状态与评估方法状态分别保存，页面显示文字由两个字段共同决定。
- 成功任务提供进入评估集版本的操作。
- 每行可以展开阶段、错误与日志。

### 4.8 读取单个引入任务

`GET /api/v1/dataset-imports/{import_id}`

除列表字段外返回：

- `source`：不含上传凭据的完整来源快照。
- `stages: Array<{ name, status, started_at, completed_at, message }>`
- `validation_summary?: { case_count, split_counts, column_count, source_sha256, content_sha256 }`
- `retry_of_import_id?: string`

### 4.9 取消与重试引入任务

`POST /api/v1/dataset-imports/{import_id}/cancel`

- 仅 `queued` 或 `running` 可以取消。
- 返回 `202` 与更新后的任务。
- 后台工作停止后状态变为 `cancelled`。

`POST /api/v1/dataset-imports/{import_id}/retry`

- 仅 `failed` 或 `cancelled` 可以重试。
- 重试创建新的 `import_id`，来源快照保持一致。
- 原上传对象仍存在时直接复用；不存在时返回 `409 source_unavailable`。
- 返回 `202` 与新任务。

### 4.10 引入日志

- 历史读取：`GET /api/v1/dataset-imports/{import_id}/logs?cursor=&limit=`
- 连续读取：`GET /api/v1/dataset-imports/{import_id}/logs/stream?cursor=`

每条日志字段：

- `log_id`
- `timestamp`
- `level: debug | info | warning | error`
- `stage`
- `message`

日志不包含对象存储签名参数、远程访问令牌或其他鉴权内容。

### 4.11 文件校验与标准化

- 支持 `.json`、`.jsonl`、`.parquet` 与只含 Parquet 文件的 `.zip`。
- JSON 顶层必须为对象数组。JSONL 每一行必须为对象。
- JSON 与 JSONL 汇集全部出现过的 key，字段顺序按照首次出现顺序保存，缺少字段保存为 null。
- 同一字段出现不兼容类型时引入失败。对象与数组允许保存，页面以 JSON 形式展示。
- Parquet 分片必须具有完全相同的字段名称、顺序与类型。
- 单个上传文件与 ZIP 中全部 Parquet 文件属于同一个 split，名称为 `default`。
- ZIP 分片按照文件路径顺序合并，不根据文件名生成多个 split。
- 系统不接受图片、音频、视频或其他二进制字段。
- 标准化结果为不可变 Parquet 分片，并生成 manifest。manifest 保存 schema、key 顺序、split、分片、行数、来源和哈希。
- `source_sha256` 根据原文件字节计算。
- `content_sha256` 根据规范化 schema、key 顺序与全部行内容计算。
- 同一评估集已有相同 `content_sha256` 时拒绝创建版本，返回 `409 duplicate_dataset_content` 和已有 `version_id`。
- 任一 split 下载或校验失败时，整个引入任务失败，不创建可用版本。任务产生的临时对象随后删除。

## 5. 评估集详情页面

页面顶部展示基本信息，版本区域展示全部版本与用例数量。选择版本后显示 split 选择框、动态用例表格和评估方法配置。

用户可以编辑简介与 Tag，选择版本和 split，翻阅用例，配置评估方法，查看配置校验错误，并下载原文件、标准化数据或 manifest。

### 5.1 读取评估集

`GET /api/v1/datasets/{dataset_id}`

返回字段：

- `dataset_id`
- `slug`
- `name`
- `description`
- `tags`
- `subset_key`
- `version_count`
- `latest_imported_at`
- `revision`
- `created_at`、`updated_at`

`subset_key` 在评估集创建时确定。上传来源根据评估集 slug 生成不可修改的值；远程来源使用选中的 subset。该评估集后续版本沿用同一值。

### 5.2 编辑基本信息

`PATCH /api/v1/datasets/{dataset_id}`

请求字段：

- `description: string`
- `tags: string[]`
- `expected_revision: integer`

评估集名称不允许修改。成功返回更新后的评估集。页面顶部的“编辑基本信息”操作展开编辑区域，保存完成后收起并刷新卡片信息。

### 5.3 读取版本列表

`GET /api/v1/datasets/{dataset_id}/versions?cursor=&limit=&sort=-imported_at`

返回项字段：

- `version_id`
- `version_label`
- `source_type`
- `source_ref`：公开来源名称，不含上传签名地址。
- `subset_key`
- `split_counts: Array<{ split, case_count }>`
- `case_count`：全部 split 的用例总数。
- `evaluation_case_count?: integer`：配置完成后返回最终 `eval_split` 的用例数。
- `evaluation_method_status`
- `method_validation_status`
- `evaluation_method_type?: evalscope | text_similarity`
- `evaluation_method_name?: string`
- `content_sha256`
- `imported_at`

评估方法状态：

- `pending`：版本可用，尚未配置评估方法。
- `validating`：候选配置正在检查全部用例，且当前没有生效配置。
- `configured`：存在可发起评估的生效配置。新候选正在校验或校验失败时仍保持该状态。
- `validation_failed`：候选配置检查失败，且当前没有生效配置。

`method_validation_status` 表达最新候选的校验过程，页面据此显示“正在校验新配置”或候选错误。

### 5.4 读取版本内容

`GET /api/v1/datasets/{dataset_id}/versions/{version_id}`

返回字段：

- 版本列表中的全部字段。
- `source`：来源类型、文件名称或远程 repo、config、`requested_revision`、`resolved_commit`。
- `splits: Array<{ name, case_count, columns }>`
- `manifest_download_available: boolean`
- `original_download_available: boolean`
- `normalized_download_available: boolean`
- `active_evaluation_method?: EvaluationMethodConfig`
- `candidate_evaluation_method?: EvaluationMethodValidation`

### 5.5 读取用例表格

`GET /api/v1/datasets/{dataset_id}/versions/{version_id}/cases`

查询参数：

- `split: string`
- `page: integer`
- `page_size: integer`

返回字段：

- `columns: Array<{ key, data_type, nullable, ordinal }>`
- `items: Array<{ case_id, ordinal, values }>`
- `page`、`page_size`、`total_items`、`total_pages`

`columns` 严格按照来源 key 顺序返回。`values` 是以来源 key 为键的对象。对象与数组返回原 JSON 值，前端负责格式化和展开长内容。

默认 split 规则：

- 已有生效评估方法时选择最终 `eval_split`。
- 待配置时选择来源顺序中的第一个 split。
- 页面切换 split 后，页码回到第一页。

### 5.6 读取 EvalScope adapter 目录

`GET /api/v1/evaluation-methods/evalscope/adapters`

查询参数：

- `dataset_version_id: string`
- `query?: string`
- `cursor?: string`
- `limit?: integer`

返回项字段：

- `adapter_id`
- `benchmark_name`
- `display_name`
- `description`
- `adapter_kind: builtin | general`
- `compatible: boolean`
- `incompatibilities: Array<{ code, message, fields }>`
- `config_schema`：前端生成配置表单所需的 JSON Schema。
- `default_config`
- `eval_split`
- `train_split?: string`
- `primary_metric: { name, value_min, value_max, higher_is_better }`
- `evalscope_version`
- `evaluation_version`

平台读取当前受支持 EvalScope 版本中的全部 adapter，并只在选择框中展示 `compatible=true` 的项目。上传数据额外提供 `general_qa`、`general_mcq`、`general_fc` 和其他已登记通用 adapter。前端使用 `config_schema` 控制字段显示与校验，常用字段使用专用控件，其余登记参数使用 JSON 对象输入；未登记参数不能提交。

### 5.7 读取通用文本相似度算法

`GET /api/v1/evaluation-methods/text-similarity/algorithms`

返回项字段：

- `algorithm_id`
- `display_name`
- `description`
- `algorithm_version`
- `package_digest`
- `config_schema`
- `score_range: { min: 0, max: 100 }`

算法目录：

- `exact_match`
- `normalized_exact_match`
- `token_f1`
- `rouge_l`
- `levenshtein_ratio`

一个评估集版本只能选择一个算法。多参考答案取最高分，全部用例取平均分。算法直接输出 `0` 至 `100`。

### 5.8 保存评估方法候选配置

`PUT /api/v1/datasets/{dataset_id}/versions/{version_id}/evaluation-method`

请求头需要 `Idempotency-Key`。

EvalScope 请求字段：

- `method_type: evalscope`
- `adapter_id: string`
- `config: object`：符合 adapter 的 `config_schema`。
- `expected_method_revision: integer`

通用文本相似度请求字段：

- `method_type: text_similarity`
- `algorithm_id: string`
- `input.mode: template | messages_field`
- `input.prompt_template?: string`
- `input.messages_field?: string`
- `input.system_prompt?: string`
- `reference_fields: string[]`
- `normalization: { trim, lowercase, unicode_normalization, collapse_whitespace, remove_punctuation }`
- `algorithm_config: object`
- `expected_method_revision: integer`

模板使用数据 key 作为变量。`messages_field` 必须指向符合 OpenAI Chat Completions 消息结构的数组。模型响应使用 `choices[0].message.content` 作为评分文本。

每个参考答案字段可以是字符串或字符串数组。多个字段及数组内容合并为参考答案集合，空集合会使配置校验失败。

返回 `202`：

- `validation_id`
- `status: queued`
- `candidate_revision`
- `active_method_revision?: integer`

保存规则：

- 后台校验任务遍历最终 `eval_split` 的全部用例。
- 校验内容包括字段存在性、字段类型、模板渲染、参考答案格式、adapter 转换、主指标定义与 Sandbox 要求。
- 候选配置通过后以一次数据库事务替换生效配置。
- 候选配置失败时保存错误，原生效配置继续可用。
- 配置记录保存 `evalscope_version`、adapter `evaluation_version`、Runner 镜像 digest、主指标规则和配置哈希。
- 系统升级 EvalScope 不会改变已有配置。用户再次保存评估方法后才采用新版本。
- EvalScope 自定义插件选项在页面中保持禁用，API 收到该类型时返回 `422 method_type_disabled`。

### 5.9 读取评估方法校验状态

`GET /api/v1/evaluation-method-validations/{validation_id}`

返回字段：

- `validation_id`
- `dataset_version_id`
- `status: queued | running | succeeded | failed`
- `processed_cases`
- `total_cases`
- `error_count`
- `created_at`、`started_at?`、`updated_at`、`completed_at?`

错误列表可以分页读取：

`GET /api/v1/evaluation-method-validations/{validation_id}/errors?page=&page_size=`

状态连续读取：

`GET /api/v1/evaluation-method-validations/{validation_id}/events`

### 5.10 下载评估集文件

`POST /api/v1/datasets/{dataset_id}/versions/{version_id}/downloads`

请求字段：

- `file_kind: original | normalized | manifest`

返回字段：

- `download_url`
- `file_name`
- `content_type`
- `size_bytes`
- `sha256`
- `expires_at`

接口不做用户权限校验。签名 URL 具有短期有效时间，过期后可以再次请求。原文件与标准化数据均公开下载。

## 6. 创建榜单页面

用户可以搜索评估集，选择或移除版本，填写榜单名称与简介，取消填写或创建榜单。

### 6.1 读取可选评估集版本

`GET /api/v1/dataset-versions?evaluation_ready=true&query=&cursor=&limit=`

返回项字段：

- `dataset_id`
- `dataset_name`
- `dataset_slug`
- `version_id`
- `version_label`
- `evaluation_case_count`
- `evaluation_method_type`
- `evaluation_method_name`
- `configured_at`

页面按评估集分组，一个榜单必须选择一个或多个评估集版本。同一个评估集在同一榜单中只允许选择一个版本。

### 6.2 创建榜单

`POST /api/v1/leaderboards`

请求头需要 `Idempotency-Key`。

请求字段：

- `name: string`
- `description: string`
- `dataset_version_ids: string[]`

返回 `201`：

- `leaderboard_id`
- `slug`
- `name`
- `description`
- `dataset_versions`
- `revision: 1`
- `created_at`
- `updated_at`

名称全站唯一。请求必须包含至少一个已经配置评估方法的版本。创建成功后进入榜单详情页。

## 7. 全部榜单页面

用户可以搜索榜单、继续读取下一页，并点击榜单卡片进入详情。

### 7.1 读取榜单列表

`GET /api/v1/leaderboards`

查询参数：

- `cursor`、`limit`
- `query?: string`
- `sort?: -ranking_activity_at | name | -name | -ranked_model_count | -dataset_version_count`

返回项字段：

- `leaderboard_id`
- `slug`
- `name`
- `description`
- `dataset_version_count`
- `ranked_model_count`
- `partial_model_count`
- `dataset_preview: Array<{ dataset_id, dataset_name, version_id, version_label }>`
- `remaining_dataset_count`
- `ranking_activity_at`
- `updated_at`

已删除榜单不会出现在列表中。卡片点击后进入榜单详情页。

## 8. 榜单详情页面

用户可以搜索模型、继续读取下一页、查看各版本得分、进入得分来源任务、进入编辑页面或删除榜单。

### 8.1 读取榜单信息

`GET /api/v1/leaderboards/{leaderboard_id}`

返回字段：

- `leaderboard_id`
- `slug`
- `name`
- `description`
- `revision`
- `dataset_versions: Array<{ dataset_id, dataset_name, version_id, version_label, evaluation_method_name }>`
- `ranked_model_count`
- `partial_model_count`
- `ranking_activity_at`
- `created_at`、`updated_at`

已经删除的榜单返回 `410 leaderboard_deleted`。

### 8.2 读取榜单排名

`GET /api/v1/leaderboards/{leaderboard_id}/rankings`

查询参数：

- `cursor`、`limit`
- `query?: string`：匹配 `model_id`。

返回顶层字段：

- `leaderboard_id`
- `leaderboard_revision`
- `dataset_columns: Array<{ dataset_id, dataset_name, version_id, version_label }>`
- `items`
- `next_cursor`
- `has_more`
- `calculated_at`

每个排名项字段：

- `model_id`
- `rank: integer | null`
- `average_score: number | null`
- `result_count: integer`
- `required_result_count: integer`
- `complete: boolean`
- `dataset_scores: Array<{ dataset_version_id, score: number | null, result_id: string | null, task_id: string | null, completed_at: string | null }>`：顺序与 `dataset_columns` 一致，缺少结果的列使用 null。
- `latest_result_at`

排名在用户打开页面时根据数据库中的成功结果计算。cursor 分页不建立排名快照，翻页期间有新结果时允许排名变化。

排名规则：

- 每个 `model_id + dataset_version_id` 选择 `completed_at` 最新的成功 attempt。
- `completed_at` 相同时选择 `result_id` 较大的记录，保证来源选择稳定。
- 评估方法更新后，旧成功结果继续参与排名，直到同一模型产生更新的成功结果。
- 任意参数覆盖产生的成功结果都可以参与排名。
- 只有全部榜单版本都有结果的模型进入正式排名。
- 平均分是全部版本得分的等权平均值。
- 相同平均分采用竞争排名，例如 `1、2、2、4`。
- 正式排名按照平均分倒序、`model_id` 升序返回；`model_id` 只决定同分项的稳定显示顺序，不改变同分名次。
- 缺少结果的模型显示在正式排名之后，`rank` 与 `average_score` 返回 `null`。
- 缺少结果的模型依次按照已有结果数量倒序、已有结果平均分倒序、`model_id` 升序排列。
- 榜单自动使用系统内满足条件的全部成功评估结果，不提供手工添加模型结果接口。

### 8.3 删除榜单

`DELETE /api/v1/leaderboards/{leaderboard_id}?expected_revision=`

`expected_revision` 是必填查询参数。

成功返回 `204`。后端写入 `deleted_at`，从公开列表隐藏，并永久保存配置、排名来源与变更历史。名称继续保留，原详情地址返回 `410`。

## 9. 编辑榜单页面

页面通过榜单详情接口读取当前信息，通过可选评估集版本接口提供搜索与选择。

用户可以修改名称与简介，增加、移除或更换评估集版本，取消编辑或保存完整配置。

### 9.1 保存榜单

`PUT /api/v1/leaderboards/{leaderboard_id}`

请求字段：

- `name: string`
- `description: string`
- `dataset_version_ids: string[]`
- `expected_revision: integer`

更新规则：

- 请求提交完整评估集版本列表。
- 一次数据库事务更新名称、简介、组成关系、`revision` 和变更历史。
- `revision` 冲突返回 `409 revision_conflict`，页面重新读取后由用户确认内容。
- 更新后至少保留一个评估集版本。
- 同一个评估集只能选择一个版本。
- 修改组成后，下一次读取详情与排名立即按照新组成计算。
- 变更历史在数据库永久保存，公开页面只显示当前配置。

成功返回更新后的榜单资源。

## 10. 评估任务页面

用户可以搜索任务、按照状态筛选、继续读取下一页、进入任务详情、取消活动任务或重试未成功项。

### 10.1 读取任务概况

`GET /api/v1/evaluation-tasks/summary`

返回字段：

- `running_count`
- `queued_count`
- `today_succeeded_count`
- `today_partially_succeeded_count`
- `timezone`
- `date`

`running_count` 包含 `running` 与 `cancelling`。`queued_count` 只计算等待 controller 领取的父任务。

### 10.2 读取评估任务列表

`GET /api/v1/evaluation-tasks`

查询参数：

- `cursor`、`limit`
- `query?: string`：匹配任务名称、`display_id`、`task_id` 与 `model_id`。
- `status?: queued | running | succeeded | partially_succeeded | failed | cancelling | cancelled`
- `dataset_id?: string`：筛选包含该评估集任一版本的父任务。
- `sort?: -created_at | created_at | -updated_at`

返回项字段：

- `task_id`
- `display_id`
- `name`
- `model_id`
- `status`
- `progress: { processed_cases, requested_cases, percentage }`
- `dataset_version_count`
- `child_status_counts`
- `scores: Array<{ dataset_version_id, dataset_name, version_label, status, score }>`
- `average_score: number | null`
- `created_at`、`updated_at`、`completed_at?`
- `can_cancel`
- `can_retry_unsuccessful`

列表操作：

- 点击任务名称进入详情页。
- 活动任务提供取消操作。
- `failed`、`partially_succeeded` 与 `cancelled` 提供“重试未成功项”。
- 不提供删除任务操作。

父任务平均分只在全部子任务成功时返回。部分成功、失败、取消或运行中的任务返回 `null`。

## 11. 发起评估页面

页面配置任务名称、`model_id`、`base_url`、鉴权 Header、评估集版本、公共生成参数和版本专属覆盖值。

用户可以增加或移除 Header、测试模型连接、搜索并选择评估集版本、设置公共参数、设置版本专属覆盖值、取消填写或发起评估。

### 11.1 读取可评估版本

`GET /api/v1/dataset-versions?evaluation_ready=true&query=&cursor=&limit=`

返回项字段：

- `dataset_id`
- `dataset_name`
- `version_id`
- `version_label`
- `subset_key`
- `evaluation_case_count`
- `evaluation_method_type`
- `evaluation_method_name`
- `default_generation_config`
- `override_schema`

只有存在生效评估方法且方法校验成功的版本返回 `evaluation_ready=true`。

### 11.2 测试模型连接

`POST /api/v1/model-endpoints/validate`

请求字段：

- `base_url: string`
- `model_id: string`
- `headers: Array<{ name, value }>`
- `request_timeout?: number`

后端向 `{base_url}/chat/completions` 发送一次最小推理请求。请求使用一个短输入、`temperature=0` 与很小的 `max_tokens`。该操作为可选操作，失败或未执行不会阻止创建任务。

返回字段：

- `status: succeeded | failed`
- `latency_ms?: integer`
- `response_model?: string`
- `error?: { code, message, retryable, http_status }`
- `checked_at`

该接口不保存 Header 值。响应与服务日志都不记录 Header 值。

### 11.3 创建评估任务

`POST /api/v1/evaluation-tasks`

请求头需要 `Idempotency-Key`。

请求字段：

- `name: string`
- `model.model_id: string`
- `model.base_url: string`
- `model.headers: Array<{ name, value }>`
- `dataset_versions: Array<{ dataset_version_id, method_overrides?, generation_overrides? }>`
- `generation_config: object`

`generation_config` 可以包含：

- `temperature?: number`，页面默认 `0`。
- `max_tokens?: integer`
- `top_p?: number`
- `seed?: integer`
- `request_timeout?: number`
- `eval_batch_size?: integer`，页面默认 `8`。
- `reasoning_effort?: string`
- `extra_body?: object`

固定规则：

- `repeats=1`，得分含义为 Pass@1 或评估方法定义的单次结果。
- 每次评估处理最终 `eval_split` 的全部用例。
- 单个模型请求最多尝试五次，每次间隔十秒。
- 公共参数应用到全部子任务；每个版本可以提交专属覆盖值。
- 最终取值顺序为版本专属值、父任务公共值、评估方法默认值、EvalScope 默认值。
- adapter、数据来源、subset、split、字段映射与主指标不允许覆盖。
- prompt、system prompt、few-shot 数量、adapter 已登记扩展参数与模型生成参数允许覆盖。
- 每个子任务保存最终生效的完整配置快照。
- `dataset_versions` 中的 `dataset_version_id` 必须唯一；同一版本即使使用不同覆盖值也只允许出现一次，重复时返回 `422 duplicate_dataset_version`。

`base_url` 规则：

- 只接受 `http` 与 `https`。
- 值表示 OpenAI-compatible `/v1` 根地址。
- 规范化后保存并在任务详情公开显示完整地址。
- URL 不允许包含用户名、密码、查询参数或 fragment。
- 不限制目标主机、IP 地址或网络区域。

Header 规则：

- 允许零条或多条 Header。
- 名称忽略大小写后不得重复。
- 页面提供 `Authorization` 快捷项。
- 拒绝 `Host`、`Content-Length`、`Connection` 和其他由 HTTP 客户端管理的字段。
- Header 值写入该父任务专用的 Kubernetes Secret，数据库只保存 Header 名称、掩码和 Secret 引用。
- Kubernetes Secret 使用不可变 revision。更新 Header 时创建新的 Secret，并将后续 attempt 指向新 revision。
- 全部 Secret revision 永久保留，供配置复查和人工重试使用。

创建前执行并发校验：

- 对请求中的每个 `model_id + dataset_version_id` 查询活动子任务。
- 活动状态包括 `queued`、`scheduling`、`running`、`scoring`、`saving_results`、`waiting_retry`、`cancelling`。
- 任意版本存在冲突时，整个请求返回 `409 evaluation_already_active`。
- 错误 `details.conflicts` 返回冲突的 `task_id`、`child_run_id` 与 `dataset_version_id`。
- 不设置全站任务数量、上传数量、调用频率或 endpoint 数量限制。

返回 `202`：

- `task_id`
- `display_id`
- `status: queued`
- `children: Array<{ child_run_id, display_id, dataset_version_id, status: queued }>`
- `created_at`

## 12. 评估任务详情页面

页面包含基本信息、进度、评估集子任务、日志、评估结果和下载文件。多个子任务使用独立 Tab 展示日志，不提供合并日志流。

用户可以切换子任务与 attempt，持续查看进度和日志，查看汇总结果与逐用例结果，下载产物，取消父任务，重试未成功项或重试单个子任务。

### 12.1 读取父任务详情

`GET /api/v1/evaluation-tasks/{task_id}`

返回字段：

- `task_id`
- `display_id`
- `name`
- `model: { model_id, base_url, header_names, headers_configured }`
- `status`
- `progress`
- `average_score: number | null`
- `generation_config`
- `children: EvaluationChildRun[]`
- `config_snapshot`
- `created_at`、`started_at?`、`updated_at`、`completed_at?`
- `cancel_requested_at?`
- `can_cancel`
- `can_retry_unsuccessful`

`header_names` 每项只含名称和掩码，例如 `{ "name": "Authorization", "masked_value": "••••••••" }`。任何 API 均不返回 Header 原值。

详情响应中的 `config_snapshot` 不返回 Secret 名称、resourceVersion 或对象存储内部键，只返回 Header 名称和其他公开配置。数据库中的任务快照保留对应引用。

每个 `EvaluationChildRun` 包含：

- `child_run_id`
- `display_id`
- `dataset_id`、`dataset_name`
- `dataset_version_id`、`version_label`
- `status`
- `processed_cases`、`requested_cases`、`succeeded_cases`、`zero_score_cases`、`errored_cases`、`percentage`
- `score?: number`
- `current_attempt_id?: string`
- `attempt_count`
- `error?: { category, code, message, retryable }`
- `started_at?`、`completed_at?`
- `can_retry`

### 12.2 读取进度

`GET /api/v1/evaluation-tasks/{task_id}/progress`

返回字段：

- `task_id`
- `status`
- `processed_cases`
- `requested_cases`
- `succeeded_cases`
- `zero_score_cases`
- `errored_cases`
- `percentage`
- `children: Array<{ child_run_id, status, processed_cases, requested_cases, succeeded_cases, zero_score_cases, errored_cases, percentage }>`
- `updated_at`

父任务进度使用全部子任务 `processed_cases` 之和除以 `requested_cases` 之和。子任务提前失败时，父任务进入终态后进度可以低于 `100`。

### 12.3 订阅任务状态

`GET /api/v1/evaluation-tasks/{task_id}/events?after=`

事件类型：

- `task.updated`
- `child.updated`
- `attempt.created`
- `attempt.updated`
- `progress.updated`
- `result.available`
- `artifact.available`
- `heartbeat`

事件 data 包含对应资源 ID、最新状态、更新时间和页面需要替换的字段。状态事件只用于及时刷新，重新连接后页面仍以详情接口返回值为准。

### 12.4 读取子任务 attempt

`GET /api/v1/evaluation-tasks/{task_id}/children/{child_run_id}/attempts?cursor=&limit=`

返回项字段：

- `attempt_id`
- `attempt_number`
- `trigger: initial | automatic_retry | manual_retry`
- `status`
- `kubernetes_job_name?: string`
- `error?: { category, code, message, retryable }`
- `created_at`、`started_at?`、`updated_at`、`completed_at?`
- `next_cursor`、`has_more`

### 12.5 读取日志

历史读取：

`GET /api/v1/evaluation-tasks/{task_id}/children/{child_run_id}/logs?attempt_id=&cursor=&limit=`

连续读取：

`GET /api/v1/evaluation-tasks/{task_id}/children/{child_run_id}/logs/stream?attempt_id=&cursor=`

每条日志字段：

- `log_id`
- `timestamp`
- `level`
- `source: controller | runner | evalscope | sandbox`
- `attempt_id`
- `message`

页面先选择评估集版本 Tab，再选择 attempt。初次进入默认选择当前或最新 attempt。日志服务过滤已配置 Header 值、常见鉴权字段、对象存储签名参数和 Kubernetes Secret 内容。

### 12.6 读取汇总结果

`GET /api/v1/evaluation-tasks/{task_id}/results`

返回字段：

- `task_id`
- `status`
- `average_score: number | null`
- `children: Array<{ child_run_id, dataset_version_id, status, score, metric_name, result_id, completed_at }>`

只有全部子任务成功时返回父任务 `average_score`。分数为各子任务得分的等权平均值。

### 12.7 读取逐用例结果

`GET /api/v1/evaluation-tasks/{task_id}/children/{child_run_id}/case-results`

查询参数：

- `page`、`page_size`
- `status?: succeeded | scored_zero | failed`
- `query?: string`

返回字段：

- `dataset_columns: Array<{ key, data_type, nullable, ordinal }>`
- `result_columns: Array<{ key, label, data_type }>`
- `items: Array<{ case_id, ordinal, dataset_values, model_output, score, status, error }>`
- `page`、`page_size`、`total_items`、`total_pages`

成功子任务完成产物校验后开放查看。对象、数组与长文本由前端格式化并按需展开。

### 12.8 读取和下载产物

`GET /api/v1/evaluation-tasks/{task_id}/artifacts?child_run_id=&attempt_id=&cursor=&limit=`

查询参数：

- `child_run_id?: string`
- `attempt_id?: string`
- `cursor?: string`
- `limit?: integer`

返回项字段：

- `artifact_id`
- `child_run_id`
- `attempt_id`
- `kind: evalscope_report | text_similarity_report | html_report | model_outputs | case_scores | logs | task_config | manifest`
- `file_name`
- `content_type`
- `size_bytes`
- `sha256`
- `created_at`
- `next_cursor`、`has_more`

`POST /api/v1/evaluation-artifacts/{artifact_id}/download`

返回 `download_url`、`expires_at`、文件信息与哈希。全部产物公开下载。`task_config` 是公开副本，删除 `api_key` 与全部 Header 值，只保留 Header 名称和非凭据配置。

### 12.9 取消父任务

`POST /api/v1/evaluation-tasks/{task_id}/cancel`

返回 `202` 与父任务最新状态。

规则：

- 父任务进入 `cancelling`。
- controller 取消全部排队或运行中的子任务，并删除对应活动 Job。
- 已经成功的子任务结果与产物继续保存并立即可见。
- 全部子任务停止后，父任务状态统一为 `cancelled`。
- 再次取消返回当前任务，不重复执行操作。

### 12.10 重试父任务未成功项

`POST /api/v1/evaluation-tasks/{task_id}/retry`

请求字段：

- `headers_mode: reuse | replace`
- `headers?: Array<{ name, value }>`

规则：

- 只为 `failed` 或 `cancelled` 子任务创建新 attempt。
- 已成功子任务保持不变。
- `reuse` 使用已有 Kubernetes Secret。
- `replace` 创建新 Secret revision、更新父任务当前引用，再创建 attempt。
- 返回 `202` 与新 attempt 列表。
- 创建 attempt 前再次执行 `model_id + dataset_version_id` 活动冲突校验。

### 12.11 重试单个子任务

`POST /api/v1/evaluation-tasks/{task_id}/children/{child_run_id}/retry`

请求字段与父任务重试相同。仅 `failed` 或 `cancelled` 子任务可以操作。返回 `202` 与新 attempt。

## 13. 数据模型

### 13.1 Dataset

- `dataset_id: uuid`
- `slug: string`
- `name: string`
- `normalized_name: string`：名称唯一校验使用。
- `description: string`
- `subset_key: string`
- `revision: integer`
- `created_at`、`updated_at`

`DatasetTag` 保存 `dataset_id`、Tag 原显示值与用于去重的规范值。更新简介与 Tag 时写入 `DatasetMetadataHistory`，记录旧值、新值、revision 与时间。

### 13.2 DatasetVersion

- `version_id: uuid`
- `dataset_id: uuid`
- `version_label: string`
- `source_type: upload | huggingface | modelscope`
- `source_snapshot: jsonb`
- `subset_key: string`
- `source_sha256?: string`
- `content_sha256: string`
- `manifest_storage_key: string`
- `original_storage_prefix: string`
- `normalized_prefix: string`
- `case_count: integer`
- `import_id: uuid`
- `imported_at`

唯一约束为 `(dataset_id, version_label)` 与 `(dataset_id, content_sha256)`。成功版本的行只允许读取，后续评估方法配置保存在独立表中。

`source_snapshot` 对远程来源保存 `dataset_repo`、`config_name`、`subset_key`、`requested_revision`、`resolved_commit` 与来源 URL；对上传来源保存 `upload_id`、原文件名称与哈希。远程来源下载的全部原文件也写入 `original_storage_prefix`，公开下载时生成 ZIP。

### 13.3 DatasetSplit 与 DatasetColumn

`DatasetSplit`：

- `split_id`
- `version_id`
- `name`
- `ordinal`
- `case_count`
- `storage_prefix`

`DatasetColumn`：

- `column_id`
- `version_id`
- `split_id?: uuid`：全部 split 共用 schema 时可以为空。
- `key`
- `data_type`
- `nullable`
- `ordinal`

`ordinal` 保证用例表头遵循来源 key 顺序。

### 13.4 UploadSession

- `upload_id`
- `storage_adapter`
- `storage_key`
- `file_name`
- `content_type`
- `size_bytes`
- `source_sha256?: string`
- `status: created | uploading | ready | aborted`
- `provider_upload_token?: string`
- `created_at`、`completed_at?`

上传会话只保存对象引用和上传状态，不保存签名 URL。

`created` multipart 会话已经提交数据库记录，正在等待 provider 初始化，此时 `provider_upload_token` 为空。初始化完成后状态转换为 `uploading` 并保存 token。`aborted` 会话允许保留 token，也允许在初始化前保持为空。

### 13.5 DatasetImport

- `import_id`
- `dataset_id`
- `version_label`
- `source_snapshot`
- `status`
- `stage`
- `processed_units`、`total_units`、`progress_unit`
- `retry_of_import_id?: uuid`
- `error_category?`、`error_code?`、`error_message?`
- `created_at`、`started_at?`、`updated_at`、`completed_at?`

`DatasetImportLog` 永久保存每条引入日志。

引入阶段依次使用 `resolving_source`、`downloading`、`validating`、`normalizing` 与 `publishing`。上传来源从 `validating` 开始。任务状态进入 `succeeded` 前，版本不会出现在公开评估集列表中。

### 13.6 EvaluationMethodConfig

- `method_config_id`
- `dataset_version_id`
- `revision`
- `method_type: evalscope | text_similarity`
- `config: jsonb`
- `config_sha256`
- `adapter_id?: string`
- `benchmark_name?: string`
- `evalscope_version?: string`
- `evaluation_version?: string`
- `runner_image_digest: string`
- `eval_split: string`
- `train_split?: string`
- `primary_metric: jsonb`
- `created_at`、`updated_at`

每个 DatasetVersion 最多有一条 `EvaluationMethodConfig`。`EvaluationMethodCandidate` 保存待校验配置，`EvaluationMethodValidation` 保存后台校验状态、进度和错误。候选通过后更新当前配置并增加 revision。旧任务与旧结果继续保存各自的完整配置快照。

### 13.7 EvalScopeAdapterDefinition

- `adapter_id`
- `benchmark_name`
- `display_name`
- `adapter_kind`
- `config_schema`
- `default_config`
- `eval_split`
- `train_split?`
- `primary_metric`
- `evalscope_version`
- `evaluation_version`
- `runner_image_digest`
- `enabled`

adapter 目录按照 EvalScope 版本建立。兼容结果根据版本 schema 与 adapter 要求动态计算，不写入 DatasetVersion。

### 13.8 Leaderboard

- `leaderboard_id`
- `slug`
- `name`
- `normalized_name`
- `description`
- `revision`
- `created_at`、`updated_at`、`deleted_at?`

`LeaderboardDatasetVersion` 保存 `leaderboard_id`、`dataset_id`、`version_id` 与显示顺序。同一榜单内 `dataset_id` 唯一。

`LeaderboardRevision` 保存每次创建或编辑后的完整名称、简介、版本 ID 列表、revision 与时间。删除操作同样写入历史。

### 13.9 EvaluationTask

- `task_id`
- `display_id`
- `name`
- `model_id`
- `base_url`
- `header_names: jsonb`
- `current_kubernetes_secret_name`
- `status`
- `generation_config: jsonb`
- `config_snapshot: jsonb`
- `processed_cases`、`requested_cases`、`succeeded_cases`、`zero_score_cases`、`errored_cases`
- `created_at`、`started_at?`、`updated_at`、`completed_at?`
- `cancel_requested_at?`

数据库不保存 Header 值。`header_names` 只保存当前 revision 的名称和显示掩码。`config_snapshot` 保存全部非凭据配置、Header 名称、Secret 名称与 Secret resourceVersion。

### 13.10 EvaluationChildRun

- `child_run_id`
- `display_id`
- `task_id`
- `dataset_id`
- `dataset_version_id`
- `method_config_id`
- `method_config_revision`
- `status`
- `final_config_snapshot: jsonb`
- `final_config_sha256`
- `processed_cases`、`requested_cases`、`succeeded_cases`、`zero_score_cases`、`errored_cases`
- `score?: numeric`
- `metric_name?: string`
- `raw_metric_value?: numeric`
- `successful_attempt_id?: uuid`
- `created_at`、`started_at?`、`updated_at`、`completed_at?`

活动状态下 `(model_id, dataset_version_id)` 只有一个子任务。该约束通过创建事务中的行级锁与活动记录查询保证。

任务与子任务的 `display_id` 使用带类型前缀的 ULID 生成，在各自范围内建立唯一索引，用于列表、日志和页面展示；关联与接口路径继续使用 UUID。

### 13.11 EvaluationAttempt

- `attempt_id`
- `child_run_id`
- `attempt_number`
- `trigger`
- `status`
- `queue_available_at`
- `lease_owner?`、`lease_expires_at?`
- `kubernetes_secret_name`
- `kubernetes_namespace?`、`kubernetes_job_name?`、`kubernetes_job_uid?`
- `error_category?`、`error_code?`、`error_message?`、`retryable?`
- `created_at`、`started_at?`、`updated_at`、`completed_at?`

每个子任务最多进行三次系统执行，包括首次执行。人工重试会新建 attempt 并重新开始系统执行次数。

### 13.12 EvaluationResult 与 CaseResult

`EvaluationResult`：

- `result_id`
- `attempt_id`
- `child_run_id`
- `model_id`
- `dataset_version_id`
- `method_config_id`
- `method_config_revision`
- `score`
- `metric_name`
- `raw_metric_value`
- `case_count`
- `config_snapshot`
- `completed_at`

`EvaluationCaseResult`：

- `case_result_id`
- `result_id`
- `case_id`
- `ordinal`
- `model_output`
- `score`
- `status`
- `error?`
- `artifact_row_ref?`

数据库可以保存页面查询需要的索引字段，完整逐用例内容保存在对象存储的 Parquet 产物中。

### 13.13 Artifact 与日志

`Artifact` 保存 `artifact_id`、所属 task、child、attempt、类型、对象键、文件名称、内容类型、字节数、哈希与创建时间。

`EvaluationLog` 保存 `log_id`、task、child、attempt、时间、级别、来源与消息。`TaskEvent` 保存 SSE 事件序号、类型、data 和创建时间。

所有数据库记录、日志、配置快照、评估结果、引入文件和下载产物永久保存。

## 14. 评估状态规则

### 14.1 子任务状态

- `queued`：已经创建，等待 controller 领取。
- `scheduling`：controller 正在创建 Kubernetes Job。
- `running`：Runner 正在请求模型或调用 EvalScope。
- `scoring`：模型输出已经完成，正在计算逐用例分数和汇总分数。
- `saving_results`：正在上传产物并写入结果。
- `waiting_retry`：可自动重试错误正在等待下一次 attempt。
- `succeeded`：完整结果已经保存并通过校验。
- `failed`：系统执行次数已经用完，或错误不允许自动重试。
- `cancelling`：正在停止 Job。
- `cancelled`：已经停止且不会继续运行。

### 14.2 父任务状态

- 全部子任务尚未开始时为 `queued`。
- 任一子任务处于活动状态时为 `running`。
- 用户发起取消后为 `cancelling`，全部活动子任务停止后为 `cancelled`。
- 全部子任务成功时为 `succeeded`。
- 至少一个子任务成功且至少一个子任务失败时为 `partially_succeeded`。
- 没有成功结果且存在失败子任务时为 `failed`。

成功子任务在父任务运行期间立即公开结果并参与榜单。父任务后续失败或取消不会移除该成功结果。

### 14.3 子任务成功条件

以下内容全部完成后，子任务进入 `succeeded`：

- EvalScope JSON 报告或文本相似度报告已经生成。
- 最终配置快照已经保存。
- 模型输出已经保存。
- 逐用例分数已经保存。
- 执行日志已经保存。
- 汇总得分是 `0` 至 `100` 的合法数值。
- 必需产物已经上传对象存储，哈希已经校验。
- 数据库结果记录已经提交。

EvalScope 产生 HTML 报告时一并保存，HTML 报告不属于成功必需条件。

### 14.4 错误与零分

- 模型返回错误答案时，该用例按照评估方法计算分数。
- 单条模型输出无法解析时，该用例记零分并保存错误。
- 模型生成代码执行失败时，该用例记零分并保存 Sandbox 错误。
- `429`、模型服务 `5xx` 与网络超时先执行单次请求重试；重试结束后该条仍失败时记零分。
- 全部模型请求均失败时，子任务失败，不生成榜单分数。
- 鉴权失败、协议不兼容、地址格式问题与整体连接失败会使子任务失败。
- EvalScope、评估服务、对象存储、Kubernetes 或 Sandbox 内部错误会使子任务失败，不生成榜单分数。

### 14.5 系统自动重试

- controller 根据错误类别决定是否自动重试。
- 每个子任务最多执行三次，包括首次执行。
- 第二次执行在第一次失败十秒后进入队列。
- 第三次执行在第二次失败三十秒后进入队列。
- 每次执行创建独立 attempt，并保留各自日志、错误和 Kubernetes 信息。
- Kubernetes API 暂时不可用、节点中断、Pod 异常退出和对象存储短暂错误属于可自动重试错误。
- 配置错误、鉴权错误、数据错误、adapter 错误与评分定义错误等待人工重试。
- Runner 内单个模型请求的五次尝试与 controller 的三次 attempt 分别记录。

## 15. 评估执行流程

### 15.1 创建父任务

1. API 校验请求字段、评估方法状态和参数覆盖范围。
2. API 在同一事务内锁定目标版本的活动评估检查范围。
3. API 检查每个 `model_id + dataset_version_id` 是否已有活动子任务。
4. API 创建父任务、每个版本对应的子任务和首次 attempt。
5. API 创建父任务专用 Kubernetes Secret，并写入 Header。
6. API 提交事务并返回 `202`。

每个评估集版本对应一个独立 Kubernetes Job。一个父任务选择多个版本时会产生多个子任务和多个 Job，子任务失败不会停止其他子任务。

### 15.2 controller 领取队列

- 独立 controller 进程读取 PostgreSQL 队列。
- controller 通过 `FOR UPDATE SKIP LOCKED` 领取到期的 queued attempt，并写入租约所有者与到期时间。
- controller 在运行期间更新租约。租约过期后，其他 controller 可以接管尚未确认创建的 attempt。
- 创建 Job 前使用 attempt ID 生成确定的 Job 名称，并查询 Kubernetes 中是否已经存在，保证重复领取不会创建多个 Job。
- controller 观察 Job 与 Pod 状态，写入状态事件和错误分类。

### 15.3 Kubernetes Job

以下参数由服务配置管理，发起评估页面不提供编辑字段：

- namespace
- Runner 镜像 digest
- ServiceAccount
- CPU 与内存申请值和上限
- active deadline
- Pod 安全设置
- Sandbox 服务地址
- 对象存储连接配置

Job 通过只读 Secret volume 获取模型 Header，通过短期对象存储凭据读取标准化数据并写入产物。环境变量与 Job 注解不包含 Header 值。

Job 使用 `attempt_id`、`child_run_id`、配置快照对象键和结果回调令牌启动 Runner。回调令牌只允许提交该 attempt 的进度与结果。

### 15.4 任务结束后的集群资源

- controller 确认数据库记录、日志和全部产物已经保存后删除 Job 与 Pod。
- 全部 Kubernetes Secret revision 永久保留，用于配置复查和人工重试。
- 数据库保留 Job 名称、UID、namespace、时间和状态，页面仍可查看执行记录。

### 15.5 远程 Sandbox

- 代码执行统一调用独立 Sandbox 服务。
- Runner 只发送用例需要的代码、测试与运行配置。
- Sandbox 返回退出码、标准输出、标准错误、超时标识与服务错误类别。
- 模型代码执行失败计该用例零分。Sandbox 服务错误使子任务失败并交给 controller 判断是否重试。

### 15.6 Runner 回传事件

`POST /api/v1/internal/evaluation-attempts/{attempt_id}/events`

该接口只供 Runner 使用。Runner 在 `X-Runner-Callback-Token` 请求头提交 attempt 专用令牌，令牌只能写入路径中的 attempt。

请求字段：

- `events: RunnerEvent[]`，每批最多 `500` 条。
- 每条事件包含 `sequence: integer`、`occurred_at: string` 与 `type`。
- `progress` 事件包含 `stage`、`requested_cases`、`processed_cases`、`succeeded_cases`、`zero_score_cases` 与 `errored_cases`。
- `log` 事件包含 `level`、`source: runner | evalscope | sandbox` 与 `message`。
- `artifact` 事件包含 `artifact_type`、`storage_key`、`file_name`、`sha256`、`size_bytes` 与 `content_type`。Runner 已经使用短期对象存储凭据完成上传，API 只登记并校验文件。
- `completion` 事件包含终态、主要指标、得分、用例数量与过滤后的错误信息。成功事件的得分必须是 `0` 至 `100` 的数值，并且必须在报告、配置、模型输出、逐用例分数和日志文件均已登记后提交。失败或取消事件允许得分为空。

幂等与顺序规则：

- `(attempt_id, sequence)` 全局唯一。
- 已接收序号与相同事件内容再次提交时返回成功；内容不一致时返回 `409 runner_sequence_conflict`。
- 一个批次内的序号严格递增。允许批次之间暂时存在缺口，响应通过 `missing_sequences` 要求 Runner 重新提交。
- completion 事件之后拒绝更高序号，重复提交相同 completion 事件仍然返回成功。
- API 在同一事务内保存事件、更新 attempt 与子任务状态，并把父任务状态重新计算加入事务。
- 只有子任务当前 attempt 可以提交会改变状态的事件。已经创建更新 attempt 的旧记录提交新事件时返回 `409 attempt_not_current`。
- attempt 已经终止后只接受内容相同的幂等重试。其他事件返回 `409 attempt_not_current`，不会修改子任务或结果。
- attempt 或父任务处于取消流程时，可以继续登记进度、日志和产物；completion 只接受 `cancelled`。其他 completion 返回 `409 attempt_cancelling`。
- `failed` completion 必须包含错误类别、错误编号、消息与是否可以重试；`cancelled` completion 的错误可以为空。

返回字段：

- `accepted_through_sequence`
- `missing_sequences: integer[]`
- `attempt_status`
- `updated_at`

该接口写入的进度供任务进度接口和 SSE 使用；日志供日志查询与日志 SSE 使用；产物供下载接口使用。只有 `succeeded` completion 生成 `EvaluationResult`，`failed` 与 `cancelled` completion 只更新状态和错误。controller 产生的 Kubernetes 事件通过同一数据模型写入数据库，不使用 Runner 令牌。

## 16. EvalScope 配置映射

### 16.1 subset 与 split

- 一个逻辑评估集只对应一个 `subset_key`。
- 一个评估集版本是该 subset 在某个来源版本上的不可变快照。
- 一个版本保存来源 subset 下的全部 split。
- 一个评估子任务只运行一个评估集版本，因此 `subset_list` 始终只有一个值。
- adapter 使用自己登记的 `eval_split`。仅在 `few_shot_num > 0` 且 adapter 需要示例时读取 `train_split`。
- adapter 的 `split_as_subset` 行为保持 EvalScope 定义。

### 16.2 每个子任务生成独立 TaskConfig

EvalScope 类型的子任务生成一个独立 `TaskConfig`，关键映射如下：

- `model` 使用父任务的 `model_id`，并作为 Chat Completions 请求中的 `model`。
- `api_url` 使用规范化后的 `base_url`。后端移除末尾 `/` 后请求 `/chat/completions`。
- `api_key` 与额外 Header 从父任务 Kubernetes Secret 读取。
- EvalScope 工作目录使用 `task_id`、`child_run_id` 与 `attempt_id` 生成，不使用 `model_id` 作为文件路径。
- `datasets = [benchmark_name]`
- `dataset_args[benchmark_name].dataset_id` 指向 Runner 已经准备好的标准化 Parquet 目录。
- `dataset_args[benchmark_name].subset_list = [dataset_version.subset_key]`
- `dataset_args[benchmark_name].eval_split = method_config.eval_split`
- `dataset_args[benchmark_name].train_split = method_config.train_split`，存在时写入。
- prompt、system prompt、few-shot 与 adapter 扩展参数使用最终配置快照。
- `eval_batch_size` 使用版本专属覆盖、父任务公共配置、方法默认值与 EvalScope 默认值中的首个已设置值。
- `generation_config` 使用同一覆盖顺序生成。
- `limit` 不设置，运行最终 `eval_split` 的全部用例。
- 重复次数固定为 `1`。
- 模型 API 类型固定为 OpenAI Chat Completions。

Runner 同时保存：

- 公开 TaskConfig JSON；上传前删除 `api_key` 与全部 Header 值，只保留 Header 名称。Runner 不保留含凭据的 TaskConfig 文件。
- EvalScope `evaluation_version`。
- `evalscope_version`。
- Runner 镜像 digest。
- 配置 SHA-256。
- 数据 manifest SHA-256。

本地 JSON 与 JSONL 在引入阶段已经转换为标准化 Parquet，Runner 不直接向 EvalScope 传入原 JSON 文件。

### 16.3 adapter 兼容检查

- 平台按照 `evalscope_version` 建立 adapter 目录。
- adapter 定义声明需要的字段、类型、split、prompt 配置、主指标、Sandbox 能力和允许覆盖参数。
- 后端将 DatasetVersion schema 与定义逐项检查，返回兼容结果。
- 用户保存配置后，后台任务使用全部评估用例执行 adapter 数据转换检查。
- 未声明主指标范围或方向的 adapter 不允许配置。
- 主指标必须满足 `value_max > value_min`，不满足时目录加载失败。
- EvalScope 自定义插件保持禁用。

### 16.4 主指标转换

每个 EvalScope adapter 只登记一个 `primary_metric`。报告中的原指标根据登记范围转换为站点得分：

- `higher_is_better=true` 时：`(raw - value_min) / (value_max - value_min) * 100`。
- `higher_is_better=false` 时：`(value_max - raw) / (value_max - value_min) * 100`。
- 转换结果限制在 `0` 至 `100`。

站点 API 与榜单只返回转换后的 `score`，所有 score 均为 `0` 至 `100` 且数值越高越好。下载的 EvalScope 原报告保留 EvalScope 自身指标值。

### 16.5 通用文本相似度

文本相似度子任务仍使用相同的模型请求、attempt、进度、产物与结果接口。Runner 按照配置完成以下步骤：

1. 使用 prompt 模板或 `messages_field` 生成 Chat Completions 请求。
2. 读取 `choices[0].message.content`。
3. 对预测文本和参考答案应用配置中的规范化规则。
4. 使用唯一选定的算法计算每个参考答案得分。
5. 多参考答案选择最高分。
6. 对全部用例得分取平均值。

算法登记项包含 JSON Schema、版本与代码包 digest。最终配置快照保存算法版本，保证旧结果可复查。

## 17. 对象存储

### 17.1 适配器能力

后端定义统一对象存储接口，包含：

- 创建单次上传或 multipart 上传会话。
- 生成上传分片地址。
- 完成或终止上传。
- 读取对象 metadata 与流。
- 写入对象与计算哈希。
- 复制对象。
- 删除临时对象。
- 生成短期下载地址。

对象存储适配器使用 S3-compatible API。业务服务只保存对象键，不保存供应商公开 URL。
API 与后台 worker 启动时检查存储桶；存储桶必须关闭 versioning，保证清理后的原内容无法通过历史版本继续读取。

### 17.2 对象键规则

对象键使用稳定 ID，不直接使用用户文件名称作为目录：

- 原文件：`datasets/{dataset_id}/versions/{version_id}/original/`
- 标准化数据：`datasets/{dataset_id}/versions/{version_id}/normalized/{split}/part-*.parquet`
- manifest：`datasets/{dataset_id}/versions/{version_id}/manifest.json`
- 评估产物：`evaluations/{task_id}/{child_run_id}/{attempt_id}/{kind}/{file_name}`
- 日志归档：`evaluations/{task_id}/{child_run_id}/{attempt_id}/logs/`

响应的 `Content-Disposition` 使用经过安全处理的原显示文件名称。

### 17.3 保留规则

- 完成上传的原文件永久保存，包括后续引入失败时用于人工重试的来源文件。
- 成功版本的标准化数据与 manifest 永久保存。
- 评估产物和日志归档永久保存。
- 引入过程产生且未归属成功版本的标准化临时对象在任务失败或取消后删除。
- 下载请求每次生成新的短期地址，公开性由 API 无权限校验保证。
- 上传终止后，后台任务等待全部已签发地址过期，终止同一对象键的全部 multipart 会话，确认 provider 已经移除分片，并写入永久保留的零字节保护对象。上传地址和 multipart 完成请求使用条件写入，延迟请求不能覆盖保护对象。数据库中的 `deleted` 表示原上传内容已经清除。

## 18. 并发与事务

### 18.1 评估创建并发

- API 在创建事务中锁定每个目标 DatasetVersion 的评估活动检查范围。
- 同一 `model_id + dataset_version_id` 只允许一个活动子任务。
- 发现任意冲突时，父任务和全部子任务都不创建。
- 不同模型或不同版本可以并行运行。
- controller 数量可以增加，队列租约确保单个 attempt 只有一个有效处理者。

### 18.2 榜单编辑并发

- 榜单每次编辑都提交当前 `expected_revision` 和完整版本列表。
- 后端在事务内检查 revision、更新资源、写入历史并增加 revision。
- revision 不一致时不修改任何内容。

### 18.3 评估方法更新并发

- 一个版本同一时间只允许一个活动候选校验任务。
- 保存新候选时提交 `expected_method_revision`。
- 校验结束时再次检查基于的 revision。revision 已改变时，候选标记为失败并返回 `method_revision_conflict`。
- 通过检查后，在事务内更新当前配置与版本的 `evaluation_method_status`。

### 18.4 排名读取并发

- 排名查询直接读取查询开始时数据库可见的成功结果。
- cursor 不绑定固定快照。
- 分页期间新结果或榜单编辑可以改变后续页内容和名次。
- 响应返回 `leaderboard_revision` 与 `calculated_at`，前端可以提示数据更新时间。

## 19. 日志、事件与页面刷新

### 19.1 页面刷新方式

- 首页、全部评估集、引入任务、全部榜单与评估任务列表使用普通 HTTP 请求和定时刷新。
- 评估集详情在方法校验期间订阅校验事件。
- 评估任务详情订阅父任务状态事件。
- 引入任务展开后订阅对应日志。
- 评估日志按照子任务和 attempt 分别订阅。

### 19.2 日志写入

- Runner 通过 `POST /api/v1/internal/evaluation-attempts/{attempt_id}/events` 写入结构化日志；controller 与 Sandbox 代理使用相同的数据模型写入数据库。
- 日志事件以 `attempt_id + sequence` 去重。
- 响应返回缺少的序号，Runner 重新提交对应事件。
- API 在数据库保存可查询日志，并定期生成对象存储归档文件。
- 页面使用数据库日志完成 cursor 查询，归档文件用于完整下载。

### 19.3 信息过滤

写入日志前执行过滤：

- 替换父任务 Secret 中全部 Header 值。
- 替换 `Authorization`、`Proxy-Authorization`、`X-API-Key` 与常见令牌字段值。
- 移除对象存储 URL 的签名查询参数。
- 移除 Kubernetes ServiceAccount 令牌。

API 响应不包含原 Header 值，错误消息也使用过滤后的内容。

## 20. 数据保留与删除行为

- 评估集、版本、引入任务、评估方法快照、评估任务、attempt、结果、日志和产物不提供删除接口。
- 榜单删除写入 `deleted_at`，所有数据继续保存。
- Kubernetes Job 与 Pod 在产物保存完成后删除。
- 全部 Kubernetes Secret revision 永久保留。
- 对象存储临时对象按照引入失败和取消规则删除，其余对象永久保存。

## 21. 主要错误代码

- `dataset_name_conflict`：评估集名称已经存在。
- `dataset_version_conflict`：版本名称已经存在。
- `duplicate_dataset_content`：同一评估集已有相同内容。
- `dataset_subset_mismatch`：新版本 subset 与评估集不一致。
- `source_revision_changed`：远程来源解析结果与检查结果不一致。
- `upload_not_ready`：上传尚未完成。
- `unsupported_file_type`：文件类型不受支持。
- `dataset_schema_conflict`：字段类型或 Parquet schema 不一致。
- `evaluation_method_required`：版本尚无生效评估方法。
- `evaluation_method_validation_failed`：方法与全部用例校验失败。
- `method_type_disabled`：方法类型未开放。
- `method_revision_conflict`：评估方法 revision 已经改变。
- `duplicate_dataset_version`：创建任务时重复选择同一个评估集版本。
- `evaluation_already_active`：相同模型和版本已有活动子任务。
- `invalid_base_url`：模型地址格式不合法。
- `invalid_header_name`：Header 名称重复或由 HTTP 客户端管理。
- `leaderboard_name_conflict`：榜单名称已经存在或被已删除榜单保留。
- `leaderboard_dataset_duplicate`：榜单选择了同一评估集的多个版本。
- `revision_conflict`：资源已经被更新。
- `task_not_cancellable`：任务当前状态无法取消。
- `task_not_retryable`：任务当前状态无法人工重试。
- `source_unavailable`：引入重试所需来源已经无法读取。
- `artifact_not_ready`：产物尚未完成保存。
- `runner_sequence_conflict`：Runner 重复序号对应的事件内容不一致。
- `attempt_not_current`：Runner 事件来自已经终止或已被较新 attempt 取代的记录。
- `attempt_cancelling`：取消流程中的 attempt 提交了非取消 completion。

错误 `details` 只返回页面处理当前错误所需的资源 ID、字段和状态，不返回内部凭据、对象键或数据库语句。

## 22. 数据库索引与查询要求

- Dataset：`normalized_name` 唯一索引，`latest_imported_at` 排序索引。
- DatasetVersion：`dataset_id + version_label` 唯一索引，`dataset_id + content_sha256` 唯一索引。
- DatasetImport：`created_at`、`status + created_at` 索引。
- EvaluationMethodConfig：`dataset_version_id` 唯一索引。
- Leaderboard：未删除记录和已删除记录共用 `normalized_name` 唯一索引。
- EvaluationTask：`display_id` 唯一索引。
- EvaluationChildRun：`display_id` 唯一索引，`dataset_version_id + status`、`task_id` 索引；活动唯一规则由创建事务保证。
- EvaluationAttempt：`status + queue_available_at`、`lease_expires_at`、`child_run_id + attempt_number` 索引。
- EvaluationResult：`model_id + dataset_version_id + completed_at + result_id` 倒序索引，用于选择榜单最新成功结果。
- EvaluationCaseResult：`result_id + ordinal` 索引。
- EvaluationLog：`child_run_id + attempt_id + log_id` 索引。
- TaskEvent：`task_id + event_id` 索引。

搜索名称、简介和 Tag 可以使用 PostgreSQL 全文索引或 trigram 索引。接口语义不依赖具体索引方案。
