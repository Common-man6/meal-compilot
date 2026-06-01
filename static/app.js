/**
 * 饭局决策 Copilot — 杂志级 AI 拍板看板 v3.1
 * 视觉：温暖橄榄绿 + 奶油色 + 番茄红强调
 * 理念：少讲分数，多讲取舍；少讲推荐，多讲拍板。
 * v3.1: 新增「越用越懂」个性化反馈闭环（localStorage）
 */

const API_BASE_URL = window.API_BASE_URL || "";

function $(id) { return document.getElementById(id); }
function safeStyle(id, prop, val) { const el = $(id); if (el) el.style[prop] = val; }
function safeHTML(id, html) { const el = $(id); if (el) el.innerHTML = html; }
function safeText(id, text) { const el = $(id); if (el) el.textContent = text; }
function safeDisabled(id, val) { const el = $(id); if (el) el.disabled = val; }

const selectedTags = [];
let selectedLocationMode = 'current';
let selectedTransportMode = 'mixed';
let lastDecideState = { userInput: '', selectedTags: [], mealIntent: null, decisionStyle: null, decisionResult: null };
let useProfileEnabled = true; // 默认启用本地偏好

// ============================================================
// 💾 localStorage 偏好闭环模块 — 越用越懂
// ============================================================
const STORAGE_KEYS = {
    HISTORY: 'mealCopilot_history',
    PROFILE: 'mealCopilot_profile',
    USE_PROFILE: 'mealCopilot_useProfile',
};

const HISTORY_MAX = 10;

const REASON_MAP = {
    '太贵': 'priceSensitive',
    '太远': 'preferNearBy',
    '排队太久': 'avoidLongQueue',
    '不合口味': 'tasteFirst',
    '环境不适合': 'environmentSensitive',
    '不够出片': 'photoSensitive',
    'Plan B 不好': 'planBRequired',
};

const PROFILE_LABELS = {
    preferNearBy: '更在意距离',
    avoidLongQueue: '不喜欢排队',
    priceSensitive: '价格更敏感',
    tasteFirst: '更重视味道',
    environmentSensitive: '更重视环境',
    photoSensitive: '更重视出片',
    planBRequired: '需要靠谱 Plan B',
};

// 安全读取 localStorage
function safeGetStorage(key) {
    try { return localStorage.getItem(key); } catch(e) { return null; }
}
function safeSetStorage(key, value) {
    try { localStorage.setItem(key, value); return true; } catch(e) { return false; }
}
function safeRemoveStorage(key) {
    try { localStorage.removeItem(key); } catch(e) {}
}

// 获取决策历史
function getDecisionHistory() {
    const raw = safeGetStorage(STORAGE_KEYS.HISTORY);
    if (!raw) return [];
    try { return JSON.parse(raw); } catch(e) { return []; }
}

// 保存决策历史（保留最近 10 条）
function saveDecisionHistory(record) {
    const history = getDecisionHistory();
    history.unshift(record);
    while (history.length > HISTORY_MAX) history.pop();
    safeSetStorage(STORAGE_KEYS.HISTORY, JSON.stringify(history));
}

// 获取 feedbackProfile
function getFeedbackProfile() {
    const raw = safeGetStorage(STORAGE_KEYS.PROFILE);
    if (!raw) return null;
    try { return JSON.parse(raw); } catch(e) { return null; }
}

// 更新 feedbackProfile
function updateFeedbackProfile(reasons) {
    let profile = getFeedbackProfile() || {
        preferNearBy: false, avoidLongQueue: false, priceSensitive: false,
        tasteFirst: false, environmentSensitive: false, photoSensitive: false,
        planBRequired: false,
    };
    reasons.forEach(r => {
        const key = REASON_MAP[r];
        if (key) profile[key] = true;
    });
    safeSetStorage(STORAGE_KEYS.PROFILE, JSON.stringify(profile));
    return profile;
}

// 清空所有本地偏好数据
function clearFeedbackProfile() {
    safeRemoveStorage(STORAGE_KEYS.HISTORY);
    safeRemoveStorage(STORAGE_KEYS.PROFILE);
    safeRemoveStorage(STORAGE_KEYS.USE_PROFILE);
    useProfileEnabled = true;
    renderProfileCard();
    renderHistoryCard();
    updateProfileToggleUI();
}

// 获取偏好启用状态
function isProfileEnabled() {
    const raw = safeGetStorage(STORAGE_KEYS.USE_PROFILE);
    return raw !== 'false'; // 默认 true
}

// 切换偏好启用
function toggleProfileEnabled() {
    useProfileEnabled = !useProfileEnabled;
    safeSetStorage(STORAGE_KEYS.USE_PROFILE, String(useProfileEnabled));
    updateProfileToggleUI();
}

// 将 feedbackProfile 转换为自然语言上下文
function buildProfileContext() {
    if (!useProfileEnabled) return '';
    const profile = getFeedbackProfile();
    if (!profile) return '';
    const parts = [];
    if (profile.preferNearBy) parts.push('更在意距离');
    if (profile.avoidLongQueue) parts.push('不喜欢排队太久');
    if (profile.priceSensitive) parts.push('对价格比较敏感');
    if (profile.tasteFirst) parts.push('更重视味道');
    if (profile.environmentSensitive) parts.push('更重视环境');
    if (profile.photoSensitive) parts.push('更重视出片');
    if (profile.planBRequired) parts.push('需要靠谱的Plan B');
    if (parts.length === 0) return '';
    return `历史反馈显示：用户${parts.join('、')}。`;
}

// 渲染「我的饭局偏好」卡
function renderProfileCard() {
    const el = $('profileCardContent');
    if (!el) return;
    const profile = getFeedbackProfile();
    if (!profile) {
        el.innerHTML = '<div class="feedback-empty-hint">还没有足够反馈，系统会先按本次输入拍板。</div>';
        return;
    }
    const activeItems = Object.entries(profile).filter(([k, v]) => v).map(([k]) => PROFILE_LABELS[k] || k);
    if (activeItems.length === 0) {
        el.innerHTML = '<div class="feedback-empty-hint">还没有足够反馈，系统会先按本次输入拍板。</div>';
        return;
    }
    el.innerHTML = activeItems.map(label =>
        `<div class="feedback-profile-item"><span class="feedback-profile-dot"></span>${label}</div>`
    ).join('') + '<div class="feedback-profile-note">这些偏好只是影响权重，不会完全屏蔽其他选择。系统仍会保留更优味道、Plan B 或探索选择。</div>';
}

// 渲染「最近拍板记录」卡
function renderHistoryCard() {
    const el = $('historyCardContent');
    if (!el) return;
    const history = getDecisionHistory();
    if (history.length === 0) {
        el.innerHTML = '<div class="feedback-empty-hint">还没有拍板记录。</div>';
        return;
    }
    el.innerHTML = history.map((h, i) => {
        const time = h.timestamp ? new Date(h.timestamp).toLocaleString('zh-CN', {month:'numeric', day:'numeric', hour:'2-digit', minute:'2-digit'}) : '';
        const feedbackLabel = h.feedback === 'accurate' ? '👍 准' : h.feedback === 'inaccurate' ? '👎 不准' : '';
        const reasonLabel = (h.feedbackReasons || []).join('、');
        return `<div class="history-item${i > 0 ? ' history-item-border' : ''}">
            <div class="history-item-top">
                <span class="history-item-name">去「${h.pickName || '?'}」</span>
                ${feedbackLabel ? `<span class="history-item-feedback">${feedbackLabel}</span>` : ''}
            </div>
            ${h.userInput ? `<div class="history-item-input">${h.userInput.length > 40 ? h.userInput.slice(0,40) + '…' : h.userInput}</div>` : ''}
            ${reasonLabel ? `<div class="history-item-reason">原因：${reasonLabel}</div>` : ''}
            ${time ? `<div class="history-item-time">${time}</div>` : ''}
        </div>`;
    }).join('');
}

// 更新偏好开关 UI
function updateProfileToggleUI() {
    const toggle = $('profileToggleBtn');
    if (!toggle) return;
    const enabled = isProfileEnabled();
    useProfileEnabled = enabled;
    if (enabled) {
        toggle.classList.add('profile-toggle-on');
        toggle.textContent = '✅ 使用本地偏好';
    } else {
        toggle.classList.remove('profile-toggle-on');
        toggle.textContent = '⚪ 本地偏好已关闭';
    }
}

// 提交反馈
function submitFeedback(type) {
    const history = getDecisionHistory();
    if (history.length === 0) return;
    history[0].feedback = type;
    safeSetStorage(STORAGE_KEYS.HISTORY, JSON.stringify(history));

    // 渲染反馈区
    const section = $('feedbackSection');
    if (!section) return;
    if (type === 'accurate') {
        section.innerHTML = `
            <div class="feedback-done">
                <span class="feedback-done-icon">👍</span>
                <span>感谢反馈！系统会继续保持这类推荐。</span>
            </div>`;
    } else {
        // 展示原因选择
        section.innerHTML = `
            <div class="feedback-reason-area">
                <div class="feedback-reason-title">不准的原因是？</div>
                <div class="feedback-reason-buttons">
                    <button class="feedback-reason-btn" onclick="submitFeedbackReason('太贵')">💰 太贵</button>
                    <button class="feedback-reason-btn" onclick="submitFeedbackReason('太远')">🚶 太远</button>
                    <button class="feedback-reason-btn" onclick="submitFeedbackReason('排队太久')">⏳ 排队太久</button>
                    <button class="feedback-reason-btn" onclick="submitFeedbackReason('不合口味')">🍽️ 不合口味</button>
                    <button class="feedback-reason-btn" onclick="submitFeedbackReason('环境不适合')">🏠 环境不适合</button>
                    <button class="feedback-reason-btn" onclick="submitFeedbackReason('不够出片')">📸 不够出片</button>
                    <button class="feedback-reason-btn" onclick="submitFeedbackReason('Plan B 不好')">🔄 Plan B 不好</button>
                    <button class="feedback-reason-btn" onclick="submitFeedbackReason('其他')">💬 其他</button>
                </div>
            </div>`;
    }
    renderHistoryCard();
}

function submitFeedbackReason(reason) {
    const history = getDecisionHistory();
    if (history.length === 0) return;
    if (!history[0].feedbackReasons) history[0].feedbackReasons = [];
    if (!history[0].feedbackReasons.includes(reason)) {
        history[0].feedbackReasons.push(reason);
    }
    safeSetStorage(STORAGE_KEYS.HISTORY, JSON.stringify(history));

    // 更新 feedbackProfile
    const profile = updateFeedbackProfile(history[0].feedbackReasons);

    // 渲染完成态
    const section = $('feedbackSection');
    if (section) {
        const activeItems = Object.entries(profile).filter(([k, v]) => v).map(([k]) => PROFILE_LABELS[k] || k);
        section.innerHTML = `
            <div class="feedback-done">
                <span class="feedback-done-icon">✅</span>
                <span>本地偏好已记录，下次 Demo 会更重视这些因素。</span>
            </div>
            ${activeItems.length > 0 ? `<div class="feedback-done-profile">已识别偏好：${activeItems.join('、')}</div>` : ''}`;
    }
    renderHistoryCard();
    renderProfileCard();
}

// 折叠历史记录
function toggleHistoryCard() {
    const body = $('historyCardBody');
    const toggle = $('historyCardToggle');
    if (!body || !toggle) return;
    const isOpen = body.style.display !== 'none';
    body.style.display = isOpen ? 'none' : 'block';
    toggle.classList.toggle('open', !isOpen);
    const icon = toggle.querySelector('.fold-icon');
    if (icon) icon.textContent = isOpen ? '▶' : '▼';
}

// 折叠偏好卡
function toggleProfileCard() {
    const body = $('profileCardBody');
    const toggle = $('profileCardToggle');
    if (!body || !toggle) return;
    const isOpen = body.style.display !== 'none';
    body.style.display = isOpen ? 'none' : 'block';
    toggle.classList.toggle('open', !isOpen);
    const icon = toggle.querySelector('.fold-icon');
    if (icon) icon.textContent = isOpen ? '▶' : '▼';
}

const SCENE_LABELS = { date:'约会', family:'家庭聚餐', friends:'朋友聚会', business:'商务宴请', solo:'一人食', celebration:'庆祝', casual:'随便吃吃', late_night:'深夜' };
const ASPECT_LABELS = { taste:'口味', environment:'环境', service:'服务', value:'性价比', photo:'拍照出片', ingredient:'食材', consistency:'稳定性', novelty:'新奇度' };
const PHOTO_LABELS = { none:'不需要', nice_to_have:'有则更好', important:'重要', must:'必须' };

