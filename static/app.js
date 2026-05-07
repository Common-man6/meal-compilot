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
    try { renderResults(data); }
    catch (err) {
        console.error('渲染失败:', err);
        alert('接口已返回，但页面渲染失败，请查看控制台（F12）');
        safeText('rawJson', JSON.stringify(data, null, 2));
        safeStyle('results', 'display', 'block');
    }
}

function clearAll() {
    const el = $('userInput'); if (el) el.value = '';
    selectedTags.length = 0;
    document.querySelectorAll('.pill-tag').forEach(b => b.classList.remove('active'));
    safeStyle('results', 'display', 'none');
}

// ============================================================
// 渲染结果 — 行动决策版
// ============================================================
function renderResults(data) {
    safeStyle('results', 'display', 'block');

    // 1. 帮你拍板
    renderFinalDecision(data);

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

    // 7. 平台榜 vs 饭局榜
    renderRankings(data.platformRanking, data.decisionRanking);

    // 8. 如果偏好变了（默认折叠）
    renderCounterfactual(data.counterfactualExplanations);

    // 9. 多人怎么折中
    renderGroupCompromise(data);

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
        const whyThisOne = fd.whyThisOne || [];
        const tradeOffs = fd.tradeOffs || [];

        el.innerHTML = `
            <div class="decision-name">${name}</div>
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
        el.innerHTML = `
            <div class="wait-advice">
                <span class="wait-verdict">${worthIcon} ${wwa.worthWaiting ? '值得等' : '不值得等'}</span>
                ${maxWait ? `<span class="wait-max">${maxWait}</span>` : ''}
            </div>
            ${wwa.reason ? `<div class="wait-reason">${wwa.reason}</div>` : ''}
            ${wwa.switchToPlanBIf ? `<div class="wait-switch">🔄 ${wwa.switchToPlanBIf}</div>` : ''}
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

// ---- 双榜对比 ----
function renderRankings(platformRanking, decisionRanking) {
    renderRankList('platformRanking', platformRanking || [], 'platform');
    renderRankList('decisionRanking', decisionRanking || [], 'decision');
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
// 初始化
// ============================================================
document.addEventListener('DOMContentLoaded', () => {
    checkHealth();
    loadTagGroups();
});
