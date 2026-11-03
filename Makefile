# 运行平台由 .env 的 HOST_PLATFORM 决定：windows 或 linux、写错时报错
# 只读取 .env 中的变量，不会改动文件
-include .env
HOST_PLATFORM ?= linux

KIND_CLUSTER ?= kind-evaluation-workbench
RUNNER_IMAGE ?= evaluation-workbench/evalscope-runner:dev
SANDBOX_API_KEY ?= sandbox-local-only
PIP_INDEX ?= https://pypi.tuna.tsinghua.edu.cn/simple
PIP_ARGS = -i $(PIP_INDEX)
# GitHub 直连不可达时用加速前缀拉取 git 依赖；网络可达时置空 GITHUB_PROXY 即直连
GITHUB_PROXY ?= https://gh-proxy.com/
RUNNER_PIP_PACKAGES = seqeval soundfile pandas "pyarrow<17" editdistance jieba
RUNNER_GIT_PACKAGES = "git+$(GITHUB_PROXY)https://github.com/sierra-research/tau-bench" "git+$(GITHUB_PROXY)https://github.com/sierra-research/tau2-bench@v0.2.0" "claw-eval[sandbox,mock,web] @ git+$(GITHUB_PROXY)https://github.com/claw-eval/claw-eval.git@d3f02d4938ab0832377d90535013def2b1a2fdc0"

.PHONY: help env-check backend-venv local-setup backend-check backend-run backend-migrate evalscripts-venv evalscripts-check catalog-export sandbox-server runner-image k8s-setup frontend-install frontend-check frontend-run e2e check

help:
	@echo "当前平台：$(HOST_PLATFORM)（由 .env 的 HOST_PLATFORM 决定）"
	@echo "env-check           检查系统依赖并给出缺失项的安装命令"
	@echo "backend-venv        创建后端虚拟环境并安装依赖"
	@echo "local-setup         创建 .env 中的数据库与对象存储 bucket"
	@echo "backend-migrate     对 .env 中的数据库执行 alembic 迁移"
	@echo "backend-check       后端 ruff 与测试（排除 e2e）"
	@echo "backend-run         启动 FastAPI 开发服务器"
	@echo "evalscripts-venv    创建执行脚本虚拟环境并安装 evalscope 与依赖"
	@echo "evalscripts-check   执行脚本 ruff 与测试"
	@echo "catalog-export      从 evalscope 注册表导出 LLM benchmark 目录 JSON"
	@echo "sandbox-server      在本机启动 ms-enclave 沙箱服务（端口 1234）"
	@echo "runner-image        构建 runner 镜像并加载到 kind"
	@echo "k8s-setup           创建命名空间与对象存储 Secret，并按平台处理宿主机地址"
	@echo "frontend-install    安装前端依赖"
	@echo "frontend-check      前端类型检查、组件测试与构建"
	@echo "frontend-run        启动前端开发服务器"
	@echo "e2e                 在 kind 中真实运行引入任务的端到端测试"
	@echo "check               依次运行 backend-check evalscripts-check frontend-check"

ifeq ($(HOST_PLATFORM),windows)

# 与 runner 镜像（evalscripts/Dockerfile）同一份依赖；Polygon3 没有 Windows wheel，本机不装 ocr_bench
EVALSCOPE_EXTRAS = sandbox,ifeval,ifbench,multi_if,arena_hard,openai_mrcr,cc_ocr_v2,omnidoc_bench,olmocr_bench,maritime_ocr_bench,miniwob,olympiad_bench,air_bench,caption,swe_bench,torgo,toolathlon,bfcl,wide_search
PYTHON ?= python
BACKEND_PY = backend/.venv/Scripts/python.exe
SCRIPTS_PY = evalscripts/.venv/Scripts/python.exe

env-check:
	powershell -NoProfile -ExecutionPolicy Bypass -File scripts/check_env.ps1

backend-venv:
	$(PYTHON) -m venv backend/.venv
	$(BACKEND_PY) -m pip install $(PIP_ARGS) --upgrade pip
	$(BACKEND_PY) -m pip install $(PIP_ARGS) -e "./backend[dev]"

local-setup:
	cmd /c "cd backend && .venv\Scripts\python.exe -m app.local_setup"

backend-migrate:
	cmd /c "cd backend && .venv\Scripts\alembic.exe upgrade head"

backend-check:
	cmd /c "cd backend && .venv\Scripts\ruff.exe check app tests && .venv\Scripts\ruff.exe format --check app tests && .venv\Scripts\pytest.exe -q"

backend-run:
	cmd /c "cd backend && .venv\Scripts\uvicorn.exe app.main:app --host 0.0.0.0 --port 8010 --reload"

evalscripts-venv:
	$(PYTHON) -m venv evalscripts/.venv
	$(SCRIPTS_PY) -m pip install $(PIP_ARGS) --upgrade pip
	$(SCRIPTS_PY) -m pip install $(PIP_ARGS) -e "./evalscope[$(EVALSCOPE_EXTRAS)]"
	$(SCRIPTS_PY) -m pip install $(PIP_ARGS) $(RUNNER_PIP_PACKAGES)
	$(SCRIPTS_PY) -m pip install $(PIP_ARGS) $(RUNNER_GIT_PACKAGES)
	$(SCRIPTS_PY) -m pip install $(PIP_ARGS) -e "./evalscripts[dev]"

