# 模型评估平台

任何人都可以引入评估集、发起模型评估、录入外部成绩、建立并查看模型榜单。评估集与评估能力复用 `evalscope/` 目录中的 EvalScope 源码（固定版本 1.11.0，只读）。

## 目录

- `frontend/`：Vue 3 + TypeScript + Vite 浏览器应用。
- `backend/`：FastAPI 服务，负责数据集目录、引入任务、Kubernetes Job 创建、runner 回调与状态巡检。
- `evalscripts/`：在 Kubernetes Job 中运行的 runner（`dataset-import-runner`、`evaluation-runner`）、评估集目录导出命令（`evalscope-catalog`）、镜像 Dockerfile 与集群资源。
- `evalscope/`：EvalScope 源码，只读复用。
- `deisgn/`：页面样式参考。

## 数据集引入流程

1. 页面从 `GET /api/v1/evalscope/benchmarks` 读取目录里的全部 benchmark（llm / vlm / agent 三类，用 `category` 字段区分，「全部评估集」页按评测对象筛选与展示），凡是能用快照方式引入的都可以引入（swe 系列显示不能引入的原因）；能否用于发起评估由评估集管理单独控制，「全部评估集」把允许评估的排在前面，未允许的用浅色显示，`GET /api/v1/datasets` 支持 `evaluation_enabled` 筛选。
2. `POST /api/v1/dataset-imports` 创建数据集记录与引入任务，并在 Kubernetes 中创建 Job。
3. Job 里的 runner 用 EvalScope 的 `download_dataset_snapshot` 下载快照，用对应 adapter 从本地快照加载并统计，把快照与 `manifest.json` 上传到对象存储的 `datasets/{dataset_id}/imports/{import_id}/` 前缀。
4. runner 通过 `POST /internal/v1/dataset-imports/{import_id}/events` 回传进度、日志与完成结果，鉴权使用请求头 `X-Runner-Callback-Token`。
5. 后端每 10 秒巡检进行中的任务对应的 Job，Job 失败或消失时把任务标记为 failed。

一个 benchmark 对应一条数据集记录，重新引入会用新的快照替换现有数据；同一数据集同时只允许一个引入任务。`DELETE /api/v1/datasets/{id}` 删除评估集记录、引入任务与对象存储里的快照；有进行中的引入、已有评估结果或录入成绩或被榜单引用时返回 409。

## 模型评估流程

1. 页面填写 OpenAI Chat Completions 兼容接口的模型 ID、Base URL（含 `/v1`）、API Key 与可选的额外 Header，可先用「测试连接」发送一次真实的最小请求。
2. `POST /api/v1/evaluation-tasks` 创建评估任务：凭据写入 Kubernetes Secret `eval-task-<id>`，每个评估集一个子任务（run），每个子任务一个 attempt。
3. 后台线程按 `EVALUATION_MAX_ACTIVE_RUNS` 的并发上限为排队中的 attempt 创建 Job；Job 里的 `evaluation-runner` 下载数据集快照，用 evalscope 执行评估（`ignore_errors=True`、流式输出、`enable_progress_tracker=True`），每 5 秒回传进度，evalscope 日志经 handler 转发到后端。
4. 评估结束后 runner 上传完整输出目录到 `evaluations/{task_id}/{run_id}/{attempt_id}/work/`，分批上报逐样本结果，再上报得分（主指标 × 100）、指标表、报告与产物列表。
5. 父任务状态由子任务推导（queued / running / succeeded / partial / failed / cancelled），平均分在全部子任务成功后显示。失败或取消的子任务可以重试，新 attempt 会下载上一次上传的输出并用 evalscope 的 `use_cache` 续跑；重试时可替换凭据。成功但有样本请求失败的子任务可以「断点续评」：同样从缓存续跑，只补评缺少结果的样本（请求失败的样本不会写入预测缓存），并可调小评估并发数避开接口限流，该并发数记为子任务的覆盖值。evalscope 把并发数等运行参数算进缓存指纹，参数变化时它会拒绝直接复用缓存，runner 按其规定自动改用 `rerun_review=True`：复用已有预测、重新判分，只对缺少预测的样本重新请求模型。
6. 全部样本请求都失败的子任务记为 failed（错误码 `no_successful_samples`）；部分样本失败时子任务仍记为 succeeded，页面显示失败样本数。
7. runner 每 5 分钟把当前输出上传为检查点，并在进度事件里标记 `artifacts_uploaded`；Job 被强杀（例如超过 `EVALUATION_JOB_ACTIVE_DEADLINE_SECONDS`，默认 72 小时，设为 0 表示不限制）后重试仍能从检查点续跑，续跑前会丢弃检查点里写到一半的 JSONL 行。评估 Job 申请 1Gi 内存、上限 4Gi。

