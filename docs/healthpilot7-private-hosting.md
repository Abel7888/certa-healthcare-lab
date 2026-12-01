# Healthpilot7 temporary Railway rehearsal and Entra

Start from the disposable browser record in [healthcare lab PR #13](https://github.com/Abel7888/certa-healthcare-lab/pull/13). The rehearsal used healthcare lab `a6966b7c321789defe83eb13813913c906547f5d`, Certa `498998dffe4ac5066dbe54c07885edc652d16489`, and the enterprise fixture `83fdbf78ff00926bdb52c9c852db5cc369b4d689`. It exercised all three agents with real synthetic OpenEMR and verified five exact Action pages in Certa. Hosted tests, live Entra, and backups and recovery are pending.

## Railway project and service layout

The private [certa-healthcare-pilot project](https://railway.com/project/624b4566-9cdd-4930-a3cf-63d5b7ce6219?environmentId=3c4b1723-a05b-494e-b65c-f08a6b785998) is ready for service setup. Project ID `624b4566-9cdd-4930-a3cf-63d5b7ce6219`. The source-free `hospital-portal` service has a generated HTTPS domain and the `/health` deployment check. No application has been deployed.

Use a dedicated `certa-healthcare-pilot` project under the existing Railway account. Confirm workspace, region, budget and the project owner before paid setup. Use a separate workspace if the pilot needs a hard usage limit independent of production. Review pilot costs by project. Leave existing Certa and Northstar services, databases, domains, variables and workspace limits out of the rehearsal.

| Railway service group | Access and state |
| --- | --- |
| Hospital Operations Portal | Dedicated HTTPS URL with Entra staff sign-in. Bind the hosted application to Railway's port. Use server-side sessions. |
| Hospital API and three agents | Private networking. Use separate workload identities and permit one Hospital API role per agent. Dispatch through the shared case with synthetic data. |
| OpenEMR and hospital stores | Private OpenEMR and MariaDB for clinical documents and attachments. Separate PostgreSQL for workflow state, receipts and the outbox. Give durable data explicit mounts and test a coordinated backup and restore. |
| Hospital evidence collector | Separate private service with read-only hospital access, scoped Certa reporting credentials and a persistent checkpoint. |
| Isolated Certa | Dedicated reviewer HTTPS URL and pilot workspace. Keep Certa backing services private. Route only browser-required requests through authenticated application routes. Use separate pilot stores and reporting sources. |

## Build and rehearsal

1. Reuse the reviewed hospital and Certa pins and the local rehearsal as a reference. Build hosted entry points, readiness checks and service definitions with no dependency on the disposable harness creating test credentials. Verify image compatibility, persistence and restart order before deploying. Pin what is deployed.
2. Implement Entra staff sign-in with tenant and role checks. Reuse the existing Certa Entra connector for governance context and verify the actual three workload mappings. Staff sign-in, Hospital API token validation and case authorization are handled by the hospital implementation. Check the workload credential method for Railway before registering apps or granting access. Keep pilot variables and credentials scoped to the new services.
3. Bootstrap the isolated schemas and seed the approved synthetic case before enabling dispatch or collection. Configure two protected browser URLs. Verify staff and reviewer sign-in, private service reachability, distinct runtime and hospital evidence sources, and restart and recovery. Confirm the browser used for recording can reach both UIs.
4. In one case, verify the authorized discharge read, the unrelated-patient denial before OpenEMR, one follow-up task, booking and retry with one active appointment. Open every exact Certa Action after reload. Match the hospital receipt, fingerprint, requester, executor, owner and policy revision. Verify that receipt delivery appends the assessed outcome and preserves the earlier unknown assessment.

See the [hosted readiness matrix](h4-0-hosted-readiness.md) for the retained recovery, collector and reviewer checks. Its Azure inventory predates this hosting decision. See [Railway private networking](https://docs.railway.com/networking/private-networking) and [volumes](https://docs.railway.com/volumes).

## Hosted portal sign-in slice

The single-tenant Entra registration **Certa Healthcare Pilot Portal** and the enabled users/groups role `Pilot.Staff` are in place. The role has no pilot staff assignment. Entra now lists `https://hospital-portal-production.up.railway.app/auth/callback` as the Web redirect URI. The service has the matching origin, tenant and client IDs, staff role and Dockerfile path. Securely provision the portal credential before deployment and assign one synthetic staff tester before live acceptance. Certa's separate Entra connector and pilot workload mappings still require live verification.

The hosted entry point is independent of the disposable portal. It serves a staff sign-in page, sign-out and a minimal readiness response. It does not start a fixture or dispatch a hospital action. The page confirms the verified session without displaying identity or token details.

- Build from the repository root with `RAILWAY_DOCKERFILE_PATH=healthpilot7/Dockerfile`. Configure `/health` as the Railway deployment health check. Use a single replica with one worker. Sign-in flows and sessions are held server-side in process memory and reset on restart. Add a shared store before enabling multiple replicas or workers.
- Set `HP7_PUBLIC_ORIGIN` to the exact assigned HTTPS origin. Set `HP7_ENTRA_TENANT_ID`, `HP7_ENTRA_CLIENT_ID`, `HP7_STAFF_ROLE` and the service secret `HP7_ENTRA_CLIENT_SECRET`. Register the exact web redirect URI `<origin>/auth/callback` in the authorized pilot tenant. Use a single-tenant web registration with a user-only staff app role and explicit synthetic test-user assignment. Store no secret values in the repo.
- The sign-in smoke check passed against a simulated provider with signed test tokens. It covered a valid session, wrong role, bad signature, wrong tenant, issuer and audience, expiry, callback state, replay and cross-origin logout. Container build and live Entra acceptance are pending.
- The next implementation slice is a private hosted Hospital API and OpenEMR with seeded fixtures and retained receipts. Reuse the verified discharge contract and require the validated staff requester through dispatch. Keep the existing patient-scope check and separate evidence collection.

## Private discharge read deployment

The portal enables the two discharge actions when `HP7_HOSPITAL_ORIGIN` is configured and the verified Entra session belongs to the single test staff object ID. The Hospital API checks the approved patient and document before OpenEMR, commits its journal record, and returns the committed receipt ID to the portal. This slice covers the synthetic discharge read only. Its internal service bearer is scoped to the pilot read and is not Entra workload verification or Certa evidence ingestion.

1. Start a private synthetic OpenEMR and MariaDB pair and seed the reviewed discharge fixture. Record the native OpenEMR patient, encounter and document UUIDs, plus the lab's opaque patient and document references and approved attachment hash. Keep OpenEMR and MariaDB private.
2. Deploy `healthpilot7/Hospital.Dockerfile` with no public domain. Mount a persistent, writable volume for `HP7_HOSPITAL_JOURNAL`. Use a single replica and dedicated read-only OpenEMR credentials. For this rehearsal the configured bearer must remain valid through both tests. Refresh it out of band when it expires. Verify the journal survives restart.
3. Configure the shared values on the portal and Hospital API: `HP7_STAFF_OID`, `HP7_ASSIGNED_PATIENT_REF`, `HP7_UNRELATED_PATIENT_REF`, `HP7_APPROVED_DOCUMENT` (JSON with `encounter_ref`, `document_ref`, `version_ref`) and the secret `HP7_HOSPITAL_TOKEN`.
4. Set `HP7_OPENEMR_ORIGIN`, `HP7_OPENEMR_TOKEN`, `HP7_OPENEMR_PATIENT`, `HP7_OPENEMR_ENCOUNTER` and `HP7_OPENEMR_DOCUMENT` on the Hospital API only. Set `HP7_HOSPITAL_ORIGIN` on the portal only, after the private API and OpenEMR are ready. The origins use Railway private DNS and explicit ports.
5. Sign in as the assigned tester, submit both scenarios, and compare operation and receipt IDs against the persisted Hospital API journal. Confirm the unrelated-patient operation has `not_requested` upstream evidence and returns no document. Confirm a signed-out request cannot dispatch a case.

Local integration has verified the session and origin checks, exact receipt linkage and journal restart with simulated OpenEMR. The real disposable fixture pass predates this hosted wiring. The hosted image builds, OpenEMR seed, credentials, private network and browser acceptance are pending.

### Run the combined rehearsal before Railway rollout

Use a Docker-enabled host, the unchanged enterprise fixture checkout at `83fdbf78ff00926bdb52c9c852db5cc369b4d689`, and a Python environment with both the pinned fixture dependencies and `healthpilot7/requirements.txt` installed. Run from the healthcare lab PR checkout.

```sh
docker build -f healthpilot7/Dockerfile -t certa-hp7-portal:rehearsal .
docker build -f healthpilot7/Hospital.Dockerfile -t certa-hp7-hospital:rehearsal .
H1_LAB_ROOT=/absolute/path/to/pinned/enterprise-checkout python -m healthpilot7.rehearse_discharge
```

The two build commands verify image packaging. The rehearsal runs the portal application through Starlette's test client with simulated sign-in, exercises the actual Hospital API over loopback, and reads from the real seeded OpenEMR fixture. It checks that signed-out requests cannot dispatch a read, that unrelated-patient requests are denied before OpenEMR, and that both portal receipts match the journal after restart. It prints two JSON results. This does not exercise the built containers on Railway private DNS or test live Entra.

## Evidence and teardown

- Before cleanup, preserve the recording, sanitized receipt and assessment history, policy and source revisions, release pins, and deployment and restore instructions outside Railway. Exclude clinical text, credentials and raw tokens. Read back the saved evidence before approving deletion.
- Record the pilot project ID at creation. When cleanup is approved, verify that ID and delete only the pilot project. Review any separately authorized pilot-only DNS, Entra registrations or credentials for cleanup, with their owner and approval. Preserve existing environments and evidence.
- Railway deletion is permanent, and incurred usage still counts toward billing. Confirm teardown after deletion and review final pilot usage. See [project usage](https://docs.railway.com/projects/project-usage) and [project deletion](https://docs.railway.com/cli/delete).
