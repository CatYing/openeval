PYTHON ?= C:/Users/Administrator/AppData/Local/Programs/Python/Python311/python.exe
BACKEND_PY = backend/.venv/Scripts/python.exe
SCRIPTS_PY = evalscripts/.venv/Scripts/python.exe
KIND_CLUSTER ?= kind-evaluation-workbench
RUNNER_IMAGE ?= evaluation-workbench/evalscope-runner:dev
SANDBOX_API_KEY ?= sandbox-local-only
PIP_INDEX ?= https://pypi.tuna.tsinghua.edu.cn/simple
PIP_ARGS = -i $(PIP_INDEX)
# GitHub 直连不可达时用加速前缀拉取 git 依赖；网络可达时置空 GITHUB_PROXY 即直连
GITHUB_PROXY ?= https://gh-proxy.com/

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
	$(BACKEND_PY) -m pip install $(PIP_ARGS) --upgrade pip
	$(BACKEND_PY) -m pip install $(PIP_ARGS) -e "./backend[dev]"

local-setup:
	backend/.venv/Scripts/python.exe -m app.local_setup

backend-migrate:
	cmd /c "cd backend && .venv\Scripts\alembic.exe upgrade head"

backend-check:
	cmd /c "cd backend && .venv\Scripts\ruff.exe check app tests && .venv\Scripts\ruff.exe format --check app tests && .venv\Scripts\pytest.exe -q"

backend-run:
	cmd /c "cd backend && .venv\Scripts\uvicorn.exe app.main:app --host 0.0.0.0 --port 8010 --reload"

# 与 runner 镜像（evalscripts/Dockerfile）同一份依赖；Polygon3 没有 Windows wheel（源码构建需要 MSVC），
# 本机 venv 不装它，只影响在本机直接实例化 ocr_bench / ocr_bench_v2，K8s 里的引入与评估不受影响
EVALSCOPE_EXTRAS = sandbox,ifeval,ifbench,multi_if,arena_hard,openai_mrcr,cc_ocr_v2,omnidoc_bench,olmocr_bench,maritime_ocr_bench,miniwob,olympiad_bench,air_bench,caption,swe_bench,torgo,toolathlon,bfcl,wide_search
RUNNER_PIP_PACKAGES = seqeval soundfile pandas "pyarrow<17" editdistance jieba
RUNNER_GIT_PACKAGES = "git+$(GITHUB_PROXY)https://github.com/sierra-research/tau-bench" "git+$(GITHUB_PROXY)https://github.com/sierra-research/tau2-bench@v0.2.0" "claw-eval[sandbox,mock,web] @ git+$(GITHUB_PROXY)https://github.com/claw-eval/claw-eval.git@d3f02d4938ab0832377d90535013def2b1a2fdc0"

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

runner-image:
	docker build -f evalscripts/Dockerfile -t $(RUNNER_IMAGE) .
	kind load docker-image $(RUNNER_IMAGE) --name $(KIND_CLUSTER)

k8s-setup:
	evalscripts/k8s/setup.sh

frontend-install:
	cmd /c "cd frontend && npm install"

frontend-check:
	cmd /c "cd frontend && npm run typecheck && npm run test && npm run build"

frontend-run:
	cmd /c "cd frontend && npm run dev"

e2e:
	cmd /c "cd backend && .venv\Scripts\pytest.exe -q -m e2e -o addopts="

check: backend-check evalscripts-check frontend-check
