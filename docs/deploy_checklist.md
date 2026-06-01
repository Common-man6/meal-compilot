# 部署清单 — 饭局决策 Copilot

---

## 1. 环境要求

| 项目 | 要求 |
|------|------|
| Python | **3.11+**（推荐 3.13），不要使用 Python 3.6 |
| 依赖 | `pip install -r requirements.txt` |

> Python 3.10 及以下会因 `dict[str, str]` 等新式类型注解语法报错。

---

## 2. 本地提交前检查

```bash
# 1. 确认工作区干净
git status --short

# 2. 确认 .env 未被跟踪（不应出现在 git status 输出中）
git ls-files .env
# 预期：无输出

# 3. 运行测试
D:\Anaconda\python.exe -m pytest tests/ -q

# 4. 数据质量检查
D:\Anaconda\python.exe scripts/check_data_quality.py

# 5. 手动语义检查
D:\Anaconda\python.exe scripts/run_manual_semantic_check.py

# 6. 场景审计（需后端运行中）
D:\Anaconda\python.exe scripts/run_scenario_audit.py --base-url http://localhost:8001
```

---

## 3. GitHub 同步

```bash
git add -A
git commit -m "release: 参赛提交版本"
git push origin main
```

确认：
- [ ] `.env` 未被提交
- [ ] 无 `*.log` 文件被提交
- [ ] 无 API Key 泄露

---

## 4. 服务器同步

```bash
# SSH 到服务器
ssh <SERVER_USER>@<SERVER_IP>

# 进入项目目录
cd <PROJECT_DIR>

# 拉取最新代码
git pull origin main

# 激活虚拟环境
source .venv/bin/activate

# 更新依赖（如有变更）
pip install -r requirements.txt

# 重启服务
sudo systemctl restart <SERVICE_NAME>
sudo systemctl status <SERVICE_NAME>
```

---

## 5. uvicorn / systemd 模板

```ini
[Unit]
Description=Meal Decision Copilot
After=network.target

[Service]
WorkingDirectory=<PROJECT_DIR>
ExecStart=<PROJECT_DIR>/.venv/bin/uvicorn app:app --host 0.0.0.0 --port 8001
EnvironmentFile=<PROJECT_DIR>/.env
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

使用方式：
```bash
# 保存为 /etc/systemd/system/<SERVICE_NAME>.service
sudo systemctl daemon-reload
sudo systemctl enable <SERVICE_NAME>
sudo systemctl start <SERVICE_NAME>
```

---

## 6. Smoke Test

```bash
# 健康检查
curl http://47.93.46.60:8001/api/health

# 决策接口
curl -X POST http://47.93.46.60:8001/api/decide \
  -H "Content-Type: application/json" \
  -d '{"userInput":"约会，不想排队，环境安静","selectedTags":[]}'
```

确认：
- [ ] `/api/health` 返回 200
- [ ] `/api/decide` 返回正常 JSON

---

## 7. Rollback

```bash
# 查看提交历史
git log --oneline -5

# 回退到上一个稳定版本
git checkout <last-good-commit> -- .
sudo systemctl restart <SERVICE_NAME>

# 或者用 git revert
git revert HEAD
git push origin main
sudo systemctl restart <SERVICE_NAME>
```

---

## 8. 安全

- **不提交 `.env`** — 包含 LLM API Key，已在 `.gitignore` 中
- **不提交 API Key** — 使用 `.env.example` 作为模板，只含占位符
- **不提交日志** — `*.log` 已在 `.gitignore` 中；如意外被跟踪，用 `git rm --cached <logfile>` 移除
- **合成数据声明** — Demo 使用合成虚构餐厅数据，不代表真实消费建议
