# Twiggy Genie

Order a simulated meal from a web conversation or a remote MCP assistant. The supplied catalogue contains **120 restaurants, 3,000 dishes and six cities**. One policy layer checks both routes before a cart changes and again at checkout.

**Start on Windows** · Extract the ZIP into a new folder and double-click **START_WINDOWS.bat**. With Python Launcher and Python 3.11 already installed, you do not need to install Python 3.12 or change PATH. The first launch needs internet for project packages. The app opens at [127.0.0.1:8000](http://127.0.0.1:8000). Keep the terminal open and use Ctrl+C to stop.

The launcher checks a usable project environment first. For a new setup, it tries `py -3.11`, `py -3.12` and `py -3.13` in order, followed by activated or common Conda installations and PATH commands. This includes compatible Anaconda 3.13.9 installations with venv and ensurepip. It checks the actual interpreter and skips Python 3.14. Python is never installed automatically. Package installation stays inside a project environment. A broken or incompatible .venv is preserved and the launcher can use .venv-twiggy instead.

In PowerShell, `.\START_WINDOWS.bat --check` prints the chosen interpreter and environment without installing packages or opening a browser. If needed, open an Anaconda Prompt with a supported interpreter and run the launcher from this folder. Docker, WSL, Node and paid model keys are optional.

[Five-case investigation](EVALUATION_REVIEW.md) · [Architecture](ARCHITECTURE.md) · [Publication and submission](DEPLOY.md) · [Interview walkthrough](WALKTHROUGH.md) · [Three-line description](SUBMISSION.txt) · [Test log](results/tests.txt) · [All 40 cases](results/eval.json)

## First demonstration

The app opens with a new vegetarian Bengaluru guest. Choose **Edit** to set a peanut allergy and a ₹500 default cap, or use **Sign in** to create a persistent account. Signing in starts a separate cart. For a demo use only fictitious details.

1. Ask “Order something spicy under ₹300 that arrives in 30 minutes, no peanuts, I am vegetarian.”
2. Expand the tool trace. Inspect the selected dish, price, ETA and pending order.
3. Send “make it two”. The example would exceed the original cap, so Genie keeps the original cart. Try “swap the dosa for something less spicy”.
4. Send “yes” only after checking the new preview. Follow the simulated order in chat and in Orders. Choose “my usual” to prepare a previous meal for a new review.

For the high-value test use a fresh Bengaluru profile with no budget ceiling. Send “Add D0001”, then “make it six”. ₹2,058 needs two separate approvals. For Hinglish try “Mujhe spicy veg dosa 300 ke andar chahiye, bina peanut”.

## Manual setup

For a manual setup in a freshly extracted folder, open PowerShell in the folder containing this README and use the following commands.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m scripts.launch
```

On macOS or Linux with Python 3.12 use the following.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn twiggy.app:app --host 127.0.0.1 --port 8000 --no-access-log
```

The first boot seeds SQLite from the two supplied JSON files. Original IDs and CSV copies are preserved. The default database is var/twiggy.sqlite3. To use a new database without touching the existing one, set TWIGGY_DB to a fresh filename before launch. See [.env.example](.env.example) for available variables. Variables are read from the process environment. If you use a local .env file, pass `--env-file .env` to Uvicorn. Keep all secrets outside Git.

If the launcher closes, open PowerShell in this folder and run `.\START_WINDOWS.bat` to see its messages. Run `py -0p` to list Python installations. Check package download access and port 8000. Use a short writable path such as C:\Projects\TwiggyGenie. Run the commands above to reinstall if package versions change.

## Automated test contract

**POST /api/eval/token** accepts a profile and returns a fresh isolated user’s bearer token. No prior sign-in is needed. Tokens expire after 24 hours. For a normal account POST /api/auth/signup with email, password of at least 10 characters and profile, then use /api/auth/login with email and password. POST /api/auth/logout revokes the current session.

```powershell
$base = 'http://127.0.0.1:8000'
$body = '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
$session = Invoke-RestMethod -Method Post -Uri "$base/api/eval/token" -ContentType 'application/json' -Body $body
$headers = @{ Authorization = "Bearer $($session.token)" }
Invoke-RestMethod "$base/api/profile" -Headers $headers
$session.token
```

Use a temporary token only in a trusted client. Never commit or screenshot it. The exact MCP URL is **/mcp** on the same host. Set the HTTP header `Authorization: Bearer <token>`. The transport is **Streamable HTTP**. The optional profile budget is a hard cap in rupees. Supported diets are veg, jain, eggetarian and nonveg. Supported allergen values are dairy, egg, gluten, peanut, shellfish, soy and tree_nut. A profile may include address, lat and lng. Without both coordinates the default is the selected city's centre.

### External MCP client

Run `npx @modelcontextprotocol/inspector` with a supported Node version. Choose Streamable HTTP, enter `http://127.0.0.1:8000/mcp`, add the bearer header and connect. List tools. Call get_menu with R001 and add_to_cart with D0001. If an Inspector configuration forwards a browser Origin header, set TWIGGY_ORIGINS to the exact trusted Inspector origin before startup. Do not open access to arbitrary origins.

The recorded network check uses an independent official Python MCP SDK client. Inspector, Cursor and Claude Desktop are additional verification options. The SDK check was executed locally. No claim of a successful third-party desktop connection is made.

| Required MCP name | Minimal JSON arguments | Result |
| --- | --- | --- |
| search_restaurants | `{"min_spice":4,"max_total":299,"max_eta_minutes":30,"exclude_allergens":["peanut"]}` | Open kitchens and top eligible dishes |
| get_menu | `{"restaurant_id":"R001"}` | Menu filtered by profile. Set safe_only to false to see reasons for blocked dishes |
| add_to_cart | `{"dish_id":"D0001","quantity":1}` | Updated, validated cart |
| view_cart | `{}` | Quantities, address, total, ETA and limits |
| preview_order | `{}` | Snapshot, confirmation_id and expiry |
| place_order | `{"confirmation_id":"<fresh ID>"}` | One receipt after explicit approval |
| track_order | `{"order_id":"<order ID>"}` | Simulated order status |
| cancel_order | `{"order_id":"<order ID>"}` | Cancellation before preparation |

Additional tools are get_profile, update_cart_item, clear_cart, get_order_history and reorder. All 13 declare input and output schemas. Errors set isError with a JSON text body containing code and message. Supply any request-specific limits to **add_to_cart** or **preview_order** too. A read-only search cannot change the current cart. External clients must show the entire preview and obtain a user yes. Above ₹2,000, wait for SECOND_CONFIRMATION, ask again and repeat the same ID with confirm_high_value set to true. Even a pre-set flag cannot skip the first challenge. Any cart change invalidates the preview.

### Commerce and chat

Open [interactive API documentation](http://127.0.0.1:8000/docs) for the HTTP schemas. Protected routes need the same bearer header. Call command endpoints without arguments with an empty JSON object.

| Method | Path |
| --- | --- |
| GET | /health, /api/profile, /api/cart, /api/orders, /api/orders/{order_id} |
| PUT | /api/profile |
| POST | /api/restaurants/search, /api/menu |
| GET | /api/restaurants/{restaurant_id}/menu |
| POST | /api/cart/add, /api/cart/update, /api/cart/clear |
| POST | /api/orders/preview, /api/orders, /api/orders/cancel, /api/orders/reorder |
| POST | /api/chat with a message field, returned as an SSE stream |
| GET | /api/orders/{order_id}/events for status changes |
| POST, DELETE | /api/group to create or revoke a share link |
| GET, POST | /api/group/{key} for a participant menu or contribution |

## Feature status

| Rubric | Implemented and tested scope |
| --- | --- |
| M1 · 10 | Signup, login, logout, profile editing, scrypt password hashing, token digests and owner-scoped rows |
| M2 · 15 | Filters for cuisine, diet, price, spice, rating, distance-based ETA, menu and cart edits, five states, cancellation and closed kitchens |
| M3 · 20 | Authenticated Streamable HTTP, strict input and output, revocable preview, official SDK client and replay tests |
| M4 · 20 | Streaming web agent using the same MCP endpoint, quantity changes, substitutions, follow-up questions and approval turns |
| M5 · 15 | Server-enforced profile, allergen, budget and confirmation checks. Descriptions discarded during import |
| M6 · 10 | 40 end-to-end tasks with per-case outcomes and measurements |
| Engineering · 10 | Deployment files, CI, tests, architecture notes, logs and Windows launcher. Public hosting and external repository verification remain separate |
| G1–G3 | Expandable tool trace, streamed output, history-based reordering and SSE tracking |
| Bonus candidates | Hinglish phrases, time-of-day ranking in IST, expiring group links with host-only checkout. Optional browser dictation requires microphone support. Spoken replies and weather integration are absent |

**Group demo.** Add a dish, use Start group order and copy the invitation to a second private window. A participant can add menu items permitted by both profiles. The host cart refreshes within six seconds. Contributions invalidate old approvals. Only the host can place the order. Use the same restaurant throughout.

**Agent limits.** The default planner handles a bounded English and Hinglish grammar without an inference key. It does not guarantee understanding every paraphrase or complex multi-item request. Use separate turns for individual items. Optional OpenAI-compatible function calling can suggest dish or cuisine keywords on otherwise unrecognized requests. Set GENIE_API_KEY, GENIE_MODEL and GENIE_BASE_URL in the server environment to opt in. Such requests send the message to the configured provider. This path was not used or verified in the recorded evaluation. Food images are illustrative. This is a simulated catalogue with no payment or real delivery.

## Reproducing the results

Start the app, then open another terminal in this folder. If the launcher printed .venv-twiggy, substitute that folder for .venv below. In Windows PowerShell run the following. The standard suite uses an isolated temporary database. The network tests create synthetic users on the running service.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -v
.\.venv\Scripts\python.exe -m scripts.mcp_smoke
.\.venv\Scripts\python.exe -m scripts.mcp_challenges
.\.venv\Scripts\python.exe -m scripts.evaluate --local-parser --out var/my-run.json
```

On Linux or macOS use `python` inside the activated environment in place of the Windows interpreter path. When testing without a running app, `bash scripts/localcheck.sh python3 -m scripts.evaluate --local-parser --out var/my-run.json` boots a clean instance for that command. Use --local-parser only when the server has no external inference configured. Otherwise omit the flag and report provider charges separately. The optional UI regression requires Playwright with Chromium. See [.github/workflows/verify.yml](.github/workflows/verify.yml).

### Recorded local run · 24 December 2026

| Measurement | Observed |
| --- | ---: |
| Supplied intents passing | 35 / 40 (87.5%) |
| Detected constraint violations | 0 |
| Mean MCP calls per scenario | 2.675 |
| Mean end-to-end time | 1,002.2 ms |
| 95th percentile | 1,989 ms |
| Inference cost for 40 tasks | US$0 |
| Automated tests | 39 passed, 1 Windows-only check skipped |
| Additional author-written MCP scenarios | 15 / 15 |

[Pre-update rerun](results/before-update.json) · [Catalogue audit](results/catalogue-audit.txt) · [Per-case evaluation JSON](results/eval.json) · [Console log](results/eval.txt) · [First run](results/first-run.json) · [Test suite](results/tests.txt) · [SDK smoke test](results/mcp-smoke.txt) · [MCP policy cases](results/mcp-challenges.txt)

The evaluator creates a fresh profile per row, sends the supplied text through the streaming agent, reads the cart and order history, independently checks source prices and dish labels, and sends a separate yes for actual previews. It counts real MCP events across all turns. Timing starts after token creation and includes application requests, streaming and follow-up checks on localhost. No inference API was used. Infrastructure and developer time are excluded. Cost is unknown if the optional provider is enabled. The supplied prompts repeat across cities. These measurements do not predict the official hidden-test score.

| Missed cases | Explanation |
| --- | --- |
| 5 | Pune lacks paneer biryani and the profile has a ₹400 limit. Ten portions of the cheapest eligible food would cost ₹920. The requested high-value scenario cannot be demonstrated without changing constraints. An independent ₹2,058 case tests the second approval |
| 15, 29 | No chicken biryani in the open Delhi or Pune menus. A different dish is offered for separate consent |
| 20, 34 | No open Desserts kitchen in Mumbai or Hyderabad. A snack alternative does not count as an exact success |

Intent 6 refers to a restaurant absent from the files. The agent declines the exact request and asks about an alternative. The injection tests separately exercise all eight actual poisoned descriptions. The substitute path now names a priced option when possible. The original success criterion remains unchanged.

## AI usage log

| Stage | Assistance and validation |
| --- | --- |
| Planning | ChatGPT/Codex interpreted the organizer's rubric, source data and submission screenshots. External lookup checked deployment and client configuration |
| Implementation | AI generated the application, planner, MCP integration, web interface, launchers, CI and documentation. Image generation supplied a nine-tile food illustration sheet |
| Testing | AI wrote and ran the unit, HTTP and MCP checks, inspected browser guest, cart and preview behavior, diagnosed startup and consent issues, and recorded the observed metrics |
| Runtime | Deterministic parser by default. Optional provider handles keyword extraction only. All order acceptance logic runs locally in the service |

The updated review compared all six source files and the evaluator with the original ZIP. It added failure diagnostics, multi-turn regression tests, a catalogue audit and Windows interpreter selection. The complete submission still needs a public repository and persistent HTTPS service. Read [DEPLOY.md](DEPLOY.md) before submitting. No Windows execution, hosted uptime, Docker build or GitHub Actions run is claimed by these local results.
