/**
 * 饭局决策 Copilot — v5.0 行动决策版
 *
 * 核心理念：少讲分数，多讲取舍；少讲推荐，多讲拍板。
 * 所有数据均为合成数据，不代表真实消费建议。
 */

const API_BASE_URL = window.API_BASE_URL || "";

// ============================================================
// 安全 DOM 工具
// ============================================================
function $(id) { return document.getElementById(id); }
function safeStyle(id, prop, val) { const el = $(id); if (el) el.style[prop] = val; }
function safeHTML(id, html) { const el = $(id); if (el) el.innerHTML = html; }
function safeText(id, text) { const el = $(id); if (el) el.textContent = text; }
function safeDisabled(id, val) { const el = $(id); if (el) el.disabled = val; }

// ============================================================
// 标签选择
// ============================================================
const selectedTags = [];

// ============================================================
// 重规划状态（持久化上一次 /api/decide 的关键数据）
// ============================================================
let lastDecideState = {
    userInput: '',
    selectedTags: [],
    mealIntent: null,
    decisionStyle: null,
    decisionResult: null,
};

async function checkHealth() {
    try {
        await fetch(`${API_BASE_URL}/api/health`);
    } catch (e) {
        console.warn('健康检查失败:', e);
    }
}

async function loadTagGroups() {
    try {
        const resp = await fetch(`${API_BASE_URL}/api/tags`);
        const data = await resp.json();
        renderTagGroups(data.tagGroups || []);
    } catch (e) { console.warn('标签加载失败:', e); }
}

function renderTagGroups(tagGroups) {
    const container = $('tagGroupsContainer');
    if (!container) return;
    container.innerHTML = tagGroups.map(g => `
        <div class="tag-group">
            <div class="tag-group-header" onclick="toggleTagGroup(this)">
                <span class="arrow">▶</span> ${g.title}
            </div>
            <div class="tag-group-body collapsed">
                ${g.tags.map(t => `<button class="pill pill-tag" data-group="${g.group}" data-value="${t.value}" data-label="${t.label}" onclick="toggleTag(this)">${t.label}</button>`).join('')}
            </div>
        </div>
    `).join('');
}

function toggleTagGroup(header) {
    const body = header.nextElementSibling;
    if (!body) return;
    body.classList.toggle('collapsed', !body.classList.contains('collapsed'));
    header.classList.toggle('open', body.classList.contains('collapsed') === false);
}

function toggleTag(btn) {
    const { group, value, label } = btn.dataset;
    const idx = selectedTags.findIndex(t => t.value === value && t.group === group);
    if (idx >= 0) { selectedTags.splice(idx, 1); btn.classList.remove('active'); }
    else { selectedTags.push({ group, value, label }); btn.classList.add('active'); }
}

// 示例按钮
document.querySelectorAll('.pill-ghost[data-input]').forEach(btn => {
    btn.addEventListener('click', () => { const el = $('userInput'); if (el) el.value = btn.dataset.input; });
});

// ============================================================
// 映射表
// ============================================================
const SCENE_LABELS = { date:'约会', family:'家庭聚餐', friends:'朋友聚会', business:'商务宴请', solo:'一人食', celebration:'庆祝', casual:'随便吃吃', late_night:'深夜' };
const ASPECT_LABELS = { taste:'口味', environment:'环境', service:'服务', value:'性价比', photo:'拍照出片', ingredient:'食材', consistency:'稳定性', novelty:'新奇度' };
const PHOTO_LABELS = { none:'不需要', nice_to_have:'有则更好', important:'重要', must:'必须' };
const RISK_LABELS = { very_low:'极低', low:'低', medium:'中等', high:'高' };

// ============================================================
// 主决策
// ============================================================
async function handleDecide() {
    const inputEl = $('userInput');
    const userInput = inputEl ? inputEl.value.trim() : '';
    if (!userInput && selectedTags.length === 0) { alert('请输入饭局需求或选择标签'); return; }

    safeStyle('loading', 'display', 'block');
    safeStyle('results', 'display', 'none');
    safeDisabled('decideBtn', true);

    let data = null, errorType = null, errorMsg = '';
    try {
        const resp = await fetch(`${API_BASE_URL}/api/decide`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ userInput, selectedTags: [...selectedTags] })
        });
        if (!resp.ok) { errorType = 'api'; errorMsg = `接口返回错误 ${resp.status}`; throw new Error(errorMsg); }
        data = await resp.json();
    } catch (err) {
        if (!errorType) { errorType = 'network'; errorMsg = '无法连接后端服务，请确认 uvicorn 已启动'; }
        alert(errorMsg + '（' + err.message + '）');
    } finally {
        safeStyle('loading', 'display', 'none');
        safeDisabled('decideBtn', false);
    }
    if (!data) return;

       // 保存决策状态，供重规划使用
    lastDecideState = {
        userInput: userInput,
        selectedTags: [...selectedTags],
        mealIntent: data.mealIntent || null,
        decisionStyle: data.decisionStyleApplied?.style || null,
        decisionResult: data,
    };

    try { renderResults(data); }
    catch (err) {
        console.error('渲染失败:', err);
        alert('接口已返回，但页面渲染失败，请查看控制台（F12）');
        safeText('rawJson', JSON.stringify(data, null, 2));
        safeStyle('results', 'display', 'block');
    }

    // 显示重规划模块
    safeStyle('replanSection', 'display', 'block');
    safeStyle('replanResults', 'display', 'none');
}

function clearAll() {
    const el = $('userInput'); if (el) el.value = '';
    selectedTags.length = 0;
    document.querySelectorAll('.pill-tag').forEach(b => b.classList.remove('active'));
    safeStyle('results', 'display', 'none');
    safeStyle('replanSection', 'display', 'none');
    safeStyle('replanResults', 'display', 'none');
    clearReplan();
}

// ============================================================
// 渲染结果 — 行动决策版
// ============================================================
function renderResults(data) {
    safeStyle('results', 'display', 'block');

    // 1. 帮你拍板
    renderFinalDecision(data);
    renderConstraintSatisfaction(data.constraintSatisfaction);

    // 2. AI 理解了什么
    renderMealIntent(data.mealIntent);
    renderAIUnderstandingBadge(data);

    // 3. 值不值得等
    renderWaitWorthAdvice(data);

    // 4. 为什么选它
    renderEvidenceCards(data);

    // 5. 点什么不踩雷
    renderDishAdvice(data.dishAdvice);

    // 6. 不行就换这家
    renderPlanB(data.planB);

    // 6.5 今晚路线
    renderDecisionRoute(data);

    // 6.6 接下来怎么做
    renderActionTimeline(data);

    // 7. 饭局决策榜 + 折叠的平台榜对照
    renderRankings(data.platformRanking, data.decisionRanking);

    // 8. 如果偏好变了（默认折叠）
    renderCounterfactual(data.counterfactualExplanations);

    // 9. 多人怎么折中
    renderGroupCompromise(data);

    // 9.5 大家各自让了什么
    renderGroupFairnessLedger(data);

    // 10. 高级解释（默认折叠）
    renderWeightProfile(data);
    renderReview(data.decisionReview);
    renderAgentTrace(data.agentTrace);
    renderLLMStatus(data);
    safeText('dataDisclaimer', data.dataDisclaimer || '本 demo 使用合成数据，仅用于产品逻辑验证，不代表真实消费建议。');
    safeText('rawJson', JSON.stringify(data, null, 2));

    const el = $('results');
    if (el) el.scrollIntoView({ behavior: 'smooth' });
}

