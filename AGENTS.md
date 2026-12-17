# Accenova engineering instructions
Read docs/PROJECT_CONTEXT.md and the organizer guidelines before changing code. The current task scope overrides suggested later milestones; organizer rules govern all work.
- Work incrementally; inspect existing files first, explain plan and acceptance criteria, avoid unrelated edits.
- Beginner-friendly: explain how to run and test changes on Windows; report files changed and actual test outcomes.
- Use data/Accenova_products_v3.json as trusted catalog source; inspect actual schema, preserve IDs/prices and do not fabricate inventory. Use synthetic data only.
- Build storefront first with simple HTML/CSS/JS unless explicitly instructed otherwise. No external dependencies or API calls for milestone 1 without approval. Graceful image placeholders, responsive purple theme, light/dark, accessible controls.
- Later AI integration: approved OpenAI models/tools only. AI proposes product IDs and quantities; backend determines prices and security. Never put API keys or signing secrets in frontend or repository.
- Every payment requires explicit customer consent; signed mandates, scoped single-use tokens, atomic replay prevention and budget checks are mandatory. Never implement actual payments; do not claim browser-only simulations are secure.
- Never fabricate logs, metrics, test results or live AI behavior. Label mock data and offline outputs. Agent transparency shows observable events, not private reasoning.
- Run relevant tests and review errors after each change. Update README and docs/PROGRESS.md with completed work, known issues and next task. Avoid destructive commands and unnecessary dependencies. Ask before external actions or privileged changes.

## Engineering mentorship and delivery
- Explain each new or changed module, its location, inputs, outputs, functions, integration, tests and security implications in docs/CODE_WALKTHROUGH.md. Explain unfamiliar technical terms in beginner-friendly language. Work in tested checkpoints and pause for confirmation before the next checkpoint.
- Review .gitignore before staging; exclude credentials, environment files, environments, caches, databases, logs and sensitive reference documents. Inspect staged files for secrets. Preserve the storefront baseline and ask before every commit. Never create a remote or push without explicit approval.
- Configure OpenAI credentials only on the server through environment variables, either centrally for an approved hosted demonstration or independently by each reviewer. Never request or store keys in chat or expose them to the frontend. Bound requests, per-session rates and tokens, record actual usage without credentials, and handle missing credentials and exhausted credits gracefully.
- Use portable paths and reproducible dependency and Windows startup instructions. Keep .env.example placeholder-only. Isolate sessions and document local execution, storage limitations and future HTTPS deployment requirements. Do not deploy without an approved hosting environment.

## Permanent engineering standards
- Implement only approved scope; report unrelated defects separately. Preserve existing user changes and explain proposed deletions before removing files.
- Write readable, consistently formatted code with descriptive names, cohesive functions and useful whitespace. Remove obsolete code only after checking references. Avoid unnecessary duplication, complexity, dependencies and secrets. Document public interfaces, security-sensitive logic, business rules and non-obvious decisions; comments should explain why.
- Maintain README.md, docs/PROGRESS.md, the architecture and file map, and the code walkthrough. Use existing formatting and lint tools when available; ask before adding tooling.
- Use Conventional Commit messages. After each meaningful tested checkpoint, report changed files, actual tests, risks, a proposed commit message and explicit review, staging and commit commands; wait for confirmation before the next checkpoint. Never automatically stage, commit, push or rewrite history. Inspect staged changes and exclude credentials, local databases and unrelated changes before recommending a commit.