真实端到端测试（`make e2e`）从仓库根目录的 `to_test` 文件读取模型接口地址、API Key 与模型名，该文件不能提交。

## 成绩管理

外部来源的成绩（论文、其他榜单页面等）通过「成绩管理」录入，不跑模型、不创建 Job。一个成绩任务（`ScoreTask`）对应一个模型与若干评估集，每个评估集一条成绩（`ScoreEntry`），必须填写 0–100 的得分与 http/https 信息来源 URL，保证分数可追溯。

- `GET/POST /api/v1/score-tasks`、`GET/PUT/DELETE /api/v1/score-tasks/{id}`：任务名称与模型 ID 创建后模型 ID 锁定；编辑提交完整的成绩列表，按评估集比对，只有得分或信息来源变化的条目会刷新 `updated_at`，未变化的条目保持原时间。
- 同一模型 + 同一评估集允许跨任务存在多条录入成绩（来源与参数可能不同）；任务内每个评估集只能有一条。
- 录入与修改的成绩立即作为有效结果参与榜单，比较时间用条目的 `updated_at`；删除任务会级联删除全部成绩，榜单相应回退。
- 评估集不能处于引入中；引入失败的评估集不需要跑数据，可以录入成绩。有录入成绩的评估集不能删除。

## 评估集管理

`evalscripts/catalog/evalscope_llm_benchmarks.json` 是平台支持的评估集目录，由 `make catalog-export` 从 EvalScope 注册表与源码导出（共 221 个，llm 127 / vlm 67 / agent 27，`category` 字段区分；aigc 类 5 个 benchmark 里 4 个共享 T2V-Eval-Prompts 仓库无法快照引入，整类在导出脚本的 `EXCLUDED_CATEGORIES` 里排除；无法用快照方式引入或运行环境不满足的 21 个在 `EXCLUDED_BENCHMARKS` 里直接排除，swe 系列、dataset_id 指向 GitHub 仓库或为占位符、仓库文件命名与加载器约定不符的共 10 个保留在目录里并标注原因），简介取 evalscope 自带的中文说明（去掉标题），标签按 `TAG_LABELS` 映射成中文；每条记录登记信息、判分方式（`scoring_policy`）、沙箱要求（`sandbox_mode`）、额外 pip 依赖、NLTK 数据、`extra_params` 定义，以及不能用快照方式引入的原因（`snapshot_compatible` 与 `limitation`）。后端通过 `BENCHMARK_CATALOG_PATH` 读取该文件，并与数据库中的开放状态、默认配置合并。

页面「评估集管理」（`/datasets/manage`）有三个 Tab：

- 评估集：`GET /api/v1/benchmarks` 列出目录，`PATCH /api/v1/benchmarks/{name}/settings` 保存是否允许发起评估、默认裁判模型与判分策略、默认沙箱服务、`extra_params` 取值与备注。允许评估要求快照兼容；必须裁判的评估集要先设置裁判模型，沙箱必需的评估集要先设置沙箱服务；`extra_params` 只接受目录里声明的键与取值。未允许评估的评估集仍可引入和查看，创建评估任务时返回 422 `benchmark_not_enabled`。多 subset 的评估集可以在设置里勾选「参与的 subset」（`subset_list`），引入只下载并统计选中的 subset，评估也只跑这些 subset；目录里 `default_subsets` 给出默认值（LiveCodeBench 的 28 个 subset 互相重叠，默认只取 `v6`，其它评估集默认全部），改动后需要重新引入。脚本型数据集仓库（如 alpaca_eval，config 定义在加载脚本里，本地无法按 subset 加载）在引入 runner 的 `SNAPSHOT_FIXUPS` 表里登记：只下载需要的数据文件，并在快照 README 里显式声明 config、split 与文件的对应关系。
- 裁判模型：`/api/v1/judge-profiles` 维护 OpenAI 兼容接口的裁判模型，API Key 写入 Secret `judge-profile-<id>`；「测试连接」发送一次真实请求并记录结果。
- 沙箱服务：`/api/v1/sandbox-profiles` 维护远程 ms-enclave 服务，API Key 写入 Secret `sandbox-profile-<id>`；「健康检查」请求 `GET {check_url 或 base_url}/health`。