// ---- 帮你拍板 ----
function renderFinalDecision(data) {
    const el = $('finalDecision');
    if (!el) return;

    const fd = data.finalDecision;
    const rec = data.topRecommendation;

    if (fd && fd.pick) {
        // 优先使用 finalDecision 字段
        const name = fd.pick.restaurantName || '—';
        const decision = fd.decision || `如果你不想继续纠结，直接选「${name}」就行。`;
        const finalText = data.finalDecisionText || buildFinalDecisionText(data);
        const whyThisOne = fd.whyThisOne || [];
        const tradeOffs = fd.tradeOffs || [];

        el.innerHTML = `
            <div class="decision-name">${name}</div>
            ${finalText ? `<div class="final-decision-text">${finalText}</div>` : ''}
            <div class="decision-action">${decision}</div>
            ${whyThisOne.length > 0 ? `
                <div class="decision-tradeoff">
                    <div class="tradeoff-gains">
                        <h4>✅ 为什么选它</h4>
                        <ul>${whyThisOne.map(g => `<li>${g}</li>`).join('')}</ul>
                    </div>
                    ${tradeOffs.length > 0 ? `
                        <div class="tradeoff-costs">
                            <h4>⚠️ 但要接受</h4>
                            <ul>${tradeOffs.map(c => `<li>${c}</li>`).join('')}</ul>
                        </div>
                    ` : ''}
                </div>
            ` : ''}
        `;
    } else if (rec) {
        // 降级到 topRecommendation
        const name = rec.restaurantName || '—';
        const gains = (rec.recommendationReasons || []).slice(0, 3);
        const costs = (rec.riskWarnings || []).slice(0, 2);

        el.innerHTML = `
            <div class="decision-name">${name}</div>
            ${rec.oneLiner ? `<div class="decision-one-liner">${rec.oneLiner}</div>` : ''}
            <div class="decision-action">如果你不想继续纠结，现在就选这家。</div>
            ${gains.length > 0 ? `
                <div class="decision-tradeoff">
                    <div class="tradeoff-gains">
                        <h4>✅ 你换来了</h4>
                        <ul>${gains.map(g => `<li>${g}</li>`).join('')}</ul>
                    </div>
                    ${costs.length > 0 ? `
                        <div class="tradeoff-costs">
                            <h4>⚠️ 但要接受</h4>
                            <ul>${costs.map(c => `<li>${c}</li>`).join('')}</ul>
                        </div>
                    ` : ''}
                </div>
            ` : ''}
        `;
    } else {
        el.innerHTML = '<p class="cf-empty">暂无推荐</p>';
    }
}

function buildFinalDecisionText(data) {
    const fd = data.finalDecision || {};
    const pick = fd.pick || {};
    const name = pick.restaurantName || data.topRecommendation?.restaurantName || '';
    if (!name) return '';
    const parts = [`去「${name}」吧。`];
    const why = (fd.whyThisOne || []).find(Boolean);
    if (why) parts.push(ensureSentence(why));
    const trade = (fd.tradeOffs || []).find(Boolean);
    if (trade) parts.push(`这次要接受的是：${stripPeriod(trade)}。`);
    const wait = data.waitWorthAdvice || {};
    if (typeof wait.maxSuggestedWaitMinutes === 'number' && wait.maxSuggestedWaitMinutes > 0) {
        parts.push(`最多建议等 ${wait.maxSuggestedWaitMinutes} 分钟。`);
    }
    const planBName = data.planB?.restaurant?.name || '';
    if (planBName) {
        const trigger = wait.switchToPlanBIf || (fd.whenToSwitchToPlanB || []).find(Boolean) || '首选现场条件不合适';
        parts.push(`如果${stripPeriod(trigger)}，直接换「${planBName}」。`);
    }
    return parts.join('');
}

function stripPeriod(text) {
    return String(text || '').trim().replace(/[。.!！]+$/g, '');
}

function ensureSentence(text) {
    const value = String(text || '').trim();
    if (!value) return '';
    return /[。.!！]$/.test(value) ? value : `${value}。`;
}

function renderConstraintSatisfaction(satisfaction) {
    const section = $('constraintSatisfactionSection');
    const el = $('constraintSatisfaction');
    if (!section || !el) return;
    if (!satisfaction) {
        section.style.display = 'none';
        return;
    }
    const satisfied = satisfaction.satisfied || [];
    const violated = satisfaction.violated || [];
    const warnings = satisfaction.warnings || [];
    const summary = satisfaction.summary || '';
    if (!summary && satisfied.length === 0 && violated.length === 0 && warnings.length === 0) {
        section.style.display = 'none';
        return;
    }
    section.style.display = 'block';
    const renderItems = (items) => (items || []).slice(0, 4).map(item => {
        if (typeof item === 'string') return `<li>${item}</li>`;
        return `<li>${item.description || item.reason || item.type || JSON.stringify(item)}</li>`;
    }).join('');
    el.innerHTML = `
        ${summary ? `<div class="constraint-summary">${summary}</div>` : ''}
        <div class="constraint-grid">
            ${satisfied.length ? `<div class="constraint-box ok"><h4>守住了</h4><ul>${renderItems(satisfied)}</ul></div>` : ''}
            ${warnings.length ? `<div class="constraint-box warn"><h4>要留意</h4><ul>${renderItems(warnings)}</ul></div>` : ''}
            ${violated.length ? `<div class="constraint-box bad"><h4>没完全满足</h4><ul>${renderItems(violated)}</ul></div>` : ''}
        </div>
    `;
}

// ---- AI 理解了什么 ----
function renderMealIntent(intent) {
    const el = $('mealIntent');
    if (!el) return;
    if (!intent) { el.innerHTML = '<p class="cf-empty">暂无画像数据</p>'; return; }

    const items = [
        { label: '场景', value: SCENE_LABELS[intent.scene] || intent.scene || '—' },
        { label: '预算', value: intent.budgetMax != null ? `${intent.budgetMax} 元/人` : '没提' },
        { label: '人数', value: intent.partySize ? `${intent.partySize} 人` : '—' },
        { label: '菜系', value: (intent.cuisinePreference || []).join('、') || '不限' },
        { label: '最在意', value: (intent.priorityAspects || []).map(a => ASPECT_LABELS[a] || a).join('、') || '—' },
        { label: '不想遇到', value: (intent.avoidRisks || []).join('、') || '无' },
        { label: '饮食限制', value: (intent.dietConstraints || []).join('、') || '无' },
        { label: '拍照', value: PHOTO_LABELS[intent.photoNeed] || intent.photoNeed || '—' },
        { label: '最多等', value: intent.waitToleranceMinutes != null ? `${intent.waitToleranceMinutes} 分钟` : '没提' },
        { label: '距离', value: intent.distanceToleranceMinutes != null ? `${intent.distanceToleranceMinutes} 分钟内` : '没提' },
    ];
    if (intent.toleratedWeaknesses && intent.toleratedWeaknesses.length > 0)
        items.push({ label: '能将就', value: intent.toleratedWeaknesses.join('、') });
    if (intent.conflictPoints && intent.conflictPoints.length > 0)
        items.push({ label: '矛盾点', value: intent.conflictPoints.join('；') });
    if (intent.wantsLocal)
        items.push({ label: '偏好', value: '本地人常去' });

    el.innerHTML = items.map(it => `
        <div class="intent-item"><div class="label">${it.label}</div><div class="value">${it.value}</div></div>
    `).join('');
}

