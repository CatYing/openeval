PYTHON ?= /opt/anaconda3/envs/agent_sdk/bin/python3.11
BACKEND_PY = backend/.venv/bin/python
SCRIPTS_PY = evalscripts/.venv/bin/python
KIND_CLUSTER ?= evaluation-workbench
RUNNER_IMAGE ?= evaluation-workbench/evalscope-runner:dev
SANDBOX_API_KEY ?= sandbox-local-only

.PHONY: help backend-venv local-setup backend-check backend-run backend-migrate evalscripts-venv evalscripts-check runner-image k8s-setup frontend-install frontend-check frontend-run e2e check

help:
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
	@echo "k8s-setup           创建命名空间与对象存储 Secret"
	@echo "frontend-install    安装前端依赖"
	@echo "frontend-check      前端类型检查、组件测试与构建"
	@echo "frontend-run        启动前端开发服务器"
	@echo "e2e                 在 kind 中真实运行引入任务的端到端测试"
	@echo "check               依次运行 backend-check evalscripts-check frontend-check"

backend-venv:
	$(PYTHON) -m venv backend/.venv
	$(BACKEND_PY) -m pip install --upgrade pip
	$(BACKEND_PY) -m pip install -e './backend[dev]'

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
	$(SCRIPTS_PY) -m pip install --upgrade pip
	$(SCRIPTS_PY) -m pip install -e './evalscope[sandbox,ifeval,ifbench]'
	$(SCRIPTS_PY) -m pip install -e './evalscripts[dev]'

catalog-export:
	cd evalscripts && .venv/bin/evalscope-catalog --output catalog/evalscope_llm_benchmarks.json

sandbox-server:
	evalscripts/.venv/bin/ms-enclave server --host 0.0.0.0 --port 1234 --api-key $(SANDBOX_API_KEY)

evalscripts-check:
	cd evalscripts && .venv/bin/ruff check src tests && .venv/bin/ruff format --check src tests && .venv/bin/pytest -q

runner-image:
	docker build -f evalscripts/Dockerfile -t $(RUNNER_IMAGE) .
	kind load docker-image $(RUNNER_IMAGE) --name $(KIND_CLUSTER)

k8s-setup:
	evalscripts/k8s/setup.sh

frontend-install:
	cd frontend && npm install

frontend-check:
	cd frontend && npm run typecheck && npm run test && npm run build

frontend-run:
	cd frontend && npm run dev

e2e:
	cd backend && .venv/bin/pytest -q -m e2e -o addopts=""

check: backend-check evalscripts-check frontend-check