发起评估时，每个评估集按目录要求带上裁判模型（默认取评估集设置，可改选）与沙箱服务；子任务冻结这些配置，Job 通过 `envFrom` 注入对应 Secret，runner 据此构造 EvalScope 的 `judge` 与 `sandbox` 配置。一个评估任务里最多只有一个使用沙箱的评估集；远程沙箱服务的沙箱池是全局的，调度器让同一个沙箱服务同时只运行一个子任务，其余排队。

沙箱服务的容器只能由 ms-enclave 自己管理。直接用 `docker rm` 删除 `sandbox-*` 容器后，服务端仍保留这些沙箱的记录，之后的执行会落到失效沙箱上并报 `No such container`，正确代码也会被判错；需要清理时重启 `make sandbox-server`。

本机验证沙箱时用 `make sandbox-server` 启动 `ms-enclave server`（端口 1234，API Key 取 `.env` 的 `SANDBOX_API_KEY`），沙箱服务的 Base URL 填 `http://host.docker.internal:1234`，检查地址填 `http://127.0.0.1:1234`。

## 榜单

榜单由一个或多个评估集组成，评估集与榜单是多对多关系；评估集处于引入中时不能加入，引入失败的可以加入（榜单只读取录入成绩时不需要数据）。页面有全部榜单（卡片列表，支持搜索与按最近活跃、模型数量、评估集数量、名称排序）、创建榜单、榜单详情（排名表）与编辑榜单。

- `GET/POST /api/v1/leaderboards`、`GET/PUT/DELETE /api/v1/leaderboards/{id}`：名称全站唯一（忽略大小写与首尾空白），保存时提交完整的评估集列表，删除后记录消失。
- `GET /api/v1/leaderboards/{id}/rankings`：打开页面时按数据库中的成功子任务与录入成绩实时计算，不保存快照。每个模型（以 `model_id` 合并）在每个评估集取自动评估成功子任务（`completed_at`）与录入成绩（`updated_at`）中时间最新的一条，时间相同时保留自动评估结果；全部评估集都有结果的模型进入正式排名，平均分为等权平均，同分并列名次（1、2、2、4）；缺少结果的模型列在正式排名之后，按已有结果数与已有平均分倒序。自动评估得分链接到来源评估任务，录入得分带「录入」标记并链接到信息来源 URL。
- 榜单的「最近活跃」取榜单更新时间与所含评估集最新结果时间（成功子任务或录入成绩）中的较新值。

## 本地配置

`.env` 的 `HOST_PLATFORM` 决定运行平台，取值 `windows` 或 `linux`。Makefile 按它选择虚拟环境路径与命令形式，后端按它决定是否给 Job 添加 `host.docker.internal` 的 hostAliases。切换平台只改这一项，然后重新执行 `make k8s-setup` 并重启后端。值写错时 make 直接报错。

| 项目 | Windows | Linux |
|---|---|---|
| 虚拟环境位置 | `.venv/Scripts/` | `.venv/bin/` |
| `host.docker.internal` | Docker Desktop 自带解析 | `make k8s-setup` 写入网关地址，后端给 Job 加 hostAliases |
| 对象存储监听 | `127.0.0.1` 即可 | 必须 `0.0.0.0`，Pod 通过宿主机网关访问 |
| 环境检查脚本 | `scripts/check_env.ps1` | `scripts/check_env.sh` |

以下步骤在两种平台通用，命令都在仓库根目录执行。

### 1. 系统依赖

需要 Python 3.11、Node.js 18 及以上、git、Docker、kind、kubectl。执行 `make env-check` 检查，缺失项会给出对应平台的安装命令。Python 3.11 不在默认位置时，用 `make PYTHON=/path/to/python3.11 backend-venv` 指定解释器。

### 2. 配置文件

```bash
cp .env.example .env
```