// ---- 为什么选它 ----
function renderEvidenceCards(data) {
    const el = $('evidenceCards');
    if (!el) return;

    // 优先使用 evidenceCards 字段
    const ec = data.evidenceCards;
    if (ec) {
        let html = '';
        const recEvidence = ec.recommendationEvidence || [];
        const riskEvidence = ec.riskEvidence || [];
        const waitEvidence = ec.waitingEvidence || [];
        const budgetEvidence = ec.budgetEvidence || [];

        if (recEvidence.length > 0) {
            html += `<div class="evidence-card evidence-pro">
                <h4>✅ 选它的理由</h4>
                <ul>${recEvidence.map(r => `<li>${r}</li>`).join('')}</ul>
            </div>`;
        }
        if (riskEvidence.length > 0) {
            html += `<div class="evidence-card evidence-con">
                <h4>⚠️ 要注意的</h4>
                <ul>${riskEvidence.map(w => `<li>${w}</li>`).join('')}</ul>
            </div>`;
        }
        if (waitEvidence.length > 0) {
            html += `<div class="evidence-card evidence-trend">
                <h4>⏳ 等位情况</h4>
                <ul>${waitEvidence.map(w => `<li>${w}</li>`).join('')}</ul>
            </div>`;
        }
        if (budgetEvidence.length > 0) {
            html += `<div class="evidence-card evidence-logic">
                <h4>💰 预算情况</h4>
                <ul>${budgetEvidence.map(b => `<li>${b}</li>`).join('')}</ul>
            </div>`;
        }
        el.innerHTML = html || '<p class="cf-empty">暂无证据</p>';
        return;
    }

    // 降级到 topRecommendation
    const rec = data.topRecommendation;
    if (!rec) { el.innerHTML = '<p class="cf-empty">暂无证据</p>'; return; }

    const reasons = rec.recommendationReasons || [];
    const warnings = rec.riskWarnings || [];
    const trend = rec.recentTrendSummary || '';
    const wp = data.weightProfile || {};
    const explanations = (wp.explanations || []).slice(0, 3).map(e => {
        const icon = e.direction === 'boost' ? '⬆️' : '⬇️';
        return `${icon} ${e.reason || ''}`;
    });

    let html = '';
    if (reasons.length > 0) {
        html += `<div class="evidence-card evidence-pro">
            <h4>✅ 选它的理由</h4>
            <ul>${reasons.map(r => `<li>${r}</li>`).join('')}</ul>
        </div>`;
    }
    if (warnings.length > 0) {
        html += `<div class="evidence-card evidence-con">
            <h4>⚠️ 要注意的</h4>
            <ul>${warnings.map(w => `<li>${w}</li>`).join('')}</ul>
        </div>`;
    }
    if (explanations.length > 0) {
        html += `<div class="evidence-card evidence-logic">
            <h4>为什么这么排</h4>
            <ul>${explanations.map(e => `<li>${e}</li>`).join('')}</ul>
        </div>`;
    }
    if (trend) {
        html += `<div class="evidence-card evidence-trend">
            <h4>最近怎么样</h4>
            <p>${trend}</p>
        </div>`;
    }
    el.innerHTML = html || '<p class="cf-empty">暂无证据</p>';
}

// ---- 值不值得等 ----
function renderWaitWorthAdvice(data) {
    const section = $('waitWorthSection');
    const el = $('waitWorthAdvice');
    if (!section || !el) return;

    // 优先使用 waitWorthAdvice 字段
    const wwa = data.waitWorthAdvice;
    if (wwa) {
        section.style.display = 'block';
        const worthIcon = wwa.worthWaiting ? '✅' : '❌';
        const maxWait = wwa.maxSuggestedWaitMinutes != null ? `建议最多等 ${wwa.maxSuggestedWaitMinutes} 分钟` : '';
        const strategy = data.waitStrategyAdvice || {};
        el.innerHTML = `
            <div class="wait-advice">
                <span class="wait-verdict">${worthIcon} ${wwa.worthWaiting ? '值得等' : '不值得等'}</span>
                ${maxWait ? `<span class="wait-max">${maxWait}</span>` : ''}
            </div>
            ${wwa.reason ? `<div class="wait-reason">${wwa.reason}</div>` : ''}
            ${wwa.switchToPlanBIf ? `<div class="wait-switch">🔄 ${wwa.switchToPlanBIf}</div>` : ''}
            ${strategy.action ? `<div class="wait-strategy">${strategy.action}</div>` : ''}
            ${strategy.dataNote ? `<div class="data-note">${strategy.dataNote}</div>` : ''}
        `;
        return;
    }

    // 降级到旧逻辑
    const intent = data.mealIntent || {};
    const rec = data.topRecommendation || {};
    const waitTol = intent.waitToleranceMinutes;
    const rest = rec.restaurant || {};

    if (waitTol == null && !rest.estimatedWaitMinutes) {
        section.style.display = 'none';
        return;
    }

    section.style.display = 'block';
    const waitEst = rest.estimatedWaitMinutes || rest.waitTimeMinutes;
    let advice = '';

    if (waitTol != null && waitTol <= 15) {
        advice = `你说了最多等 ${waitTol} 分钟。`;
        if (waitEst && waitEst > waitTol) { advice += `这家估计要等 ${waitEst} 分钟，可能超了。`; }
        else { advice += `这家等位时间应该在你的范围内。`; }
    } else if (waitTol != null) {
        advice = `你能等 ${waitTol} 分钟。`;
        if (waitEst && waitEst > waitTol) { advice += `这家估计要等 ${waitEst} 分钟，可能有点久。`; }
        else { advice += `这家等位时间可以接受。`; }
    } else {
        advice = `你没提等位要求。`;
        if (waitEst) { advice += `这家估计要等 ${waitEst} 分钟。`; }
        else { advice += `这家通常不用等太久。`; }
    }

    const downgraded = data.downgradedHighScoreShops || [];
    const waitRisks = downgraded
        .filter(d => (d.downgradeReasons || []).some(r => (r.description || '').includes('等位') || (r.description || '').includes('排队')))
        .map(d => `${d.restaurant?.name || '?'}：等位风险较高`)
        .slice(0, 2);

    el.innerHTML = `
        <div class="wait-advice">${advice}</div>
        ${waitRisks.length > 0 ? `<div class="wait-warnings"><h4>等位风险提醒</h4><ul>${waitRisks.map(w => `<li>⚠️ ${w}</li>`).join('')}</ul></div>` : ''}
    `;
}

// ---- 点什么不踩雷 ----
function renderDishAdvice(advice) {
    const el = $('dishAdvice');
    if (!el) return;
    if (!advice) { el.innerHTML = '<p class="cf-empty">暂无建议</p>'; return; }

    const recDishes = (advice.recommendedDishes || []).map(d =>
        `<div class="dish-item rec-dish"><span class="dish-name">${d.name || '?'}</span> <span class="dish-price">${d.referencePrice || '?'}元</span>${d.reason ? `<div class="dish-reason">${d.reason}</div>` : ''}</div>`
    ).join('');
    const riskyDishes = (advice.riskyDishes || []).map(d =>
        `<div class="dish-item risk-dish"><span class="dish-name">${d.name || '?'}</span> <span class="dish-price">${d.referencePrice || '?'}元</span>${d.reason ? `<div class="dish-reason">${d.reason}</div>` : ''}</div>`
    ).join('');

    let dietHtml = '';
    if (advice.dietWarnings && advice.dietWarnings.length > 0) {
        dietHtml = `<div class="diet-warnings"><h4>⚠️ 饮食提醒</h4>${advice.dietWarnings.map(w => `<div class="diet-warning-item">${w}</div>`).join('')}</div>`;
    }
    let stratHtml = '';
    if (advice.orderingStrategy) {
        stratHtml = `<div class="ordering-strategy"><h4>📋 点菜策略</h4><p>${advice.orderingStrategy}</p></div>`;
    }
    let pkgHtml = '';
    if (advice.recommendedPackage) {
        const pkg = advice.recommendedPackage;
        pkgHtml = `<div class="package-box"><h4>📦 套餐：${pkg.name || '?'}（${pkg.price || '?'}元）</h4><p>${pkg.reason || ''}</p></div>`;
    }
    let comboHtml = '';
    if (advice.budgetCombo) {
        const combo = advice.budgetCombo;
        comboHtml = `<div class="combo-box"><h4>💰 预算组合：${(combo.dishes || []).join(' + ')} = ${combo.totalPrice || '?'}元</h4><p>${combo.comment || ''}</p></div>`;
    }

    el.innerHTML = `
        <div class="dish-grid">
            <div class="dish-col recommend"><h4>✅ 放心点</h4>${recDishes || '<p class="cf-empty">暂无</p>'}</div>
            <div class="dish-col risky"><h4>❌ 慎重点</h4>${riskyDishes || '<p class="cf-empty">暂无</p>'}</div>
        </div>
        ${dietHtml}${stratHtml}${pkgHtml}${comboHtml}
    `;
}

