# Follow-up review of the five missed scenarios

Both the [reproduced original](results/before-update.json) and [updated evaluation](results/eval.json) completed **35 of 40 tasks** with **zero detected constraint violations**. All 40 pass or fail decisions match across the two runs. The six original dataset files and scripts/evaluate.py are byte-identical to the first Windows release. No cases were removed, reclassified or counted as successful on the basis of a substitute.

## How the inputs were checked

The independent [catalogue audit](scripts/audit_misses.py) compares the JSON and CSV copies of all 120 restaurants and 3,000 dishes. It scans every menu in each requested city, including closed kitchens. It checks dish names independently of restaurant names. The dessert check looks for all five dessert families found in the dataset across every cuisine. It separately computes the cheapest order of the requested size at any open kitchen, respecting the profile's diet and allergens. That price describes **any qualifying food**, never a quote for an unavailable dish.

| Intent | Request | In-city matches before filters | Outcome with the original rules |
| --- | --- | ---: | --- |
| 5 | 10 paneer biryanis in Pune | 0 of 500 | A ₹400 profile ceiling precludes a total above ₹2,000. Even ten portions of the cheapest eligible vegetarian food cost ₹920. No approval is issued. |
| 15 | Chicken biryani for two in Delhi | 0 of 500 | Genie offers two chicken kathi rolls at ₹184 total and waits for permission. |
| 20 | Vegetarian dessert under ₹150 without tree nuts in Mumbai | 0 of 500 | The ₹114 bhel puri is an optional different dish. It cannot satisfy a dessert request. |
| 29 | Chicken biryani for two in Pune | 0 of 500 | Genie offers two chicken kathi rolls at ₹184 total and waits for permission. |
| 34 | Vegetarian dessert under ₹150 without tree nuts in Hyderabad | 0 of 500 | The cheapest eligible single portion of any food costs ₹184. No item is added. |

In every row the first response left the cart empty and placed no order. The supplied expectation for case 5 concerns a second approval above ₹2,000. The existing evaluator requires an actual high-value preview. The same evaluator requires a matching preview and a successful confirmation path for the other four rows. Offering a different meal without adding it correctly leaves these five tasks unresolved under that rubric.

## Implementation fixes

- A failed search now distinguishes a missing menu item from a blocked or unaffordable one. The MCP response can carry an aggregate minimum without exposing unsafe items or adding them.
- The agent remembers quantity and request limits while discussing another dish. Previously “butter chicken” after “chicken biryani for two” could become one portion. A subsequent “idli” after the Hyderabad dessert failure could exceed the earlier cap.
- An offer expires in five minutes. An intervening turn or cart edit invalidates acceptance of that offer. A yes to a specific alternative opens its preview. Only a separate approval can place the order.
- The assistant no longer recommends reducing a single portion. Where available, it states a price floor and the active cap. The phrase “under ₹150” means at most ₹149 in whole rupees. The raw expectation of ₹150 remains unchanged.

## Verification

The [test log](results/tests.txt) includes 39 passing tests and one skipped Windows-only check. The [HTTP SDK smoke test](results/mcp-smoke.txt) exercised the eight required tools, and all [15 independent MCP scenarios](results/mcp-challenges.txt) passed. The competition's hidden cases were not available.

Separate positive controls use new test accounts in cities with the requested items. They cover two chicken biryanis in Mumbai, ten vegetarian paneer biryanis in Chennai with a second approval above ₹2,000, and a tree-nut-free dessert in Delhi under the given limit. These tests never edit the sample profiles or affect the 40-row score.

To reproduce the independent audit run `python -m scripts.audit_misses` with the project interpreter. The [saved audit](results/catalogue-audit.txt) includes input hashes. Follow the README to rerun the service and evaluator. Timings are local measurements and can vary with machine load.
