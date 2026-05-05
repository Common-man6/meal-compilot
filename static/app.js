/**
 * 饭局决策 Copilot — 前端交互 v3.0
 *
 * 核心改造：
 * - 标签组从后端 /api/tags 动态加载
 * - 使用新格式 {group, value, label} 发送标签
 * - 移除故事按钮为主入口，改为自然语言 + 标准标签组
 * - 测试样例保留在底部，标注为测试用例
 *
 * 所有数据均为合成数据，不使用真实美团/大众点评评论，不爬取平台数据。
 */

// ============================================================
// 标签选择逻辑（从后端动态加载）
// ============================================================
const selectedTags = [];  // 存储 {group, value, label} 对象

// 加载标签配置
async function loadTagGroups() {
    try {
        const resp = await fetch('/api/tags');
        const data = await resp.json();
        renderTagGroups(data.tagGroups || []);
    } catch (e) {
        console.warn('标签配置加载失败，使用空标签:', e);
    }
}

function renderTagGroups(tagGroups) {
    const container = document.getElementById('tagGroupsContainer');
    if (!container) return;

    container.innerHTML = tagGroups.map(group => `
        <div class="tag-group-collapsible">
            <div class="tag-group-header" onclick="toggleTagGroup(this)">
                <span class="tag-group-title">${group.title}</span>
                <span class="tag-group-toggle">▼</span>
            </div>
            <div class="tag-group-body" style="display:none;">
                <div class="tag-group-tags">
                    ${group.tags.map(tag => `
                        <button class="tag-btn" data-group="${group.group}" data-value="${tag.value}" data-label="${tag.label}" onclick="toggleTag(this)">
                            ${tag.label}
                        </button>
                    `).join('')}
                </div>
            </div>
        </div>
    `).join('');
}

function toggleTagGroup(header) {
    const body = header.nextElementSibling;
    const toggle = header.querySelector('.tag-group-toggle');
    if (body.style.display === 'none') {
        body.style.display = 'block';
        toggle.textContent = '▲';
    } else {
        body.style.display = 'none';
        toggle.textContent = '▼';
    }
}

function toggleTag(btn) {
    const group = btn.dataset.group;
    const value = btn.dataset.value;
    const label = btn.dataset.label;

    const idx = selectedTags.findIndex(t => t.value === value && t.group === group);
    if (idx >= 0) {
        selectedTags.splice(idx, 1);
        btn.classList.remove('active');
    } else {
        selectedTags.push({ group, value, label });
        btn.classList.add('active');
    }
}

// ============================================================
// 测试样例按钮
// ============================================================
document.querySelectorAll('.example-btn').forEach(btn => {
    btn.addEventListener('click', () => {
        const input = btn.dataset.input;
        document.getElementById('userInput').value = input;
        // 清除已有标签
        selectedTags.length = 0;
        document.querySelectorAll('.tag-btn').forEach(b => b.classList.remove('active'));
    });
});

// ============================================================
// 场景标签映射
// ============================================================
const SCENE_LABELS = {
    date: '约会', family: '家庭聚餐', friends: '朋友聚会',
    business: '商务宴请', solo: '一人食', celebration: '庆祝',
    casual: '随便吃吃', late_night: '深夜'
};

const ASPECT_LABELS = {
    taste: '口味', environment: '环境', service: '服务',
    value: '性价比', photo: '拍照出片', ingredient: '食材',
    consistency: '稳定性', novelty: '新奇度'
};

const PHOTO_LABELS = {
    none: '不需要', nice_to_have: '有则更好', important: '重要', must: '必须'
};

const RISK_TOLERANCE_LABELS = {
    very_low: '极低', low: '低', medium: '中等', high: '高'
};

const WEIGHT_LABELS = {
    platform_rating: '平台评分', taste_score: '口味', ingredient_score: '食材',
    consistency_score: '稳定性', environment_score: '环境', service_score: '服务',
    value_score: '性价比', photo_social_score: '拍照社交', waiting_risk: '等位风险',
    distance_minutes: '距离', influencer_hype_risk: '网红溢价风险',
    prepared_food_risk: '预制菜风险', recent_trend: '近期趋势',
    budget_match: '预算匹配', diet_constraint_match: '饮食约束',
};