// ---- AI 理解了什么 - 参与标识 ----
function renderAIUnderstandingBadge(data) {
    const el = $('aiUnderstandingBadge');
    if (!el) return;
    const llmUsedFor = data.llmUsedFor || [];
    if (llmUsedFor.includes('intent_parsing')) {
        el.innerHTML = '<span class="ai-participated">✨ AI 已参与需求理解</span>';
        el.style.display = 'block';
    } else {
        el.style.display = 'none';
    }
}

// ---- 高级解释 - 权重概况 ----
function renderWeightProfile(data) {
    const el = $('weightProfile');
    if (!el) return;
    const wp = data.weightProfile || {};
    const explanations = (wp.explanations || []).map(e => {
        const icon = e.direction === 'boost' ? '⬆️' : e.direction === 'reduce' ? '⬇️' : '➡️';
        return `${icon} ${e.reason || ''}（${(e.affected_weights || []).join('、')}）`;
    });
    const dsa = data.decisionStyleApplied || {};
    let html = '';
    if (dsa.label && dsa.style !== 'balanced') {
        html += `<h4>决策风格：${dsa.label}</h4>`;
        if (dsa.weightAdjustments && dsa.weightAdjustments.length > 0) {
            html += `<ul>${dsa.weightAdjustments.map(a => `<li>${a}</li>`).join('')}</ul>`;
        }
    }
    if (data.whyRankingChanged) {
        html += `<h4>排序为什么不一样</h4><p>${data.whyRankingChanged}</p>`;
    }
    if (data.downgradedHighScoreShops && data.downgradedHighScoreShops.length > 0) {
        html += `<h4>平台高分 ≠ 适合你</h4>`;
        html += data.downgradedHighScoreShops.map(d => {
            const r = d.restaurant || {};
            const reasons = (d.downgradeReasons || []).map(re => `<div class="downgrade-reason">${re.description || ''}</div>`).join('');
            return `<div class="downgrade-item"><div class="shop-name">📉 ${r.name || '?'}（平台 ${r.platformRating || '?'} 分，但不太适合这顿饭）</div>${reasons}</div>`;
        }).join('');
    }
    if (explanations.length > 0) {
        html += `<h4>调权说明</h4><ul>${explanations.map(e => `<li>${e}</li>`).join('')}</ul>`;
    }
    el.innerHTML = html || '<p class="cf-empty">暂无高级解释</p>';
}

// ---- 不行就换这家 ----
function renderPlanB(planB) {
    const section = $('planBSection');
    const el = $('planB');
    if (!section) return;
    if (!planB || !planB.restaurant) { section.style.display = 'none'; return; }
    section.style.display = 'block';
    if (!el) return;
    const r = planB.restaurant;
    const triggers = (planB.triggerConditions || []).map(t => `<li>${t}</li>`).join('');
    const guarantees = (planB.constraintGuarantees || []).map(g => `<li>✅ ${g}</li>`).join('');
    el.innerHTML = `
        <div class="planb-card">
            <div class="planb-name">🏠 ${r.name || '?'}（${r.cuisine || ''}，人均${r.avgPrice || '?'}元）</div>
            <div class="planb-triggers"><h4>什么情况下换这家</h4><ul>${triggers || '<li>首选店等位超时</li>'}</ul></div>
            ${guarantees ? `<div class="planb-guarantees"><h4>换这家至少保底</h4><ul>${guarantees}</ul></div>` : ''}
            ${planB.tradeOffSummary ? `<div class="planb-tradeoff">⚖️ ${planB.tradeOffSummary}</div>` : ''}
        </div>
    `;
}

// ---- 如果偏好变了 ----
function renderCounterfactual(cfs) {
    const el = $('counterfactualExplanations');
    if (!el) return;
    if (!cfs || cfs.length === 0) {
        el.innerHTML = '<p class="cf-empty">当前接口暂未返回反事实解释。</p>';
        return;
    }

    el.innerHTML = cfs.map(cf => {
        const before = cf.topRestaurantBefore || {};
        const after = cf.topRestaurantAfter || {};
        const changed = cf.rankingChanged;
        const top3 = (cf.top3After || []).map((t, i) => `${i + 1}. ${t.name || t.id || '—'}`).join('、');

        return `<div class="cf-card">
            <div class="cf-scenario">${cf.scenario || '—'}</div>
            <div class="cf-row">
                <div class="cf-before">之前选：${before.name || '—'}</div>
                <div class="cf-after">之后选：${after.name || '—'}</div>
            </div>
            <span class="cf-changed ${changed ? 'yes' : 'no'}">${changed ? '会换店' : '不用换'}</span>
            ${cf.summary ? `<div class="cf-summary">${cf.summary}</div>` : ''}
            ${cf.keyReason ? `<div class="cf-key-reason">${cf.keyReason}</div>` : ''}
            ${top3 ? `<div class="cf-top3">变化后前 3：${top3}</div>` : ''}
        </div>`;
    }).join('');
}