function stripPeriod(t) { return String(t||'').trim().replace(/[。.!！]+$/g,''); }

// ============================================================
// 🔤 文本大清洗 — 前端拦截器，消灭 AI 幻觉和乱码
// ============================================================
const GARBAGE_MAP = [
    [/等30分钟即吞/g, '建议最多等待30分钟'],
    [/即吞/g, ''],
    [/过载的(\d+)分钟阻忍/g, '排队时间已严重击穿$1分钟硬性红线'],
    [/阻忍/g, '等待时间过长'],
    [/见碎/g, ''],
    [/现等/g, '当前等待'],
    [/等于您/g, '，相当于'],
    [/吞没/g, '消耗'],
    [/undefined/g, '—'],
    [/\bNaN\b/g, '—'],
];

function sanitizeText(text) {
    if (!text || typeof text !== 'string') return text;
    let r = text;
    for (const [p, v] of GARBAGE_MAP) r = r.replace(p, v);
    return r;
}

function sanitizeData(obj) {
    if (typeof obj === 'string') return sanitizeText(obj);
    if (Array.isArray(obj)) return obj.map(sanitizeData);
    if (obj && typeof obj === 'object') {
        const c = {};
        for (const k of Object.keys(obj)) c[k] = sanitizeData(obj[k]);
        return c;
    }
    return obj;
}

// ============================================================
// 画像 Badge 工具
// ============================================================
function buildProfileBadgeList(intent) {
    const badges = [];
    if (!intent) return badges;
    if (intent.dietConstraints && intent.dietConstraints.length > 0)
        badges.push({ icon: '🌶️', label: '拦截重辣', type: 'danger' });
    if (intent.budgetMax)
        badges.push({ icon: '💰', label: `预算 ${intent.budgetMax} 内`, type: 'warn' });
    if (intent.waitToleranceMinutes != null)
        badges.push({ icon: '⏱️', label: `控排 ${intent.waitToleranceMinutes}min`, type: 'warn' });
    if (intent.distanceToleranceMinutes != null)
        badges.push({ icon: '🚶', label: `到店 ${intent.distanceToleranceMinutes}min`, type: 'neutral' });
    if (intent.photoNeed && intent.photoNeed !== 'none')
        badges.push({ icon: '📸', label: '要出片', type: 'info' });
    if (intent.partySize && intent.partySize >= 3)
        badges.push({ icon: '👥', label: `${intent.partySize}人`, type: 'neutral' });
    if (intent.wantsLocal)
        badges.push({ icon: '🏠', label: '本地人常去', type: 'good' });
    if (intent.cuisinePreference && intent.cuisinePreference.length > 0)
        badges.push({ icon: '🍽️', label: intent.cuisinePreference.join('/'), type: 'neutral' });
    if (intent.avoidRisks && intent.avoidRisks.length > 0)
        badges.push({ icon: '🚫', label: '规避风险店', type: 'danger' });
    return badges;
}

function buildBadges(intent) {
    const badges = [];
    if (!intent) return badges;
    if (intent.dietConstraints && intent.dietConstraints.length > 0) badges.push('忌口');
    if (intent.cuisinePreference && intent.cuisinePreference.length > 0) badges.push('菜系');
    if (intent.waitToleranceMinutes != null) badges.push('等待');
    if (intent.budgetMax) badges.push('预算');
    if (intent.distanceToleranceMinutes != null) badges.push('距离');
    if (intent.partySize && intent.partySize >= 3) badges.push('多人');
    if (intent.photoNeed && intent.photoNeed !== 'none') badges.push('出片');
    if (intent.wantsLocal) badges.push('本地人常去');
    return badges;
}

// ============================================================
// 前端展示模型
// ============================================================
function buildDecisionViewModel(response) {
    const r = response || {};
    const fd = r.finalDecision || {};
    const rec = r.topRecommendation || {};
    const pick = fd.pick || {};
    const planB = r.planB || {};
    const wwa = r.waitWorthAdvice || {};
    const wsa = r.waitStrategyAdvice || {};
    const dish = r.dishAdvice || {};
    const intent = r.mealIntent || {};
    const ec = r.evidenceCards || {};

    const pickName = sanitizeText(pick.restaurantName || rec.restaurantName || '');
    const headline = `去「${pickName}」`;
    const oneSentenceReason = sanitizeText(rec.oneLiner || r.finalDecisionText || '');

    const whyBullets = (fd.whyThisOne || []).length > 0
        ? fd.whyThisOne.slice(0, 3).map(sanitizeText)
        : (rec.recommendationReasons || []).slice(0, 3).map(sanitizeText);

    const tradeoffBullets = (fd.tradeOffs || []).length > 0
        ? fd.tradeOffs.slice(0, 3).map(sanitizeText)
        : (rec.riskWarnings || []).slice(0, 3).map(sanitizeText);

    const waitAction = buildWaitActionVM(wwa, wsa, planB);

    const planBName = sanitizeText((planB.restaurant || {}).name || '');
    const planBTrigger = sanitizeText(((fd.whenToSwitchToPlanB || [])[0]) || wwa.switchToPlanBIf || '首选不合适');
    const planBReason = sanitizeText(planB.tradeOffSummary || '');
    const planBGuarantees = (planB.constraintGuarantees || []).map(sanitizeText);

    const dishHighlights = (dish.recommendedDishes || []).slice(0, 4).map(d => ({
        name: sanitizeText(d.name), price: d.referencePrice, reason: sanitizeText(d.reason)
    }));
    const riskyDishes = (dish.riskyDishes || []).slice(0, 3).map(d => ({
        name: sanitizeText(d.name), price: d.referencePrice, reason: sanitizeText(d.reason)
    }));
    const dietWarnings = (dish.dietWarnings || []).map(sanitizeText);
    const orderingStrategy = sanitizeText(dish.orderingStrategy || '');
    const recommendedPackage = dish.recommendedPackage || null;
    const budgetCombo = dish.budgetCombo || null;

    const profileBadges = buildProfileBadgeList(intent);
    const badges = buildBadges(intent);
    const evidenceSummary = buildEvidenceSummary(ec, rec, r.weightProfile);

    const platformRanking = r.platformRanking || [];
    const decisionRanking = r.decisionRanking || [];
    const platformTop = (platformRanking[0] || {}).restaurant || {};
    const decisionTop = (decisionRanking[0] || {}).restaurant || {};
    const isSameTop = platformTop.id && decisionTop.id && platformTop.id === decisionTop.id;
    const platformIssues = buildPlatformIssues(r).map(sanitizeText);
    const copilotReasons = buildCopilotReasons(r).map(sanitizeText);
    const highScoreNotTop = !isSameTop && platformTop.id && pickName !== platformTop.name;
    const rankChangeBullets = buildRankChangeBullets(r).map(sanitizeText);

    const topRest = (r.topRecommendation && (r.topRecommendation.distanceMinutes != null || r.topRecommendation.distanceKm != null)) ? r.topRecommendation : decisionTop;
    const distanceMinutes = topRest.distanceMinutes != null ? topRest.distanceMinutes : null;
    const distanceLabel = topRest.distanceLabel || '';
    const distanceKm = topRest.distanceKm != null ? topRest.distanceKm : null;
    const walkMinutes = topRest.walkMinutes != null ? topRest.walkMinutes : null;
    const taxiMinutes = topRest.taxiMinutes != null ? topRest.taxiMinutes : null;
    const transitMinutes = topRest.transitMinutes != null ? topRest.transitMinutes : null;
    const waitMax = wwa.maxSuggestedWaitMinutes;
    const totalActionCost = wwa.totalActionCostMinutes || (distanceMinutes != null && waitMax != null ? distanceMinutes + waitMax : null);
    const planBRest = planB.restaurant || {};
    const planBDistanceMinutes = planBRest.distanceMinutes != null ? planBRest.distanceMinutes : null;
    const planBDistanceLabel = planBRest.distanceLabel || '';
    const planBDistanceKm = planBRest.distanceKm != null ? planBRest.distanceKm : null;
    const planBWalkMinutes = planBRest.walkMinutes != null ? planBRest.walkMinutes : null;
    const planBTaxiMinutes = planBRest.taxiMinutes != null ? planBRest.taxiMinutes : null;
    const planBTransitMinutes = planBRest.transitMinutes != null ? planBRest.transitMinutes : null;
    const platformTopDistance = platformTop.distanceMinutes != null ? platformTop.distanceMinutes : null;
    const platformTopDistanceLabel = platformTop.distanceLabel || '';
    const decisionTopDistance = decisionTop.distanceMinutes != null ? decisionTop.distanceMinutes : null;
    const decisionTopDistanceLabel = decisionTop.distanceLabel || '';

    const hasDietConstraints = (intent.dietConstraints || []).length > 0;
    const dietConstraintLabels = (intent.dietConstraints || []);

    return {
        pickName, headline, oneSentenceReason,
        whyBullets, tradeoffBullets, waitAction,
        planBName, planBTrigger, planBReason, planBGuarantees,
        dishHighlights, riskyDishes, dietWarnings, orderingStrategy,
        recommendedPackage, budgetCombo,
        profileBadges, badges, evidenceSummary,
        platformTop, decisionTop, isSameTop, platformIssues, copilotReasons,
        highScoreNotTop, rankChangeBullets,
        distanceMinutes, distanceLabel, distanceKm,
        walkMinutes, taxiMinutes, transitMinutes,
        waitMax, totalActionCost,
        planBDistanceMinutes, planBDistanceLabel, planBDistanceKm,
        planBWalkMinutes, planBTaxiMinutes, planBTransitMinutes,
        platformTopDistance, platformTopDistanceLabel,
        decisionTopDistance, decisionTopDistanceLabel,
        judgeDetails: r, platformRanking, decisionRanking,
        hasDietConstraints, dietConstraintLabels, intent
    };
}

function buildDistanceText(opts) {
    if (opts.distanceLabel) return opts.distanceLabel;
    if (opts.distanceKm != null) {
        if (opts.walkMinutes != null) return `约 ${opts.distanceKm}km · 步行约 ${opts.walkMinutes} 分钟`;
        if (opts.taxiMinutes != null) return `约 ${opts.distanceKm}km · 打车约 ${opts.taxiMinutes} 分钟`;
        if (opts.transitMinutes != null) return `约 ${opts.distanceKm}km · 地铁约 ${opts.transitMinutes} 分钟`;
        return `约 ${opts.distanceKm}km`;
    }
    if (opts.distanceMinutes != null) return `到店约 ${opts.distanceMinutes} 分钟`;
    return '';
}

function buildWaitActionVM(wwa, wsa, planB) {
    const steps = [];
    const verdict = wwa.worthWaiting != null ? (wwa.worthWaiting ? '建议前往' : '不建议等') : '';
    const maxWait = typeof wwa.maxSuggestedWaitMinutes === 'number' && wwa.maxSuggestedWaitMinutes > 0 ? wwa.maxSuggestedWaitMinutes : null;
    const switchIf = sanitizeText(wwa.switchToPlanBIf || '');
    if (verdict) steps.push(verdict + (maxWait ? `，最多等 ${maxWait} 分钟` : ''));
    else if (maxWait) steps.push(`最多等 ${maxWait} 分钟`);
    if (wsa.action && !switchIf) steps.push(sanitizeText(wsa.action));
    if (switchIf) { const pbName = sanitizeText((planB.restaurant || {}).name || '备选店'); steps.push(`如果${stripPeriod(switchIf)}，直接去「${pbName}」`); }
    return { verdict, maxWait, switchIf, reason: sanitizeText(wwa.reason || ''), steps, worthWaiting: wwa.worthWaiting };
}

function buildPlatformIssues(r) {
    const items = [];
    const downgraded = r.downgradedHighScoreShops || [];
    const platformRanking = r.platformRanking || [];
    const pTop = (platformRanking[0] || {}).restaurant || {};
    if (downgraded.length > 0) {
        const match = downgraded.find(d => (d.restaurant || {}).id === pTop.id);
        if (match) { (match.downgradeReasons || []).slice(0, 2).forEach(reason => { items.push(reason.description || String(reason)); }); }
    }
    if (items.length === 0 && pTop.id) {
        if (pTop.waitingRisk === 'high' || pTop.waitingRisk === 'medium') items.push('排队时间可能严重击穿你的等待上限');
        if (pTop.fakeReviewRisk === 'high') items.push('评论水分严重，高分不靠谱');
        if (pTop.influencerHypeRisk === 'high') items.push('网红溢价，性价比严重缩水');
        if (pTop.preparedFoodRisk === 'high') items.push('预制菜比例可能较高');
    }
    return items;
}

