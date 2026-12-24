# How Twiggy Genie handles an order

A single FastAPI process serves the UI, chat stream, MCP transport and REST API. Chat can decide what to search for. The commerce service decides whether the requested state change is valid.

```mermaid
flowchart TD
  UI["Browser and live cart"] -->|POST chat| Genie["Genie conversation"]
  Genie -->|SSE replies and trace| UI
  Genie --> SDK["Official MCP client"]
  SDK -->|Streamable HTTP over ASGI| MCP["Authenticated /mcp"]
  Other["External MCP clients"] -->|HTTPS and bearer| MCP
  UI --> REST["Authenticated Commerce API"]
  MCP --> Gate["Typed command and policy checks"]
  REST --> Gate
  Gate --> DB[("SQLite WAL")]
  Data["JSON seed without descriptions"] --> DB
  DB --> Status["Time-based status simulator"]
  Status -->|SSE| UI
```

## Ownership and schema

The account and session belong to the service, never to the model. A signed-in browser stores its bearer in tab-scoped session storage. Every MCP HTTP request is authenticated before the SDK sees it. A request-scoped context variable carries the authenticated user into the stateless tool handler. Strict models reject extra properties such as a caller-supplied user ID. The web agent uses the official SDK over the same ASGI route, including auth, JSON-RPC initialization, schema handling and response decoding. External clients use an actual network connection. The REST adapter shares the policy layer and data model.

| Table | Key and responsibility |
| --- | --- |
| users | Random ID, unique optional email, scrypt password verifier, profile, cart revision, active constraints and clarification state |
| sessions | Token digest, owner, 24-hour expiry. Logout revokes that token |
| restaurants | Supplied ID, city, coordinates, cuisine, opening flag, hours, rating and price band |
| dishes | Supplied ID and restaurant foreign key, price, prep, spice, dietary flags and allergen array |
| cart | Composite user and dish key with integer count from 1 to 100 |
| previews | Digest of current confirmation ID, unique owner, snapshot digest, expiry and approval stage |
| pending | Short-lived chat capability, owner, revision and stage. The raw approval is kept here for the next chat turn. It is never emitted to the browser by chat |
| orders | Random order ID, owner, immutable receipt JSON, timestamp and cancellation flag |
| invites | Digest of the single current invitation for a host with a 30-minute expiry |

The schema is in [twiggy/schema.sql](twiggy/schema.sql). Profiles and receipts are validated JSON snapshots. Rows under independent ownership use foreign keys. Old receipts retain their original prices and address when a user edits a profile. Reads use a consistent snapshot. A writer acquires an immediate transaction before reading the cart. If a check raises, SQLite rolls back the whole command, including earlier edits or additions.

## Approval protocol

```mermaid
flowchart TD
  Edit["Mutate cart or group contribution"] --> Check{"All rules pass?"}
  Check -->|No| Undo["Roll back"]
  Check -->|Yes| Rev["Increment revision and revoke previews"]
  Rev --> Preview["Preview exact cart for five minutes"]
  Preview --> Consent{"Fresh explicit yes?"}
  Consent -->|No| Hold["Wait, clarify or decline"]
  Consent -->|Yes| Validate{"Owner, ID, time, snapshot and policy valid?"}
  Validate -->|No| Reject["Reject and request new preview"]
  Validate -->|Yes| High{"Above ₹2,000?"}
  High -->|No| Write["Save receipt and consume approval atomically"]
  High -->|Yes| Ask["Persist second stage and ask again"]
  Ask -->|Separate yes| Recheck["Check again with high-value acknowledgement"]
  Recheck -->|Valid| Write
  Recheck -->|Invalid| Reject
```