// ---- 多人怎么折中 ----
function renderGroupCompromise(data) {
    const section = $('groupCompromiseSection');
    const el = $('groupCompromise');
    if (!section || !el) return;

    // 优先使用 groupCompromise 字段
    const gc = data.groupCompromise;
    if (gc && gc.enabled) {
        section.style.display = 'block';
        let html = '';
        const common = gc.commonConstraints || [];
        const conflicts = gc.conflicts || [];
        const strategy = gc.strategy || '';
        const whoCompromise = gc.whoMayCompromise || [];

        if (common.length > 0) {
            html += `<div class="compromise-common">
                <h4>✅ 共同约束</h4>
                <ul>${common.map(c => `<li>${c}</li>`).join('')}</ul>
            </div>`;
        }
        if (conflicts.length > 0) {
            html += `<div class="compromise-conflicts">
                <h4>⚡ 冲突点</h4>
                <ul>${conflicts.map(c => `<li>${c}</li>`).join('')}</ul>
            </div>`;
        }
        if (strategy) {
            html += `<div class="compromise-strategy">
                <h4>🤝 折中策略</h4>
                <p>${strategy}</p>
            </div>`;
        }
        if (whoCompromise.length > 0) {
            html += `<div class="compromise-who">
                <h4>🙃 可能需要妥协</h4>
                <ul>${whoCompromise.map(w => `<li>${w}</li>`).join('')}</ul>
            </div>`;
        }
        el.innerHTML = html || '<p class="cf-empty">暂无折中建议</p>';
        return;
    }

    // 降级到旧逻辑
    const intent = data.mealIntent || {};
    const conflicts = intent.conflictPoints || [];
    const partySize = intent.partySize || 2;

    if (partySize < 3 && conflicts.length === 0) {
        section.style.display = 'none';
        return;
    }

    section.style.display = 'block';
    let html = '';
    if (conflicts.length > 0) {
        html += `<div class="compromise-conflicts">
            <h4>⚡ 冲突点</h4>
            <ul>${conflicts.map(c => `<li>${c}</li>`).join('')}</ul>
        </div>`;
    }
    const rec = data.topRecommendation || {};
    const reasons = rec.recommendationReasons || [];
    const warnings = rec.riskWarnings || [];
    if (partySize >= 3) {
        html += `<div class="compromise-explain">
            <p>${partySize} 个人吃饭，很难面面俱到。当前推荐是在各种需求之间取了折中：</p>
            <ul>
                ${reasons.slice(0, 2).map(r => `<li>✅ 满足了：${r}</li>`).join('')}
                ${warnings.slice(0, 2).map(w => `<li>⚠️ 妥协了：${w}</li>`).join('')}
            </ul>
        </div>`;
    }
    const planB = data.planB;
    if (planB && planB.restaurant) {
        html += `<div class="compromise-alt">
            <p>如果有人实在不满意，备选是 <strong>${planB.restaurant.name || '?'}</strong>。</p>
        </div>`;
    }
    el.innerHTML = html || '<p class="cf-empty">暂无折中建议</p>';
}

// ---- 今晚路线 ----
function renderDecisionRoute(data) {
    const section = $('decisionRouteSection');
    const el = $('decisionRoute');
    if (!section || !el) return;

    const dr = data.decisionRoute;
    if (!dr || !dr.primary || !dr.primary.restaurantName) {
        section.style.display = 'none';
        return;
    }
    section.style.display = 'block';

    const primary = dr.primary;
    const fallbacks = dr.fallbacks || [];
    const summary = dr.routeSummary || '';
    const fallbackName = (rest) => rest.restaurantName || rest.name || rest.displayName || '暂无第三备选';
    const fallbackText = (value, fallback) => {
        if (value == null) return fallback;
        if (typeof value === 'string') return value || fallback;
        if (typeof value === 'object') return value.description || value.reason || value.message || fallback;
        return String(value);
    };

    let html = `
        <div class="route-primary">
            <div class="route-level-badge route-a">A 首选</div>
            <div class="route-name">${primary.restaurantName || '—'}</div>
            <div class="route-reason">${primary.reason || ''}</div>
        </div>
    `;

    fallbacks.forEach(fb => {
        const levelClass = fb.level === 'B' ? 'route-b' : 'route-c';
        const rest = fb.restaurant || {};
        const name = fallbackName(rest);
        const trigger = fallbackText(fb.trigger, fb.level === 'C' ? 'B 也不可用时' : '首选不可用');
        const tradeOff = fallbackText(fb.tradeOff, fb.level === 'C' ? '暂无更稳妥的第三选择' : '');
        const bestFor = fallbackText(fb.bestFor, fb.level === 'C' ? '暂无第三备选' : '');
        html += `
            <div class="route-arrow">↓ 如果 ${trigger}</div>
            <div class="route-fallback">
                <div class="route-level-badge ${levelClass}">${fb.level} 备选</div>
                <div class="route-name">${name}</div>
                <div class="route-tradeoff">⚖️ ${tradeOff}</div>
                <div class="route-bestfor">🎯 ${bestFor}</div>
            </div>
        `;
    });

    if (!fallbacks.some(fb => fb.level === 'C')) {
        html += `<div class="route-empty-c">暂无更稳妥的第三选择</div>`;
    }

    if (summary) {
        html += `<div class="route-summary">${summary}</div>`;
    }
    if (dr.dataNote) {
        html += `<div class="data-note">${dr.dataNote}</div>`;
    }

    el.innerHTML = html;
}

// ---- 接下来怎么做 ----
function renderActionTimeline(data) {
    const section = $('actionTimelineSection');
    const el = $('actionTimeline');
    if (!section || !el) return;

    const at = data.actionTimeline;
    if (!at || !at.steps || at.steps.length === 0) {
        section.style.display = 'none';
        return;
    }
    section.style.display = 'block';

    const steps = at.steps;
    const summary = at.summary || '';
    const cta = at.cta || '';

    let html = '';
    if (summary) {
        html += `<div class="timeline-summary">${summary}</div>`;
    }

    html += '<div class="timeline-steps">';
    steps.forEach((step, i) => {
        const isLast = i === steps.length - 1;
        const offsetText = step.timeOffsetMinutes > 0 ? `约 ${step.timeOffsetMinutes} 分钟后` : '现在';
        html += `
            <div class="timeline-step">
                <div class="timeline-dot ${isLast ? 'last' : ''}"></div>
                ${!isLast ? '<div class="timeline-line"></div>' : ''}
                <div class="timeline-content">
                    <div class="timeline-label">${step.label || ''}</div>
                    <div class="timeline-offset">${offsetText}</div>
                    <div class="timeline-action">${step.action || ''}</div>
                    ${step.target ? `<div class="timeline-target">→ ${step.target}</div>` : ''}
                </div>
            </div>
        `;
    });
    html += '</div>';

    if (cta) {
        html += `<div class="timeline-cta">💡 ${cta}</div>`;
    }
    if (at.dataNote) {
        html += `<div class="data-note">${at.dataNote}</div>`;
    }

    el.innerHTML = html;
}

// ---- 大家各自让了什么 ----
function renderGroupFairnessLedger(data) {
    const section = $('groupFairnessSection');
    const el = $('groupFairnessLedger');
    if (!section || !el) return;

    const gfl = data.groupFairnessLedger;
    if (!gfl || !gfl.enabled) {
        section.style.display = 'none';
        return;
    }
    section.style.display = 'block';

    const stakeholders = gfl.stakeholders || [];
    const summary = gfl.summary || '';
    const fairnessNote = gfl.fairnessNote || '';

    let html = '';
    if (summary) {
        html += `<div class="fairness-summary">${summary}</div>`;
    }

    stakeholders.forEach(sh => {
        const impactClass = `impact-${sh.impactLevel || 'low'}`;
        const impactLabel = { low: '轻微', medium: '中等', high: '明显' }[sh.impactLevel] || sh.impactLevel;
        const protectedNeeds = (sh.protectedNeeds || []).map(n => `<li>✅ ${n}</li>`).join('');
        const compromises = (sh.compromises || []).map(c => `<li>⚠️ ${c}</li>`).join('');

        html += `
            <div class="stakeholder-card">
                <div class="stakeholder-header">
                    <span class="stakeholder-role">${sh.role || '—'}</span>
                    <span class="stakeholder-impact ${impactClass}">${impactLabel}妥协</span>
                </div>
                ${protectedNeeds ? `
                    <div class="stakeholder-protected">
                        <h5>保障了</h5>
                        <ul>${protectedNeeds}</ul>
                    </div>
                ` : ''}
                ${compromises ? `
                    <div class="stakeholder-compromises">
                        <h5>让步了</h5>
                        <ul>${compromises}</ul>
                    </div>
                ` : ''}
                ${sh.explanation ? `<div class="stakeholder-explanation">${sh.explanation}</div>` : ''}
            </div>
        `;
    });

    if (fairnessNote) {
        html += `<div class="fairness-note">🤝 ${fairnessNote}</div>`;
    }

    el.innerHTML = html || '<p class="cf-empty">暂无妥协账本</p>';
}