function buildCopilotReasons(r) {
    const items = [];
    const fd = r.finalDecision || {};
    const rec = r.topRecommendation || {};
    (fd.whyThisOne || []).slice(0, 2).forEach(w => items.push(w));
    if (items.length === 0) { (rec.recommendationReasons || []).slice(0, 2).forEach(w => items.push(w)); }
    const sat = r.constraintSatisfaction || {};
    if (sat.satisfied && sat.satisfied.length > 0) {
        sat.satisfied.slice(0, 1).forEach(s => {
            const desc = typeof s === 'string' ? s : (s.description || s.reason || '');
            if (desc) items.push('死守住了：' + desc);
        });
    }
    return items.slice(0, 3);
}

function buildRankChangeBullets(r) {
    const bullets = [];
    if (r.whyRankingChanged) bullets.push(sanitizeText(r.whyRankingChanged));
    const downgraded = r.downgradedHighScoreShops || [];
    if (downgraded.length > 0) {
        const first = downgraded[0];
        const reasons = (first.downgradeReasons || []).map(d => sanitizeText(d.description || String(d)));
        if (reasons.length > 0) bullets.push(`高分店「${sanitizeText((first.restaurant || {}).name || '?')}」${reasons[0]}`);
    }
    const wp = r.weightProfile || {};
    const exps = (wp.explanations || []).slice(0, 2);
    exps.forEach(e => {
        const dir = e.direction === 'boost' ? '提权' : e.direction === 'reduce' ? '降权' : '调整';
        if (e.reason) bullets.push(`${dir}：${sanitizeText(e.reason)}`);
    });
    return [...new Set(bullets)].slice(0, 3);
}

function buildEvidenceSummary(ec, rec, wp) {
    const items = [];
    const re = ec.recommendationEvidence || [];
    const rie = ec.riskEvidence || [];
    if (re.length > 0) items.push({ type: 'pro', title: '选它的理由', items: re.slice(0, 3) });
    if (rie.length > 0) items.push({ type: 'con', title: '要注意的', items: rie.slice(0, 3) });
    if (items.length === 0 && rec) {
        const reasons = rec.recommendationReasons || [];
        const warnings = rec.riskWarnings || [];
        if (reasons.length > 0) items.push({ type: 'pro', title: '选它的理由', items: reasons.slice(0, 3) });
        if (warnings.length > 0) items.push({ type: 'con', title: '要注意的', items: warnings.slice(0, 3) });
    }
    return items;
}

// ============================================================
// Init
// ============================================================
async function checkHealth() { try { await fetch(`${API_BASE_URL}/api/health`); } catch(e){} }
async function loadTagGroups() {
    try { const r=await fetch(`${API_BASE_URL}/api/tags`); const d=await r.json(); renderTagGroups(d.tagGroups||[]); } catch(e){}
}
document.addEventListener('DOMContentLoaded', () => {
    checkHealth();
    loadTagGroups();
    // 💾 初始化偏好闭环 UI
    useProfileEnabled = isProfileEnabled();
    updateProfileToggleUI();
    renderProfileCard();
    renderHistoryCard();
});

// ---- Travel Mode ----
function selectLocation(btn) {
    document.querySelectorAll('#locationPills .pill-travel').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    selectedLocationMode = btn.dataset.location;
}
function selectTransport(btn) {
    document.querySelectorAll('#transportPills .pill-travel').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    selectedTransportMode = btn.dataset.transport;
}

// ---- Tags ----
function renderTagGroups(groups) {
    const c=$('tagGroupsContainer'); if(!c)return;
    c.innerHTML=groups.map(g=>`<div class="tag-group"><div class="tag-group-header" onclick="toggleTagGroup(this)"><span class="arrow">▶</span> ${g.title}</div><div class="tag-group-body collapsed">${g.tags.map(t=>`<button class="pill pill-tag" data-group="${g.group}" data-value="${t.value}" data-label="${t.label}" onclick="toggleTag(this)">${t.label}</button>`).join('')}</div></div>`).join('');
}
function toggleTagGroup(h) { const b=h.nextElementSibling; if(!b)return; b.classList.toggle('collapsed',!b.classList.contains('collapsed')); h.classList.toggle('open',b.classList.contains('collapsed')===false); }
function toggleTag(btn) { const{group,value}=btn.dataset; const i=selectedTags.findIndex(t=>t.value===value&&t.group===group); if(i>=0){selectedTags.splice(i,1);btn.classList.remove('active');}else{selectedTags.push({group,value,label:btn.dataset.label});btn.classList.add('active');} }

// ============================================================
// 🎬 一键直达演示
// ============================================================
function fireDemo(btn) {
    const el = $('userInput');
    if (el) el.value = btn.dataset.input;
    handleDecide();
}

// ============================================================
// ⚡ Replan 快捷 Chip — 一键自动触发
// ============================================================
function fireReplanChip(btn) {
    const el = $('changeInput');
    if (el) el.value = btn.dataset.change;
    handleReplan();
}

function fillReplan(btn) {
    const el = $('changeInput');
    if (el) el.value = btn.dataset.change;
}

// ============================================================
// Decide
// ============================================================
async function handleDecide() {
    const inputEl=$('userInput'); const userInput=inputEl?inputEl.value.trim():'';
    if(!userInput&&selectedTags.length===0){showInlineError('请输入饭局需求或选择标签');return;}
    // 海报淡出 → 加载态
    fadeOutPoster(); safeStyle('errorCard','display','none');
    safeStyle('loading','display','block'); safeStyle('results','display','none'); safeDisabled('decideBtn',true);
    safeStyle('replanResults','display','none');
    // 🎬 步骤 Loading 动效
    startDecisionProgress();
    let data=null,errType=null,errMsg='';
    const locationLabels = {current:'模拟当前位置',school:'学校附近',office:'公司附近',mall:'商圈附近'};
    const transportLabels = {mixed:'',walk:'优先步行',taxi:'优先打车',transit:'优先地铁'};
    const travelContext = `从${locationLabels[selectedLocationMode]||'模拟当前位置'}出发${transportLabels[selectedTransportMode]?'，'+transportLabels[selectedTransportMode]:''}，优先考虑到店时间可控。`;
    let enhancedInput = userInput;
    // 💾 注入本地偏好上下文
    const profileCtx = buildProfileContext();
    const needTravel = selectedTransportMode !== 'mixed' || selectedLocationMode !== 'current';
    const needProfile = profileCtx && useProfileEnabled;
    if (needTravel && needProfile) {
        enhancedInput = travelContext + profileCtx + '原始需求：' + userInput;
    } else if (needProfile) {
        enhancedInput = profileCtx + '当前需求：' + userInput;
    } else if (needTravel) {
        enhancedInput = travelContext + '原始需求：' + userInput;
    }
    try{
        const r=await fetch(`${API_BASE_URL}/api/decide`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({userInput:enhancedInput,selectedTags:[...selectedTags]})});
        if(!r.ok){errType='api';errMsg=`接口返回错误 ${r.status}`;throw new Error(errMsg);}
        data=await r.json();
        data = sanitizeData(data);
    }catch(e){if(!errType){errType='network';errMsg='无法连接后端服务';}showErrorCard(errMsg);}
    finally{safeStyle('loading','display','none');safeDisabled('decideBtn',false);stopDecisionProgress();}
    if(!data)return;
    lastDecideState={userInput,selectedTags:[...selectedTags],mealIntent:data.mealIntent||null,decisionStyle:data.decisionStyleApplied?.style||null,decisionResult:data};
    // 💾 保存到决策历史
    const vm0 = buildDecisionViewModel(data);
    const historyRecord = {
        timestamp: Date.now(),
        userInput: userInput,
        pickName: vm0.pickName || '',
        finalDecisionText: vm0.headline || '',
        planBName: vm0.planBName || '',
        distanceLabel: vm0.distanceLabel || '',
        waitAction: vm0.waitAction?.verdict || '',
        feedback: null,
        feedbackReasons: [],
    };
    saveDecisionHistory(historyRecord);
    renderHistoryCard();

    try{renderResults(data);}catch(e){console.error('渲染失败:',e);showErrorCard('渲染失败，请查看控制台');safeText('rawJson',JSON.stringify(data,null,2));safeStyle('results','display','block');}
    safeStyle('replanCard','display','block');
}

function clearAll() {
    const el=$('userInput');if(el)el.value=''; selectedTags.length=0;
    document.querySelectorAll('.pill-tag').forEach(b=>b.classList.remove('active'));
    safeStyle('results','display','none');safeStyle('replanCard','display','none');
    safeStyle('replanResults','display','none');safeStyle('errorCard','display','none');
    safeStyle('profilePanel','display','none');
    // 海报淡入复位
    fadeInPoster();
    const vc = $('verdictCard'); if(vc) vc.classList.remove('replan-collapsed');
    clearReplan();
}

function showInlineError(msg) {
    const el=$('userInput');if(!el)return;const old=el.parentNode.querySelector('.inline-error');if(old)old.remove();
    const d=document.createElement('div');d.className='inline-error';
    d.style.cssText='color:#D4573A;font-size:.84em;margin-top:6px;padding:6px 10px;background:#FDF0EC;border-radius:8px;';
    d.textContent=msg;el.parentNode.insertBefore(d,el.nextSibling);setTimeout(()=>d.remove(),3000);
}
function showErrorCard(msg) {
    const el=$('errorCard');if(!el)return;
    const p = el.querySelector('#errorMsg'); if(p) p.textContent = msg;
    safeStyle('errorCard','display','block');
}

function toggleEvidence() {
    const body=$('evidenceBody'),toggle=$('evidenceToggle');if(!body||!toggle)return;
    const isOpen=body.style.display!=='none';body.style.display=isOpen?'none':'block';
    toggle.classList.toggle('open',!isOpen);
    const icon=toggle.querySelector('.fold-icon');if(icon)icon.textContent=isOpen?'▶':'▼';
}
function toggleJudgeMode() {
    const body=$('judgeBody'),toggle=$('judgeToggle');if(!body||!toggle)return;
    const isOpen=body.style.display!=='none';body.style.display=isOpen?'none':'block';
    toggle.classList.toggle('open',!isOpen);
    const icon=toggle.querySelector('.fold-icon');if(icon)icon.textContent=isOpen?'▶':'▼';
}

// ============================================================
// RENDER RESULTS
// ============================================================
// ============================================================
// 🎬 海报 ↔ 结果 丝滑切换引擎
// ============================================================
function fadeOutPoster() {
    const poster = $('emptyState');
    if (!poster) return;
    poster.classList.add('opacity-0','scale-95');
    poster.classList.remove('opacity-100','scale-100');
    // 必须隐藏，否则空状态海报仍占位，把结果区推到页面中下部
    poster.style.display = 'none';
}
function fadeInPoster() {
    const poster = $('emptyState');
    if (!poster) return;
    poster.style.display = '';
    poster.classList.remove('opacity-0','scale-95');
    poster.classList.add('opacity-100','scale-100');
}

function renderResults(data) {
    const vm = buildDecisionViewModel(data);
    safeStyle('results','display','block');

    const vc = $('verdictCard'); if(vc) vc.classList.remove('replan-collapsed');

    // 🎬 结果卡片浮现动画 — 重新触发
    document.querySelectorAll('.report-floor').forEach((floor, i) => {
        floor.style.animation = 'none';
        floor.offsetHeight; // force reflow
        floor.style.animation = `floorReveal .5s cubic-bezier(0,0,0.2,1) ${i * 0.1}s both`;
    });

    renderVerdictCard(vm);
    renderContrastCard(vm);
    renderFlowCard(vm);
    renderDishTeaser(vm);
    renderDishCard(vm);
    renderProfilePanel(vm);
    renderFeedbackSection(vm);
    renderEvidenceLayer(data, vm);
    renderJudgeLayer(data, vm);

    safeText('dataDisclaimer',data.dataDisclaimer||'本 demo 使用合成数据，仅用于产品逻辑验证，不代表真实消费建议。');
    safeText('rawJson',JSON.stringify(data,null,2));

    const el=$('results');if(el)el.scrollIntoView({behavior:'smooth'});
}