const BREAKDOWN_LABELS = {
    taste: '口味', ingredient: '食材', consistency: '稳定性',
    environment: '环境', service: '服务', value: '性价比',
    photo_social: '拍照社交', budget_match: '预算匹配', waiting: '等位',
    distance: '距离', review_reliability: '评论可靠性', influencer_risk: '网红风险',
    prepared_food_risk: '预制菜风险', recent_trend: '近期趋势',
    negative_signals: '负面信号', diet_constraint: '饮食约束',
};

// ============================================================
// 主决策函数
// ============================================================
async function handleDecide() {
    const userInput = document.getElementById('userInput').value.trim();
    const tags = [...selectedTags];  // 新格式标签对象数组

    if (!userInput && tags.length === 0) {
        alert('请输入饭局需求或选择至少一个标签');
        return;
    }

    // 显示加载
    document.getElementById('loading').style.display = 'block';
    document.getElementById('results').style.display = 'none';
    document.getElementById('decideBtn').disabled = true;

    try {
        const response = await fetch('/api/decide', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                userInput: userInput,
                selectedTags: tags
            })
        });

        if (!response.ok) {
            throw new Error(`请求失败: ${response.status}`);
        }

        const data = await response.json();
        renderResults(data);
    } catch (err) {
        alert('请求失败，请确认服务已启动：' + err.message);
    } finally {
        document.getElementById('loading').style.display = 'none';
        document.getElementById('decideBtn').disabled = false;
    }
}

// ============================================================
// 渲染结果
// ============================================================
function renderResults(data) {
    document.getElementById('results').style.display = 'block';

    renderMealIntent(data.mealIntent);
    renderWeightProfile(data.weightProfile);
    renderRankings(data.platformRanking, data.decisionRanking);
    renderDowngraded(data.downgradedHighScoreShops);
    renderWhyChanged(data.whyRankingChanged);
    renderTopRecommendation(data.topRecommendation);
    renderScoreBreakdown(data.decisionRanking);
    renderDishAdvice(data.dishAdvice);
    renderPlanB(data.planB);
    renderReview(data.decisionReview);
    document.getElementById('dataDisclaimer').textContent = data.dataDisclaimer;

    // 滚动到结果区
    document.getElementById('results').scrollIntoView({ behavior: 'smooth' });
}

// ---- 饭局画像 ----
function renderMealIntent(intent) {
    const el = document.getElementById('mealIntent');
    const items = [
        { label: '场景', value: SCENE_LABELS[intent.scene] || intent.scene },
        { label: '预算上限', value: `${intent.budgetMax} 元/人` },
        { label: '人数', value: `${intent.partySize} 人` },
        { label: '优先维度', value: intent.priorityAspects.map(a => ASPECT_LABELS[a] || a).join('、') },
        { label: '规避风险', value: intent.avoidRisks.length > 0 ? intent.avoidRisks.join('、') : '无' },
        { label: '等位容忍', value: `${intent.waitToleranceMinutes} 分钟` },
        { label: '距离容忍', value: `${intent.distanceToleranceMinutes} 分钟` },
        { label: '拍照需求', value: PHOTO_LABELS[intent.photoNeed] || intent.photoNeed },
        { label: '风险容忍', value: RISK_TOLERANCE_LABELS[intent.riskTolerance] || intent.riskTolerance },
    ];

    // 饮食约束
    if (intent.dietConstraints && intent.dietConstraints.length > 0) {
        items.push({ label: '饮食约束', value: intent.dietConstraints.join('、') });
    }

    // 菜系偏好
    if (intent.cuisinePreference && intent.cuisinePreference.length > 0) {
        items.push({ label: '菜系偏好', value: intent.cuisinePreference.join('、') });
    }

    // 容忍短板
    if (intent.toleratedWeaknesses && intent.toleratedWeaknesses.length > 0) {
        items.push({ label: '容忍短板', value: intent.toleratedWeaknesses.join('、') });
    }

    // 冲突点
    if (intent.conflictPoints && intent.conflictPoints.length > 0) {
        items.push({ label: '冲突点', value: intent.conflictPoints.join('；') });
    }

    // 本地偏好
    if (intent.wantsLocal) {
        items.push({ label: '偏好', value: '本地人常去的小馆' });
    }

    el.innerHTML = items.map(it => `
        <div class="intent-item">
            <div class="label">${it.label}</div>
            <div class="value">${it.value}</div>
        </div>
    `).join('');
}