// ---- 双榜对比 ----
function renderRankings(platformRanking, decisionRanking) {
    renderRankList('decisionRanking', decisionRanking || [], 'decision');
    renderRankList('platformRanking', platformRanking || [], 'platform');
    renderRankingContrast(platformRanking || [], decisionRanking || []);
}

function renderRankingContrast(platformRanking, decisionRanking) {
    const el = $('rankingContrast');
    if (!el) return;
    const platformTop = platformRanking[0]?.restaurant || {};
    const decisionTop = decisionRanking[0]?.restaurant || {};
    if (!platformTop.name && !decisionTop.name) {
        el.innerHTML = '<p class="cf-empty">暂无对照信息</p>';
        return;
    }
    const same = platformTop.id && platformTop.id === decisionTop.id;
    const hardScope = lastDecideState.decisionResult?.candidateSetScope?.scopeDescription || '';
    el.innerHTML = `
        <div class="ranking-contrast-copy">
            <p><strong>评分榜第一：</strong>${platformTop.name || '—'}${platformTop.cuisine ? `（${platformTop.cuisine}）` : ''}</p>
            <p><strong>本次拍板：</strong>${decisionTop.name || '—'}${decisionTop.cuisine ? `（${decisionTop.cuisine}）` : ''}</p>
            <p>${same ? '这次饭局榜和评分榜首选一致。' : '评分最高不等于这顿饭最适合：饭局榜会先守住本次硬约束，再比较味道、等待、预算和风险。'}</p>
            ${hardScope ? `<p class="data-note">${hardScope}</p>` : ''}
        </div>
    `;
}

function renderRankList(elId, ranking, type) {
    const el = $(elId);
    if (!el) return;
    if (!ranking || ranking.length === 0) { el.innerHTML = '<p class="cf-empty">暂无排名数据</p>'; return; }

    el.innerHTML = ranking.map(r => {
        const rest = r.restaurant || {};
        const isTop = r.rank === 1;
        const score = type === 'platform'
            ? (rest.platformRating || 0).toFixed(1)
            : (r.score != null ? (typeof r.score === 'number' ? r.score.toFixed(1) : r.score) : '—');
        const boosts = (r.boostReasons || []).slice(0, 2).map(b => `<span class="rank-tag boost">${b.description || b}</span>`).join('');
        const penalties = (r.penaltyReasons || []).slice(0, 2).map(p => `<span class="rank-tag penalty">${p.description || p}</span>`).join('');
        const dist = rest.distanceMinutes != null ? `${rest.distanceMinutes}分钟` : (rest.area || '');
        return `<div class="rank-card">
            <div class="rank-num ${isTop ? 'gold' : ''}">#${r.rank || '?'}</div>
            <div class="rank-info">
                <div class="rank-name">${rest.name || '—'}</div>
                <div class="rank-meta">${rest.cuisine || ''} · 人均${rest.avgPrice || '?'}元 · ${dist}</div>
                ${boosts}${penalties}
            </div>
            <div class="rank-score">${score}</div>
        </div>`;
    }).join('');
}

// ---- 决策复核 ----
function renderReview(review) {
    const el = $('decisionReview');
    if (!el) return;
    if (!review) { el.innerHTML = '<p class="cf-empty">暂无复核数据</p>'; return; }
    const checks = (review.checks || []).map(c =>
        `<div class="review-item ${c.passed ? 'passed' : 'failed'}">
            <span class="review-icon">${c.passed ? '✅' : '❌'}</span>
            <div class="review-detail"><span class="check-name">${c.name || ''}</span>：${c.detail || ''}</div>
        </div>`
    ).join('');
    const suggestions = (review.suggestions || []).map(s => `<div class="review-suggestion">💡 ${s}</div>`).join('');
    el.innerHTML = checks + suggestions;
}

// ---- Agent Trace ----
function renderAgentTrace(trace) {
    const el = $('agentTrace');
    if (!el) return;
    if (!trace || !trace.length) { el.innerHTML = '<p class="cf-empty">暂无执行记录</p>'; return; }
    el.innerHTML = trace.map((step, i) => {
        const tool = step.usedTool ? `<span class="trace-tool">[${step.usedTool}]</span> ` : '';
        const detail = step.detail || step.outputSummary || step.inputSummary || '';
        const duration = step.durationMs != null ? `${step.durationMs}ms` : '';
        const fallback = step.fallback ? `<span class="trace-fallback">fallback</span>` : '';
        return `<div class="trace-step">
            <div class="trace-idx">${i + 1}</div>
            <div class="trace-info">${tool}${step.step || ''}${detail ? `<div class="trace-detail">${detail}</div>` : ''}</div>
            <div class="trace-meta">${duration} ${fallback}</div>
        </div>`;
    }).join('');
}

// ---- AI 模式 ----
function renderLLMStatus(data) {
    const el = $('llmStatus');
    if (!el) return;
    if (!data.llmUsed) {
        el.innerHTML = '<p class="llm-off">当前为规则模式，排序由可解释算法完成，不依赖 AI 黑盒。</p>';
        return;
    }
    const items = [
        { label: '模式', value: data.aiMode || '—' },
        { label: 'AI 参与了', value: (data.llmUsedFor || []).join('、') || '—' },
    ];
    if (data.timing) items.push({ label: '耗时', value: typeof data.timing === 'object' ? JSON.stringify(data.timing) : String(data.timing) });
    if (data.llmWarnings && data.llmWarnings.length > 0) items.push({ label: '注意', value: data.llmWarnings.join('；') });
    el.innerHTML = `<div class="llm-grid">${items.map(it => `<div class="llm-item"><div class="llm-label">${it.label}</div><div class="llm-value">${it.value}</div></div>`).join('')}</div>`;
}

// ============================================================
// 折叠切换
// ============================================================
function toggleSection(bodyId) {
    const body = $(bodyId);
    if (!body) return;
    const title = body.previousElementSibling;
    const icon = title ? title.querySelector('.toggle-icon') : null;
    const isOpen = body.style.display !== 'none';
    body.style.display = isOpen ? 'none' : 'block';
    if (icon) icon.textContent = isOpen ? '▶' : '▼';
}

// ============================================================
// 重规划 — 计划有变？我重新帮你判断
// ============================================================

// 重规划示例按钮
function initReplanExampleButtons() {
    document.querySelectorAll('.pill-replan[data-change]').forEach(btn => {
        btn.addEventListener('click', () => {
            const el = $('changeInput');
            if (el) el.value = btn.dataset.change;
        });
    });
}

// 清空重规划输入
function clearReplan() {
    const el = $('changeInput'); if (el) el.value = '';
    safeStyle('replanResults', 'display', 'none');
    safeStyle('replanLoading', 'display', 'none');
}

