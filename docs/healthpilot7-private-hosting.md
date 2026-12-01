# Healthpilot7 private hosting and Entra

Start from the disposable browser record in [healthcare lab PR #13](https://github.com/Abel7888/certa-healthcare-lab/pull/13). The rehearsal used healthcare lab `a6966b7c321789defe83eb13813913c906547f5d`, Certa `498998dffe4ac5066dbe54c07885edc652d16489`, and the enterprise fixture `83fdbf78ff00926bdb52c9c852db5cc369b4d689`. It exercised all three agents with real synthetic OpenEMR and verified five exact Action pages in Certa. Hosted tests, live Entra, and backups and recovery are pending.

## First hosted topology

Propose one isolated Azure Linux VM and a dedicated pilot Certa workspace on that VM, subject to capacity review. Give the portal and Certa distinct HTTPS hostnames on port 443, with approved network access and application authentication. Confirm the access route from the recording browser before scheduling the rehearsal. Keep OpenEMR, MariaDB, Hospital API, hospital PostgreSQL, collector, Certa service APIs, PostgreSQL, Redis and ClickHouse on internal container networks. Route only the paths the two browser apps actually need. Keep the existing finance environment and its evidence outside the pilot.

Use the disposable acceptance launcher as a reference for dependency order, tested revisions and evidence checks. It starts temporary services and creates synthetic identities and credentials. Build a separate hosted entry point with persistent services, explicit operator-run schema and synthetic seed steps, and verified health checks. Identify the reviewed Certa schema head at image build time. Start dispatch and collection only after schema compatibility and private service readiness pass. Supply credentials through the approved secret mechanism. Keep the OpenEMR fixture pin and demo case version in the release record.

## Implementation order

| Step | Work |
| --- | --- |
| 7.1 · Staff sign-in | Add a hosted portal entry point with single-tenant Entra OIDC. Use a maintained library for authorization code flow with PKCE and validate state, nonce, signature, issuer, audience, expiry and tenant. Require an explicitly assigned synthetic staff role. Keep the session server-side and protect mutations with session-bound CSRF checks. Resolve the requester from verified tenant and object IDs. Test allowed, expired, wrong-tenant and unassigned sessions before live Entra verification. |
| 7.2 · Agent and hospital boundary | Give each executor its own workload identity and Hospital API role. Use an access token for the Hospital API audience. Validate the token and actor at the API, then enforce the stored case grant and operation prerequisites. Carry the resolved staff requester and executor separately through the operation and Certa evidence. Check wrong-role denial and revocation for subsequent work. |
| 7.3 · Deployment and collector | Author the private Compose and HTTPS configuration after fixing the entry points and image pins. Run the collector separately from the executors with its own read-only hospital access, scoped reporting identity and durable checkpoint. Use the cutover and recovery checks in the [hosted readiness matrix](h4-0-hosted-readiness.md). Verify isolated recovery of OpenEMR database and sites, hospital workflow and audit state, and Certa evidence and assessment history. |
| 7.4 · Hosted acceptance | Record the two browser URLs and reviewer access. Run one approved synthetic case only after deployment and test approvals. Retain the build, identity, source and policy revisions alongside the observed results. |

Use tenant and subject validation at both identity boundaries. See [Microsoft’s claims validation guidance](https://learn.microsoft.com/en-us/entra/identity-platform/claims-validation).

## Decisions before Azure changes

Record the subscription, tenant, region, resource group, portal and Certa hostnames, operator access route, budget ceiling and alert recipient. Obtain an estimate for the selected VM, disks, backup and network charges, including what remains billable when the VM is stopped. Agree on shutdown and rollback ownership. Name the Azure resource operator, Entra app registration owner, hospital audit operator, and least-privilege Certa reviewer. Confirm separate approval for provisioning, tenant changes, migrations and the hosted synthetic run.

## Recording gate

- Open both protected URLs in the intended recording browser. Verify staff sign-in, reviewer access and three distinct Entra executors with matching Certa references.
- Show the authorized OpenEMR discharge read, one task from the approved instruction and referral, one booking and a repeat that returns the existing appointment. Confirm both attempts appear and one appointment remains. Show the unrelated-patient denial before OpenEMR.
- Open the exact Certa Action for each step and reload. Match the receipt, fingerprint, requester, executor, owner and policy revision. Verify that separately delivered hospital evidence appends an assessment and preserves the earlier unknown entry.
- Check collector restart and recovery before the walkthrough. Record the hosted result separately from the existing disposable browser result.
