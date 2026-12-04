PYTHON ?= python
BACKEND_PORT ?= 8000
FRONTEND_PORT ?= 5173

.PHONY: help init install test check run api frontend build docker-up docker-down logs clean

help: ## 显示可用命令
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

init: ## 从模板创建 .env
	@test -f .env || (cp .env.example .env && echo "已创建 .env，请填入 DASHSCOPE_API_KEY")

install: ## 安装后端与前端依赖
	$(PYTHON) -m pip install -r requirements.txt
	cd frontend && npm install

test: ## 运行后端单元测试
	$(PYTHON) -m unittest discover -s tests -v

check: ## 语法编译检查
	$(PYTHON) -m compileall -q agent.py rag_agent.py career_store.py db.py tools.py api_client.py bm25_index.py resume_export.py job_import.py job_radar.py interview_engine.py voice_engine.py api evals

run: ## 启动后端 API
	$(PYTHON) -m uvicorn api.main:app --reload --port $(BACKEND_PORT)

frontend: ## 启动前端开发服务器
	cd frontend && npm run dev

build: ## 构建前端产物
	cd frontend && npm run build

docker-up: ## 用 Docker Compose 启动前后端
	docker compose up -d --build

docker-down: ## 停止 Docker Compose 服务
	docker compose down

logs: ## 查看后端容器日志
	docker compose logs -f backend

clean: ## 清理 Python 缓存
	find . -type d -name __pycache__ -not -path './frontend/node_modules/*' -exec rm -rf {} + 2>/dev/null || true