catalog-export:
	cmd /c "cd evalscripts && .venv\Scripts\evalscope-catalog.exe --output catalog/evalscope_llm_benchmarks.json"

sandbox-server:
	evalscripts/.venv/Scripts/ms-enclave.exe server --host 0.0.0.0 --port 1234 --api-key $(SANDBOX_API_KEY)

evalscripts-check:
	cmd /c "cd evalscripts && .venv\Scripts\ruff.exe check src tests && .venv\Scripts\ruff.exe format --check src tests && .venv\Scripts\pytest.exe -q"

frontend-install:
	cmd /c "cd frontend && npm install"

frontend-check:
	cmd /c "cd frontend && npm run typecheck && npm run test && npm run build"

frontend-run:
	cmd /c "cd frontend && npm run dev"

e2e:
	cmd /c "cd backend && .venv\Scripts\pytest.exe -q -m e2e -o addopts="

# Windows 下 host.docker.internal 由 Docker Desktop 解析，不需要写入网关地址
k8s-setup:
	kubectl --context $(KUBERNETES_CONTEXT) create namespace $(KUBERNETES_NAMESPACE) --dry-run=client -o yaml | kubectl --context $(KUBERNETES_CONTEXT) apply -f -
	kubectl --context $(KUBERNETES_CONTEXT) -n $(KUBERNETES_NAMESPACE) create secret generic $(RUNNER_S3_SECRET_NAME) --from-literal=S3_ENDPOINT_URL=$(S3_RUNNER_ENDPOINT_URL) --from-literal=S3_ACCESS_KEY_ID=$(S3_ACCESS_KEY_ID) --from-literal=S3_SECRET_ACCESS_KEY=$(S3_SECRET_ACCESS_KEY) --from-literal=S3_REGION=$(S3_REGION) --dry-run=client -o yaml | kubectl --context $(KUBERNETES_CONTEXT) apply -f -

else ifeq ($(HOST_PLATFORM),linux)

# 与 runner 镜像（evalscripts/Dockerfile）同一份依赖，Polygon3 在 Linux 上源码编译
EVALSCOPE_EXTRAS = sandbox,ifeval,ifbench,multi_if,arena_hard,openai_mrcr,ocr_bench,cc_ocr_v2,omnidoc_bench,olmocr_bench,maritime_ocr_bench,miniwob,olympiad_bench,air_bench,caption,swe_bench,torgo,toolathlon,bfcl,wide_search
PYTHON ?= python3.11
BACKEND_PY = backend/.venv/bin/python
SCRIPTS_PY = evalscripts/.venv/bin/python

env-check:
	bash scripts/check_env.sh

backend-venv:
	$(PYTHON) -m venv backend/.venv
	$(BACKEND_PY) -m pip install $(PIP_ARGS) --upgrade pip
	$(BACKEND_PY) -m pip install $(PIP_ARGS) -e './backend[dev]'

local-setup:
	cd backend && .venv/bin/python -m app.local_setup

backend-migrate:
	cd backend && .venv/bin/alembic upgrade head

backend-check:
	cd backend && .venv/bin/ruff check app tests && .venv/bin/ruff format --check app tests && .venv/bin/pytest -q

backend-run:
	cd backend && .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8010 --reload

evalscripts-venv:
	$(PYTHON) -m venv evalscripts/.venv
	$(SCRIPTS_PY) -m pip install $(PIP_ARGS) --upgrade pip
	$(SCRIPTS_PY) -m pip install $(PIP_ARGS) -e './evalscope[$(EVALSCOPE_EXTRAS)]'
	$(SCRIPTS_PY) -m pip install $(PIP_ARGS) $(RUNNER_PIP_PACKAGES)
	$(SCRIPTS_PY) -m pip install $(PIP_ARGS) $(RUNNER_GIT_PACKAGES)
	$(SCRIPTS_PY) -m pip install $(PIP_ARGS) -e './evalscripts[dev]'

catalog-export:
	cd evalscripts && .venv/bin/evalscope-catalog --output catalog/evalscope_llm_benchmarks.json

sandbox-server:
	evalscripts/.venv/bin/ms-enclave server --host 0.0.0.0 --port 1234 --api-key $(SANDBOX_API_KEY)

evalscripts-check:
	cd evalscripts && .venv/bin/ruff check src tests && .venv/bin/ruff format --check src tests && .venv/bin/pytest -q

frontend-install:
	cd frontend && npm install

frontend-check:
	cd frontend && npm run typecheck && npm run test && npm run build

frontend-run:
	cd frontend && npm run dev

e2e:
	cd backend && .venv/bin/pytest -q -m e2e -o addopts=

# 创建命名空间与对象存储 Secret，并把宿主机网关地址写入 .env 的 RUNNER_HOST_ALIAS_IP
k8s-setup:
	bash evalscripts/k8s/setup.sh

else

$(error HOST_PLATFORM 只能是 windows 或 linux，当前值：$(HOST_PLATFORM))

endif

runner-image:
	docker build -f evalscripts/Dockerfile -t $(RUNNER_IMAGE) .
	kind load docker-image $(RUNNER_IMAGE) --name $(KIND_CLUSTER)

check: backend-check evalscripts-check frontend-check
