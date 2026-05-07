# 演示前自检清单

> 比赛演示前按此清单逐项检查，确保不会出现旧服务、LLM fallback、接口地址混乱等问题。

---

## 一、确认当前代码路径

确保运行的是最新代码，不是旧版本：

```bash
python -c "import app, services.agent, services.llm_interface; print(app.__file__); print(services.agent.__file__); print(services.llm_interface.__file__)"
```

确认输出路径指向当前项目目录，而非其他旧项目。

---

## 二、确认端口配置

确保 `.env` 中配置了正确的端口：

```bash
# .env 文件中应包含：
API_BASE_URL=http://localhost:8001
LOCAL_DEV_PORT=8001
FRONTEND_ORIGINS=http://localhost:8001,http://127.0.0.1:8001
```

**注意**：本地统一使用 **8001** 端口，避免 8000 被旧服务占用导致访问到旧代码。

---

## 三、确认 LLM 配置

确保 `.env` 中 LLM 配置正确：

```bash
LLM_ENABLE=true
LLM_MODE=intent_only
LLM_API_KEY=你的真实API_Key
LLM_BASE_URL=你的API端点
LLM_MODEL=gpt-4o-mini
LLM_DEBUG=true   # 演示时建议开启，方便在 agentTrace 中查看 LLM 状态
```

---

## 四、启动服务

```bash
python -m uvicorn app:app --reload --host 0.0.0.0 --port 8001
```

启动后观察日志，确认无报错。

---

## 五、检查基础接口

### Swagger 文档

浏览器访问：http://localhost:8001/docs

确认页面正常加载，接口列表完整。

### 健康检查

浏览器访问：http://localhost:8001/api/health

预期返回：

```json
{"status": "ok", "message": "饭局决策 Copilot API is running (v2.0)"}
```

### 标签配置

浏览器访问：http://localhost:8001/api/tags

预期返回包含 `tagGroups` 的 JSON。

---

## 六、测试 /api/decide

### 测试输入

```
约会，不想排队，环境安静点，味道不能翻车
```

### 验收标准

1. **LLM 成功参与**：
   - `llmUsedFor` 包含 `"intent_parsing"`
   - `llmWarnings` 不包含 `"LLM 输出严重异常"` 或类似严重异常文案
   - `agentTrace` 中 `parse_intent` 步骤的 `fallback` 不为 `true`

2. **画像识别准确**：
   - `mealIntent.scene` 为 `"date"` 或约会相关场景
   - `mealIntent.priorityAspects` 包含 `"taste"` 或 `"consistency"`（味道不能翻车）
   - `mealIntent.priorityAspects` 包含 `"environment"`（环境安静）
   - `mealIntent.avoidRisks` 包含 `"long_queue"` 或排队相关项（不想排队）

3. **不应出现的问题**：
   - 不出现 `"超出您 0 分钟容忍"` 措辞（waitToleranceMinutes 为 null 时不应做硬约束比较）
   - `mealIntent.budgetMax` 为 `null` 时不应该等于 `200`（未提预算保持 null）
   - `aiMode` 不应为 `"rule"`（如果 LLM 配置正确，应为 `"llm_intent_only"`）

4. **AI 理解展示**（建议在前端展示）：
   - "AI 已理解：约会 / 不想排队 / 味道不能翻车 / 环境安静"

---

## 七、检查 CORS（NoCode 对接时）

如果 NoCode 前端需要跨域调用，确保 `.env` 中 `FRONTEND_ORIGINS` 包含 NoCode 页面域名。

本地调试时默认已允许 `http://localhost:8001` 和 `http://127.0.0.1:8001`。

---

## 八、NoCode 对接地址

- **本地调试**：`http://localhost:8001`
- **正式对接**：`https://your-api-domain.com`（公网 HTTPS 地址）
- **注意**：NoCode 在线页面不能直接访问 `localhost`，必须使用公网可访问的 HTTPS 后端地址

接口路径：

```
GET  {API_BASE_URL}/api/health
GET  {API_BASE_URL}/api/tags
POST {API_BASE_URL}/api/decide
```

---

## 九、演示前最终确认

- [ ] 代码路径正确（不是旧项目）
- [ ] 端口 8001 启动成功
- [ ] `/api/health` 返回 `ok`
- [ ] `/api/tags` 返回标签配置
- [ ] `/api/decide` LLM 成功参与，不 fallback
- [ ] 饭局画像识别准确
- [ ] 不出现"超出您 0 分钟容忍"
- [ ] `budgetMax` 为 `null` 时不被默认为 `200`
- [ ] CORS 配置正确
- [ ] 数据合规声明正常展示

---

## 十、常见问题排查

### 问题：LLM fallback 到规则模式

检查：
1. `.env` 中 `LLM_ENABLE=true`
2. `LLM_API_KEY` 是否有效
3. `LLM_BASE_URL` 是否可达
4. 查看 `agentTrace` 中 `parse_intent` 的 `fallbackReason`

### 问题：访问到旧服务

检查：
1. 是否在 8001 端口启动（不是 8000）
2. 浏览器是否缓存了旧页面，尝试 Ctrl+Shift+R 强制刷新
3. 终端中 `netstat -ano | findstr 8001` 确认是当前进程

### 问题：CORS 错误

检查：
1. `.env` 中 `FRONTEND_ORIGINS` 是否包含前端页面域名
2. 前端请求是否使用了正确的 `API_BASE_URL`