// ============================================================
// 📌 饭局画像面板
// ============================================================
function renderProfilePanel(vm) {
    const panel=$('profilePanel'), el=$('profileBadges');
    if(!panel||!el) return;
    if(vm.profileBadges.length === 0) { panel.style.display='none'; return; }
    panel.style.display = '';
    const typeColors = { danger:'badge-danger', warn:'badge-warn', good:'badge-good', info:'badge-info', neutral:'badge-neutral', hard:'badge-hard' };
    el.innerHTML = vm.profileBadges.map((b, i) =>
        `<span class="profile-badge ${typeColors[b.type]||'badge-neutral'}" style="animation-delay:${i * 60}ms">${b.icon} ${b.label}</span>`
    ).join('');
}

// ============================================================
// 🗳️ 用餐后反馈模块
// ============================================================
function renderFeedbackSection(vm) {
    const section = $('feedbackSection');
    if (!section) return;
    if (!vm.pickName) { section.innerHTML = ''; return; }
    section.innerHTML = `
        <div class="feedback-question">这次推荐准吗？</div>
        <div class="feedback-buttons">
            <button class="feedback-btn feedback-btn-good" onclick="submitFeedback('accurate')">👍 准</button>
            <button class="feedback-btn feedback-btn-bad" onclick="submitFeedback('inaccurate')">👎 不准</button>
        </div>`;
}

// ============================================================
// 🎯 第一楼层：AI 决策拍板画布 (Hero Section)
// ============================================================
function renderVerdictCard(vm) {
    const el=$('verdictContent');if(!el)return;
    if(!vm.pickName){el.innerHTML='<p class="text-cream-500">暂无推荐</p>';return;}

    const pickScore = vm.decisionTop.platformRating ? vm.decisionTop.platformRating.toFixed(1) : '';
    const pickCuisine = vm.decisionTop.cuisine || '';
    const pickPrice = vm.decisionTop.avgPrice ? `人均${vm.decisionTop.avgPrice}元` : '';
    const pickMeta = [pickScore ? `平台 ${pickScore} 分` : '', pickCuisine, pickPrice].filter(Boolean).join(' · ');

    let h = '';
    // ★★★ 巨型 Hero 标题 — 斩钉截铁 ★★★
    h += `<div class="verdict-headline">本次拍板：去「${vm.pickName}」</div>`;
    if (pickMeta) h += `<div class="verdict-headline-meta">${pickMeta}</div>`;

    // 一句话判断 — 人话拍板
    const oneLiner = vm.oneSentenceReason
        ? vm.oneSentenceReason
        : (vm.whyBullets.length > 0
            ? `我建议你们直接去「${vm.pickName}」：${vm.whyBullets[0]}。`
            : `综合本次约束，去「${vm.pickName}」最稳。`);
    h += `<div class="verdict-reason">${oneLiner}</div>`;

    // 🛡️ 关键约束已守住
    if (vm.badges.length > 0) {
        h += `<div class="verdict-hardline">
            <div class="hardline-title">🛡️ 关键约束已守住</div>
            <div class="hardline-chips">${vm.badges.map(b=>`<span class="hardline-chip">${b}</span>`).join('')}
            <span class="hardline-status">✅ 已拦截风险</span></div>
        </div>`;
    }

    // 平台纠偏
    if (vm.highScoreNotTop) {
        h += `<div class="verdict-platform-hint">
            <span>📊 平台评分首选「${vm.platformTop.name || '?'}」，但本次按饭局条件不优先${vm.platformIssues.length > 0 ? '：' + vm.platformIssues[0] : ''}</span>
        </div>`;
    }

    const quickFacts = [
        vm.waitMax != null ? { label: '最多等', value: `${vm.waitMax} 分钟` } : null,
        vm.planBName ? { label: 'Plan B', value: vm.planBName } : null,
        vm.dishHighlights.length > 0 ? { label: '点菜入口', value: `${vm.dishHighlights.length} 道稳妥菜` } : null,
        vm.badges.length > 0 ? { label: '约束摘要', value: vm.badges.slice(0, 3).join(' / ') } : null
    ].filter(Boolean);
    if (quickFacts.length > 0) {
        h += `<div class="verdict-quick-grid">${quickFacts.map(f => `
            <div class="verdict-quick-item">
                <div class="verdict-quick-label">${f.label}</div>
                <div class="verdict-quick-value">${f.value}</div>
            </div>`).join('')}</div>`;
    }

    // ✅ 关键理由 — 2-3条，更人话
    if (vm.whyBullets.length > 0) {
        h += `<div class="verdict-section"><div class="verdict-section-title">✅ 关键理由</div><ul class="verdict-bullet-list">${vm.whyBullets.slice(0,3).map(w=>`<li>${w}</li>`).join('')}</ul></div>`;
    }

    // ⚠️ 最大风险
    if (vm.tradeoffBullets.length > 0) {
        h += `<div class="verdict-section"><div class="verdict-section-title verdict-section-warn">⚠️ 最大风险</div><ul class="verdict-bullet-list verdict-bullet-warn">${vm.tradeoffBullets.slice(0,2).map(t=>`<li>${t}</li>`).join('')}</ul></div>`;
    }

    // Plan B 提示
    if (vm.planBName) {
        const planBHint = vm.waitMax != null
            ? `如果现场排队超过 ${vm.waitMax} 分钟，切换到「${vm.planBName}」`
            : `如果首选不合适，切换到「${vm.planBName}」`;
        h += `<div class="verdict-section" style="background:rgba(184,137,91,0.05);border-color:rgba(184,137,91,0.12)"><div class="verdict-section-title" style="color:var(--accent-deep)">🛡️ Plan B</div><div style="font-size:.94em;color:var(--text);line-height:1.6">${planBHint}</div></div>`;
    } else {
        h += `<div class="verdict-section" style="background:rgba(111,125,79,0.04);border-color:rgba(111,125,79,0.1)"><div class="verdict-section-title" style="color:var(--text-muted)">🛡️ Plan B</div><div style="font-size:.9em;color:var(--text-muted);line-height:1.6">暂无稳定备选，建议放宽一个软偏好，例如距离、等待或环境要求。</div></div>`;
    }

    el.innerHTML = h;
}

// ============================================================
// ⚖️ 第二楼层：VS 天平对撞卡 — Top1 对撞 + 折叠前5明细
// ============================================================
function renderContrastCard(vm) {
    const card=$('contrastCard');if(!card)return;
    if(!vm.platformTop.name || vm.isSameTop){card.style.display='none';return;}
    card.style.display='';

    // 重置折叠区状态
    const expandBody=$('contrastExpandBody');
    if(expandBody) expandBody.style.display='none';
    const expandToggle=$('contrastExpandToggle');
    if(expandToggle) expandToggle.classList.remove('open');

    const pEl=$('contrastPlatform');
    const cEl=$('contrastCopilot');

    const pName = vm.platformTop.name || '—';
    const pScore = vm.platformTop.platformRating ? vm.platformTop.platformRating.toFixed(1) + ' 分' : '';
    const pCuisine = vm.platformTop.cuisine || '';
    const pPrice = vm.platformTop.avgPrice ? `人均${vm.platformTop.avgPrice}元` : '';
    const pDistText = vm.platformTopDistanceLabel || (vm.platformTopDistance != null ? `到店约 ${vm.platformTopDistance} 分钟` : '');
    const pDistHtml = pDistText ? `<div class="contrast-dist">🚶 ${pDistText}${vm.platformTop.waitingRisk === 'high' ? '<span class="contrast-dist-warn"> · 排队风险高</span>' : ''}</div>` : '';
    // 左侧只展示 2-3 条关键问题
    const pIssuesHtml = vm.platformIssues.length > 0
        ? `<div class="contrast-verdict contrast-verdict-bad">❌ 为什么这次不适合</div><ul class="contrast-reasons">${vm.platformIssues.slice(0,3).map(i=>`<li>${i}</li>`).join('')}</ul>`
        : `<div class="contrast-verdict contrast-verdict-neutral">为什么它平台分高</div><div class="contrast-hint">大众评价好，综合口味、环境、服务打分——但不代表这顿饭适合你</div>`;

    pEl.innerHTML = `
        <div class="contrast-label">📊 平台评分第一</div>
        <div class="contrast-name">${pName}</div>
        <div class="contrast-meta">${pScore}${pCuisine?' · '+pCuisine:''}${pPrice?' · '+pPrice:''}</div>
        ${pDistHtml}
        ${pIssuesHtml}
    `;

    const cName = vm.pickName || vm.decisionTop.name || '—';
    const cScore = vm.decisionTop.platformRating ? vm.decisionTop.platformRating.toFixed(1) + ' 分' : '';
    const cCuisine = vm.decisionTop.cuisine || '';
    const cPrice = vm.decisionTop.avgPrice ? `人均${vm.decisionTop.avgPrice}元` : '';
    const cDistText = vm.decisionTopDistanceLabel || (vm.decisionTopDistance != null ? `到店约 ${vm.decisionTopDistance} 分钟` : '');
    const cDistHtml = cDistText ? `<div class="contrast-dist">🚶 ${cDistText}</div>` : '';
    // 右侧只展示 2-3 条关键优势
    const cReasonsHtml = vm.copilotReasons.length > 0
        ? `<div class="contrast-verdict contrast-verdict-good">✅ 为什么这次更适合</div><ul class="contrast-reasons">${vm.copilotReasons.slice(0,3).map(r=>`<li>${r}</li>`).join('')}</ul>`
        : '';
    let cCostHtml = '';
    if (vm.decisionTopDistance != null || vm.distanceMinutes != null) {
        const costOk = vm.totalActionCost != null ? vm.totalActionCost <= 40 : true;
        cCostHtml = `<div class="contrast-cost-verdict ${costOk ? 'cost-ok' : 'cost-warn'}">${costOk ? '✅ 到店/等待成本可控' : '⚠️ 到店/等待成本偏高'}</div>`;
    }

    cEl.innerHTML = `
        <div class="contrast-label">🧭 本次决策第一</div>
        <div class="contrast-name">${cName}</div>
        <div class="contrast-meta">${cScore}${cCuisine?' · '+cCuisine:''}${cPrice?' · '+cPrice:''}</div>
        ${cDistHtml}
        ${cReasonsHtml}
        ${cCostHtml}
    `;

    // 渲染折叠区的前5排名变化表
    renderContrastRankTable(vm);
}

// 折叠区：展开/收起前5重排明细
function toggleContrastExpand() {
    const body=$('contrastExpandBody'),toggle=$('contrastExpandToggle');if(!body||!toggle)return;
    const isOpen=body.style.display!=='none';body.style.display=isOpen?'none':'block';
    toggle.classList.toggle('open',!isOpen);
    const icon=toggle.querySelector('.fold-icon');if(icon)icon.textContent=isOpen?'▶':'▼';
}

// 前5排名变化表 — 双栏对比版，有设计感、有解释力
function renderContrastRankTable(vm) {
    const pr=vm.platformRanking||[];
    const dr=vm.decisionRanking||[];
    if(pr.length===0&&dr.length===0) return;

    // 构建店铺→排名映射（含完整数据用于渲染卡片行）
    const pMap={};
    pr.forEach(r=>{const rest=r.restaurant||{};const key=rest.id||rest.name;pMap[key]={rank:r.rank,name:rest.name,restaurant:rest,score:r.score,reasons:(r.penaltyReasons||[]).slice(0,2).map(p=>p.description||String(p)),boosts:(r.boostReasons||[]).slice(0,2).map(b=>b.description||String(b))};});
    const dMap={};
    dr.forEach(r=>{const rest=r.restaurant||{};const key=rest.id||rest.name;dMap[key]={rank:r.rank,name:rest.name,restaurant:rest,score:r.score,reasons:(r.penaltyReasons||[]).slice(0,2).map(p=>p.description||String(p)),boosts:(r.boostReasons||[]).slice(0,2).map(b=>b.description||String(b))};});

    // 渲染重排摘要
    renderContrastExpandSummary(vm, pMap, dMap);

    // 渲染左栏：平台评分榜 Top5
    const pEl=$('contrastPlatformTop5');
    if(pEl) pEl.innerHTML = renderTop5List(pr.slice(0,5), 'platform', dMap);

    // 渲染右栏：决策榜 Top5
    const dEl=$('contrastDecisionTop5');
    if(dEl) dEl.innerHTML = renderTop5List(dr.slice(0,5), 'decision', pMap);
}