Windows 下用 `Copy-Item .env.example .env`，并把 `HOST_PLATFORM` 改成 `windows`。按本机服务地址修改 `DATABASE_URL`、`S3_ENDPOINT_URL`、`S3_ACCESS_KEY_ID`、`S3_SECRET_ACCESS_KEY`、`S3_BUCKET`。`KUBERNETES_CONTEXT` 要与 kind 集群名对应，格式为 `kind-<集群名>`，默认集群名 `kind-evaluation-workbench` 对应 `kind-kind-evaluation-workbench`。

### 3. 数据库与对象存储

需要已经运行的 PostgreSQL（默认 `127.0.0.1:54329`，数据库 `workbench_claude`）与 S3 兼容对象存储（默认 MinIO `127.0.0.1:19000`，bucket `workbench-claude`）。

Linux 上 MinIO 必须监听 `0.0.0.0`（例如 `minio server --address :19000`），kind 里的 Job 通过宿主机网关地址访问它；只监听 `127.0.0.1` 时 Pod 无法连接。Windows 下 Docker Desktop 会把 `host.docker.internal` 转发到宿主机回环地址，MinIO 监听 `127.0.0.1` 即可。

### 4. 安装依赖

```bash
make backend-venv
make evalscripts-venv
make frontend-install
```

`make evalscripts-venv` 会安装 evalscope 的全部 extras 与三个 git 依赖。Linux 版的 extras 包含 `ocr_bench`，Polygon3 需要编译工具链，Debian/Ubuntu 上先安装 `build-essential`，RHEL 系安装 `gcc gcc-c++ make`；Windows 上 Polygon3 没有可用的 wheel，本机 venv 不装该 extra。git 依赖经 `GITHUB_PROXY` 加速，网络可达时用 `make GITHUB_PROXY= evalscripts-venv` 直连。

### 5. 初始化数据库与对象存储

```bash
make local-setup
make backend-migrate
```

### 6. kind 集群与 runner 镜像

```bash
kind create cluster --name kind-evaluation-workbench
make runner-image
make k8s-setup
```

`make k8s-setup` 创建命名空间与对象存储 Secret。Linux 下它从 kind 控制平面容器读取宿主机网关地址写入 `.env` 的 `RUNNER_HOST_ALIAS_IP`，后端创建 Job 时把这个地址作为 `host.docker.internal` 的 hostAliases；Windows 下只用 kubectl 完成这两步，`RUNNER_HOST_ALIAS_IP` 保持为空，由 Docker Desktop 解析。修改 `.env` 后需要重启后端。

Linux 上如果 Job 报连接被拒绝而宿主机上服务正常，检查宿主机防火墙是否允许来自 kind 网段（默认 `172.18.0.0/16`）访问 8010 与 19000 端口。

### 7. 启动

```bash
make backend-run
make frontend-run
```

后端监听 `http://127.0.0.1:8010`，前端开发服务器监听 `http://127.0.0.1:5183` 并把 `/api` 代理到后端。

## 命令

运行 `make help` 查看全部命令，它会显示当前生效的平台。

- `make env-check`：检查系统依赖，缺失项给出对应平台的安装命令。
- `make backend-venv`、`make evalscripts-venv`、`make frontend-install`：安装依赖。
- `make local-setup`：创建 `.env` 中的数据库与 bucket。
- `make backend-migrate`：执行数据库迁移。
- `make backend-run`：启动后端（`http://127.0.0.1:8010`）。
- `make frontend-run`：启动前端开发服务器（`http://127.0.0.1:5183`，`/api` 代理到后端）。
- `make runner-image`：构建 runner 镜像并加载到 kind。
- `make k8s-setup`：创建命名空间与对象存储 Secret，Linux 下写入宿主机网关地址到 `.env`。
- `make backend-check`、`make evalscripts-check`、`make frontend-check`、`make check`：代码检查与测试。后端测试使用真实的 PostgreSQL 与 MinIO，名称为 `.env` 中的数据库名加 `_test`、bucket 名加 `-test`。
- `make catalog-export`：重新导出评估集目录 JSON。
- `make sandbox-server`：在本机启动 ms-enclave 沙箱服务。
- `make e2e`：在 kind 中真实运行五个 benchmark 的引入任务，aime26 的真实模型评估（含错误凭据后重试续跑、运行中取消、裁判模型判分），以及开放 humaneval 后用本机沙箱服务的真实评估（需要先执行 `make sandbox-server`）。测试服务器使用 `.env` 端口加 1，测试库与 bucket 使用名称加 `_test` / `-test`。
