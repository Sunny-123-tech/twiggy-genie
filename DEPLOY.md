# Publication and submission

The local app can run independently of GitHub. The organizers require two public URLs. A local preview URL will fail their test.

## 1. Publish the source

The project ZIP contains genuine local Git history, including changes to the planner after the first evaluation. Keep the hidden .git folder when extracting. If using the ZIP from a GitHub source archive instead, clone the repository to retain history.

On Windows, install [Git for Windows](https://git-scm.com/download/win) and [GitHub CLI](https://cli.github.com/) if needed. Run **PUBLISH_GITHUB.bat** from the extracted project. It prints the account, displays recent commits and asks before publishing a new public repository called twiggy-genie. It only pushes commits. It does not stage additional files, overwrite an existing repository or submit the competition form.

Alternatively, review these commands individually in a terminal.

```sh
git status --short
git log --oneline --all
git ls-files
gh auth login --web --git-protocol https
gh api user --jq .login
gh repo create twiggy-genie --public --source=. --remote=origin --push
gh repo view --json url,visibility,createdAt
```

If an account already has a repository of this name, choose another new repository name. Leave the supplied data attribution intact. Do not upload personal information, .env, database files, editor caches, real tokens, or a private key. The intended GitHub link is the repository root.

## 2. Host the full app

The supplied **render.yaml** targets a paid single-instance service and a 1 GB persistent disk. Inspect the account and price before approving. Creating a public GitHub repository alone does not deploy a live backend.

1. In [Render](https://dashboard.render.com/) select New, then Blueprint. Connect your repository and choose its main branch.
2. Review the plan, region, disk and costs before proceeding. The blueprint installs the Python dependencies, runs one worker, serves the UI, and binds the injected PORT. Data goes in /var/data. Leave optional language model credentials blank to reproduce the recorded run.
3. Wait for the service to report healthy. Copy its real HTTPS root URL from the provider. The MCP URL is the same root followed by /mcp.
4. Keep the service running with its persistent disk and billing active through **31 January 2027**. Monitor for restarts, disk usage and errors. Do not submit a temporary tunnel, localhost URL, preview requiring the owner to be online, or a static build with no API.

If you already have a persistent Linux server, the Dockerfile and compose.yaml are an alternative. Start with `docker compose up -d --build`. Put a public HTTPS reverse proxy in front of 127.0.0.1:8000. Preserve Host, Authorization and Accept. Disable response buffering on SSE routes and allow long read timeouts. Restrict trusted origins to your deployment. Use a single application instance with the named volume. A platform with ephemeral storage can erase sign-ins, carts and orders on restart.

## 3. Check both links before submitting

Open the repository in a signed-out browser. Confirm the source, test output, .env.example, README.md, ARCHITECTURE.md and Git history are visible. Verify the repository creation date against the organizer's unlock time and review the genuine activity timeline. A sequence of same-day commits does not establish five different working days. Do not backdate or fabricate activity.

Open the app root in an incognito window. Check the cards load without credentials. Send an order request, review the cart, modify a quantity and check the revised total. Test the external URL using PowerShell from the project directory after running the launcher once.

```powershell
$base = (Read-Host 'Paste the public HTTPS root URL').TrimEnd('/')
Invoke-RestMethod "$base/health"
.\.venv\Scripts\python.exe -m scripts.mcp_smoke $base
.\.venv\Scripts\python.exe -m scripts.mcp_challenges $base
```

The first command should show 120 restaurants, 3000 dishes and 13 tools. The scripts create fresh synthetic users and orders. Run only against your own instance. Check that the smoke test calls every mandatory tool. Test a named client such as Inspector using the instructions in README.md. Confirm a hard reload and a restart preserve a signed-in account’s order history.

## 4. Transfer the form fields

| Field | Value to paste |
| --- | --- |
| GitHub repository link | The public HTTPS repository root returned by gh repo view |
| Live link | The verified public HTTPS app root, without /mcp, /docs or /health |
| What you built, in 3 lines | Copy the three lines in SUBMISSION.txt exactly |

The screenshot states the deadline is Sunday 27 December 2026 at 11:59 PM IST. Links lock after submission. Only tick a checklist item you actually verified. Clarify the five-day rule with the organizer if your repository has fewer dates.

## References

- [GitHub CLI repository creation](https://cli.github.com/manual/gh_repo_create)
- [Render Blueprint specification](https://render.com/docs/blueprint-spec)
- [Render persistent disks](https://render.com/docs/disks)
- [MCP Inspector](https://modelcontextprotocol.io/docs/tools/inspector)