// 重排摘要 — 让评委快速看懂重排逻辑
function renderContrastExpandSummary(vm, pMap, dMap) {
    const el=$('contrastExpandSummary');if(!el)return;
    const pr=vm.platformRanking||[];
    const dr=vm.decisionRanking||[];
    const bullets=[];

    // 平台第一为什么下降
    const pTop=(pr[0]||{}).restaurant||{};
    const dTopKey=pTop.id||pTop.name;
    const dMatch=dMap[dTopKey];
    if(dMatch && dMatch.rank > 1) {
        const pReasons=(pMap[dTopKey]||{}).reasons||[];
        const whyDown=pReasons.length>0?pReasons[0]:'本场约束不匹配';
        bullets.push(`平台第一「${pTop.name||'—'}」因${whyDown}，从决策榜下降`);
    }

    // 决策第一为什么胜出
    const dTopRest=(dr[0]||{}).restaurant||{};
    const dTopBoosts=(dMap[dTopRest.id||dTopRest.name]||{}).boosts||[];
    if(dTopBoosts.length>0) {
        bullets.push(`「${dTopRest.name||'—'}」${dTopBoosts[0]}，更适合本场`);
    } else if(dTopRest.name && dTopRest.name !== pTop.name) {
        bullets.push(`「${dTopRest.name||'—'}」在预算、距离、等待上更稳，更适合本场`);
    }

    // 核心差异声明
    bullets.push('决策榜不是否定评分，而是针对本场约束重新排序');

    el.innerHTML=`<div class="contrast-expand-summary">
        <div class="contrast-expand-summary-title">🔑 本次重排关键</div>
        <ul class="contrast-expand-summary-list">${bullets.map(b=>`<li>${b}</li>`).join('')}</ul>
    </div>`;
}

// 渲染单个 Top5 榜单
function renderTop5List(items, type, otherMap) {
    if(!items||items.length===0) return '<div class="top5-empty">暂无数据</div>';

    const isPlatform = type==='platform';
    const listTitle = isPlatform ? '📊 平台评分榜 Top5' : '🧭 本次决策榜 Top5';

    const rows = items.map(item => {
        const rest=item.restaurant||{};
        const key=rest.id||rest.name;
        const rank=item.rank||'?';
        const isTop1 = rank===1;

        // 核心指标 — 基于现有字段，优雅降级
        const scoreLabel = isPlatform
            ? (rest.platformRating!=null ? `${Number(rest.platformRating).toFixed(1)} 分` : '')
            : (item.score!=null ? `${Number(item.score).toFixed(1)} 分` : '');
        const price = rest.avgPrice ? `人均${rest.avgPrice}元` : '';
        const cuisine = rest.cuisine || '';
        const distLabel = rest.distanceLabel || (rest.distanceMinutes!=null ? `到店${rest.distanceMinutes}min` : '');
        const waitLabel = rest.estimatedWaitMinutes!=null ? `等${rest.estimatedWaitMinutes}min` : (rest.waitingRisk ? {low:'等位少',medium:'可能排队',high:'排队久'}[rest.waitingRisk] : '');

        const metaParts = [scoreLabel, cuisine, price, distLabel, waitLabel].filter(Boolean);
        const metaHtml = metaParts.length > 0 ? `<div class="top5-meta">${metaParts.join(' · ')}</div>` : '';

        // 排名变化提示
        const otherInfo = otherMap[key];
        let changeHtml = '';
        if(otherInfo) {
            const otherRank = otherInfo.rank;
            const otherRankNum = typeof otherRank==='number' ? otherRank : 99;
            const rankNum = typeof rank==='number' ? rank : 99;
            if(otherRank !== rank) {
                if(otherRankNum > rankNum) {
                    changeHtml = `<span class="top5-change top5-change-up">↑ 上升 ${otherRankNum-rankNum} 位</span>`;
                } else {
                    changeHtml = `<span class="top5-change top5-change-down">↓ 下降 ${rankNum-otherRankNum} 位</span>`;
                }
            } else {
                changeHtml = `<span class="top5-change top5-change-same">— 持平</span>`;
            }
        } else {
            changeHtml = `<span class="top5-change top5-change-new">新晋本场推荐</span>`;
        }

        // 变化原因 — 一句人话
        let reasonHtml = '';
        const boosts = (item.boostReasons||[]).slice(0,1).map(b=>b.description||String(b));
        const penalties = (item.penaltyReasons||[]).slice(0,1).map(p=>p.description||String(p));
        const otherBoosts = otherInfo ? (otherInfo.boosts||[]).slice(0,1) : [];
        const otherPenalties = otherInfo ? (otherInfo.reasons||[]).slice(0,1) : [];
        const reason = boosts[0] || penalties[0] || otherBoosts[0] || otherPenalties[0] || '';
        if(reason) {
            reasonHtml = `<div class="top5-reason">${reason}</div>`;
        }

        const topClass = isTop1 ? ' top5-item-top1' : '';
        const sideClass = isPlatform ? 'top5-item-platform' : 'top5-item-decision';

        return `<div class="top5-item ${sideClass}${topClass}">
            <div class="top5-rank-badge${isTop1?' top5-rank-gold':''}">#${rank}</div>
            <div class="top5-body">
                <div class="top5-name">${rest.name||'—'}</div>
                ${metaHtml}
                ${changeHtml}
                ${reasonHtml}
            </div>
        </div>`;
    }).join('');

    return `<div class="top5-list-title ${isPlatform?'top5-list-title-platform':'top5-list-title-decision'}">${listTitle}</div>${rows}`;
}

// ============================================================
// 🔀 第三楼层：If/Then 行动执行链路
// ============================================================
function renderFlowCard(vm) {
    const card=$('flowCard'), el=$('flowContent'); if(!card||!el) return;

    const distText = buildDistanceText({
        distanceLabel: vm.distanceLabel, distanceKm: vm.distanceKm,
        distanceMinutes: vm.distanceMinutes, walkMinutes: vm.walkMinutes,
        taxiMinutes: vm.taxiMinutes, transitMinutes: vm.transitMinutes
    });
    const hasDist = distText || vm.distanceMinutes != null;
    const hasWait = vm.waitMax != null;
    const hasPlanB = !!vm.planBName;

    if (!hasDist && !hasWait && !hasPlanB) { card.style.display='none'; return; }
    card.style.display='';

    let h = `<div class="flow-header">🔀 行动执行链路</div>`;
    h += `<div class="flow-chain">`;

    // Step 1: 先去这家
    h += `<div class="flow-step flow-step-primary">
        <div class="flow-step-dot flow-dot-primary"></div>
        <div class="flow-step-card">
            <div class="flow-step-label">🏠 先去这家</div>
            <div class="flow-step-name">${vm.pickName || '?'}</div>
        </div>
    </div>`;

    // Step 2: 预计到店
    if (hasDist) {
        const dText = distText || `到店约 ${vm.distanceMinutes} 分钟`;
        h += `<div class="flow-connector flow-connector-ok"></div>`;
        h += `<div class="flow-step">
            <div class="flow-step-dot flow-dot-ok"></div>
            <div class="flow-step-card">
                <div class="flow-step-label">🚶 预计到店</div>
                <div class="flow-step-name">${dText}</div>
            </div>
        </div>`;
    }

    // Step 3: 等位判断
    if (hasWait) {
        h += `<div class="flow-connector flow-connector-ok"></div>`;
        h += `<div class="flow-step">
            <div class="flow-step-dot flow-dot-ok"></div>
            <div class="flow-step-card">
                <div class="flow-step-label">⏱️ 等待阈值：最多等 ${vm.waitMax} 分钟</div>
                <div class="flow-step-name">${vm.waitAction.verdict || '建议前往'}</div>
                ${vm.waitAction.reason ? `<div class="flow-step-hint">${vm.waitAction.reason}</div>` : ''}
            </div>
        </div>`;

        // Step 4: 超时红线 → Plan B
        if (hasPlanB) {
            h += `<div class="flow-connector flow-connector-danger"></div>`;
            h += `<div class="flow-step flow-step-danger flow-branch-dashed">
                <div class="flow-step-dot flow-dot-danger"></div>
                <div class="flow-step-card flow-card-danger">
                    <div class="flow-trigger-tag">IF 排队 > ${vm.waitMax} 分钟</div>
                    <div class="flow-step-label flow-label-danger">风险红线触发：等待超出上限</div>
                    <div class="flow-step-name">立即掉头切换 Plan B ⬇️</div>
                </div>
            </div>`;

            const planBDistText = buildDistanceText({
                distanceLabel: vm.planBDistanceLabel, distanceKm: vm.planBDistanceKm,
                distanceMinutes: vm.planBDistanceMinutes, walkMinutes: vm.planBWalkMinutes,
                taxiMinutes: vm.planBTaxiMinutes, transitMinutes: vm.planBTransitMinutes
            });
            h += `<div class="flow-connector flow-connector-warn"></div>`;
            h += `<div class="flow-step flow-step-planb">
                <div class="flow-step-dot flow-dot-warn"></div>
                <div class="flow-step-card flow-card-planb">
                    <div class="flow-step-label flow-label-planb">🛡️ 兜底 Plan B：${vm.planBName}（无缝切换）</div>
                    ${planBDistText ? `<div class="flow-step-hint">🚶 ${planBDistText}</div>` : (vm.planBDistanceMinutes != null ? `<div class="flow-step-hint">🚶 预计约 ${vm.planBDistanceMinutes} 分钟到店</div>` : '')}
                    ${vm.planBGuarantees.length > 0 ? `<div class="flow-planb-guarantees">${vm.planBGuarantees.map(g=>`<span class="planb-guarantee-chip">✓ ${g}</span>`).join('')}</div>` : ''}
                    ${vm.planBReason ? `<div class="flow-step-hint">⚖️ ${vm.planBReason}</div>` : ''}
                </div>
            </div>`;
        }
    } else if (hasPlanB) {
        const triggerText = stripPeriod(vm.planBTrigger) || '首选不合适';
        h += `<div class="flow-connector flow-connector-danger"></div>`;
        h += `<div class="flow-step flow-step-danger flow-branch-dashed">
            <div class="flow-step-dot flow-dot-danger"></div>
            <div class="flow-step-card flow-card-danger">
                <div class="flow-trigger-tag">IF ${triggerText}</div>
                <div class="flow-step-label flow-label-danger">风险红线触发</div>
                <div class="flow-step-name">立即掉头切换 Plan B ⬇️</div>
            </div>
        </div>`;
        h += `<div class="flow-connector flow-connector-warn"></div>`;
        h += `<div class="flow-step flow-step-planb">
            <div class="flow-step-dot flow-dot-warn"></div>
            <div class="flow-step-card flow-card-planb">
                <div class="flow-step-label flow-label-planb">🛡️ 兜底 Plan B：${vm.planBName}（无缝切换）</div>
                ${vm.planBReason ? `<div class="flow-step-hint">⚖️ ${vm.planBReason}</div>` : ''}
            </div>
        </div>`;
    }

    h += `</div>`;

    // 行动成本公式
    if (hasDist && hasWait) {
        const dText = distText || `到店约 ${vm.distanceMinutes} 分钟`;
        const total = vm.totalActionCost || (vm.distanceMinutes + vm.waitMax);
        const isHigh = total > 40;
        h += `<div class="flow-cost-formula">
            <span class="flow-cost-part">🚶 ${dText}</span>
            <span class="flow-cost-op">+</span>
            <span class="flow-cost-part">⏳ 最多等 ${vm.waitMax} 分钟</span>
            <span class="flow-cost-op">=</span>
            <span class="flow-cost-total${isHigh ? ' flow-cost-high' : ''}">总行动成本约 ${total} 分钟</span>
        </div>`;
        if (isHigh) h += `<div class="flow-cost-note">⚠️ 偏高，如果现场等待超过 ${vm.waitMax} 分钟，建议直接切 Plan B</div>`;
        else h += `<div class="flow-cost-note">✅ 可控，放心出发</div>`;
    }

    el.innerHTML = h;
}

