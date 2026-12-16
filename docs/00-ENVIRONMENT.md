# 本机开发环境

从仓库根目录运行 PowerShell。本机解释器为 E:\Study_venv\python_venv\yiwu\.venv\Scripts\python.exe，可在 IDE 中直接选用。其他机器可把下面路径替换为项目根目录的 .venv。

```powershell
$venv = 'E:\Study_venv\python_venv\yiwu\.venv'
if (!(Test-Path "$venv\Scripts\python.exe")) { uv venv $venv --python 3.12 }
$py = "$venv\Scripts\python.exe"
uv pip install --python $py -r backend/requirements-dev.txt
uv pip check --python $py
if (!(Test-Path .env)) { Copy-Item .env.example .env }
npm.cmd ci --prefix frontend
```

Node 22，npm 10。运行服务前在本地 .env 填写管理员密码。管理员默认名 admin。生产依赖见 backend/requirements.txt，开发清单另加测试与格式检查。直接依赖固定版本，传递依赖未完全锁定。

## 模型

示例默认 LLM_PROVIDER=mock，离线演示无需凭证。真实调用设置 LLM_PROVIDER=openai，表示使用 OpenAI 兼容协议。目标为 https://api.deepseek.com，模型 deepseek-flash。python-dotenv 从进程 DEEPSEEK_API_KEY 展开 LLM_API_KEY。不要把真实值粘贴进示例、前端或提交记录。更换供应商时同时更换地址与对应凭据。真实运行会发送相关资料、会话内容并产生 API 用量。改动配置后重启服务。

## 本地命令

```powershell
& $py -m pytest backend -q
& "$venv\Scripts\ruff.exe" check backend
& "$venv\Scripts\ruff.exe" format --check backend
& $py -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

另一终端运行 npm.cmd run dev --prefix frontend，打开 http://localhost:5173/chat 和 /admin/login。后端接口文档 http://127.0.0.1:8000/docs。构建用 npm.cmd run build --prefix frontend。Docker 在本机双端验收后单独验证。