// 处理重规划
async function handleReplan() {
    const changeInputEl = $('changeInput');
    const changeInput = changeInputEl ? changeInputEl.value.trim() : '';
    if (!changeInput) { alert('请输入变化或追问内容'); return; }

    if (!lastDecideState.mealIntent && !lastDecideState.userInput) {
        alert('请先进行第一次决策，再使用追问功能');
        return;
    }

    safeStyle('replanLoading', 'display', 'flex');
    safeStyle('replanResults', 'display', 'none');
    safeDisabled('replanBtn', true);

    // 构造请求体
    const requestBody = {
        baseUserInput: lastDecideState.userInput,
        selectedTags: lastDecideState.selectedTags,
        changeInput: changeInput,
        baseMealIntent: lastDecideState.mealIntent,
        baseDecisionResult: lastDecideState.decisionResult,
    };
    if (lastDecideState.decisionStyle) {
        requestBody.decisionStyle = lastDecideState.decisionStyle;
    }

    let data = null, errorType = null, errorMsg = '';
    try {
        const resp = await fetch(`${API_BASE_URL}/api/replan`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(requestBody),
        });
        if (!resp.ok) { errorType = 'api'; errorMsg = `重规划接口返回错误 ${resp.status}`; throw new Error(errorMsg); }
        data = await resp.json();
    } catch (err) {
        if (!errorType) { errorType = 'network'; errorMsg = '无法连接后端服务，请确认 uvicorn 已启动'; }
        alert(errorMsg + '（' + err.message + '）');
    } finally {
        safeStyle('replanLoading', 'display', 'none');
        safeDisabled('replanBtn', false);
    }

    if (!data) return;
    try { renderReplanResults(data); }
    catch (err) {
        console.error('重规划渲染失败:', err);
        alert('重规划接口已返回，但页面渲染失败，请查看控制台（F12）');
        safeText('replanRawJson', JSON.stringify(data, null, 2));
        safeStyle('replanResults', 'display', 'block');
    }
}

