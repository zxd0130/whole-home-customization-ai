(() => {
  "use strict";

  const DATA = window.DEMO_DATA;
  const NODE_LABELS = {
    route_node: "意图路由", requirement_node: "需求解析", rag_node: "知识检索",
    design_node: "设计方案", qa_node: "知识问答", cutlist_node: "拆单排版",
    bom_quote_node: "BOM 与报价", clarify_node: "需求澄清", final: "结果汇总",
  };
  const LAYER_LABELS = {rule: "规则", vector: "向量", classifier: "分类", llm_fallback: "兜底"};
  const INTENT_LABELS = {
    design_consult: "设计咨询", material_qa: "材料问答", cutlist_request: "拆单",
    quote_request: "报价", clarify: "澄清",
  };
  const DEEPSEEK_ENDPOINT = "https://api.deepseek.com/chat/completions";
  const DEEPSEEK_MODEL = "deepseek-flash";
  const DEEPSEEK_KEY_STORAGE = "wholehome_deepseek_key";

  const ui = {
    history: document.getElementById("history"),
    historyCount: document.getElementById("history-count"),
    topTitle: document.getElementById("top-title"),
    clock: document.getElementById("clock"),
    chat: document.getElementById("chat"),
    input: document.getElementById("input"),
    send: document.getElementById("send"),
    quick: document.getElementById("quick"),
    toggle: document.getElementById("deepseek-toggle"),
    modeChip: document.getElementById("mode-chip"),
    composerNote: document.getElementById("composer-note"),
    keyButton: document.getElementById("key-button"),
    keyDialog: document.getElementById("key-dialog"),
    keyForm: document.getElementById("key-form"),
    keyInput: document.getElementById("key-input"),
    keySave: document.getElementById("key-save"),
    keyCancel: document.getElementById("key-cancel"),
    keyClear: document.getElementById("key-clear"),
    keyError: document.getElementById("key-error"),
  };

  const app = {
    conversations: [],
    activeId: "",
    generating: false,
    draft: "",
    deepseekEnabled: false,
    deepseekKey: "",
  };

  function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, (char) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    }[char]));
  }

  function formatNumber(value) {
    const number = Number(value);
    if (Number.isFinite(number)) {
      return number.toLocaleString("zh-CN", {maximumFractionDigits: 1});
    }
    return String(value ?? "");
  }

  function formatMoney(value) {
    const number = Number(value);
    return Number.isFinite(number)
      ? `¥${number.toLocaleString("zh-CN", {minimumFractionDigits: 2, maximumFractionDigits: 2})}`
      : `¥${value}`;
  }

  function truncate(text, length = 18) {
    const value = String(text).replace(/\s+/g, " ").trim();
    return value.length <= length ? value : `${value.slice(0, length)}…`;
  }

  function createRecord() {
    return {
      id: `c${Date.now().toString(36)}${Math.random().toString(36).slice(2, 7)}`,
      title: "新对话",
      turns: [],
      sceneId: "",
    };
  }

  function activeRecord() {
    return app.conversations.find((record) => record.id === app.activeId) || app.conversations[0];
  }

  function promote(record) {
    const index = app.conversations.indexOf(record);
    if (index > 0) {
      app.conversations.splice(index, 1);
      app.conversations.unshift(record);
    }
  }

  function scenarioFor(text) {
    const exact = DATA.quick.find((item) => item.prompt === text);
    if (exact) return DATA.scenarios[exact.key];
    if (/板材|环保|ENF|E0|甲醛|铰链|滑轨|五金|封边/i.test(text)) return DATA.scenarios.material;
    if (/拆单|板件|开料|排版|下料/.test(text)) return DATA.scenarios.cutlist_generic;
    if (/报价|价格|多少钱|预算|费用|核价/.test(text)) return DATA.scenarios.quote_generic;
    if (/方案|设计|搭配|布局|风格/.test(text)) return DATA.scenarios.simple;
    return DATA.scenarios.clarify;
  }

  function markdown(text) {
    const inline = (value) => escapeHtml(value)
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
    return String(text).trim().split(/\n{2,}/).map((block) => {
      const lines = block.split("\n");
      if (lines.every((line) => /^\s*-\s+/.test(line))) {
        return `<ul>${lines.map((line) => `<li>${inline(line.replace(/^\s*-\s+/, ""))}</li>`).join("")}</ul>`;
      }
      return `<p>${lines.map(inline).join("<br>")}</p>`;
    }).join("");
  }

  function renderHistory() {
    ui.historyCount.textContent = String(app.conversations.length);
    ui.history.innerHTML = app.conversations.map((record) => `
      <button class="history-item${record.id === app.activeId ? " active" : ""}" data-id="${record.id}" title="${escapeHtml(record.title)}">
        ${escapeHtml(record.title)}
      </button>
    `).join("");
  }

  function renderTop() {
    ui.topTitle.textContent = activeRecord().title;
    ui.topTitle.title = activeRecord().title;
  }

  function renderQuick() {
    ui.quick.innerHTML = DATA.quick.map((item) => `
      <button class="quick-item${item.prompt === app.draft ? " active" : ""}" data-prompt="${escapeHtml(item.prompt)}">
        ${escapeHtml(item.label)}
      </button>
    `).join("");
  }

  function updateSend() {
    ui.send.disabled = app.generating || ui.input.value.trim() === "";
  }

  function setDraft(prompt) {
    app.draft = prompt;
    ui.input.value = prompt;
    renderQuick();
    updateSend();
    ui.input.focus();
  }

  function setGenerating(value) {
    app.generating = value;
    updateSend();
    updateMode();
  }

  function updateMode() {
    ui.toggle.checked = app.deepseekEnabled;
    ui.toggle.disabled = app.generating;
    ui.modeChip.textContent = app.deepseekEnabled
      ? "DeepSeek · 直接回答"
      : "本地流程 · 知识 / 拆单 / 报价";
    ui.composerNote.textContent = app.deepseekEnabled
      ? "当前消息发给 DeepSeek（浏览器直连）"
      : "静态演示 · 全部计算在浏览器内完成";
    ui.keyButton.classList.toggle("configured", Boolean(app.deepseekKey));
    ui.keyButton.title = app.deepseekKey
      ? "DeepSeek 密钥已配置（仅当前标签页）"
      : "配置 DeepSeek API 密钥";
  }

  function openKeyDialog() {
    ui.keyInput.value = app.deepseekKey;
    ui.keyError.textContent = "";
    ui.keyClear.hidden = !app.deepseekKey;
    if (typeof ui.keyDialog.showModal === "function") {
      ui.keyDialog.showModal();
    } else {
      ui.keyDialog.setAttribute("open", "");
    }
    ui.keyInput.focus();
  }

  function closeKeyDialog() {
    if (typeof ui.keyDialog.close === "function") {
      ui.keyDialog.close();
    } else {
      ui.keyDialog.removeAttribute("open");
    }
  }

  function saveKey() {
    const key = ui.keyInput.value.trim();
    if (!key) {
      ui.keyError.textContent = "请输入 DeepSeek API 密钥。";
      return;
    }
    try {
      sessionStorage.setItem(DEEPSEEK_KEY_STORAGE, key);
    } catch (error) {
      // Session storage can be unavailable in private modes; keep the key in memory.
    }
    app.deepseekKey = key;
    app.deepseekEnabled = true;
    closeKeyDialog();
    updateMode();
  }

  function clearKey() {
    try {
      sessionStorage.removeItem(DEEPSEEK_KEY_STORAGE);
    } catch (error) {
      // Ignore unavailable storage.
    }
    app.deepseekKey = "";
    app.deepseekEnabled = false;
    closeKeyDialog();
    updateMode();
  }

  function scrollToLatestTurn() {
    const turns = document.querySelectorAll(".turn");
    if (turns.length) {
      turns[turns.length - 1].scrollIntoView({block: "start", behavior: "smooth"});
    } else {
      window.scrollTo({top: 0, behavior: "smooth"});
    }
  }

  function placeholder(text) {
    return `<aside class="demo-card demo-empty"><strong>该模块数据待接入 · 当前为占位</strong><p class="demo-subtle">${escapeHtml(text)}</p></aside>`;
  }

  function table(headers, rows, variant = "") {
    const head = headers.map((header) => `<th>${escapeHtml(header)}</th>`).join("");
    const body = rows.map((row) => `<tr>${row.map((value) => {
      if (Array.isArray(value)) value = value.join("、");
      if (typeof value === "number") return `<td class="number">${formatNumber(value)}</td>`;
      const number = Number(value);
      if (typeof value === "string" && value !== "" && value.trim() === value && Number.isFinite(number)) {
        return `<td class="number" title="${escapeHtml(value)}">${formatNumber(value)}</td>`;
      }
      return `<td>${escapeHtml(value)}</td>`;
    }).join("")}</tr>`).join("");
    return `<div class="table-wrap ${variant}"><table class="demo-table"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
  }

  function tracePanel(scenario) {
    const trace = scenario.trace || [];
    if (!trace.length) return placeholder("生成后可查看节点顺序和耗时。");
    const chain = trace.map((item) => NODE_LABELS[item.node] || item.node).join(" → ");
    const total = trace.reduce((sum, item) => sum + item.latency_ms, 0);
    const cards = trace.map((item) => {
      const opened = item.node === "route_node" || item.node === "clarify_node" ? " open" : "";
      return `<details class="demo-card"${opened}>
        <summary><strong>${escapeHtml(NODE_LABELS[item.node] || item.node)}</strong>
          <code>${escapeHtml(item.node)}</code>
          <span class="demo-pill ${escapeHtml(item.route_layer)}">${escapeHtml(item.route_layer)}</span>
          <span class="elapsed">${Number(item.latency_ms).toFixed(1)} ms</span></summary>
        <div class="trace-body">
          <section><h3>输入摘要</h3><pre class="demo-summary">${escapeHtml(item.input_summary)}</pre></section>
          <section><h3>输出摘要</h3><pre class="demo-summary">${escapeHtml(item.output_summary)}</pre></section>
        </div>
      </details>`;
    }).join("");
    return `<p class="route-head">${escapeHtml(chain)}</p>
      <p class="demo-subtle">${escapeHtml(LAYER_LABELS[trace[0].route_layer] || trace[0].route_layer)}命中 · ${trace.length} 个节点 · 节点累计 ${total.toFixed(1)} ms</p>
      <div class="timeline">${cards}</div>`;
  }

  function routePanel(scenario) {
    if (!scenario.route) return placeholder("生成后可比较四层的候选与置信度。");
    let passed = false;
    const cards = (scenario.routeLayers || []).map((layer) => {
      const selected = layer.layer === scenario.route.routeLayer;
      const badge = selected ? '<span class="demo-pill hit">命中</span>' : '<span class="demo-pill">未命中</span>';
      const preview = passed ? '<p class="demo-subtle layer-preview">候选预览</p>' : "";
      const candidates = layer.candidates.length ? layer.candidates.map((candidate) => `
        <li><strong>${escapeHtml(INTENT_LABELS[candidate.intent] || candidate.intent)}</strong> · ${(candidate.score * 100).toFixed(1)}%
          <br><code>${escapeHtml(candidate.intent)}</code>
          <p class="demo-subtle">${escapeHtml(candidate.reason)}</p></li>`).join("")
        : '<li class="demo-subtle">未发现规则关键词。</li>';
      passed = passed || selected;
      return `<article class="demo-card"><div class="layer-head"><h3>${escapeHtml(LAYER_LABELS[layer.layer] || layer.layer)}</h3>${badge}</div>
        ${preview}<ul class="candidates">${candidates}</ul></article>`;
    }).join("");
    const route = scenario.route;
    return `<p class="route-head">分类阈值 75%。命中层之后展示候选预览。</p>
      <div class="layer-grid">${cards}</div>
      <section class="demo-card route-result"><h3>最终 RouteResult</h3><dl>
        <div><dt>intent</dt><dd>${escapeHtml(INTENT_LABELS[route.intent] || route.intent)}<br><code>${escapeHtml(route.intent)}</code></dd></div>
        <div><dt>confidence</dt><dd>${(route.confidence * 100).toFixed(1)}%</dd></div>
        <div><dt>route_layer</dt><dd>${escapeHtml(LAYER_LABELS[route.routeLayer] || route.routeLayer)} · <code>${escapeHtml(route.routeLayer)}</code></dd></div>
      </dl><p>${escapeHtml(route.reason)}</p></section>`;
  }

  function requirementPanel(scenario) {
    if (!scenario.requirement) return placeholder("设计、拆单或报价分支会生成需求卡片。");
    const missing = scenario.missingLabels.length
      ? scenario.missingLabels.map((label) => `<span class="demo-pill missing">${escapeHtml(label)}</span>`).join("")
      : '<span class="demo-subtle">无</span>';
    const fields = `<pre class="demo-pre">${escapeHtml(JSON.stringify(scenario.requirement, null, 2))}</pre>`;
    let reasons = "";
    if (scenario.design) {
      const sentences = scenario.design.trim().split(/(?<=[。！？])\s*/).filter(Boolean);
      const rows = [...sentences.slice(0, 2), sentences.slice(2).join(" ")].filter(Boolean);
      reasons = `<section class="demo-card design-reasons"><h3>推荐理由</h3><ol>${rows.map((row) => `<li>${escapeHtml(row)}</li>`).join("")}</ol></section>`;
    } else {
      reasons = placeholder("推荐理由由设计分支生成。");
    }
    return `<div class="requirement-grid">
      <section class="demo-card"><h3>结构化需求</h3>${fields}</section>
      <section class="demo-card"><h3>missing_slots</h3><div class="slots">${missing}</div></section>
    </div>${reasons}`;
  }

  function knowledgePanel(scenario) {
    if (!scenario.docs.length) return placeholder("材料问答和设计分支会在此展示命中的文档。");
    const caption = scenario.knowledge && scenario.knowledge.query
      ? `<p class="demo-subtle">本轮知识检索 · ${escapeHtml(scenario.knowledge.topic || "")} · ${escapeHtml(scenario.knowledge.query)}</p>`
      : "";
    const cards = scenario.docs.map((doc) => `
      <article class="demo-card">
        <h3>${escapeHtml(doc.title)}</h3>
        <p class="demo-subtle">引用【${escapeHtml(doc.doc_id)} · ${escapeHtml(doc.title)}】 · 关键词覆盖率 ${(doc.keyword_coverage * 100).toFixed(1)}%</p>
        <p>${escapeHtml(doc.matching_paragraph)}</p>
        <details><summary>所属父块 · ${escapeHtml(doc.title)}</summary><div class="parent-text">${escapeHtml(doc.parent_text)}</div></details>
      </article>`).join("");
    return `${caption}<div class="docs">${cards}</div>`;
  }

  function quotePanel(scenario) {
    if (!scenario.cutlist) return placeholder("拆单和报价分支会在此展示板件与排版。");
    const cutlist = scenario.cutlist;
    const panels = cutlist.panels.map((panel) => [
      panel.name, panel.width_mm, panel.height_mm, panel.thickness_mm,
      panel.edge_banding, panel.grain_direction, panel.material,
    ]);
    const board = table(["名称", "宽（mm）", "高（mm）", "厚（mm）", "封边", "纹理", "材料"], panels, "board-table");
    const metrics = `<div class="metric-row">
      <div class="demo-metric"><span class="demo-subtle">标准板数量</span><strong>${formatNumber(cutlist.boardCount)} 张</strong></div>
      <div class="demo-metric"><span class="demo-subtle">利用率</span><strong>${Number(cutlist.utilization).toFixed(1)}%</strong></div>
      <div class="demo-metric"><span class="demo-subtle">板件数</span><strong>${cutlist.panels.length} 件</strong></div>
    </div>`;
    let quote = "";
    if (scenario.bom.length && scenario.quote) {
      const bomRows = scenario.bom.map((item) => [
        item.category, item.name, item.spec, item.qty, item.unit,
        item.unit_price, item.total_price, item.store_id,
      ]);
      const quoteRows = scenario.quote.items.map((item) => [
        item.category, item.name, item.spec, item.qty, item.unit,
        item.unit_price, item.total_price, item.store_id,
      ]);
      quote = `<h4 class="subhead">原始 BOM</h4>${table(["品类", "名称", "规格", "数量", "单位", "单价（元）", "金额（元）", "门店 ID"], bomRows)}
        <h4 class="subhead">报价汇总 · ${escapeHtml(scenario.quote.quote_mode)}</h4>
        ${table(["品类", "名称", "规格", "数量", "单位", "单价（元）", "金额（元）", "门店 ID"], quoteRows)}
        <div class="metric-row">
          <div class="demo-metric"><span class="demo-subtle">税前小计</span><strong>${formatMoney(scenario.quote.subtotal)}</strong></div>
          <div class="demo-metric"><span class="demo-subtle">税额</span><strong>${formatMoney(scenario.quote.tax)}</strong></div>
          <div class="demo-metric total"><span class="demo-subtle">含税合计</span><strong>${formatMoney(scenario.quote.total)}</strong></div>
        </div>`;
    } else {
      quote = placeholder("报价分支会生成 BOM 和报价汇总。");
    }
    return `<div class="quote-grid">
      <div><h4 class="subhead">板件表</h4>${board}</div>
      <div><h4 class="subhead">标准板排版</h4><div class="diagram">${cutlist.svg}</div>
        <p class="demo-subtle">2440 × 1220 mm · 锯缝 4 mm · 可悬停查看板件尺寸</p></div>
    </div>${metrics}${quote}`;
  }

  function architecturePanel() {
    const rows = DATA.architecture.map((row) => [
      `${row.capability}\n${row.mock}`, row.replacement,
    ]);
    return table(["当前 mock", "生产替换"], rows, "architecture-table");
  }

  function detailsHtml(scenario, showNote) {
    const tabs = [
      ["trace", "编排追踪"], ["route", "意图路由"], ["requirement", "需求卡片"],
      ["knowledge", "知识检索"], ["quote", "拆单与报价"], ["architecture", "架构说明"],
    ];
    return `<details class="demo-details" open>
      <summary>演示详情</summary>
      <div class="details-body">
        ${showNote ? '<p class="demo-subtle static-note">静态演示：当前问题复用了同类预置场景的真实运行结果。</p>' : ""}
        <div class="tabs">${tabs.map(([key, label], index) => `<button class="tab${index === 0 ? " active" : ""}" data-tab="${key}">${label}</button>`).join("")}</div>
        <div class="panel active" data-panel="trace">${tracePanel(scenario)}</div>
        <div class="panel" data-panel="route">${routePanel(scenario)}</div>
        <div class="panel" data-panel="requirement">${requirementPanel(scenario)}</div>
        <div class="panel" data-panel="knowledge">${knowledgePanel(scenario)}</div>
        <div class="panel" data-panel="quote">${quotePanel(scenario)}</div>
        <div class="panel" data-panel="architecture">${architecturePanel()}</div>
      </div>
    </details>`;
  }

  function renderConversation() {
    const record = activeRecord();
    if (!record.turns.length) {
      ui.chat.innerHTML = `<section class="welcome">
        <span class="brand-mark" aria-hidden="true">AI</span>
        <h1>今天想定制什么？</h1>
        <p>问问柜体适合什么板材，或输入尺寸、风格和预算。</p>
      </section>`;
      return;
    }
    const html = record.turns.map((turn, index) => {
      const latest = index === record.turns.length - 1;
      const direct = turn.mode === "deepseek";
      const answer = turn.pending
        ? '<div class="answer"><span class="thinking">正在思考…</span></div>'
        : `<div class="answer">${markdown(turn.answer)}</div>`;
      const note = !turn.pending && turn.answerNote
        ? `<div class="answer-note">${escapeHtml(turn.answerNote)}</div>`
        : "";
      const details = latest && turn.scenario && !turn.pending
        ? detailsHtml(turn.scenario, turn.question !== turn.scenario.question)
        : "";
      return `<div class="turn">
        <div class="turn-user"><p>${escapeHtml(turn.question)}</p></div>
        <div class="assistant">
          <div class="assistant-head"><span class="brand-mark" aria-hidden="true">AI</span><strong>${direct ? "DeepSeek" : "全屋定制 AI"}</strong></div>
          ${answer}
          ${note}
          ${details}
        </div>
      </div>`;
    }).join("");
    ui.chat.innerHTML = html;
    ui.chat.querySelectorAll(".demo-details").forEach((details) => {
      details.querySelectorAll(".tab").forEach((button) => {
        button.addEventListener("click", () => {
          details.querySelectorAll(".tab").forEach((item) => item.classList.toggle("active", item === button));
          details.querySelectorAll(".panel").forEach((panel) => {
            panel.classList.toggle("active", panel.dataset.panel === button.dataset.tab);
          });
        });
      });
    });
  }

  function renderAll() {
    renderHistory();
    renderTop();
    renderQuick();
    renderConversation();
    updateSend();
  }

  function typeAnswer(element, text, done) {
    element.classList.add("typing");
    let index = 0;
    const tick = () => {
      index = Math.min(text.length, index + 3 + Math.floor(Math.random() * 4));
      element.textContent = text.slice(0, index);
      if (index < text.length) {
        window.setTimeout(tick, 14);
      } else {
        element.classList.remove("typing");
        element.innerHTML = markdown(text);
        done();
      }
    };
    tick();
  }

  function startTurn(text, turn) {
    const record = activeRecord();
    record.turns.push(turn);
    if (record.turns.length === 1) record.title = truncate(text);
    promote(record);
    app.draft = "";
    ui.input.value = "";
    setGenerating(true);
    renderHistory();
    renderTop();
    renderQuick();
    renderConversation();
    scrollToLatestTurn();
    return {record, answer: ui.chat.querySelector(".turn:last-child .answer")};
  }

  function sendMessage() {
    const text = ui.input.value.trim();
    if (!text || app.generating) return;
    if (app.deepseekEnabled) {
      sendDeepSeek(text);
      return;
    }
    const scenario = scenarioFor(text);
    const turn = {question: text, answer: "", pending: true, scenario};
    const {answer} = startTurn(text, turn);
    window.setTimeout(() => {
      typeAnswer(answer, scenario.answer, () => {
        turn.answer = scenario.answer;
        turn.pending = false;
        setGenerating(false);
        renderAll();
        scrollToLatestTurn();
      });
    }, 420);
  }

  async function sendDeepSeek(text) {
    if (!app.deepseekKey) {
      openKeyDialog();
      return;
    }
    const turn = {question: text, answer: "", pending: true, mode: "deepseek", answerNote: ""};
    const {record, answer: answerElement} = startTurn(text, turn);
    const prior = record.turns.slice(0, -1)
      .filter((item) => item.mode === "deepseek" && item.answer && !item.answerNote)
      .slice(-6);
    const messages = [];
    for (const item of prior) {
      messages.push({role: "user", content: item.question});
      messages.push({role: "assistant", content: item.answer});
    }
    messages.push({role: "user", content: text});

    let content = "";
    let finished = false;
    let lengthLimited = false;
    answerElement.classList.add("typing");
    try {
      const response = await fetch(DEEPSEEK_ENDPOINT, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${app.deepseekKey}`,
        },
        body: JSON.stringify({
          model: DEEPSEEK_MODEL,
          thinking: {type: "disabled"},
          max_tokens: 1536,
          stream: true,
          messages,
        }),
      });
      if (!response.ok) {
        let detail = "";
        try {
          const body = await response.json();
          detail = body?.error?.message || "";
        } catch (error) {
          // The error body may not be JSON.
        }
        throw new Error(`HTTP ${response.status}${detail ? `：${detail}` : ""}`);
      }
      if (!response.body) throw new Error("浏览器未收到流式响应");
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      while (!finished) {
        const {done, value} = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, {stream: true});
        let newline = buffer.indexOf("\n");
        while (newline >= 0) {
          const line = buffer.slice(0, newline).replace(/\r$/, "");
          buffer = buffer.slice(newline + 1);
          newline = buffer.indexOf("\n");
          if (!line.startsWith("data:")) continue;
          const data = line.slice(5).trim();
          if (data === "[DONE]") {
            finished = true;
            break;
          }
          let event;
          try {
            event = JSON.parse(data);
          } catch (error) {
            continue;
          }
          if (event.error) throw new Error(event.error.message || "DeepSeek 流式错误");
          const choice = event.choices?.[0];
          if (choice?.finish_reason === "length") lengthLimited = true;
          const delta = choice?.delta?.content;
          if (typeof delta === "string" && delta) {
            content += delta;
            answerElement.textContent = content;
          }
        }
      }
      if (!content.trim()) throw new Error("DeepSeek 返回了空回答");
      turn.answer = content.trim();
      turn.pending = false;
      if (lengthLimited) turn.answerNote = "本次回答达到长度上限，可发送「继续」。";
      else if (!finished) turn.answerNote = "流式连接提前中断，以上为已接收内容。";
    } catch (error) {
      turn.answer = content.trim();
      turn.pending = false;
      turn.answerNote = `DeepSeek 调用失败：${error?.message || error}`;
    }
    setGenerating(false);
    renderAll();
    scrollToLatestTurn();
  }

  function startNewChat() {
    if (app.generating) return;
    let record = app.conversations.find((item) => !item.turns.length);
    if (record) {
      promote(record);
    } else {
      record = createRecord();
      app.conversations.unshift(record);
    }
    app.activeId = record.id;
    app.draft = "";
    ui.input.value = "";
    renderAll();
  }

  function switchChat(id) {
    if (app.generating || id === app.activeId) return;
    app.activeId = id;
    app.draft = "";
    ui.input.value = "";
    renderAll();
    scrollToLatestTurn();
  }

  function updateClock() {
    const now = new Date();
    ui.clock.dateTime = now.toISOString();
    ui.clock.textContent = new Intl.DateTimeFormat("zh-CN", {
      hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23",
    }).format(now);
  }

  ui.history.addEventListener("click", (event) => {
    const item = event.target.closest(".history-item");
    if (item) switchChat(item.dataset.id);
  });

  ui.quick.addEventListener("click", (event) => {
    const item = event.target.closest(".quick-item");
    if (item) setDraft(item.dataset.prompt);
  });

  document.querySelector(".new-chat").addEventListener("click", startNewChat);
  ui.send.addEventListener("click", sendMessage);

  ui.toggle.addEventListener("change", () => {
    if (ui.toggle.checked && !app.deepseekKey) {
      app.deepseekEnabled = false;
      updateMode();
      openKeyDialog();
      return;
    }
    app.deepseekEnabled = ui.toggle.checked;
    updateMode();
  });

  ui.keyButton.addEventListener("click", openKeyDialog);
  ui.keySave.addEventListener("click", saveKey);
  ui.keyCancel.addEventListener("click", closeKeyDialog);
  ui.keyClear.addEventListener("click", clearKey);
  ui.keyForm.addEventListener("submit", (event) => {
    event.preventDefault();
    saveKey();
  });
  ui.keyDialog.addEventListener("click", (event) => {
    if (event.target === ui.keyDialog) closeKeyDialog();
  });

  ui.input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      sendMessage();
    }
  });

  ui.input.addEventListener("input", () => {
    if (app.draft && ui.input.value !== app.draft) {
      app.draft = "";
      renderQuick();
    }
    updateSend();
  });

  try {
    app.deepseekKey = sessionStorage.getItem(DEEPSEEK_KEY_STORAGE) || "";
  } catch (error) {
    app.deepseekKey = "";
  }
  app.deepseekEnabled = Boolean(app.deepseekKey);

  const first = createRecord();
  app.conversations.push(first);
  app.activeId = first.id;
  renderAll();
  updateMode();
  updateClock();
  window.setInterval(updateClock, 1000);
})();


