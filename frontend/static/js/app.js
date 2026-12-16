(() => {
    "use strict";

    function getCookie(name) {
        const cookieValue = document.cookie
            .split(";")
            .map((c) => c.trim())
            .find((c) => c.startsWith(name + "="));
        return cookieValue ? decodeURIComponent(cookieValue.split("=")[1]) : "";
    }

    function escapeHtml(text) {
        const div = document.createElement("div");
        div.textContent = text == null ? "" : String(text);
        return div.innerHTML;
    }

    function showToast(message, type = "info") {
        const container = document.getElementById("toast-container");
        if (!container) return;
        const toast = document.createElement("div");
        toast.className = `toast toast--${type}`;
        toast.textContent = message;
        container.appendChild(toast);
        setTimeout(() => {
            toast.remove();
        }, 4200);
    }

    window.DocuMindUtils = {
        getCsrfToken: () => getCookie("csrftoken"),
        escapeHtml,
        showToast,
    };

    const Dashboard = {
        init() {
            this.dropZone = document.getElementById("drop-zone");
            this.fileInput = document.getElementById("file-input");
            this.triggerBtn = document.getElementById("trigger-upload-btn");
            this.progressWrap = document.getElementById("upload-progress-wrap");
            this.progressLabel = document.getElementById("upload-progress-label");
            this.progressPct = document.getElementById("upload-progress-pct");
            this.progressBar = document.getElementById("upload-progress-bar");
            this.queueList = document.getElementById("upload-queue-list");
            this.tableBody = document.getElementById("document-library-body");
            this.recentList = document.getElementById("recent-uploads-list");

            if (!this.dropZone || !this.fileInput) return;

            this.bindEvents();
        },

        bindEvents() {
            this.triggerBtn?.addEventListener("click", () => this.fileInput.click());
            this.dropZone.addEventListener("click", () => this.fileInput.click());
            this.dropZone.addEventListener("keydown", (e) => {
                if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    this.fileInput.click();
                }
            });

            this.fileInput.addEventListener("change", () => {
                if (this.fileInput.files?.length) {
                    this.handleFiles(Array.from(this.fileInput.files));
                    this.fileInput.value = "";
                }
            });

            ["dragenter", "dragover"].forEach((evt) => {
                this.dropZone.addEventListener(evt, (e) => {
                    e.preventDefault();
                    this.dropZone.classList.add("is-dragover");
                });
            });

            ["dragleave", "drop"].forEach((evt) => {
                this.dropZone.addEventListener(evt, (e) => {
                    e.preventDefault();
                    this.dropZone.classList.remove("is-dragover");
                });
            });

            this.dropZone.addEventListener("drop", (e) => {
                const files = e.dataTransfer?.files;
                if (files?.length) {
                    this.handleFiles(Array.from(files));
                }
            });

            this.tableBody?.addEventListener("click", (e) => {
                const deleteBtn = e.target.closest(".btn-delete");
                if (deleteBtn) {
                    const id = deleteBtn.dataset.id;
                    const name = deleteBtn.dataset.name || "this document";
                    this.deleteDocument(id, name);
                    return;
                }
                const reindexBtn = e.target.closest(".btn-reindex");
                if (reindexBtn) {
                    this.reindexDocument(reindexBtn.dataset.id, reindexBtn);
                }
            });
        },

        async handleFiles(files) {
            this.progressWrap.classList.remove("hidden");
            this.queueList.innerHTML = "";

            const queueItems = files.map((file) => {
                const li = document.createElement("li");
                li.className = "upload-queue-item";
                li.innerHTML = `<span>${escapeHtml(file.name)}</span><span class="muted">Queued</span>`;
                this.queueList.appendChild(li);
                return { file, li, statusEl: li.querySelector("span:last-child") };
            });

            for (let i = 0; i < queueItems.length; i++) {
                const item = queueItems[i];
                item.statusEl.textContent = "Uploading & indexing...";
                this.progressLabel.textContent = `Processing ${i + 1} of ${files.length}: ${item.file.name}`;
                this.setProgress(Math.round((i / files.length) * 100));

                try {
                    const response = await this.uploadSingleFile(item.file, (pct) => {
                        const overall = ((i + pct / 100) / files.length) * 100;
                        this.setProgress(Math.min(99, Math.round(overall)));
                    });

                    const resItem = response.results?.[0];
                    if (resItem?.ok) {
                        item.statusEl.textContent = resItem.skipped_duplicate ? "Already indexed" : "Indexed";
                        item.statusEl.style.color = "var(--success)";
                        showToast(resItem.message, "success");
                    } else {
                        const msg = resItem?.message || response.error || "Failed";
                        item.statusEl.textContent = msg;
                        item.statusEl.style.color = "var(--danger)";
                        showToast(msg, "error");
                    }
                } catch (err) {
                    item.statusEl.textContent = err.message || "Upload failed";
                    item.statusEl.style.color = "var(--danger)";
                    showToast(err.message || "Upload failed", "error");
                }
            }

            this.setProgress(100);
            this.progressLabel.textContent = "Upload batch complete";
            await this.refreshLibrary();
        },

        setProgress(pct) {
            this.progressPct.textContent = `${pct}%`;
            this.progressBar.style.width = `${pct}%`;
        },

        uploadSingleFile(file, onProgress) {
            return new Promise((resolve, reject) => {
                const xhr = new XMLHttpRequest();
                xhr.open("POST", "/api/documents/upload/");
                xhr.setRequestHeader("X-CSRFToken", getCookie("csrftoken"));

                xhr.upload.addEventListener("progress", (e) => {
                    if (e.lengthComputable && onProgress) {
                        onProgress(Math.round((e.loaded / e.total) * 100));
                    }
                });

                xhr.onload = () => {
                    if (xhr.status === 401) {
                        window.location.href = "/accounts/login/";
                        return;
                    }
                    try {
                        const data = JSON.parse(xhr.responseText || "{}");
                        resolve(data);
                    } catch {
                        reject(new Error("Invalid server response during upload."));
                    }
                };

                xhr.onerror = () => reject(new Error("Network error while uploading file."));

                const formData = new FormData();
                formData.append("files", file);
                xhr.send(formData);
            });
        },

        async reindexDocument(docId, buttonEl) {
            buttonEl.disabled = true;
            buttonEl.textContent = "Indexing...";
            try {
                const res = await fetch(`/api/documents/${docId}/reindex/`, {
                    method: "POST",
                    headers: { "X-CSRFToken": getCookie("csrftoken") },
                });
                const data = await res.json();
                showToast(data.message || "Re-index complete", data.ok ? "success" : "error");
            } catch {
                showToast("Network error while re-indexing document.", "error");
            } finally {
                await this.refreshLibrary();
            }
        },

        async deleteDocument(docId, filename) {
            if (!window.confirm(`Delete "${filename}" and remove all of its indexed vectors?`)) {
                return;
            }
            try {
                const res = await fetch(`/api/documents/${docId}/`, {
                    method: "DELETE",
                    headers: { "X-CSRFToken": getCookie("csrftoken") },
                });
                const data = await res.json();
                if (!res.ok) {
                    showToast(data.error || "Failed to delete document.", "error");
                    return;
                }
                showToast(data.message || "Document deleted.", "success");
                await this.refreshLibrary();
            } catch {
                showToast("Network error while deleting document.", "error");
            }
        },

        async refreshLibrary() {
            try {
                const res = await fetch("/api/documents/");
                if (!res.ok) return;
                const data = await res.json();
                this.renderStats(data.stats);
                this.renderRecent(data.documents.slice(0, 5));
                this.renderTable(data.documents);
            } catch {
                // Keep existing DOM if refresh fails silently
            }
        },

        renderStats(stats) {
            if (!stats) return;
            document.getElementById("stat-total-docs").textContent = stats.total_documents;
            document.getElementById("stat-indexed-docs").textContent = stats.indexed_documents;
            document.getElementById("stat-total-chunks").textContent = stats.total_chunks;
        },

        formatDate(isoString) {
            const dt = new Date(isoString);
            if (Number.isNaN(dt.getTime())) return "";
            return dt.toLocaleString(undefined, {
                month: "short",
                day: "2-digit",
                year: "numeric",
                hour: "2-digit",
                minute: "2-digit",
                hour12: false,
            });
        },

        renderRecent(docs) {
            if (!this.recentList) return;
            if (!docs.length) {
                this.recentList.innerHTML = '<li class="empty-inline">No documents uploaded yet.</li>';
                return;
            }
            this.recentList.innerHTML = docs
                .map(
                    (doc) => `
                <li class="recent-item">
                    <div class="recent-info">
                        <span class="file-badge file-badge--${escapeHtml(doc.file_type)}">${escapeHtml(doc.file_type.toUpperCase())}</span>
                        <span class="recent-name" title="${escapeHtml(doc.filename)}">${escapeHtml(doc.filename)}</span>
                    </div>
                    <div class="recent-meta">
                        <span class="badge badge--${escapeHtml(doc.status)}">${escapeHtml(doc.status_label)}</span>
                        <span class="muted">${escapeHtml(this.formatDate(doc.created_at))}</span>
                    </div>
                </li>`
                )
                .join("");
        },

        renderTable(docs) {
            const countLabel = document.getElementById("library-count-label");
            if (countLabel) {
                countLabel.textContent = `${docs.length} file${docs.length === 1 ? "" : "s"}`;
            }
            if (!docs.length) {
                this.tableBody.innerHTML = `
                    <tr id="empty-library-row">
                        <td colspan="7" class="empty-table">
                            No documents in your library yet. Upload a PDF, DOCX, or TXT file above to get started.
                        </td>
                    </tr>`;
                return;
            }

            this.tableBody.innerHTML = docs
                .map((doc) => {
                    const pages = doc.page_count
                        ? `<span class="doc-submeta">${doc.page_count} page${doc.page_count === 1 ? "" : "s"}</span>`
                        : "";
                    const err = doc.error_message
                        ? `<p class="doc-error-msg">${escapeHtml(doc.error_message)}</p>`
                        : "";
                    const reindexBtn =
                        doc.status !== "indexed"
                            ? `<button type="button" class="btn-icon btn-reindex" data-id="${escapeHtml(doc.id)}" title="Retry indexing">Re-index</button>`
                            : "";
                    return `
                        <tr data-doc-id="${escapeHtml(doc.id)}">
                            <td>
                                <div class="doc-name-cell">
                                    <span class="doc-name" title="${escapeHtml(doc.filename)}">${escapeHtml(doc.filename)}</span>
                                    ${pages}
                                    ${err}
                                </div>
                            </td>
                            <td><span class="file-badge file-badge--${escapeHtml(doc.file_type)}">${escapeHtml(doc.file_type.toUpperCase())}</span></td>
                            <td class="muted">${escapeHtml(doc.human_file_size)}</td>
                            <td class="muted">${escapeHtml(this.formatDate(doc.created_at))}</td>
                            <td><span class="badge badge--${escapeHtml(doc.status)}">${escapeHtml(doc.status_label)}</span></td>
                            <td class="mono">${doc.chunk_count}</td>
                            <td class="text-right">
                                <div class="row-actions">
                                    ${reindexBtn}
                                    <button type="button" class="btn-icon btn-icon--danger btn-delete" data-id="${escapeHtml(doc.id)}" data-name="${escapeHtml(doc.filename)}" title="Delete document">Delete</button>
                                </div>
                            </td>
                        </tr>`;
                })
                .join("");
        },
    };

    window.DocuMindDashboard = Dashboard;
})();
