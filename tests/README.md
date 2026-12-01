# Automated tests

Five suites at four levels (unit, integration, component/black-box, system) plus non-functional tests.
Every test names the requirement and the designed test case it implements (see `docs/test-cases.md`).

Tests whose name ends in `_DEFECT` (Python) or whose Javadoc names an issue (JUnit, `qa/`) assert the
**specified** behaviour, so they **fail on the vendor build**: each failure is the evidence for a GitHub
issue, and the test will pass once the vendor fixes that defect. For the Portal suite, `tests/known-defects.txt`
lists the 16 JUnit tests that fail this way, and `python tests/portal_results.py --ci` (run by the *Tests*
workflow on every pull request and on `main`) passes only while the failing tests are exactly those.

| Suite | Level | Tool | What it covers | Command |
|---|---|---|---|---|
| `portal/src/test/.../qa/` | Unit + integration, **white-box** | JUnit 5, Spring Test, MockMvc | Portal services, state machine, access control, CSRF, the real AI prompt, Engine outage | `cd portal` then `.\mvnw.cmd test` (macOS/Linux `./mvnw test`) |
| `tests/api` | Component, **black-box** | Python 3 `unittest` | Engine REST contract (`engine/openapi.yaml`) | `python tests/run_all.py api` |
| `tests/performance` | Non-functional | Python 3 | Engine ranking latency (PERF-02); list pages and pagination (PERF-01, PERF-05) | `python tests/run_all.py rank` / `pages` |
| `tests/system` | System | Python 3 | Portal defects reproduced over HTTP as each role; last-seat race | `python tests/run_all.py system` / `race` |
| `tests/ai-eval` | AI properties + experiment | Python 3 | Prompt privacy and format (model-free); repeated runs on the 20 ai-eval letters | `python tests/run_all.py ai`; experiment below |

Only a JDK 17+ (for the Portal suite) and Python 3.8+ are needed; the Python suites use only the standard
library. On macOS/Linux write `python3` where this page says `python`.

## How to run

1. Start the system on fresh data: Windows `.\start.cmd --reset`, macOS/Linux `./start.sh --reset`
   (Engine on 8081, Portal on 8080).
2. From the repository folder:

```powershell
python tests/run_all.py                   # api, rank, ai: these never change any data
python tests/run_all.py system race       # these CHANGE data: run them once, right after --reset
python tests/run_all.py pages             # adds 1,000 applications, then measures the list pages
python tests/run_all.py api rank --save   # --save also writes docs/results/<suite>.txt (dated, with your name)
```

3. The Portal white-box suite (needs the JDK; the first run downloads Maven and the libraries):

```powershell
cd portal
.\mvnw.cmd test "-Dmaven.test.failure.ignore=true"   # macOS/Linux: ./mvnw test -Dmaven.test.failure.ignore=true
cd ..
python tests/portal_results.py           # counts, failing tests with their issues, JaCoCo coverage
python tests/portal_results.py --save    # also writes docs/results/portal.txt; --ci = the CI gate
# raw reports: portal/target/surefire-reports    coverage: portal/target/site/jacoco/index.html
```

If `mvnw.cmd` says `JAVA_HOME not found`, set it for the current window to your JDK folder, for example
`$env:JAVA_HOME = "C:\Program Files\Eclipse Adoptium\jdk-17.0.13.11-hotspot"`.

## Results on the vendor build (Engine 1.0.0, fresh `--reset`; dated outputs in `docs/results/`)

| Suite | Tests | Pass | Fail = defects | Notes | Output |
|---|---|---|---|---|---|
| Portal, vendor's own tests | 147 | 147 | 0 | Three of them assert buggy behaviour and are reported as defects (D45, D46, D52) | `portal.txt`, 01/12 |
| Portal, our `qa/` tests | 16 | 0 | 16 | `PortalDefectTest` 8, `SecurityAccessTest` 3, `AiPromptDefectTest` 3, `EngineOutageTest` 2; each listed with its issue in `tests/known-defects.txt` | `portal.txt`, 01/12 |
| Engine contract (`api`) | 39 | 21 | 18 | every failure is a `_DEFECT` test of a reported issue | `api.txt`, 01/12 |
| Engine ranking latency (`rank`) | 1 | 0 | 1 | 150 candidates p95 0.3 s; 200 candidates p95 4.7 s (budget 0.5 s) | `rank.txt`, 01/12 |
| Portal list pages (`pages`) | 5 | 3 | 2 | with 1,000 extra applications: Outbox 1,121 rows and Postings 31 rows on one page; all pages render in < 0.1 s | `pages.txt`, 01/12 |
| System reproductions (`system`) | 12 | 0 | 12 | D05, D48, D06, D07, D27, D28, D29, D39, D47, D35, D49, D33 | `system.txt`, 28/11 (re-checked 01/12: same 12) |
| Last-seat race (`race`) | 1 | 0 | 1 | both students accepted for one seat (D03) | `race.txt`, 01/12 |
| AI prompt properties (`ai`) | 6 | 3 | 3 | the shipped prompt (v1) fails all three; our v2 passes | `ai.txt`, 28/11 |

**Coverage (JaCoCo, all Portal tests):** service layer 77.1% of lines and 55.4% of branches; whole Portal
61.1% of lines. The vendor's suite alone also reaches 77.1% of service lines, so MAINT-01 (at least 70%) is
met; our `qa/` tests do not add coverage — each one targets one specific defect.

`system` and `race` change the data (a password, a withdrawal, an acceptance), so a second run without
`--reset` reports some checks as `ok` or `ERROR`. That is expected; run them right after a reset.

## AI Assistant experiment (needs a free AI key; never commit it)

The criterion for adopting the improved prompt v2 was fixed before any run (top of `tests/ai-eval/analyze.py`).
We ran it on 30/11/2026 with two free models (results: `docs/results/ai-experiment-gemini.txt` and
`docs/results/ai-experiment.txt`). Free model names change often: list the models your key can use first.

```powershell
Remove-Item tests/ai-eval/raw -Recurse -ErrorAction SilentlyContinue    # start from a clean folder
$env:AI_API_KEY  = "paste-your-key-here"                                 # never commit it, never paste it in chat
# Google AI Studio key:
$env:AI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
$env:AI_MODEL    = "gemini-3.5-flash-lite"
# or a Groq key:  AI_BASE_URL = "https://api.groq.com/openai/v1"   AI_MODEL = "openai/gpt-oss-20b"
python tests/ai-eval/run_eval.py --prompt v1 --runs 3 --sleep 3
python tests/ai-eval/run_eval.py --prompt v2 --runs 3 --sleep 3
python tests/ai-eval/analyze.py --save          # table + decision + per-letter scores -> docs/results/ai-experiment.txt
```

The table shows, per prompt: `valid` (structure-valid rate), `band` (score inside the letter's reference band),
`spread` (mean within-letter spread), `max` and `>10` (largest spread, and the letters above 10 points: AI-09
is per letter), `inj`/`pii` (leaks) and `rob` (injection/PII letters failing condition 4). `--out NAME.txt`
saves under another name, so a re-run of one prompt does not overwrite the comparison.

If many lines say `ERROR`, the key, the base URL or the model name is wrong (or the rate limit was hit): the
error text says which. Fix it, clear the `raw` folder and run again. OpenRouter also works
(`https://openrouter.ai/api/v1`, a model ending in `:free`), but its free tier allows only about 50 requests a
day. Raw answers stay in `tests/ai-eval/raw/` (ignored by Git); only the summary is committed.
`python tests/ai-eval/run_eval.py --prompt v2 --runs 3 --simulate` checks the harness offline (not a model).
