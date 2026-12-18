# Screenshots Required for College Project Report — DocuMind

Because screenshots cannot be captured automatically without running and interacting with the live browser UI across authenticated user flows, capture the following screenshots manually for the **Results and Discussion** / **Appendix** chapter of your report:

1. **Login Page (`/accounts/login/`)**:
   - Shows the dark-themed DocuMind sign-in card, username/password fields, and "Create an account" link.
2. **Registration Page (`/accounts/register/`)**:
   - Shows account creation form and user isolation description.
3. **Dashboard — Empty / Initial State (`/`)**:
   - Shows top navigation bar with signed-in username badge, `API Ready` pill (when `.env` keys are set), three summary stat cards (`0` documents, `0` indexed, `0` chunks), drag-and-drop upload zone, and empty Document Library table.
4. **Dashboard — Upload Progress & Document Library (`/`)**:
   - Capture while uploading or immediately after uploading PDF/DOCX/TXT files, showing the progress bar, `Indexed` status badges, page counts, chunk counts, and Recent Uploads panel.
5. **Chat Workspace — Welcome & Document Scope Sidebar (`/chat/`)**:
   - Shows the two-column layout, `All indexed documents` vs. `Selected documents only` radio controls, document checkboxes with chunk counts, and starter prompt chips.
6. **Chat Workspace — Grounded Answer with Source Citations (`/chat/`)**:
   - Shows a user question, the assistant's formatted response with `[Source N]` references, model tag (`openai/gpt-oss-20b`), and the **Sources** cards displaying filename, page number (`p. X`), chunk index, and text excerpt.
7. **Chat Workspace — Filtered Single/Multi-Document Query (`/chat/`)**:
   - Shows `Selected documents only` checked in the sidebar and toolbar summary `Querying 1 selected document: ...` alongside a response sourced strictly from that document.
8. **Multi-User Isolation Verification (Two Browser Windows / Incognito)**:
   - Side-by-side or sequential screenshots showing User A's document library vs. User B's separate document library (`0` shared files).
9. **Error Handling Example**:
   - Example of uploading an unsupported file type (e.g., `.exe`) or submitting an empty chat question, demonstrating graceful error banners/toasts without server crashes.
10. **Terminal Execution Output (Automated Tests)**:
    - Screenshot of `.\.venv\Scripts\python.exe backend\manage.py test accounts documents rag chat --verbosity=2` showing `Ran 23 tests ... OK`.