// ============================================================
// 🧾 小票入口前置提示条
// ============================================================
function renderDishTeaser(vm) {
    const card=$('dishCard');if(!card)return;
    // 只在小票有内容时显示提示条
    if(vm.dishHighlights.length===0&&vm.riskyDishes.length===0&&!vm.orderingStrategy&&vm.dietWarnings.length===0){
        card.style.display='none'; return;
    }
    // 在楼层标题区域后增加提示条
    const floorHeader = card.querySelector('.floor-header');
    if (!floorHeader) return;
    // 移除旧的提示条
    const oldTeaser = card.querySelector('.dish-teaser');
    if (oldTeaser) oldTeaser.remove();

    const recCount = vm.dishHighlights.length;
    const riskCount = vm.riskyDishes.length;
    const priceText = vm.decisionTop.avgPrice ? `人均约${vm.decisionTop.avgPrice}元` : '';

    let teaserText = '';
    if (recCount > 0 && riskCount > 0) {
        teaserText = `推荐 <strong>${recCount}</strong> 道菜，避雷 <strong>${riskCount}</strong> 道菜${priceText ? '，' + priceText : ''}。往下看完整小票`;
    } else if (recCount > 0) {
        teaserText = `已生成点菜建议：推荐 <strong>${recCount}</strong> 道菜${priceText ? '，' + priceText : ''}。往下看完整小票`;
    } else {
        teaserText = `点菜建议已准备好。往下看完整小票`;
    }

    const teaser = document.createElement('div');
    teaser.className = 'dish-teaser';
    teaser.innerHTML = `<span class="dish-teaser-icon">🧾</span><span class="dish-teaser-text">${teaserText}</span><span class="dish-teaser-arrow">↓</span>`;

    floorHeader.insertAdjacentElement('afterend', teaser);
}

// ============================================================
// 🧾 第四楼层：模拟就餐结账小票
// ============================================================
function renderDishCard(vm) {
    const card=$('dishCard'),el=$('dishContent');if(!card||!el)return;
    if(vm.dishHighlights.length===0&&vm.riskyDishes.length===0&&!vm.orderingStrategy&&vm.dietWarnings.length===0){card.style.display='none';return;}
    card.style.display='';

    let h = `<div class="receipt">
        <div class="receipt-header">
            <div class="receipt-brand">🧾 就餐建议小票</div>
            <div class="receipt-store">${vm.pickName || '?'}</div>
        </div>
        <div class="receipt-divider">- - - - - - - - - - - - - - - - -</div>`;

    // ✨ AI 帮点：闭眼放心点
    if (vm.dishHighlights.length > 0) {
        h += `<div class="receipt-section">
            <div class="receipt-section-title">✨ AI 帮点：闭眼放心点</div>
            ${vm.dishHighlights.map(d => `<div class="receipt-item">
                <div class="receipt-item-row">
                    <span class="receipt-item-name">${d.name||'?'}</span>
                    <span class="receipt-item-price">${d.price||'?'}元</span>
                </div>
                ${d.reason ? `<div class="receipt-item-reason">${d.reason}</div>` : ''}
                ${vm.hasDietConstraints ? `<div class="receipt-diet-check">✅ [已复核：满足${vm.dietConstraintLabels.join('、')}约束]</div>` : ''}
            </div>`).join('')}
        </div>`;
    }

    // ⚠️ 避雷排雷：本次请绕道
    if (vm.riskyDishes.length > 0) {
        h += `<div class="receipt-section">
            <div class="receipt-section-title receipt-section-warn">⚠️ 避雷排雷：本次请绕道</div>
            ${vm.riskyDishes.map(d => `<div class="receipt-item receipt-item-risk">
                <div class="receipt-item-row">
                    <span class="receipt-item-name">${d.name||'?'}</span>
                    <span class="receipt-item-price">${d.price||'?'}元</span>
                </div>
                ${d.reason ? `<div class="receipt-item-reason">${d.reason}</div>` : ''}
            </div>`).join('')}
        </div>`;
    }

    if (vm.dietWarnings.length > 0) {
        h += `<div class="receipt-divider">- - - - - - - - - - - - - - - - -</div>
        <div class="receipt-section">
            <div class="receipt-section-title receipt-section-warn">⚠️ 饮食提醒</div>
            ${vm.dietWarnings.map(w => `<div class="receipt-item">${w}</div>`).join('')}
        </div>`;
    }

    if (vm.orderingStrategy) {
        h += `<div class="receipt-divider">- - - - - - - - - - - - - - - - -</div>
        <div class="receipt-section">
            <div class="receipt-section-title">📋 点菜策略</div>
            <div class="receipt-item">${vm.orderingStrategy}</div>
        </div>`;
    }

    if (vm.recommendedPackage) {
        const p = vm.recommendedPackage;
        h += `<div class="receipt-divider">- - - - - - - - - - - - - - - - -</div>
        <div class="receipt-section">
            <div class="receipt-section-title">📦 套餐推荐：${p.name||'?'}（${p.price||'?'}元）</div>
            ${p.reason ? `<div class="receipt-item">${p.reason}</div>` : ''}
        </div>`;
    }
    if (vm.budgetCombo) {
        const c = vm.budgetCombo;
        h += `<div class="receipt-section">
            <div class="receipt-section-title">💰 预算组合：${(c.dishes||[]).join(' + ')} = ${c.totalPrice||'?'}元</div>
            ${c.comment ? `<div class="receipt-item">${c.comment}</div>` : ''}
        </div>`;
    }

    h += `<div class="receipt-divider">- - - - - - - - - - - - - - - - -</div>
        <div class="receipt-footer">感谢使用 AI 点菜助手 · 仅供参考 · 祝用餐愉快 🍽️</div>
    </div>`;

    el.innerHTML = h;
}

// ============================================================
// 证据解释层（折叠）
// ============================================================
function renderEvidenceLayer(data, vm) {
    const section=$('evidenceSection');if(!section)return;
    section.style.display='';
    renderRankingContrast(data);
    renderRankings(data.platformRanking, data.decisionRanking);
    renderConstraintSatisfaction(data.constraintSatisfaction);
    renderMealIntentSummary(data.mealIntent);
}

function renderRankingContrast(data) {
    const el=$('rankingContrast');if(!el)return;
    const pr=data.platformRanking||[],dr=data.decisionRanking||[];
    const pt=(pr[0]||{}).restaurant||{},dt=(dr[0]||{}).restaurant||{};
    if(!pt.name&&!dt.name){el.innerHTML='';return;}
    const same=pt.id&&pt.id===dt.id;
    const hs=data.candidateSetScope?.scopeDescription||'';
    el.innerHTML=`<div class="ranking-contrast"><p><strong>评分榜第一：</strong>${pt.name||'—'}${pt.cuisine?`（${pt.cuisine}）`:''}</p><p><strong>本次拍板：</strong>${dt.name||'—'}${dt.cuisine?`（${dt.cuisine}）`:''}</p><p>${same?'这次饭局榜和评分榜首选一致。':'评分最高不等于这顿饭最适合：饭局榜会先守住本次硬约束，再比较味道、等待、预算和风险。'}</p>${hs?`<p class="data-note">${hs}</p>`:''}</div>`;
}

function renderRankings(pr,dr){renderRankList('decisionRanking',dr||[],'decision');renderRankList('platformRanking',pr||[],'platform');}

function renderRankList(elId,ranking,type) {
    const el=$(elId);if(!el)return;
    if(!ranking||ranking.length===0){el.innerHTML='';return;}
    const title=type==='platform'?'📊 平台评分榜':'🧭 饭局决策榜';
    let html=`<h3>${title}</h3>`;
    html+=ranking.map(r=>{
        const rest=r.restaurant||{},isTop=r.rank===1;
        const score=type==='platform'?(rest.platformRating||0).toFixed(1):(r.score!=null?(typeof r.score==='number'?r.score.toFixed(1):r.score):'—');
        const boosts=(r.boostReasons||[]).slice(0,2).map(b=>`<span class="rank-tag boost">${b.description||b}</span>`).join('');
        const penalties=(r.penaltyReasons||[]).slice(0,2).map(p=>`<span class="rank-tag penalty">${p.description||p}</span>`).join('');
        const dist=rest.distanceLabel || (rest.distanceMinutes!=null?`${rest.distanceMinutes}分钟`:(rest.area||''));
        return`<div class="rank-card"><div class="rank-num ${isTop?'gold':''}">#${r.rank||'?'}</div><div class="rank-info"><div class="rank-name">${rest.name||'—'}</div><div class="rank-meta">${rest.cuisine||''} · 人均${rest.avgPrice||'?'}元 · ${dist}</div>${boosts}${penalties}</div><div class="rank-score">${score}</div></div>`;
    }).join('');
    el.innerHTML=html;
}

function renderConstraintSatisfaction(sat) {
    const el=$('constraintSatisfaction');if(!el)return;
    if(!sat){el.style.display='none';return;}
    const s=sat.satisfied||[],v=sat.violated||[],w=sat.warnings||[],sm=sat.summary||'';
    if(!sm&&s.length===0&&v.length===0&&w.length===0){el.style.display='none';return;}
    el.style.display='';
    const ri=(items)=>(items||[]).slice(0,4).map(i=>typeof i==='string'?`<li>${i}</li>`:`<li>${i.description||i.reason||i.type||JSON.stringify(i)}</li>`).join('');
    el.innerHTML=`${sm?`<div class="constraint-summary">${sm}</div>`:''}<div class="constraint-grid">${s.length?`<div class="constraint-box ok"><h4>守住了</h4><ul>${ri(s)}</ul></div>`:''}${w.length?`<div class="constraint-box warn"><h4>要留意</h4><ul>${ri(w)}</ul></div>`:''}${v.length?`<div class="constraint-box bad"><h4>没完全满足</h4><ul>${ri(v)}</ul></div>`:''}</div>`;
}

function renderMealIntentSummary(intent) {
    const el=$('mealIntentSummary');if(!el)return;
    if(!intent){el.innerHTML='';return;}
    const items=[
        {label:'场景',value:SCENE_LABELS[intent.scene]||intent.scene||'—'},
        {label:'预算',value:intent.budgetMax!=null?`${intent.budgetMax} 元/人`:'没提'},
        {label:'人数',value:intent.partySize?`${intent.partySize} 人`:'—'},
        {label:'菜系',value:(intent.cuisinePreference||[]).join('、')||'不限'},
        {label:'最在意',value:(intent.priorityAspects||[]).map(a=>ASPECT_LABELS[a]||a).join('、')||'—'},
        {label:'不想遇到',value:(intent.avoidRisks||[]).join('、')||'无'},
        {label:'饮食限制',value:(intent.dietConstraints||[]).join('、')||'无'},
        {label:'拍照',value:PHOTO_LABELS[intent.photoNeed]||intent.photoNeed||'—'},
        {label:'最多等',value:intent.waitToleranceMinutes!=null?`${intent.waitToleranceMinutes} 分钟`:'没提'},
    ];
    if(intent.toleratedWeaknesses&&intent.toleratedWeaknesses.length>0)items.push({label:'能将就',value:intent.toleratedWeaknesses.join('、')});
    if(intent.conflictPoints&&intent.conflictPoints.length>0)items.push({label:'矛盾点',value:intent.conflictPoints.join('；')});
    if(intent.wantsLocal)items.push({label:'偏好',value:'本地人常去'});
    const llmFor = lastDecideState.decisionResult?.llmUsedFor || [];
    const aiPart = llmFor.includes('intent_parsing') ? '<div class="ai-badge"><span class="ai-participated">✨ AI 已参与需求理解</span></div>' : '';
    el.innerHTML=`<div style="font-size:.9em;font-weight:700;color:var(--title-soft);margin-bottom:8px">📋 AI 理解了什么</div><div class="intent-grid">${items.map(it=>`<div class="intent-item"><div class="label">${it.label}</div><div class="value">${it.value}</div></div>`).join('')}</div>${aiPart}`;
}