// ---- 动态权重 ----
function renderWeightProfile(weightProfile) {
    const el = document.getElementById('weightProfile');
    if (!weightProfile) {
        el.innerHTML = '<p style="color:#888;">暂无权重数据</p>';
        return;
    }

    const weights = weightProfile.weights || {};
    const explanations = weightProfile.explanations || [];

    const maxWeight = Math.max(...Object.values(weights), 0.1);
    const weightBars = Object.entries(weights)
        .sort((a, b) => b[1] - a[1])
        .map(([key, val]) => {
            const label = WEIGHT_LABELS[key] || key;
            const pct = Math.round((val / maxWeight) * 100);
            const color = val > 1.5 ? '#f5a623' : val > 0.8 ? '#667eea' : '#bbb';
            return `
                <div class="weight-bar-row">
                    <div class="weight-label">${label}</div>
                    <div class="weight-bar-bg">
                        <div class="weight-bar-fill" style="width:${pct}%;background:${color}"></div>
                    </div>
                    <div class="weight-value">${val.toFixed(2)}</div>
                </div>
            `;
        }).join('');

    const explHtml = explanations.map(e => {
        const icon = e.direction === 'boost' ? '⬆️' : e.direction === 'reduce' ? '⬇️' : '↕️';
        return `<div class="weight-expl-item">${icon} ${e.reason} → 影响：${e.affected_weights.join('、')}</div>`;
    }).join('');

    el.innerHTML = `
        <div class="weight-bars">${weightBars}</div>
        ${explHtml ? `<div class="weight-explanations"><h4>权重调整说明</h4>${explHtml}</div>` : ''}
    `;
}

// ---- 双榜对比 ----
function renderRankings(platformRanking, decisionRanking) {
    renderRankingList('platformRanking', platformRanking, 'platformRating');
    renderRankingList('decisionRanking', decisionRanking, 'decisionScore');
}

function renderRankingList(elementId, ranking, scoreType) {
    const el = document.getElementById(elementId);
    el.innerHTML = ranking.map(r => {
        const restaurant = r.restaurant;
        const isTop1 = r.rank === 1;
        const scoreDisplay = scoreType === 'platformRating'
            ? restaurant.platformRating.toFixed(1)
            : (r.score !== undefined ? r.score.toFixed(2) : Math.round(restaurant[scoreType] || 0));
        return `
            <div class="ranking-item">
                <div class="rank ${isTop1 ? 'top1' : ''}">#${r.rank}</div>
                <div class="info">
                    <div class="name">${restaurant.name}</div>
                    <div class="meta">${restaurant.cuisine} · 人均${restaurant.avgPrice}元 · ${restaurant.area}</div>
                    ${r.boostReasons && r.boostReasons.length > 0 ? `<div class="ranking-boost">✅ ${r.boostReasons.slice(0,2).map(b => b.description).join('；')}</div>` : ''}
                    ${r.penaltyReasons && r.penaltyReasons.length > 0 ? `<div class="ranking-penalty">⚠️ ${r.penaltyReasons.slice(0,2).map(p => p.description).join('；')}</div>` : ''}
                </div>
                <div class="score">${scoreDisplay}</div>
            </div>
        `;
    }).join('');
}

// ---- 降级说明 ----
function renderDowngraded(shops) {
    const section = document.getElementById('downgradedSection');
    const el = document.getElementById('downgradedShops');

    if (!shops || shops.length === 0) {
        section.style.display = 'none';
        return;
    }

    section.style.display = 'block';
    el.innerHTML = shops.map(d => {
        const r = d.restaurant;
        const rankStr = d.decisionRank ? `决策榜#${d.decisionRank}` : '未进入决策Top5';
        const reasons = d.downgradeReasons.map(re => `
            <div class="downgrade-reason">[${re.severity === 'critical' ? '严重' : re.severity === 'warning' ? '警告' : '提示'}] ${re.description}</div>
        `).join('');
        return `
            <div class="downgrade-item">
                <div class="shop-name">📉 ${r.name}（平台 ${r.platformRating} 分）</div>
                <div class="rank-change">平台榜#${d.platformRank} → ${rankStr}（适配度差异）</div>
                ${reasons}
            </div>
        `;
    }).join('');
}

