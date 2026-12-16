(() => {
    "use strict";

    const { getCsrfToken, escapeHtml, showToast } = window.DocuMindUtils;

    const initialDataEl = document.getElementById("initial-chat-data");
    if (!initialDataEl) return;

    let initialState = { sessionId: "", indexedCount: 0, messages: [] };
    try {
        initialState = JSON.parse(initialDataEl.textContent || "{}");
    } catch {
        initialState = { sessionId: "", indexedCount: 0, messages: [] };
    }

    const state = {
        sessionId: initialState.sessionId || "",
        indexedCount: initialState.indexedCount || 0,
        isLoading: false,
    };

    const els = {
        sidebar: document.getElementById("chat-sidebar"),
        openSidebarBtn: document.getElementById("open-sidebar-btn"),
        closeSidebarBtn: document.getElementById("close-sidebar-btn"),
        newChatBtn: document.getElementById("new-chat-btn"),
        clearHistoryBtn: document.getElementById("clear-history-btn"),
        scopeRadios: document.querySelectorAll('input[name="scope-mode"]'),
        docCheckboxes: document.querySelectorAll(".doc-filter-checkbox"),
        selectAllBtn: document.getElementById("select-all-docs-btn"),
        clearDocsBtn: document.getElementById("clear-docs-btn"),
        scopeSummary: document.getElementById("chat-scope-summary"),
        sessionTitle: document.getElementById("chat-session-title"),
        messagesContainer: document.getElementById("chat-messages"),
        welcomeBlock: document.getElementById("chat-welcome"),
        errorBanner: document.getElementById("chat-error-banner"),
        chatForm: document.getElementById("chat-form"),
        chatInput: document.getElementById("chat-input"),
        sendBtn: document.getElementById("send-btn"),
    };

    function formatAnswerHtml(rawText) {
        const escaped = escapeHtml(rawText || "");
        // Inline code formatting on escaped text
        const withCode = escaped.replace(/`([^`]+)`/g, "<code>$1</code>");
        const bolded = withCode.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
        const lines = bolded.split("\n");
        const htmlParts = [];
        let inList = false;

        for (const line of lines) {
            const bulletMatch = line.match(/^\s*[-*]\s+(.*)$/);
            if (bulletMatch) {
                if (!inList) {
                    htmlParts.push("<ul>");
                    inList = true;
                }
                htmlParts.push(`<li>${bulletMatch[1]}</li>`);
            } else {
                if (inList) {
                    htmlParts.push("</ul>");
                    inList = false;
                }
                if (line.trim()) {
                    htmlParts.push(`<p>${line}</p>`);
                }
            }
        }
        if (inList) {
            htmlParts.push("</ul>");
        }
        return htmlParts.join("") || `<p>${escaped}</p>`;
    }

    function getScopeMode() {
        const checked = Array.from(els.scopeRadios).find((r) => r.checked);
        return checked ? checked.value : "all";
    }

    function getSelectedDocumentIds() {
        if (getScopeMode() === "all") return null;
        return Array.from(els.docCheckboxes)
            .filter((cb) => !cb.disabled && cb.checked)
            .map((cb) => cb.value);
    }

    function updateScopeSummary() {
        const mode = getScopeMode();
        if (mode === "all") {
            els.scopeSummary.textContent = `Querying all indexed documents (${state.indexedCount})`;
            return;
        }
        const selected = getSelectedDocumentIds() || [];
        if (selected.length === 0) {
            els.scopeSummary.textContent = "No documents selected — pick at least one in the sidebar";
        } else if (selected.length === 1) {
            const cb = Array.from(els.docCheckboxes).find((c) => c.value === selected[0]);
            const name = cb?.dataset.filename || "1 document";
            els.scopeSummary.textContent = `Querying 1 selected document: ${name}`;
        } else {
            els.scopeSummary.textContent = `Querying ${selected.length} selected documents`;
        }
    }

    function showError(message) {
        els.errorBanner.textContent = message;
        els.errorBanner.classList.remove("hidden");
    }

    function clearError() {
        els.errorBanner.textContent = "";
        els.errorBanner.classList.add("hidden");
    }

    function scrollToBottom() {
        els.messagesContainer.scrollTop = els.messagesContainer.scrollHeight;
    }

    function renderMessage(msg) {
        if (els.welcomeBlock) {
            els.welcomeBlock.classList.add("hidden");
        }

        const row = document.createElement("article");
        row.className = `message-row message-row--${msg.role === "user" ? "user" : "assistant"}`;

        const roleLabel = msg.role === "user" ? "You" : "DocuMind";
        const modelTag = msg.role === "assistant" && msg.model_used
            ? `<span class="mono">${escapeHtml(msg.model_used)}</span>`
            : "";

        let sourcesHtml = "";
        if (msg.role === "assistant" && Array.isArray(msg.sources) && msg.sources.length > 0) {
            const cards = msg.sources
                .map((src) => {
                    const locParts = [];
                    if (src.page_label) locParts.push(src.page_label);
                    locParts.push(`chunk #${src.chunk_index}`);
                    return `
                        <div class="source-card">
                            <div class="source-card-header">
                                <span class="source-file" title="${escapeHtml(src.filename)}">[${src.source_number}] ${escapeHtml(src.filename)}</span>
                                <span class="source-loc">${escapeHtml(locParts.join(" · "))}</span>
                            </div>
                            <p class="source-excerpt">${escapeHtml(src.excerpt || "")}</p>
                        </div>`;
                })
                .join("");

            sourcesHtml = `
                <div class="sources-box">
                    <div class="sources-title">Sources (${msg.sources.length})</div>
                    <div class="sources-list">${cards}</div>
                </div>`;
        }

        row.innerHTML = `
            <div class="message-meta">
                <span>${roleLabel}</span>
                ${modelTag}
            </div>
            <div class="message-bubble">
                <div class="message-text">${formatAnswerHtml(msg.content)}</div>
                ${sourcesHtml}
            </div>`;

        els.messagesContainer.appendChild(row);
        scrollToBottom();
    }

    function createLoadingRow() {
        if (els.welcomeBlock) {
            els.welcomeBlock.classList.add("hidden");
        }
        const row = document.createElement("article");
        row.className = "message-row message-row--assistant";
        row.id = "chat-loading-row";
        row.innerHTML = `
            <div class="message-meta"><span>DocuMind</span></div>
            <div class="message-bubble">
                <div class="loading-bubble">
                    <span class="spinner" aria-hidden="true"></span>
                    <span>Searching documents and generating answer...</span>
                </div>
            </div>`;
        els.messagesContainer.appendChild(row);
        scrollToBottom();
        return row;
    }

    async function submitQuestion(questionText) {
        if (state.isLoading) return;
        clearError();

        const trimmed = (questionText || "").trim();
        if (!trimmed) {
            showError("Please enter a question before sending.");
            return;
        }

        const selectedIds = getSelectedDocumentIds();
        if (selectedIds !== null && selectedIds.length === 0) {
            showError("Select at least one indexed document in the sidebar, or switch to 'All indexed documents'.");
            return;
        }

        state.isLoading = true;
        els.sendBtn.disabled = true;
        els.chatInput.value = "";
        autoResizeTextarea();

        // Optimistically display user message
        const tempUserMsg = { role: "user", content: trimmed };
        renderMessage(tempUserMsg);
        const loadingRow = createLoadingRow();

        try {
            const response = await fetch("/api/chat/ask/", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRFToken": getCsrfToken(),
                },
                body: JSON.stringify({
                    question: trimmed,
                    session_id: state.sessionId,
                    document_ids: selectedIds,
                }),
            });

            if (response.status === 401) {
                window.location.href = "/accounts/login/";
                return;
            }
            let data = {};
            try {
                data = await response.json();
            } catch {
                data = {};
            }
            loadingRow.remove();

            if (!response.ok) {
                showError(data.error || `Request failed (HTTP ${response.status}).`);
                return;
            }

            if (data.session?.id) {
                state.sessionId = data.session.id;
            }
            if (data.session?.title) {
                els.sessionTitle.textContent = data.session.title;
            }

            renderMessage(data.assistant_message);
        } catch {
            loadingRow.remove();
            showError("Network error while contacting the DocuMind backend.");
        } finally {
            state.isLoading = false;
            els.sendBtn.disabled = false;
            els.chatInput.focus();
        }
    }

    async function resetConversation() {
        if (state.isLoading) return;
        clearError();
        try {
            const response = await fetch("/api/chat/reset/", {
                method: "POST",
                headers: { "X-CSRFToken": getCsrfToken() },
            });
            const data = await response.json();
            if (!response.ok) {
                showError(data.error || "Could not reset chat history.");
                return;
            }
            state.sessionId = data.session.id;
            els.sessionTitle.textContent = data.session.title;

            Array.from(els.messagesContainer.querySelectorAll(".message-row")).forEach((node) =>
                node.remove()
            );
            if (els.welcomeBlock) {
                els.welcomeBlock.classList.remove("hidden");
            }
            showToast("Started a fresh conversation.", "success");
        } catch {
            showError("Network error while resetting conversation.");
        }
    }

    function autoResizeTextarea() {
        els.chatInput.style.height = "auto";
        els.chatInput.style.height = Math.min(els.chatInput.scrollHeight, 160) + "px";
    }

    function bindEvents() {
        els.openSidebarBtn?.addEventListener("click", () => els.sidebar.classList.add("is-open"));
        els.closeSidebarBtn?.addEventListener("click", () => els.sidebar.classList.remove("is-open"));

        els.scopeRadios.forEach((radio) => {
            radio.addEventListener("change", updateScopeSummary);
        });

        els.docCheckboxes.forEach((cb) => {
            cb.addEventListener("change", () => {
                const selectedRadio = Array.from(els.scopeRadios).find((r) => r.value === "selected");
                if (selectedRadio && !selectedRadio.checked) {
                    selectedRadio.checked = true;
                }
                updateScopeSummary();
            });
        });

        els.selectAllBtn?.addEventListener("click", () => {
            const selectedRadio = Array.from(els.scopeRadios).find((r) => r.value === "selected");
            if (selectedRadio) selectedRadio.checked = true;
            els.docCheckboxes.forEach((cb) => {
                if (!cb.disabled) cb.checked = true;
            });
            updateScopeSummary();
        });

        els.clearDocsBtn?.addEventListener("click", () => {
            els.docCheckboxes.forEach((cb) => {
                cb.checked = false;
            });
            updateScopeSummary();
        });

        els.newChatBtn?.addEventListener("click", resetConversation);
        els.clearHistoryBtn?.addEventListener("click", resetConversation);

        els.chatForm.addEventListener("submit", (e) => {
            e.preventDefault();
            submitQuestion(els.chatInput.value);
        });

        els.chatInput.addEventListener("input", autoResizeTextarea);
        els.chatInput.addEventListener("keydown", (e) => {
            if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                submitQuestion(els.chatInput.value);
            }
        });

        document.querySelectorAll(".prompt-chip").forEach((chip) => {
            chip.addEventListener("click", () => {
                const prompt = chip.dataset.prompt || chip.textContent;
                submitQuestion(prompt);
            });
        });
    }

    // Initialize existing conversation messages
    if (Array.isArray(initialState.messages) && initialState.messages.length > 0) {
        initialState.messages.forEach(renderMessage);
    }
    updateScopeSummary();
    bindEvents();
})();