// 渲染重规划结果
function renderReplanResults(data) {
    safeStyle('replanResults', 'display', 'block');

    const summary = data.replanSummary || {};
    const intentDelta = data.intentDelta || {};
    const decisionResult = data.decisionResult || {};
    const replanType = data.replanType || 'what_if';

    // ---- 1. 渲染摘要 ----
    renderReplanSummary(summary, replanType, intentDelta, data.event || {}, data.affectedTarget || {});

    // ---- 2. 渲染新的拍板 ----
    renderReplanFinalDecision(decisionResult);

    // ---- 3. 渲染新的 Plan B ----
    renderReplanPlanB(decisionResult.planB);

    // ---- 4. 渲染新的等位建议 ----
    renderReplanWaitAdvice(decisionResult);

    // ---- 5. 渲染新的点菜建议 ----
    renderReplanDishAdvice(decisionResult.dishAdvice);

    // ---- 6. 渲染意图变化 ----
    renderReplanIntentDelta(intentDelta, data.mergedMealIntent);

    // ---- 7. 渲染新的决策榜 ----
    renderReplanRanking(decisionResult.decisionRanking);

    // ---- 8. 原始 JSON ----
    safeStyle('replanRawJsonSection', 'display', 'block');
    safeText('replanRawJson', JSON.stringify(data, null, 2));

    // 滚动到 replan 结果
    const replanResults = $('replanResults');
    if (replanResults) replanResults.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

// ---- 重规划摘要 ----
function renderReplanSummary(summary, replanType, intentDelta, event, affectedTarget) {
    const el = $('replanSummary');
    if (!el) return;

    const rankingChanged = summary.rankingChanged || false;
    const beforePick = summary.beforePick || {};
    const afterPick = summary.afterPick || {};
    const whyChanged = summary.whyChanged || [];
    const whyOriginalPickChanged = summary.whyOriginalPickChanged || '';
    const whyNewPickWins = summary.whyNewPickWins || '';
    const tradeOff = summary.tradeOff || '';
    const addedHardConstraints = summary.addedHardConstraints || [];
    const actionAdvice = summary.actionAdvice || '';
    const understood = event.normalizedMeaning || intentDelta.explanation || '';
    const targetName = affectedTarget.restaurantName || (
        affectedTarget.targetType === 'user_preferences' ? '你的新偏好' :
        affectedTarget.targetType === 'plan_b' ? 'Plan B' :
        affectedTarget.targetType === 'current_primary' ? '当前首选店' : '候选方案'
    );

    const typeLabel = replanType === 'live_replan' ? '🔴 临场变化' : '🔵 假设追问';
    const typeDesc = replanType === 'live_replan'
        ? '现场情况发生了变化，系统已重新判断'
        : '基于你的假设条件，系统已重新评估';

    let changeIndicator = '';
    if (rankingChanged) {
        changeIndicator = `
            <div class="replan-change-badge replan-changed-yes">
                ✅ 推荐是否改变：是，建议换店
            </div>
            <div class="replan-pick-compare">
                <div class="replan-pick-before">之前：<strong>${beforePick.restaurantName || '—'}</strong></div>
                <div class="replan-pick-arrow">→</div>
                <div class="replan-pick-after">现在：<strong>${afterPick.restaurantName || '—'}</strong></div>
            </div>`;
    } else {
        changeIndicator = `
            <div class="replan-change-badge replan-changed-no">
                ➡️ 推荐是否改变：否，不用换店
            </div>
            <div class="replan-pick-compare">
                <div class="replan-pick-still">仍然推荐：<strong>${afterPick.restaurantName || beforePick.restaurantName || '—'}</strong></div>
            </div>`;
    }

    el.innerHTML = `
        <div class="replan-type-badge">${typeLabel}</div>
        <div class="replan-type-desc">${typeDesc}</div>
        <div class="replan-understood">
            <div><strong>系统理解的变化：</strong>${understood || '暂未识别出明确变化'}</div>
            <div><strong>影响对象：</strong>${targetName}</div>
        </div>
        ${changeIndicator}
        ${whyChanged.length > 0 ? `
            <div class="replan-why">
                <h4>📋 为什么变了</h4>
                <ul>${whyChanged.map(w => `<li>${w}</li>`).join('')}</ul>
            </div>
        ` : ''}
        <div class="replan-steps-grid">
            <div class="replan-step-card"><h4>新增变化</h4><p>${understood || addedHardConstraints.join('、') || '本轮没有识别到明确新增约束'}</p></div>
            <div class="replan-step-card"><h4>原首选为什么不稳</h4><p>${whyOriginalPickChanged || '原首选仍可作为候选，但已按新条件重新比较。'}</p></div>
            <div class="replan-step-card"><h4>新首选为什么胜出</h4><p>${whyNewPickWins || '新首选在本轮候选中更能兼顾主要约束。'}</p></div>
            <div class="replan-step-card"><h4>这次牺牲了什么</h4><p>${tradeOff || '没有明显新增牺牲点。'}</p></div>
        </div>
        ${actionAdvice ? `
            <div class="replan-action">
                <h4>💡 行动建议</h4>
                <p>${actionAdvice}</p>
            </div>
        ` : ''}
    `;
}

// ---- 重规划 - 新的拍板 ----
function renderReplanFinalDecision(decisionResult) {
    const card = $('replanNewDecision');
    const el = $('replanFinalDecision');
    if (!card || !el) return;

    const fd = decisionResult.finalDecision;
    const rec = decisionResult.topRecommendation;

    if (!fd && !rec) { card.style.display = 'none'; return; }
    card.style.display = 'block';

    if (fd && fd.pick) {
        const name = fd.pick.restaurantName || '—';
        const decision = fd.decision || `建议选「${name}」`;
        const finalText = decisionResult.finalDecisionText || buildFinalDecisionText(decisionResult);
        const whyThisOne = fd.whyThisOne || [];
        const tradeOffs = fd.tradeOffs || [];

        el.innerHTML = `
            <div class="decision-name">${name}</div>
            ${finalText ? `<div class="final-decision-text">${finalText}</div>` : ''}
            <div class="decision-action">${decision}</div>
            ${whyThisOne.length > 0 ? `
                <div class="decision-tradeoff">
                    <div class="tradeoff-gains">
                        <h4>✅ 为什么选它</h4>
                        <ul>${whyThisOne.map(g => `<li>${g}</li>`).join('')}</ul>
                    </div>
                    ${tradeOffs.length > 0 ? `
                        <div class="tradeoff-costs">
                            <h4>⚠️ 但要接受</h4>
                            <ul>${tradeOffs.map(c => `<li>${c}</li>`).join('')}</ul>
                        </div>
                    ` : ''}
                </div>
            ` : ''}
        `;
    } else if (rec) {
        const name = rec.restaurantName || '—';
        el.innerHTML = `
            <div class="decision-name">${name}</div>
            <div class="decision-action">建议选这家</div>
        `;
    }
}

// ---- 重规划 - 新的 Plan B ----
function renderReplanPlanB(planB) {
    const card = $('replanNewPlanB');
    const el = $('replanPlanB');
    if (!card || !el) return;
    if (!planB || !planB.restaurant) { card.style.display = 'none'; return; }

    card.style.display = 'block';
    const r = planB.restaurant;
    const triggers = (planB.triggerConditions || []).map(t => `<li>${t}</li>`).join('');
    const guarantees = (planB.constraintGuarantees || []).map(g => `<li>✅ ${g}</li>`).join('');
    el.innerHTML = `
        <div class="planb-card">
            <div class="planb-name">🏠 ${r.name || '?'}（${r.cuisine || ''}，人均${r.avgPrice || '?'}元）</div>
            <div class="planb-triggers"><h4>什么情况下换这家</h4><ul>${triggers || '<li>首选店等位超时</li>'}</ul></div>
            ${guarantees ? `<div class="planb-guarantees"><h4>换这家至少保底</h4><ul>${guarantees}</ul></div>` : ''}
            ${planB.tradeOffSummary ? `<div class="planb-tradeoff">⚖️ ${planB.tradeOffSummary}</div>` : ''}
        </div>
    `;
}

// ---- 重规划 - 新的等位建议 ----
function renderReplanWaitAdvice(decisionResult) {
    const card = $('replanNewWait');
    const el = $('replanWaitAdvice');
    if (!card || !el) return;

    const wwa = decisionResult.waitWorthAdvice;
    if (!wwa) { card.style.display = 'none'; return; }

    card.style.display = 'block';
    const worthIcon = wwa.worthWaiting ? '✅' : '❌';
    const maxWait = wwa.maxSuggestedWaitMinutes != null ? `建议最多等 ${wwa.maxSuggestedWaitMinutes} 分钟` : '';
    el.innerHTML = `
        <div class="wait-advice">
            <span class="wait-verdict">${worthIcon} ${wwa.worthWaiting ? '值得等' : '不值得等'}</span>
            ${maxWait ? `<span class="wait-max">${maxWait}</span>` : ''}
        </div>
        ${wwa.reason ? `<div class="wait-reason">${wwa.reason}</div>` : ''}
        ${wwa.switchToPlanBIf ? `<div class="wait-switch">🔄 ${wwa.switchToPlanBIf}</div>` : ''}
    `;
}

// ---- 重规划 - 新的点菜建议 ----
function renderReplanDishAdvice(advice) {
    const card = $('replanNewDish');
    const el = $('replanDishAdvice');
    if (!card || !el) return;
    if (!advice) { card.style.display = 'none'; return; }

    card.style.display = 'block';
    const recDishes = (advice.recommendedDishes || []).map(d =>
        `<div class="dish-item rec-dish"><span class="dish-name">${d.name || '?'}</span> <span class="dish-price">${d.referencePrice || '?'}元</span>${d.reason ? `<div class="dish-reason">${d.reason}</div>` : ''}</div>`
    ).join('');
    const riskyDishes = (advice.riskyDishes || []).map(d =>
        `<div class="dish-item risk-dish"><span class="dish-name">${d.name || '?'}</span> <span class="dish-price">${d.referencePrice || '?'}元</span>${d.reason ? `<div class="dish-reason">${d.reason}</div>` : ''}</div>`
    ).join('');

    el.innerHTML = `
        <div class="dish-grid">
            <div class="dish-col recommend"><h4>✅ 放心点</h4>${recDishes || '<p class="cf-empty">暂无</p>'}</div>
            <div class="dish-col risky"><h4>❌ 慎重点</h4>${riskyDishes || '<p class="cf-empty">暂无</p>'}</div>
        </div>
    `;
}

// ---- 重规划 - 意图变化 ----
function renderReplanIntentDelta(intentDelta, mergedMealIntent) {
    const card = $('replanIntentDelta');
    const el = $('replanDeltaContent');
    if (!card || !el) return;

    const changedFields = intentDelta.changedFields || {};
    const addedConstraints = intentDelta.addedConstraints || [];
    const relaxedConstraints = intentDelta.relaxedConstraints || [];
    const operations = intentDelta.operations || [];
    const explanation = intentDelta.explanation || '';

    if ((!changedFields || Object.keys(changedFields).length === 0) && operations.length === 0 && !explanation) {
        card.style.display = 'none';
        return;
    }
    card.style.display = 'block';

    let html = '';
    if (explanation) {
        html += `<div class="replan-delta-explanation">${explanation}</div>`;
    }
    if (addedConstraints.length > 0) {
        html += `<div class="replan-delta-section">
            <h5>➕ 新增约束</h5>
            <ul>${addedConstraints.map(c => `<li>${c}</li>`).join('')}</ul>
        </div>`;
    }
    if (relaxedConstraints.length > 0) {
        html += `<div class="replan-delta-section">
            <h5>➖ 放宽约束</h5>
            <ul>${relaxedConstraints.map(c => `<li>${c}</li>`).join('')}</ul>
        </div>`;
    }
    if (Object.keys(changedFields).length > 0) {
        const displayFields = Object.entries(changedFields)
            .filter(([k]) => !k.startsWith('_'))
            .map(([k, v]) => `<li><strong>${k}</strong>: ${typeof v === 'object' ? JSON.stringify(v) : v}</li>`)
            .join('');
        if (displayFields) {
            html += `<div class="replan-delta-section">
                <h5>📝 变化字段</h5>
                <ul>${displayFields}</ul>
            </div>`;
        }
    }
    if (operations.length > 0) {
        const opLabel = {
            add_constraint: '新增约束',
            remove_constraint: '移除约束',
            relax_constraint: '放宽约束',
            replace_value: '替换数值',
            add_preference: '新增偏好',
            remove_preference: '移除偏好',
            increase_tolerance: '提高容忍',
            decrease_tolerance: '降低容忍',
            penalize_restaurant: '临时降权',
            exclude_restaurant: '临时排除',
            mark_unavailable: '标记不可用',
        };
        const displayOps = operations.map(op => {
            const value = typeof op.value === 'object' && op.value !== null ? JSON.stringify(op.value) : (op.value ?? '');
            const reason = op.reason ? `：${op.reason}` : '';
            return `<li><strong>${opLabel[op.op] || op.op}</strong> ${op.field || ''} ${value}${reason}</li>`;
        }).join('');
        html += `<div class="replan-delta-section">
            <h5>🧩 变化操作</h5>
            <ul>${displayOps}</ul>
        </div>`;
    }

    el.innerHTML = html || '<p class="cf-empty">未检测到具体变化</p>';
}

// ---- 重规划 - 新的决策榜 ----
function renderReplanRanking(decisionRanking) {
    const card = $('replanNewRanking');
    const el = $('replanDecisionRanking');
    if (!card || !el) return;
    if (!decisionRanking || decisionRanking.length === 0) { card.style.display = 'none'; return; }

    card.style.display = 'block';
    renderRankList('replanDecisionRanking', decisionRanking, 'decision');
}

// ============================================================
// 初始化
// ============================================================
document.addEventListener('DOMContentLoaded', () => {
    checkHealth();
    loadTagGroups();
    initReplanExampleButtons();
});