1. Recompute the cart from trusted prices and availability. Derive the effective diet by intersecting allowed food types, union allergen exclusions and take the lower of all caps. A request can tighten existing limits. Profile changes reset the cart.
2. Preview a nonempty cart with all quantities, address, ETA and total. Generate 32 random bytes of entropy and bind the ID to one owner and a digest of the entire serialized cart, including its revision. A new preview replaces the previous one.
3. Only an explicit positive turn can let Genie call placement. A mixed message such as “yes, but what else?” invalidates the preceding chat approval. Accepting a proposed substitute only prepares its preview.
4. Re-read the cart at placement, including current prices and open flags. At ₹2,001 and above the first attempt commits only the second-stage marker and returns a structured tool error, even if the caller pre-set the flag. The next call needs the same valid ID and an affirmative flag.
5. Commit the receipt, empty the cart and delete unused credentials and invitations together. Competing requests cannot reuse the same approval.

An external MCP client must obtain a real human yes. The server can prove the sequence, freshness and cart binding of calls. It cannot prove a third-party assistant truthfully reported what a human said. A production payment integration would use a separate signed user approval surface.

## Food policy and delivery

- Vegetarian permits only veg. Jain also requires the dataset flag. Eggetarian permits veg and egg. Nonveg permits all types. Any listed allergen conflict independently blocks the item. Unverified restrictions such as vegan trigger refusal in the built-in parser. The synthetic labels do not establish kitchen cross-contact safety.
- The item source is the dataset. Only a dish ID and quantity affect the price. No taxes or delivery charges are invented. One restaurant per cart avoids mixing independent ETAs. A profile budget is a hard ceiling. For integer prices, “under ₹300” becomes at most ₹299. The cart is rechecked after quantity edits and group additions.
- Distance uses the Haversine formula with Earth radius 6,371 km. Travel minutes equal the ceiling of distance in km times 60 divided by 25 km/h. ETA is preparation plus travel. Dishes at the same kitchen prepare concurrently, so the longest preparation determines checkout ETA. Coordinates default to the selected city centre. Free-text addresses are labels and do not trigger a geocoding service.
- The supplied is_open flag determines availability. Simulated progress is independent of real-world ETA. The service advances every 25 seconds from PLACED through ACCEPTED, PREPARING, OUT_FOR_DELIVERY and DELIVERED. Cancellation is terminal and available before PREPARING. The SSE endpoint recomputes from the stored timestamp, emits changes and sends heartbeats.
- The importer discards restaurant descriptions, including the eight adversarial ones. Names are data, escaped at render time. The optional language model receives the user's message alone and can suggest a search keyword. Its response is validated. It cannot call checkout, modify the profile or override a rule.
- Group links use a high-entropy capability in a URL fragment. Participants must also have a session. They see eligible menu items and can add to the host's existing kitchen. Both profiles are checked for additions. Host details, totals, addresses, approvals and orders are not exposed to participants. Replacing, revoking, clearing or completing the cart ends the link.

## When a search finds no orderable dish

The search tool can match dish names alone, preventing a restaurant name from being mistaken for a menu item. An empty result includes a city, whether the query matched an open menu before filters, the effective cap and an optional minimum at the requested quantity. The minimum is calculated only for dishes meeting every other restriction. The tool never returns a blocked dish as selectable. Chat preserves the requested quantity and limits for a replacement. Suggestions expire after five minutes and a changed cart or intervening reply invalidates the offer. Preview and placement remain separate steps.

## Trade-offs and operating limits

| Choice | Benefit | Limit and next step |
| --- | --- | --- |
| Single worker and SQLite WAL | Reproducible local setup and atomic checkout | One persistent storage volume. Move to PostgreSQL with row locks and shared chat locks before multiple replicas |
| Deterministic planner with optional keyword model | Reproducible, auditable and usable without paid keys | Limited English and Hinglish phrasing. Extend paraphrase tests and model evaluation before widening scope |
| In-process ASGI transport for Genie | Same MCP contract without routing a server back through a public proxy | Measure external transport separately using the SDK smoke script |
| Lazy simulator and SSE | No background queue, survives process restarts with persistent storage | A production courier service would publish actual events |
| Guest token issuer | Automated test isolation and a frictionless demo | Public demo use only. Add distributed throttling, expiry cleanup for guest accounts and audit retention before large-scale use |
| Browser bearer and local proof state | Works with header-based clients and one-turn approvals | Require TLS in deployment, restrict the DB file, and add dedicated key management and client-bound authorization before real payments |

No payment, delivery partner or real restaurant is connected.
