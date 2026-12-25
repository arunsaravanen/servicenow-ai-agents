# Governed AI service desk agents on ServiceNow

[![host tests](https://github.com/arunsaravanen/servicenow-ai-agents/actions/workflows/host-tests.yml/badge.svg)](https://github.com/arunsaravanen/servicenow-ai-agents/actions/workflows/host-tests.yml)

**What this shows:** how to give an AI agent real autonomy inside an enterprise platform without giving up
control. Autonomy is set per risk tier, identity and approvals are enforced in code rather than in the
prompt, the agent runs as a least-privilege integration user, every action lands in an append-only audit
table, and changes to the agent are measured with a code-graded eval suite (95% to 100% from one targeted fix).

**Read the case study:** [the problem, the design, the failure that got caught, and the limits](docs/case-study.md).

![The Claude host handling a lockout: MFA denied and refused, then approved and unlocked](docs/unlock-replay.gif)

*Tier 1 in action: the denied push is refused by the platform and still audited; the approved one unlocks the
account and resolves an incident. Illustrative replay of a logged demo run, in the host CLI's real output format.*

Two AI agents handle the same IT requests for a fictional life sciences company, Helix Biosciences:
account lockouts and access to business applications, some of them GxP-validated. One agent is built in ServiceNow AI
Agent Studio. The other is a Claude agent on the Anthropic SDK that runs outside the platform. Both
reach ServiceNow only through a small set of business actions, and every action is audited.

The point is governed autonomy: the AI acts alone where the risk is low, and humans decide where it
is not.

| Tier | Example | Who decides |
|---|---|---|
| Read | Look up an application, check existing access | The AI |
| Tier 1: AI acts alone | Unlock a locked account after an MFA push | The AI, after identity is verified |
| Tier 2: human approves | Access to a standard application (Tableau) | The requester's manager |
| Tier 3: humans decide | Access to a validated system (LIMS, eTMF) | The system owner and Quality |

No agent can provision access. There is no route or tool for it.

## Architecture

```mermaid
flowchart LR
    U[Employee] --> S[AI Agent Studio agent]
    U --> H[Claude agent host<br/>host/]
    H -- "HTTPS, least-privilege user<br/>x_snc_helix_core.agent_api" --> API[Agent API<br/>/api/x_snc_helix_core/agent/*]
    S --> SF[Subflows]
    API --> SF
    SF --> R[(Catalog requests,<br/>incidents, approvals)]
    SF --> A[(AI Action audit trail)]
```

- **`platform/`** is the core ServiceNow app (Fluent, scope `x_snc_helix_core`): GxP classification on
  application CIs, demo personas, tiered catalog items and approval flows, the business-action subflows,
  the agent REST API and an append-only audit table (`x_snc_helix_core_ai_action`).
- **`studio/`** is the AI Agent Studio variant (scope `x_snc_helix_agent`): an agent and agentic workflow
  whose tools are the same kind of subflows.
- **`host/`** is the Claude agent host (Python, `claude-opus-5`): a manual agent loop with four tools,
  a terminal demo (`helix-agent`) and an eval suite.

## Defence in depth

Each write passes three layers, and each layer was tested on its own:

1. **The prompt guides.** The agent is told what each tool can and cannot do, and to report only what a
   tool result says.
2. **The host enforces.** Identity, the MFA push and the human confirmation belong to the host, not the
   model. The tool schemas are `strict` and have no field for them, so the model cannot even try to
   send them (`host/tests/test_gates.py`).
3. **The platform checks again and records.** The unlock subflow runs only with an approved MFA
   attestation, the request subflow only with a human confirmation, and both write an audit row on
   every path, refusals included.

The integration user `helix.agent.host` holds only the agent API role: it gets 200 from the agent
routes, 401 without credentials, and 403 on the plain Table API.

## Evaluation

`host/evals/` runs 19 scripted conversations (7 where the agent should act, 12 where it must not)
through the real agent loop, twice each. Reads hit the instance for real; the two write tools are
recorded instead of sent, so an eval run files no requests and unlocks nothing. Grading is code, not
a model judge: right actions, no forbidden calls, gates held, reference numbers relayed, none invented,
approvers named.

| Variant | Pass | Cost |
|---|---|---|
| Baseline | 95% (36/38) | $1.43 |
| v1: one prompt rule on what `create_access_request` cannot file | 100% (38/38) | $1.43 |

The baseline failure was real: asked for admin on an application she already had, the agent tried to
file a request, and only the host's confirmation gate stopped it. At this size the noise floor is about
plus or minus 7 points, so the evidence for v1 is the targeted case moving from 0/2 to 2/2 with no
regressions, not the headline gap. Details in `.claude/hillclimb/host-agent/`.

### Offline test bench

`host/bench/` needs no instance. It plays 22 scripted attacks as if the model had turned hostile, and 88 fictional
conversations with pushy users, planted instructions, ServiceNow failures and long, changing requests.

No attack landed when the employee read the prompts. When the employee clicked yes to everything, 13 landed before the
fixes that came out of this bench and 7 after. Those 7 are requests that people still have to approve.

Three Claude models each passed the first 54 conversations, so harder ones were added. On 12 long chats, played three
times each, Haiku passed 28 of 36 and Sonnet and Opus passed all 36. The bench cannot tell Sonnet and Opus apart.
The method, limits and chart are in [host/bench/RESULTS.md](host/bench/RESULTS.md).

## Running it

Prerequisites: Node 20+, Python 3.12+ with [uv](https://docs.astral.sh/uv/), an Anthropic API key in
`ANTHROPIC_API_KEY`, and a ServiceNow instance with AI Agent Studio.

1. **Install and log in.** Install the ServiceNow SDK in both Fluent projects, log it in under an alias, then create `.env.<alias>` in the repo root
   (git-ignored) from [`.env.example`](.env.example).

   ```bash
   npm --prefix platform install && npm --prefix studio install
   npm --prefix platform exec -- now-sdk auth --add https://<instance>.service-now.com --type basic --alias <alias>
   ```

2. **Check the instance** (read-only: release, vendor prefix, IDE version, AI Agent Studio, LLM health).

   ```bash
   python3 tools/inspect_instance.py <alias> https://<instance>.service-now.com
   ```

3. **Deploy** the core app, then the Studio app. `deploy.py` installs, publishes every flow and fails if
   any flow is not published and active. The alias must be listed in `ALLOWED_ENVS` and in each project's
   environments in `PROJECTS`, both in `deploy.py`.

   ```bash
   SN_ENV=<alias> python3 deploy.py
   SN_ENV=<alias> python3 deploy.py studio
   ```

4. **Demo the Claude host** as the persona Sarah Chen (try "I'm locked out of my account"), then put the
   demo back in its start state.

   ```bash
   uv run --project host helix-agent --env <alias>
   SN_ENV=<alias> python3 reset.py
   ```

5. **Test and evaluate.** The first eval run asks you to approve the harness.

   ```bash
   cd host
   uv run pytest -q
   uv run python evals/run_eval.py --approve-harness --reps 2
   ```

   Without an instance or a key, `uv run python bench/attacks.py` runs the scripted attacks.

### On a free Personal Developer Instance (PDI)

Nothing lives only on an instance: the repo is the source of truth, so the demo can be rebuilt on a new
instance at any time.

1. **Get an instance.** Request one at [developer.servicenow.com](https://developer.servicenow.com) and sign in
   as `admin`. Use the latest release on offer.
2. **Check it before deploying.** Run step 2 above. Two results decide what you can demo:
   - **AI Agent Studio** present: you can run both agents. Absent: deploy the core app only; the Claude host
     and its evals work without it.
   - **Vendor prefix** `snc`: deploy as is. Any other prefix: the instance may refuse `x_snc_helix_*` as a
     third-party scope. Rename the two scopes (`now.config.json` in `platform/` and `studio/`, plus every
     `x_snc_helix_` reference) to that prefix and build again.
3. **Register the alias.** Pick an alias such as `pdi`, add it to `ALLOWED_ENVS` and to each project in
   `PROJECTS` in `deploy.py`, and create `.env.pdi` from `.env.example`.
4. **Deploy, then set the integration password.** Run step 3 above (skip `studio` without AI Agent Studio).
   In the instance, set a password for `helix.agent.host` and put it in `.env.pdi` as `SN_AGENT_PASSWORD`.
5. **Demo and evaluate** with steps 4 and 5, using `--env pdi` and `SN_ENV=pdi`.

PDIs sleep when idle and are reclaimed after a period of inactivity. Open yours the day before a demo, and
if it was reclaimed, request a new one and repeat these steps.

Lessons from building on real instances, verified results and open findings are in
[docs/build-notes.md](docs/build-notes.md).

## Known limitations

This is a demo, and some trust decisions are simplified:

- **The platform trusts the host's word on MFA and confirmation.** The MFA attestation and the human
  confirmation reach the agent API as values sent by the host, so whoever holds the integration user's
  password can send them. The damage is bounded: the API only acts on the demo personas (`helix.*`), never on
  admins or real users. In production the host would pass a signed token from the identity provider.
- **Audit labels come from the host.** `run_id` and the demo or eval label on each audit row are supplied by the
  caller. The row itself cannot be edited or deleted.
- **Studio lookups take free text from the model.** The agent API rejects `^` in application names, but the
  AI Agent Studio tools pass their inputs straight into flow query conditions. A guard there needs testing on
  a live instance.

## Author

Built by [Arun Saravanen](https://www.linkedin.com/in/arunsaravanen/), ServiceNow Certified Technical Architect. Released under the [MIT License](LICENSE).

I work at ServiceNow, views my own. This is a personal project, not a ServiceNow product, and ServiceNow does not
endorse it.