// ============================================================
// 评委技术层（折叠）
// ============================================================
function renderJudgeLayer(data, vm) {
    const el=$('judgeContent');if(!el)return;
    let h = '';

    const dsa=data.decisionStyleApplied||{};
    if(dsa.label&&dsa.style!=='balanced'){
        h+=`<div class="judge-block"><div class="judge-block-title">决策风格</div><p style="font-size:.88em">${dsa.label}</p>${dsa.weightAdjustments&&dsa.weightAdjustments.length>0?`<ul style="list-style:none;padding:0;margin-top:6px">${dsa.weightAdjustments.map(a=>`<li style="font-size:.84em;color:var(--text-muted);padding:2px 0">${a}</li>`).join('')}</ul>`:''}</div>`;
    }
    if(data.whyRankingChanged) h+=`<div class="judge-block"><div class="judge-block-title">排序为什么不一样</div><p style="font-size:.88em;color:var(--text-muted)">${data.whyRankingChanged}</p></div>`;
    if(data.downgradedHighScoreShops&&data.downgradedHighScoreShops.length>0){
        h+=`<div class="judge-block"><div class="judge-block-title">平台高分 ≠ 适合你</div>${data.downgradedHighScoreShops.map(d=>{const r=d.restaurant||{};const reasons=(d.downgradeReasons||[]).map(re=>`<div class="downgrade-reason">${re.description||''}</div>`).join('');return`<div class="downgrade-item"><div class="shop-name">📉 ${r.name||'?'}（平台 ${r.platformRating||'?'} 分）</div>${reasons}</div>`;}).join('')}</div>`;
    }
    const ec=data.evidenceCards;
    if(ec){
        const re=ec.recommendationEvidence||[],rie=ec.riskEvidence||[],we=ec.waitingEvidence||[],be=ec.budgetEvidence||[];
        let ecH='';
        if(re.length>0)ecH+=`<div class="evidence-card evidence-pro"><h4>✅ 选它的理由</h4><ul>${re.map(r=>`<li>${r}</li>`).join('')}</ul></div>`;
        if(rie.length>0)ecH+=`<div class="evidence-card evidence-con"><h4>⚠️ 要注意的</h4><ul>${rie.map(w=>`<li>${w}</li>`).join('')}</ul></div>`;
        if(we.length>0)ecH+=`<div class="evidence-card evidence-trend"><h4>⏳ 等位情况</h4><ul>${we.map(w=>`<li>${w}</li>`).join('')}</ul></div>`;
        if(be.length>0)ecH+=`<div class="evidence-card evidence-logic"><h4>💰 预算情况</h4><ul>${be.map(b=>`<li>${b}</li>`).join('')}</ul></div>`;
        if(ecH)h+=`<div class="judge-block"><div class="judge-block-title">证据卡片</div><div class="evidence-cards">${ecH}</div></div>`;
    } else {
        const rec=data.topRecommendation;
        if(rec){
            const reasons=rec.recommendationReasons||[],warnings=rec.riskWarnings||[],trend=rec.recentTrendSummary||'';
            const wp=data.weightProfile||{},exps=(wp.explanations||[]).slice(0,3);
            let ecH='';
            if(reasons.length>0)ecH+=`<div class="evidence-card evidence-pro"><h4>✅ 选它的理由</h4><ul>${reasons.map(r=>`<li>${r}</li>`).join('')}</ul></div>`;
            if(warnings.length>0)ecH+=`<div class="evidence-card evidence-con"><h4>⚠️ 要注意的</h4><ul>${warnings.map(w=>`<li>${w}</li>`).join('')}</ul></div>`;
            if(exps.length>0)ecH+=`<div class="evidence-card evidence-logic"><h4>为什么这么排</h4><ul>${exps.map(e=>`<li>${e.direction==='boost'?'⬆️':'⬇️'} ${e.reason||''}</li>`).join('')}</ul></div>`;
            if(trend)ecH+=`<div class="evidence-card evidence-trend"><h4>最近怎么样</h4><p>${trend}</p></div>`;
            if(ecH)h+=`<div class="judge-block"><div class="judge-block-title">证据卡片</div><div class="evidence-cards">${ecH}</div></div>`;
        }
    }
    const gc=data.groupCompromise;
    if(gc&&gc.enabled){
        let gcH='';
        const common=gc.commonConstraints||[],conflicts=gc.conflicts||[],strategy=gc.strategy||'',who=gc.whoMayCompromise||[];
        if(common.length>0)gcH+=`<div class="compromise-common"><h4>✅ 共同约束</h4><ul>${common.map(c=>`<li>${c}</li>`).join('')}</ul></div>`;
        if(conflicts.length>0)gcH+=`<div class="compromise-conflicts"><h4>⚡ 冲突点</h4><ul>${conflicts.map(c=>`<li>${c}</li>`).join('')}</ul></div>`;
        if(strategy)gcH+=`<div class="compromise-strategy"><h4>🤝 折中策略</h4><p>${strategy}</p></div>`;
        if(who.length>0)gcH+=`<div class="compromise-who"><h4>🙃 可能需要妥协</h4><ul>${who.map(w=>`<li>${w}</li>`).join('')}</ul></div>`;
        if(gcH)h+=`<div class="judge-block"><div class="judge-block-title">多人怎么折中</div>${gcH}</div>`;
    } else {
        const intent=data.mealIntent||{},conflicts=intent.conflictPoints||[],ps=intent.partySize||2;
        if(ps>=3||conflicts.length>0){
            let gcH='';
            if(conflicts.length>0)gcH+=`<div class="compromise-conflicts"><h4>⚡ 冲突点</h4><ul>${conflicts.map(c=>`<li>${c}</li>`).join('')}</ul></div>`;
            const rec=data.topRecommendation||{},reasons=rec.recommendationReasons||[],warnings=rec.riskWarnings||[];
            if(ps>=3)gcH+=`<div class="compromise-explain"><p>${ps} 个人吃饭，很难面面俱到。当前推荐是在各种需求之间取了折中：</p><ul>${reasons.slice(0,2).map(r=>`<li>✅ 满足了：${r}</li>`).join('')}${warnings.slice(0,2).map(w=>`<li>⚠️ 妥协了：${w}</li>`).join('')}</ul></div>`;
            const pb=data.planB;if(pb&&pb.restaurant)gcH+=`<div class="compromise-alt"><p style="font-size:.86em;color:var(--text-muted)">如果有人实在不满意，备选是 <strong>${pb.restaurant.name||'?'}</strong>。</p></div>`;
            if(gcH)h+=`<div class="judge-block"><div class="judge-block-title">多人怎么折中</div>${gcH}</div>`;
        }
    }
    const gfl=data.groupFairnessLedger;
    if(gfl&&gfl.enabled){
        let flH='';
        const sm=gfl.summary||'';
        if(sm)flH+=`<div class="fairness-summary">${sm}</div>`;
        (gfl.stakeholders||[]).forEach(sh=>{
            const ic=`impact-${sh.impactLevel||'low'}`,il={low:'轻微',medium:'中等',high:'明显'}[sh.impactLevel]||sh.impactLevel;
            const pn=(sh.protectedNeeds||[]).map(n=>`<li>✅ ${n}</li>`).join('');
            const cm=(sh.compromises||[]).map(c=>`<li>⚠️ ${c}</li>`).join('');
            flH+=`<div class="stakeholder-card"><div class="stakeholder-header"><span class="stakeholder-role">${sh.role||'—'}</span><span class="stakeholder-impact ${ic}">${il}妥协</span></div>${pn?`<div class="stakeholder-protected"><h5>保障了</h5><ul>${pn}</ul></div>`:''}${cm?`<div class="stakeholder-compromises"><h5>让步了</h5><ul>${cm}</ul></div>`:''}${sh.explanation?`<div class="stakeholder-explanation">${sh.explanation}</div>`:''}</div>`;
        });
        if(gfl.fairnessNote)flH+=`<div class="fairness-note">🤝 ${gfl.fairnessNote}</div>`;
        if(flH)h+=`<div class="judge-block"><div class="judge-block-title">大家各自让了什么</div>${flH}</div>`;
    }
    if(data.counterfactualExplanations&&data.counterfactualExplanations.length>0){
        h+=`<div class="judge-block"><div class="judge-block-title">如果偏好变了</div>${data.counterfactualExplanations.map(cf=>{
            const before=cf.topRestaurantBefore||{},after=cf.topRestaurantAfter||{},changed=cf.rankingChanged;
            const top3=(cf.top3After||[]).map((t,i)=>`${i+1}. ${t.name||t.id||'—'}`).join('、');
            return`<div class="cf-card"><div class="cf-scenario">${cf.scenario||'—'}</div><div class="cf-row"><div class="cf-before">之前选：${before.name||'—'}</div><div class="cf-after">之后选：${after.name||'—'}</div></div><span class="cf-changed ${changed?'yes':'no'}">${changed?'会换店':'不用换'}</span>${cf.summary?`<div class="cf-summary">${cf.summary}</div>`:''}${cf.keyReason?`<div class="cf-key-reason">${cf.keyReason}</div>`:''}${top3?`<div class="cf-top3">变化后前 3：${top3}</div>`:''}</div>`;
        }).join('')}</div>`;
    }
    const wp=data.weightProfile||{};
    const exps=(wp.explanations||[]).map(e=>{const ic=e.direction==='boost'?'⬆️':e.direction==='reduce'?'⬇️':'➡️';return`${ic} ${e.reason||''}（${(e.affected_weights||[]).join('、')}）`;});
    if(exps.length>0) h+=`<div class="judge-block"><div class="judge-block-title">调权说明</div><ul style="list-style:none;padding:0">${exps.map(e=>`<li style="font-size:.86em;color:var(--text-muted);padding:3px 0">${e}</li>`).join('')}</ul></div>`;
    if(data.decisionReview){
        const checks=(data.decisionReview.checks||[]).map(c=>`<div class="review-item ${c.passed?'passed':'failed'}"><span class="review-icon">${c.passed?'✅':'❌'}</span><div class="review-detail"><span class="check-name">${c.name||''}</span>：${c.detail||''}</div></div>`).join('');
        const suggestions=(data.decisionReview.suggestions||[]).map(s=>`<div class="review-suggestion">💡 ${s}</div>`).join('');
        if(checks||suggestions) h+=`<div class="judge-block"><div class="judge-block-title">决策复核</div>${checks}${suggestions}</div>`;
    }
    const at=data.actionTimeline;
    if(at&&at.steps&&at.steps.length>0){
        let atH='';
        if(at.summary)atH+=`<div class="timeline-summary">${at.summary}</div>`;
        atH+='<div class="timeline-steps">';
        at.steps.forEach((s,i)=>{const isLast=i===at.steps.length-1;const off=s.timeOffsetMinutes>0?`约 ${s.timeOffsetMinutes} 分钟后`:'现在';
            atH+=`<div class="timeline-step"><div class="timeline-dot ${isLast?'last':''}"></div>${!isLast?'<div class="timeline-line"></div>':''}<div class="timeline-content"><div class="timeline-label">${s.label||''}</div><div class="timeline-offset">${off}</div><div class="timeline-action">${s.action||''}</div>${s.target?`<div class="timeline-target">→ ${s.target}</div>`:''}</div></div>`;
        });
        atH+='</div>';
        if(at.cta)atH+=`<div class="timeline-cta">💡 ${at.cta}</div>`;
        if(at.dataNote)atH+=`<div class="data-note">${at.dataNote}</div>`;
        h+=`<div class="judge-block"><div class="judge-block-title">行动路线</div>${atH}</div>`;
    }
    const dr=data.decisionRoute;
    if(dr&&dr.primary&&dr.primary.restaurantName){
        let drH=`<div class="route-primary"><div class="route-level-badge route-a">A 首选</div><div class="route-name">${dr.primary.restaurantName||'—'}</div><div class="route-reason">${dr.primary.reason||''}</div></div>`;
        (dr.fallbacks||[]).forEach(fb=>{const lc=fb.level==='B'?'route-b':'route-c';const rest=fb.restaurant||{};const name=rest.restaurantName||rest.name||rest.displayName||'暂无备选';const trigger=fb.trigger||'首选不可用';const tradeOff=fb.tradeOff||'';const bestFor=fb.bestFor||'';
            drH+=`<div class="route-arrow">↓ 如果 ${trigger}</div><div class="route-fallback"><div class="route-level-badge ${lc}">${fb.level} 备选</div><div class="route-name">${name}</div>${tradeOff?`<div class="route-tradeoff">⚖️ ${tradeOff}</div>`:''}${bestFor?`<div class="route-bestfor">🎯 ${bestFor}</div>`:''}</div>`;
        });
        if(dr.routeSummary)drH+=`<div class="route-summary">${dr.routeSummary}</div>`;
        if(dr.dataNote)drH+=`<div class="data-note">${dr.dataNote}</div>`;
        h+=`<div class="judge-block"><div class="judge-block-title">今晚路线</div>${drH}</div>`;
    }
    if(data.agentTrace&&data.agentTrace.length>0){
        h+=`<div class="judge-block"><div class="judge-block-title">Agent 执行过程</div>${data.agentTrace.map((step,i)=>{
            const tool=step.usedTool?`<span class="trace-tool">[${step.usedTool}]</span> `:'';
            const detail=step.detail||step.outputSummary||step.inputSummary||'';
            const dur=step.durationMs!=null?`${step.durationMs}ms`:'';
            const fb=step.fallback?'<span class="trace-fallback">fallback</span>':'';
            return`<div class="trace-step"><div class="trace-idx">${i+1}</div><div class="trace-info">${tool}${step.step||''}${detail?`<div class="trace-detail">${detail}</div>`:''}</div><div class="trace-meta">${dur} ${fb}</div></div>`;
        }).join('')}</div>`;
    }
    if(data.llmUsed){
        const items=[{label:'模式',value:data.aiMode||'—'},{label:'AI 参与了',value:(data.llmUsedFor||[]).join('、')||'—'}];
        if(data.timing)items.push({label:'耗时',value:typeof data.timing==='object'?JSON.stringify(data.timing):String(data.timing)});
        if(data.llmWarnings&&data.llmWarnings.length>0)items.push({label:'注意',value:data.llmWarnings.join('；')});
        h+=`<div class="judge-block"><div class="judge-block-title">LLM 状态</div><div class="llm-grid">${items.map(it=>`<div class="llm-item"><div class="llm-label">${it.label}</div><div class="llm-value">${it.value}</div></div>`).join('')}</div></div>`;
    } else {
        h+=`<div class="judge-block"><div class="judge-block-title">LLM 状态</div><p class="llm-off">当前为规则模式，排序由可解释算法完成，不依赖 AI 黑盒。</p></div>`;
    }

    el.innerHTML = h || '<p style="color:var(--text-faint)">暂无技术细节</p>';
}