// ---- 排序变化解释 ----
function renderWhyChanged(text) {
    document.getElementById('whyRankingChanged').textContent = text;
}

// ---- 首选推荐 ----
function renderTopRecommendation(rec) {
    const el = document.getElementById('topRecommendation');
    const reasonsHtml = rec.recommendationReasons.map(r => `<li>${r}</li>`).join('');
    const warningsHtml = rec.riskWarnings.map(w => `<li>${w}</li>`).join('');

    el.innerHTML = `
        <div class="rec-header">
            <div class="rec-name">${rec.restaurantName}</div>
            <div class="rec-score">匹配度 ${rec.intentMatchScore}</div>
        </div>
        <div class="one-liner">${rec.oneLiner}</div>
        ${reasonsHtml ? `
            <div class="rec-section">
                <h4>✅ 推荐理由</h4>
                <ul class="rec-list pros">${reasonsHtml}</ul>
            </div>
        ` : ''}
        ${warningsHtml ? `
            <div class="rec-section">
                <h4>⚠️ 风险提示</h4>
                <ul class="rec-list cons">${warningsHtml}</ul>
            </div>
        ` : ''}
        <div class="rec-section">
            <h4>📈 近期趋势</h4>
            <p style="font-size:0.9em;">${rec.recentTrendSummary}</p>
        </div>
        <div class="rec-section">
            <h4>🍽️ 点菜摘要</h4>
            <p style="font-size:0.9em;">${rec.dishAdviceSummary}</p>
        </div>
    `;
}

// ---- Score Breakdown ----
function renderScoreBreakdown(decisionRanking) {
    const section = document.getElementById('scoreBreakdownSection');
    const el = document.getElementById('scoreBreakdown');

    if (!decisionRanking || decisionRanking.length === 0) {
        section.style.display = 'none';
        return;
    }

    section.style.display = 'block';

    const topItems = decisionRanking.slice(0, 3).map(r => {
        const restaurant = r.restaurant;
        const breakdown = r.scoreBreakdown || {};
        const boostReasons = r.boostReasons || [];
        const penaltyReasons = r.penaltyReasons || [];

        const breakdownBars = Object.entries(breakdown)
            .sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]))
            .map(([key, val]) => {
                const label = BREAKDOWN_LABELS[key] || key;
                const isPositive = val >= 0;
                const color = isPositive ? '#52c41a' : '#ff4d4f';
                const width = Math.min(Math.abs(val) * 200, 100);
                return `
                    <div class="breakdown-row">
                        <div class="breakdown-label">${label}</div>
                        <div class="breakdown-bar-bg">
                            <div class="breakdown-bar-fill" style="width:${width}%;background:${color}"></div>
                        </div>
                        <div class="breakdown-value" style="color:${color}">${val > 0 ? '+' : ''}${val.toFixed(4)}</div>
                    </div>
                `;
            }).join('');

        const boostHtml = boostReasons.slice(0, 2).map(b =>
            `<div class="breakdown-reason boost">⬆️ ${b.description}</div>`
        ).join('');
        const penaltyHtml = penaltyReasons.slice(0, 3).map(p =>
            `<div class="breakdown-reason penalty">⬇️ ${p.description}</div>`
        ).join('');

        return `
            <div class="breakdown-card">
                <h4>#${r.rank} ${restaurant.name} <span class="breakdown-total">总分: ${r.score.toFixed(2)}</span></h4>
                <div class="breakdown-bars">${breakdownBars}</div>
                ${boostHtml ? `<div class="breakdown-reasons">${boostHtml}</div>` : ''}
                ${penaltyHtml ? `<div class="breakdown-reasons">${penaltyHtml}</div>` : ''}
            </div>
        `;
    }).join('');

    el.innerHTML = topItems;
}

