# Final Checklist

本文用于 GitHub 展示、简历投递和面试演示前的最后自检。

## 1. 本地运行

- [ ] Python 3.11+
- [ ] `pip install -r requirements.txt`
- [ ] `python -m uvicorn app:app --reload --host 0.0.0.0 --port 8001`
- [ ] 打开 `http://localhost:8001/`
- [ ] 打开 `http://localhost:8001/docs`

## 2. 测试

- [ ] `python -m pytest tests/ -q`
- [ ] `python scripts/check_data_quality.py`
- [ ] 启动后端后运行 `python scripts/run_manual_semantic_check.py`
- [ ] 启动后端后运行 `python scripts/run_scenario_audit.py`
- [ ] `python scripts/check_runtime_label_leakage.py`
- [ ] `python scripts/evaluate_decision_ranking.py`

说明：`run_manual_semantic_check.py` 和 `run_scenario_audit.py` 需要本地 API 服务运行在 `http://localhost:8001`。

## 3. 前端检查

- [ ] 首页可打开；
- [ ] `/api/decide` 可用；
- [ ] `/api/replan` 可用；
- [ ] 平台榜 vs 决策榜展示正常；
- [ ] `finalDecision` 展示正常；
- [ ] `waitWorthAdvice` 展示正常；
- [ ] distance cost 展示正常；
- [ ] `dishAdvice` 展示正常；
- [ ] Plan B 展示正常；
- [ ] Replan 结果展示正常；
- [ ] evidence / explanation 不编造不存在的评论证据。

## 4. GitHub 检查

- [ ] README 第一屏无乱码；
- [ ] README 第一屏说明这不是普通餐厅推荐器；
- [ ] README 明确 synthetic data 边界；
- [ ] README 不声称真实平台数据、真实排队预测、真实刷评识别；
- [ ] 不含真实 API Key；
- [ ] `.env` 未提交；
- [ ] `.env.example` 存在；
- [ ] docs 链接可用；
- [ ] 最新审计报告路径可说明；
- [ ] 简历表述与项目实际能力一致。

## 5. 云服务器检查

- [ ] `git pull` 成功；
- [ ] 依赖安装成功；
- [ ] 服务进程启动成功；
- [ ] `/health` 可访问；
- [ ] 页面可访问；
- [ ] smoke test 通过；
- [ ] 日志中没有启动时报错；
- [ ] 如使用 systemd，`systemctl restart` 和 `systemctl status` 正常。

## 6. 面试准备

- [ ] 30 秒介绍；
- [ ] 1 分钟介绍；
- [ ] 3 分钟架构讲解；
- [ ] 为什么 LLM 不直接排序；
- [ ] 硬约束和软偏好的区别；
- [ ] Plan B 如何生成；
- [ ] Replan 如何工作；
- [ ] 如何评估；
- [ ] synthetic data 边界；
- [ ] 当前不足和下一步生产化方向。

## 7. 最后确认

- [ ] 没有把项目包装成真实美团/大众点评数据项目；
- [ ] 没有声称识别真实刷评；
- [ ] 没有声称预测真实排队；
- [ ] 没有声称线上业务指标提升；
- [ ] 没有声称 LLM 直接决定最终 ranking；
- [ ] 没有为了堆栈强行加入 Redis、MQ、数据库、MCP 或多 Agent 框架。
