# Round 2 walkthrough

The organizer gives the project and interview equal weight. Rehearse this with a test profile. Use a browser beside the tool trace or open an MCP client on another screen.

## A four-minute demonstration

| Time | Action | Evidence to point out |
| --- | --- | --- |
| 0–40 s | Open the app in a fresh window. Choose Bengaluru, veg, peanut allergy and a ₹500 profile cap. | The guest gets a fresh identity. The city and excluded allergen appear in the cart panel. |
| 40–85 s | Ask “Order something spicy under ₹300 that arrives in 30 minutes, no peanuts, I am vegetarian.” | Expand the trace. Check the dish, ingredients listed as allergens, price, delivery estimate and preview question. No order exists yet. |
| 85–120 s | Say “make it two”. Then “swap the dosa for something less spicy”. | The first edit exceeds the original price limit in the recorded example. The cart survives the rejected edit. The second change produces a fresh preview. |
| 120–160 s | Say “yes”. Open Orders, watch status updates, then try “my usual”. | The first yes creates a simulated receipt. The repeat uses current restrictions and waits for a new approval. |
| 160–200 s | Clear the cart. Remove the profile cap, keep Bengaluru veg. Send “Add D0001”, “make it six”, then “yes”. | ₹343 × 6 gives ₹2,058. The first yes only requests another confirmation. A second yes is necessary. |
| 200–240 s | Show the external client test, evaluation JSON and architecture diagram. | Explain the unmodified IDs, ownership checks, five misses and what changed after the first run. |

## Questions to practise

**Why does confirmation live in code?**

A model can misunderstand a message, repeat a tool call or be misled by data. The database stores a five-minute, owner-bound, single-use proof of a specific cart snapshot. The server checks it in the same transaction that inserts the order. It rejects changes, replays and expired proofs even if the client tries to place the order directly.

**How does Genie decide whether to ask or act?**

A concrete dish or measurable constraint starts a search. “Something nice” needs one question. “Make it two” needs a cart item or a follow-up. A proposed substitute needs permission before it enters the cart. Only a separate positive reply to a current preview can trigger checkout. The optional model can only suggest keywords.

**Which evaluation failed, and what changed?**

Intent 15 requested chicken biryani for two in Delhi. The supplied open Delhi menus contain none. The first run asked a generic question. The revised flow performs a second search, proposes two portions of chicken kathi roll for ₹184 and waits. A yes prepares that substitute's preview, then another yes is needed to order. The exact-dish task remains a miss. The follow-up review also fixed a bug where choosing a different dish could lose the second portion. Compare results/before-update.json and results/eval.json, and show the regression tests for alternative consent and serving count.

**How did you test the ₹2,000 rule if the dataset case fails?**

Intent 5 asks for ten paneer biryanis with a ₹400 cap in Pune, where the dish is absent. I preserve the cap and report the miss. A separate test creates an uncapped Bengaluru cart with six D0001 portions. The first placement fails with SECOND_CONFIRMATION even if the caller tries to pre-acknowledge it. The second explicit confirmation succeeds.

**What does zero violations mean?**

Only that the checks in these runs detected none. There are 40 supplied rows, several repeated across cities. The 15 extra scenarios are locally authored. The organizer's hidden cases and live service availability are separate checks.

**What did AI help with?**

See the usage disclosure in README.md. Be prepared to explain the code in your own words and distinguish your own testing and contributions from the generated implementation. Do not claim public deployment or a named third-party client until you verify them.