// ---- 点菜建议 ----
function renderDishAdvice(advice) {
    const el = document.getElementById('dishAdvice');
    const recDishes = (advice.recommendedDishes || []).map(d => `
        <div class="dish-item rec-dish">
            <span class="dish-name">${d.name}</span>
            <span class="dish-price"> ${d.referencePrice}元</span>
            <div class="dish-reason">${d.reason}</div>
        </div>
    `).join('');

    const riskyDishes = (advice.riskyDishes || []).map(d => `
        <div class="dish-item risk-dish">
            <span class="dish-name">${d.name}</span>
            <span class="dish-price"> ${d.referencePrice}元</span>
            <div class="dish-reason">${d.reason}</div>
        </div>
    `).join('');

    // 饮食约束提醒
    let dietWarningsHtml = '';
    if (advice.dietWarnings && advice.dietWarnings.length > 0) {
        dietWarningsHtml = `
            <div class="diet-warnings">
                <h4>⚠️ 饮食约束提醒</h4>
                ${advice.dietWarnings.map(w => `<div class="diet-warning-item">${w}</div>`).join('')}
            </div>
        `;
    }

    // 点菜策略
    let strategyHtml = '';
    if (advice.orderingStrategy) {
        strategyHtml = `
            <div class="ordering-strategy">
                <h4>📋 点菜策略</h4>
                <p>${advice.orderingStrategy}</p>
            </div>
        `;
    }

    let packageHtml = '';
    if (advice.recommendedPackage) {
        const pkg = advice.recommendedPackage;
        packageHtml = `
            <div class="package-box">
                <h4>📦 推荐套餐：${pkg.name}（${pkg.price}元）</h4>
                <p>${pkg.reason}</p>
            </div>
        `;
    }

    let comboHtml = '';
    if (advice.budgetCombo) {
        const combo = advice.budgetCombo;
        comboHtml = `
            <div class="combo-box">
                <h4>💰 预算组合：${combo.dishes.join(' + ')} = ${combo.totalPrice}元</h4>
                <p>${combo.comment}</p>
            </div>
        `;
    }

    el.innerHTML = `
        <div class="dish-grid">
            <div class="dish-col recommend">
                <h4>✅ 推荐点</h4>
                ${recDishes || '<p style="color:#888;font-size:0.9em;">暂无</p>'}
            </div>
            <div class="dish-col risky">
                <h4>❌ 慎点</h4>
                ${riskyDishes || '<p style="color:#888;font-size:0.9em;">暂无</p>'}
            </div>
        </div>
        ${dietWarningsHtml}
        ${strategyHtml}
        ${packageHtml}
        ${comboHtml}
    `;
}

// ---- Plan B ----
function renderPlanB(planB) {
    const section = document.getElementById('planBSection');
    const el = document.getElementById('planB');

    if (!planB || !planB.restaurant) {
        section.style.display = 'none';
        return;
    }

    section.style.display = 'block';
    const r = planB.restaurant;
    const triggers = (planB.triggerConditions || []).map(t => `<li>${t}</li>`).join('');
    const guarantees = (planB.constraintGuarantees || []).map(g => `<li>✅ ${g}</li>`).join('');

    el.innerHTML = `
        <div class="planb-card">
            <div class="planb-name">🏠 ${r.name}（${r.cuisine}，人均${r.avgPrice}元）</div>
            <div class="planb-triggers">
                <h4>🔔 触发条件</h4>
                <ul>${triggers}</ul>
            </div>
            ${guarantees ? `<div class="planb-guarantees"><h4>🛡️ 约束保障</h4><ul>${guarantees}</ul></div>` : ''}
            <div class="planb-tradeoff">⚖️ ${planB.tradeOffSummary}</div>
        </div>
    `;
}

// ---- 决策审查 ----
function renderReview(review) {
    const el = document.getElementById('decisionReview');
    const checksHtml = (review.checks || []).map(c => `
        <div class="review-item ${c.passed ? 'passed' : 'failed'}">
            <span class="review-icon">${c.passed ? '✅' : '❌'}</span>
            <div class="review-detail">
                <span class="check-name">${c.name}</span>：${c.detail}
            </div>
        </div>
    `).join('');

    const suggestionsHtml = (review.suggestions || []).map(s => `
        <p style="font-size:0.85em;color:#d48806;margin-top:8px;">💡 ${s}</p>
    `).join('');

    el.innerHTML = checksHtml + suggestionsHtml;
}

// ============================================================
// 页面加载时初始化
// ============================================================
document.addEventListener('DOMContentLoaded', () => {
    loadTagGroups();
});
