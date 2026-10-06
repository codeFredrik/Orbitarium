/**
 * CHRONICLE — World History FAQ Chatbot Client
 * Handcrafted vanilla JavaScript. No external libraries.
 */

document.addEventListener('DOMContentLoaded', () => {
  // DOM Elements
  const chatForm = document.getElementById('chat-form');
  const userInput = document.getElementById('user-input');
  const btnSubmit = document.getElementById('btn-submit');
  const btnClear = document.getElementById('btn-clear');
  const messagesContainer = document.getElementById('messages-container');
  const chatViewport = document.getElementById('chat-viewport');
  const quillIndicator = document.getElementById('quill-indicator');
  const quillStatusText = document.getElementById('quill-status-text');
  const charCounter = document.getElementById('char-counter');
  const eraChipsContainer = document.getElementById('era-chips');
  const regionSelect = document.getElementById('region-select');
  const cardsGrid = document.getElementById('cards-grid');

  // Popover elements
  const citationPopover = document.getElementById('citation-popover');
  const popBadge = document.getElementById('pop-badge');
  const popEra = document.getElementById('pop-era');
  const popTitle = document.getElementById('pop-title');
  const popSection = document.getElementById('pop-section');
  const popRegion = document.getElementById('pop-region');
  const popLink = document.getElementById('pop-link');

  // State
  let chatHistory = [];
  let activeEra = 'All';
  let activeRegion = 'All';
  let isGenerating = false;
  let activeSourceMap = new Map(); // citation_id -> source dict
  let lastUserInquiry = '';

  // Initial load
  loadTopics();
  setupTextareaAutoResize();
  setupEraChips();
  setupRegionSelect();
  setupClearButton();
  setupPopoverDismiss();

  // --------------------------------------------------------------------------
  // API & Topic Initialization
  // --------------------------------------------------------------------------

  async function loadTopics() {
    try {
      const resp = await fetch('/api/topics');
      if (!resp.ok) return;
      const data = await resp.json();
      renderStarterCards(data.starter_questions || []);

      const offlineBadge = document.getElementById('offline-dev-badge');
      if (offlineBadge) {
        if (data.offline_dev_mode) {
          offlineBadge.classList.remove('hidden');
        } else {
          offlineBadge.classList.add('hidden');
        }
      }
    } catch (err) {
      console.warn('[Chronicle] Could not fetch topics metadata:', err);
    }
  }

  function renderStarterCards(cards) {
    if (!cardsGrid) return;
    cardsGrid.innerHTML = '';
    cards.forEach((item) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'starter-card';
      btn.innerHTML = `
        <span class="starter-card-text">${escapeHtml(item.question)}</span>
        <div class="starter-card-meta">
          <span class="starter-card-era">${escapeHtml(item.era)}</span>
          <span class="starter-card-region">${escapeHtml(item.region)}</span>
        </div>
      `;
      btn.addEventListener('click', () => {
        if (isGenerating) return;
        // Select era chip if matches
        selectEraChip(item.era);
        if (item.region && regionSelect) {
          regionSelect.value = item.region;
          activeRegion = item.region;
        }
        userInput.value = item.question;
        updateCharCount();
        submitInquiry(item.question);
      });
      cardsGrid.appendChild(btn);
    });
  }

  // --------------------------------------------------------------------------
  // Filter Handlers
  // --------------------------------------------------------------------------

  function setupEraChips() {
    if (!eraChipsContainer) return;
    eraChipsContainer.addEventListener('click', (e) => {
      const chip = e.target.closest('.chip');
      if (!chip) return;
      document.querySelectorAll('#era-chips .chip').forEach((c) => {
        c.classList.remove('active');
        c.setAttribute('aria-checked', 'false');
      });
      chip.classList.add('active');
      chip.setAttribute('aria-checked', 'true');
      activeEra = chip.dataset.era || 'All';
    });
  }

  function selectEraChip(era) {
    document.querySelectorAll('#era-chips .chip').forEach((c) => {
      if (c.dataset.era === era) {
        c.classList.add('active');
        c.setAttribute('aria-checked', 'true');
        activeEra = era;
      } else {
        c.classList.remove('active');
        c.setAttribute('aria-checked', 'false');
      }
    });
  }

  function setupRegionSelect() {
    if (!regionSelect) return;
    regionSelect.addEventListener('change', () => {
      activeRegion = regionSelect.value;
    });
  }

  function setupClearButton() {
    if (!btnClear) return;
    btnClear.addEventListener('click', () => {
      if (isGenerating) return;
      chatHistory = [];
      activeSourceMap.clear();
      hidePopover();

      // Reset messages container keeping only initial welcome message
      const welcomeFolio = messagesContainer.querySelector('.welcome-folio');
      messagesContainer.innerHTML = '';
      if (welcomeFolio) {
        messagesContainer.appendChild(welcomeFolio);
      }
      userInput.value = '';
      updateCharCount();
      userInput.focus();
    });
  }

  // --------------------------------------------------------------------------
  // Textarea & Form Input
  // --------------------------------------------------------------------------

  function setupTextareaAutoResize() {
    if (!userInput) return;

    userInput.addEventListener('input', () => {
      updateCharCount();
      userInput.style.height = 'auto';
      userInput.style.height = Math.min(userInput.scrollHeight, 140) + 'px';
    });

    userInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        chatForm.dispatchEvent(new Event('submit', { cancelable: true }));
      }
    });
  }

  function updateCharCount() {
    if (!charCounter || !userInput) return;
    const len = userInput.value.length;
    charCounter.textContent = `${len} / 500`;
  }

  chatForm.addEventListener('submit', (e) => {
    e.preventDefault();
    if (isGenerating) return;
    const text = userInput.value.trim();
    if (!text) return;
    submitInquiry(text);
  });

  // --------------------------------------------------------------------------
  // Core Chat Inscription & SSE Streaming
  // --------------------------------------------------------------------------

  async function submitInquiry(queryText) {
    if (isGenerating) return;
    isGenerating = true;
    lastUserInquiry = queryText;

    // Reset textarea
    userInput.value = '';
    userInput.style.height = 'auto';
    updateCharCount();
    btnSubmit.disabled = true;

    // Render User Message Note
    appendUserMessage(queryText);

    // Show Quill typing indicator
    showQuillIndicator('Consulting historical archives...');

    // Prepare assistant manuscript folio
    const folioEl = createAssistantFolio();
    messagesContainer.appendChild(folioEl);
    const folioBody = folioEl.querySelector('.folio-body');

    scrollToBottom();

    let fullTextAccumulator = '';
    let currentSources = [];
    let activeModelName = '';
    activeSourceMap.clear();

    try {
      const payload = {
        message: queryText,
        history: chatHistory,
        era: activeEra,
        region: activeRegion,
      };

      const response = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      if (!response.ok) {
        throw new Error(`Server returned HTTP ${response.status}`);
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder('utf-8');
      let buffer = '';

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const events = parseSSE(buffer);
        buffer = events.remaining;

        for (const ev of events.parsed) {
          if (ev.event === 'status') {
            const statusObj = tryParseJSON(ev.data);
            if (statusObj && statusObj.text) {
              setQuillStatus(statusObj.text);
            }
          } else if (ev.event === 'token') {
            hideQuillIndicator();
            const tokenObj = tryParseJSON(ev.data);
            if (tokenObj && tokenObj.text) {
              fullTextAccumulator += tokenObj.text;
              renderStreamedText(folioBody, fullTextAccumulator);
              scrollToBottom();
            }
          } else if (ev.event === 'done') {
            hideQuillIndicator();
            const doneObj = tryParseJSON(ev.data);
            if (doneObj) {
              currentSources = doneObj.sources || [];
              activeModelName = doneObj.model || '';
              // Index sources into map
              currentSources.forEach((src) => {
                activeSourceMap.set(String(src.citation_id), src);
              });
            }
          } else if (ev.event === 'error') {
            hideQuillIndicator();
            const errObj = tryParseJSON(ev.data);
            fullTextAccumulator += `\n\n*[Archival Warning: ${errObj?.message || 'Inquiry disrupted'}]*`;
            renderStreamedText(folioBody, fullTextAccumulator);
          }
        }
      }

      // Finalize folio rendering
      renderFinalFolio(folioEl, fullTextAccumulator, currentSources, activeModelName);

      // Save to chat history
      chatHistory.push({ role: 'user', content: queryText });
      chatHistory.push({ role: 'assistant', content: fullTextAccumulator });

    } catch (err) {
      console.error('[Chronicle] Inscription error:', err);
      hideQuillIndicator();
      folioBody.innerHTML = `<p class="folio-paragraph" style="color: var(--seal-red);">
        An error disrupted the archives: ${escapeHtml(err.message)}. Please verify the connection or try again.
      </p>`;
    } finally {
      isGenerating = false;
      btnSubmit.disabled = false;
      scrollToBottom();
      userInput.focus();
    }
  }

  // --------------------------------------------------------------------------
  // Message & Folio DOM Creation
  // --------------------------------------------------------------------------

  function appendUserMessage(text) {
    const userWrap = document.createElement('div');
    userWrap.className = 'user-dispatch';
    userWrap.innerHTML = `
      <div class="user-dispatch-body">${escapeHtml(text)}</div>
      <div class="wax-seal-avatar" title="Scholar Dispatch">S</div>
    `;
    messagesContainer.appendChild(userWrap);
  }

  function createAssistantFolio() {
    const folio = document.createElement('article');
    folio.className = 'folio-message assistant-message';
    folio.innerHTML = `
      <div class="folio-header">
        <span class="folio-scribe">Chronicle &bull; Archivist</span>
        <span class="folio-date">${new Date().toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' })}</span>
      </div>
      <div class="folio-body"></div>
    `;
    return folio;
  }

  function renderStreamedText(container, text) {
    container.innerHTML = formatMarkdown(text, false);
    attachCitationHoverEvents(container);
  }

  function renderFinalFolio(folioEl, fullText, sources, modelName) {
    const body = folioEl.querySelector('.folio-body');
    body.innerHTML = formatMarkdown(fullText, true);
    attachCitationHoverEvents(body);

    // If sources exist, append collapsible sources drawer
    if (sources && sources.length > 0) {
      const sourcesSection = document.createElement('div');
      sourcesSection.className = 'folio-sources-section';

      const toggleBtn = document.createElement('button');
      toggleBtn.type = 'button';
      toggleBtn.className = 'sources-toggle-btn';
      toggleBtn.setAttribute('aria-expanded', 'false');
      toggleBtn.innerHTML = `
        <span>Sources &amp; Verified Annals (${sources.length})</span>
        <svg class="sources-chevron" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2">
          <polyline points="6 9 12 15 18 9"></polyline>
        </svg>
      `;

      const drawer = document.createElement('div');
      drawer.className = 'sources-scroll-drawer collapsed';

      sources.forEach((s) => {
        const item = document.createElement('div');
        item.className = 'source-item';
        item.innerHTML = `
          <div class="source-item-header">
            <span class="source-item-badge">[${s.citation_id}] ${escapeHtml(s.title)}</span>
            <span class="popover-era">${escapeHtml(s.era || '')}</span>
          </div>
          <div class="source-item-section">Section: ${escapeHtml(s.section || 'General')}</div>
          <a href="${escapeHtml(s.url)}" target="_blank" rel="noopener" class="source-item-link">
            Examine Wikipedia source record &rarr;
          </a>
        `;
        drawer.appendChild(item);
      });

      toggleBtn.addEventListener('click', () => {
        const isCollapsed = drawer.classList.contains('collapsed');
        if (isCollapsed) {
          drawer.classList.remove('collapsed');
          toggleBtn.setAttribute('aria-expanded', 'true');
        } else {
          drawer.classList.add('collapsed');
          toggleBtn.setAttribute('aria-expanded', 'false');
        }
      });

      sourcesSection.appendChild(toggleBtn);
      sourcesSection.appendChild(drawer);
      folioEl.appendChild(sourcesSection);
    }

    // Append Folio Actions: Copy & Regenerate
    const actionsRow = document.createElement('div');
    actionsRow.className = 'folio-footer-actions';
    actionsRow.innerHTML = `
      <button type="button" class="btn-folio-action btn-copy" title="Copy answer text">
        <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2">
          <rect x="9" y="9" width="13" height="13" rx="2" ry="2"></rect>
          <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path>
        </svg>
        <span>Copy</span>
      </button>
      <button type="button" class="btn-folio-action btn-regen" title="Regenerate this response">
        <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2">
          <polyline points="23 4 23 10 17 10"></polyline>
          <path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"></path>
        </svg>
        <span>Regenerate</span>
      </button>
    `;

    // Copy handler
    const copyBtn = actionsRow.querySelector('.btn-copy');
    copyBtn.addEventListener('click', async () => {
      try {
        await navigator.clipboard.writeText(fullText);
        copyBtn.querySelector('span').textContent = 'Copied!';
        setTimeout(() => {
          copyBtn.querySelector('span').textContent = 'Copy';
        }, 2000);
      } catch (err) {
        console.warn('Copy failed:', err);
      }
    });

    // Regenerate handler
    const regenBtn = actionsRow.querySelector('.btn-regen');
    regenBtn.addEventListener('click', () => {
      if (isGenerating || !lastUserInquiry) return;
      submitInquiry(lastUserInquiry);
    });

    folioEl.appendChild(actionsRow);
  }

  // --------------------------------------------------------------------------
  // Formatting: Markdown, Drop Cap, and Citations
  // --------------------------------------------------------------------------

  function formatMarkdown(raw, finalizeDropCap) {
    if (!raw) return '';

    // Split paragraphs by double newline
    const paragraphs = raw.split(/\n\s*\n/);
    let htmlResult = '';

    paragraphs.forEach((p, idx) => {
      let trimmed = p.trim();
      if (!trimmed) return;

      // Escape basic HTML
      let formatted = escapeHtml(trimmed);

      // Bold **text**
      formatted = formatted.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
      // Italic *text*
      formatted = formatted.replace(/\*(.*?)\*/g, '<em>$1</em>');
      // Inline citations [1], [2] -> clickable/hoverable buttons
      formatted = formatted.replace(/\[(\d+)\]/g, (match, id) => {
        return `<button type="button" class="citation-mark" data-cid="${id}" aria-label="Citation ${id}">[${id}]</button>`;
      });

      // Apply illuminated drop cap on first letter of first paragraph
      if (idx === 0 && formatted.length > 0) {
        // Find first alphabetical letter
        const match = formatted.match(/^([^a-zA-Z]*)([a-zA-Z])(.*)$/s);
        if (match) {
          const prefix = match[1];
          const firstChar = match[2];
          const rest = match[3];
          formatted = `${prefix}<span class="illuminated-drop-cap">${firstChar}</span>${rest}`;
        }
      }

      htmlResult += `<p class="folio-paragraph streaming-token">${formatted}</p>`;
    });

    return htmlResult;
  }

  // --------------------------------------------------------------------------
  // Citation Popover Tooltips
  // --------------------------------------------------------------------------

  function attachCitationHoverEvents(container) {
    const marks = container.querySelectorAll('.citation-mark');
    marks.forEach((mark) => {
      mark.addEventListener('mouseenter', handleCitationEnter);
      mark.addEventListener('focus', handleCitationEnter);
      mark.addEventListener('mouseleave', handleCitationLeave);
      mark.addEventListener('blur', handleCitationLeave);
      mark.addEventListener('click', (e) => {
        e.stopPropagation();
        handleCitationEnter(e);
      });
    });
  }

  function handleCitationEnter(e) {
    const mark = e.currentTarget;
    const cid = mark.dataset.cid;
    const src = activeSourceMap.get(cid);

    popBadge.textContent = `Citation [${cid}]`;
    if (src) {
      popEra.textContent = src.era || 'Historical Record';
      popTitle.textContent = src.title || 'Archival Document';
      popSection.textContent = `Section: ${src.section || 'General'}`;
      popRegion.textContent = src.region || '';
      popLink.href = src.url || '#';
      popLink.style.display = src.url ? 'inline' : 'none';
    } else {
      popEra.textContent = 'Archival Record';
      popTitle.textContent = `Verified Source Chunk [${cid}]`;
      popSection.textContent = 'Grounded from historical corpus';
      popRegion.textContent = '';
      popLink.style.display = 'none';
    }

    // Position popover right above the citation mark
    const rect = mark.getBoundingClientRect();
    const scrollTop = window.pageYOffset || document.documentElement.scrollTop;
    const scrollLeft = window.pageXOffset || document.documentElement.scrollLeft;

    citationPopover.classList.remove('hidden');

    const popoverWidth = citationPopover.offsetWidth;
    const popoverHeight = citationPopover.offsetHeight;

    let left = rect.left + scrollLeft - (popoverWidth / 2) + (rect.width / 2);
    let top = rect.top + scrollTop - popoverHeight - 8;

    // Boundary check
    if (left < 10) left = 10;
    if (left + popoverWidth > window.innerWidth - 10) {
      left = window.innerWidth - popoverWidth - 10;
    }
    if (top < scrollTop) {
      // Show below if no room above
      top = rect.bottom + scrollTop + 8;
    }

    citationPopover.style.left = `${left}px`;
    citationPopover.style.top = `${top}px`;
  }

  function handleCitationLeave(e) {
    // Delay hide slightly to allow moving into popover if needed
    setTimeout(() => {
      if (!citationPopover.matches(':hover')) {
        hidePopover();
      }
    }, 150);
  }

  function setupPopoverDismiss() {
    citationPopover.addEventListener('mouseleave', () => {
      hidePopover();
    });
    document.addEventListener('click', (e) => {
      if (!citationPopover.contains(e.target) && !e.target.classList.contains('citation-mark')) {
        hidePopover();
      }
    });
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') hidePopover();
    });
  }

  function hidePopover() {
    citationPopover.classList.add('hidden');
  }

  // --------------------------------------------------------------------------
  // UI Helpers & Indicator
  // --------------------------------------------------------------------------

  function showQuillIndicator(status) {
    if (!quillIndicator) return;
    setQuillStatus(status);
    quillIndicator.classList.remove('hidden');
  }

  function setQuillStatus(status) {
    if (quillStatusText) {
      quillStatusText.textContent = status;
    }
  }

  function hideQuillIndicator() {
    if (quillIndicator) {
      quillIndicator.classList.add('hidden');
    }
  }

  function scrollToBottom() {
    window.scrollTo({
      top: document.body.scrollHeight,
      behavior: 'smooth',
    });
  }

  function escapeHtml(str) {
    if (!str) return '';
    return str
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#039;');
  }

  // --------------------------------------------------------------------------
  // Server-Sent Events Parser
  // --------------------------------------------------------------------------

  function parseSSE(buffer) {
    const lines = buffer.split(/\r?\n/);
    const parsed = [];
    let currentEvent = 'message';
    let currentData = '';
    let remaining = '';

    for (let i = 0; i < lines.length; i++) {
      const line = lines[i];

      if (line === '') {
        // Dispatch event block
        if (currentData) {
          parsed.push({ event: currentEvent, data: currentData });
          currentEvent = 'message';
          currentData = '';
        }
      } else if (line.startsWith('event:')) {
        currentEvent = line.substring(6).trim();
      } else if (line.startsWith('data:')) {
        const val = line.substring(5).trim();
        currentData = currentData ? currentData + '\n' + val : val;
      } else {
        // Incomplete line
        if (i === lines.length - 1) {
          remaining = line;
        }
      }
    }

    return { parsed, remaining };
  }

  function tryParseJSON(str) {
    try {
      return JSON.parse(str);
    } catch {
      return null;
    }
  }
});