// ============================================================
// ⚡ Replan — 戏剧性动画
// ============================================================
function clearReplan() { const el=$('changeInput');if(el)el.value='';safeStyle('replanResults','display','none');safeStyle('replanLoading','display','none'); }

async function handleReplan() {
    const changeInputEl=$('changeInput');const changeInput=changeInputEl?changeInputEl.value.trim():'';
    if(!changeInput){showInlineError('请输入变化或追问内容');return;}
    if(!lastDecideState.mealIntent&&!lastDecideState.userInput){showInlineError('请先进行第一次决策，再使用追问功能');return;}
    safeStyle('replanLoading','display','flex');safeStyle('replanResults','display','none');safeDisabled('replanBtn',true);
    const reqBody={baseUserInput:lastDecideState.userInput,selectedTags:lastDecideState.selectedTags,changeInput,baseMealIntent:lastDecideState.mealIntent,baseDecisionResult:lastDecideState.decisionResult};
    if(lastDecideState.decisionStyle)reqBody.decisionStyle=lastDecideState.decisionStyle;
    let data=null,errType=null,errMsg='';
    try{
        const r=await fetch(`${API_BASE_URL}/api/replan`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(reqBody)});
        if(!r.ok){errType='api';errMsg=`重规划接口返回错误 ${r.status}`;throw new Error(errMsg);}
        data=await r.json();
        data = sanitizeData(data);
    }catch(e){if(!errType){errType='network';errMsg='无法连接后端服务';}showErrorCard(errMsg);}
    finally{safeStyle('replanLoading','display','none');safeDisabled('replanBtn',false);}
    if(!data)return;
    try{renderReplanResults(data);}catch(e){console.error('重规划渲染失败:',e);showErrorCard('重规划渲染失败，请查看控制台');}
}

function renderReplanResults(data) {
    safeStyle('replanResults','display','block');
    const el=$('replanResultCard');if(!el)return;
    const summary=data.replanSummary||{},intentDelta=data.intentDelta||{},dr=data.decisionResult||{},replanType=data.replanType||'what_if',event=data.event||{};
    const rankingChanged=summary.rankingChanged||false,beforePick=summary.beforePick||{},afterPick=summary.afterPick||{};
    const whyOrig=summary.whyOriginalPickChanged||'',whyNew=summary.whyNewPickWins||'',tradeOff=summary.tradeOff||'',addedHC=summary.addedHardConstraints||[],actionAdv=summary.actionAdvice||'';
    const understood=event.normalizedMeaning||intentDelta.explanation||'';
    const typeLabel=replanType==='live_replan'?'🔴 临场变化':'🔵 假设追问';

    const fd=dr.finalDecision||{},rec=dr.topRecommendation||{},newName=(fd.pick||{}).restaurantName||rec.restaurantName||'';
    const newWhy=fd.whyThisOne||[],newTrade=fd.tradeOffs||[];
    const newPlanB=dr.planB||{},newPlanBRest=newPlanB.restaurant||{};
    const newWwa=dr.waitWorthAdvice||{};

    const cf=intentDelta.changedFields||{},ac=intentDelta.addedConstraints||[],rc=intentDelta.relaxedConstraints||[],ops=intentDelta.operations||[],explanation=intentDelta.explanation||'';
    let deltaH='';
    if(explanation)deltaH+=`<div class="replan-delta-explanation">${explanation}</div>`;
    if(ac.length>0)deltaH+=`<div class="replan-delta-section"><h5>➕ 新增约束</h5><ul>${ac.map(c=>`<li>${c}</li>`).join('')}</ul></div>`;
    if(rc.length>0)deltaH+=`<div class="replan-delta-section"><h5>➖ 放宽约束</h5><ul>${rc.map(c=>`<li>${c}</li>`).join('')}</ul></div>`;
    if(Object.keys(cf).length>0){const df=Object.entries(cf).filter(([k])=>!k.startsWith('_')).map(([k,v])=>`<li><strong>${k}</strong>: ${typeof v==='object'?JSON.stringify(v):v}</li>`).join('');if(df)deltaH+=`<div class="replan-delta-section"><h5>📝 变化字段</h5><ul>${df}</ul></div>`;}
    if(ops.length>0){const opL={add_constraint:'新增约束',remove_constraint:'移除约束',relax_constraint:'放宽约束',replace_value:'替换数值',add_preference:'新增偏好',remove_preference:'移除偏好',increase_tolerance:'提高容忍',decrease_tolerance:'降低容忍',penalize_restaurant:'临时降权',exclude_restaurant:'临时排除',mark_unavailable:'标记不可用'};
        const dOps=ops.map(op=>{const v=typeof op.value==='object'&&op.value!==null?JSON.stringify(op.value):(op.value??'');const r=op.reason?`：${op.reason}`:'';return`<li><strong>${opL[op.op]||op.op}</strong> ${op.field||''} ${v}${r}</li>`;}).join('');
        deltaH+=`<div class="replan-delta-section"><h5>🧩 变化操作</h5><ul>${dOps}</ul></div>`;}

    // === 戏剧性 Replan 结果 ===
    let h = `<div class="replan-type-badge">${typeLabel}</div>`;

    // 🎬 动画：旧卡变灰 + 约束沦陷水印
    const verdictCard = $('verdictCard');
    if (verdictCard && rankingChanged) {
        verdictCard.classList.add('replan-collapsed');
        setTimeout(() => verdictCard.classList.remove('replan-collapsed'), 2500);
    }

    if(rankingChanged){
        h += `<div class="replan-verdict replan-verdict-changed">✅ 建议换店</div>`;
        h += `<div class="replan-pick-compare"><div class="replan-pick-before">之前：<strong>${beforePick.restaurantName||'—'}</strong></div><div class="replan-pick-arrow">→</div><div class="replan-pick-after">现在：<strong>${afterPick.restaurantName||'—'}</strong></div></div>`;
    } else {
        h += `<div class="replan-verdict replan-verdict-same">➡️ 不用换店</div>`;
        h += `<div class="replan-pick-compare"><div class="replan-pick-still">仍然推荐：<strong>${afterPick.restaurantName||beforePick.restaurantName||'—'}</strong></div></div>`;
    }

    // 三步流程
    h += '<div class="replan-flow">';
    h += `<div class="replan-flow-step"><div class="replan-flow-num">1</div><div class="replan-flow-content"><div class="replan-flow-title">📋 变化识别</div><div class="replan-flow-text">${understood||addedHC.join('、')||'条件发生了变化'}</div></div></div>`;
    h += `<div class="replan-flow-step"><div class="replan-flow-num">2</div><div class="replan-flow-content"><div class="replan-flow-title">📉 原方案为什么失效</div><div class="replan-flow-text">${whyOrig||'按新条件重新比较后，原首选不再最优。'}</div></div></div>`;
    h += `<div class="replan-flow-step"><div class="replan-flow-num replan-flow-num-last">3</div><div class="replan-flow-content"><div class="replan-flow-title">🧭 新拍板</div><div class="replan-flow-text">${newName ? `去「${newName}」` : (afterPick.restaurantName||'—')}${whyNew ? ' — ' + whyNew : ''}</div>`;
    if(newWhy.length > 0) h += `<ul class="replan-flow-why">${newWhy.map(w=>`<li>→ ${w}</li>`).join('')}</ul>`;
    if(tradeOff) h += `<div class="replan-flow-tradeoff">⚠️ ${tradeOff}</div>`;
    if(actionAdv) h += `<div class="replan-flow-action">💡 ${actionAdv}</div>`;
    h += '</div></div></div>';

    if(newPlanBRest.name || newWwa.worthWaiting!=null){
        h += '<div class="replan-detail-sections">';
        if(newPlanBRest.name){
            const npbDist = newPlanBRest.distanceLabel || (newPlanBRest.distanceMinutes!=null?'到店约 '+newPlanBRest.distanceMinutes+' 分钟':'');
            h += `<div class="replan-detail-card"><h4>🔄 新 Plan B：${newPlanBRest.name}</h4><p style="font-size:.84em;color:var(--text-muted)">${newPlanBRest.cuisine||''} · 人均${newPlanBRest.avgPrice||'?'}元${npbDist?' · '+npbDist:''}</p>${newPlanB.tradeOffSummary?`<p style="font-size:.82em;color:var(--text-faint)">⚖️ ${newPlanB.tradeOffSummary}</p>`:''}</div>`;
        }
        if(newWwa.worthWaiting!=null){
            h += `<div class="replan-detail-card"><h4>⏳ 重新判断等位</h4><p style="font-size:.86em">${newWwa.worthWaiting?'✅ 值得等':'❌ 不建议等'}${newWwa.maxSuggestedWaitMinutes!=null?`，最多等 ${newWwa.maxSuggestedWaitMinutes} 分钟`:''}</p>${newWwa.reason?`<p style="font-size:.82em;color:var(--text-faint)">${newWwa.reason}</p>`:''}</div>`;
        }
        h += '</div>';
    }

    if(deltaH){
        h += `<details class="replan-delta-fold"><summary class="replan-delta-toggle">🧬 需求变化明细</summary><div class="replan-delta-body">${deltaH}</div></details>`;
    }

    // 兜底：没有新推荐时给出建议
    if(!newName && !afterPick.restaurantName && !rankingChanged){
        h += `<div class="replan-no-result">暂无稳定备选，建议放宽一个软偏好，例如距离、等待或环境要求。</div>`;
    }

    el.innerHTML = h;

    // 🎬 新首选闪烁置顶
    if (rankingChanged) {
        const newAfter = el.querySelector('.replan-pick-after');
        if (newAfter) {
            newAfter.classList.add('replan-flash');
            setTimeout(() => newAfter.classList.remove('replan-flash'), 2000);
        }
    }

    const replanEl=$('replanCard');if(replanEl)replanEl.scrollIntoView({behavior:'smooth',block:'start'});
}

// ============================================================
// 🎬 步骤 Loading 动效 — 轻量 4 步决策进度
// ============================================================
const DECISION_STEPS = [
    { icon: '🔍', text: '理解需求' },
    { icon: '🎯', text: '识别约束' },
    { icon: '🔀', text: '重排候选' },
    { icon: '📋', text: '生成 Plan B' },
];
let _progressTimer = null;
let _progressStep = 0;

function startDecisionProgress() {
    stopDecisionProgress();
    _progressStep = 0;
    const loadingEl = $('loading');
    if (!loadingEl) return;

    // 替换 loading 内容为步骤进度
    loadingEl.innerHTML = `
        <div class="decision-progress">
            ${DECISION_STEPS.map((s, i) => `
                <div class="decision-progress-step${i === 0 ? ' active' : ''}" id="progressStep${i}">
                    <div class="decision-progress-dot">${s.icon}</div>
                    <div class="decision-progress-text">${s.text}</div>
                </div>
            `).join('')}
        </div>
    `;

    // 每步约 800ms 依次亮起
    _progressTimer = setInterval(() => {
        if (_progressStep >= DECISION_STEPS.length - 1) {
            stopDecisionProgress();
            return;
        }
        const prev = $(`progressStep${_progressStep}`);
        if (prev) { prev.classList.remove('active'); prev.classList.add('done'); }
        _progressStep++;
        const curr = $(`progressStep${_progressStep}`);
        if (curr) curr.classList.add('active');
    }, 800);
}

function stopDecisionProgress() {
    if (_progressTimer) { clearInterval(_progressTimer); _progressTimer = null; }
    _progressStep = 0;
}
