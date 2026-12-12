# SPELL browser portal qualification

**Browser operator workflow — PASS. Full SPELL 0.8.0 release — HOLD.** On December 12 UTC, Microsoft Edge 158.0.4370.61 and Google Chrome 158.0.8127.108 on a Windows workstation controlled and monitored the same native SPELL execution through the Docker gateway. The workflow verdict covers the local, two-satellite GENERIC simulator deployment with an attended controller. [Machine ledger, source identities and commands](qualification.json)

| Delivered subject | Identity |
| --- | --- |
| SPELL 0.8.0 | `07fa0bdcfcfa0091f8330b24ae506ce3263541c8` |
| OpenBEXI IDE 1.2.2 and packaged resolver | `8180b2a2cfc294f29b8327950a2e4d68b52356f0` |
| Operator and qualification service image | `sha256:77579c771e97a6d523ecb8c147270b54cd3bbe1f7e3de473085a051d232b8ca2` |
| Native Executor worker image | `sha256:489ff81aaa52ecbf09b4281499ed00f22fdd8b19e51e133a0202f2bbb6a40413` |
| Latest published tag | `v0.8-rc1` at `ce45fa4fd31b77cb97a1ef3621aa3906d2c94dda`, marked unqualified. [GitHub release and asset inventory](published-baseline.json) |

## What the browsers observed

| Case | Observed result |
| --- | --- |
| Immediate launch and admission | Alice launched `commissioning`. Bob and Carol saw the original prompt in MON. Dana was denied until Bob left. Two identities raced for one seat and one won. A duplicate tab used one seat, an abandoned lease expired after 30 seconds, and WSS replay respected membership. All three remaining participants saw FINISHED. [Requests and decisions](immediate.json) · [Actual ASRUN](commissioning.ASRUN) |
| Controller changes | A rejected claim and a 60-second expired claim preserved Alice's control. The native pause, new binding and explicit Continue transferred Alice → Bob → Alice at full occupancy. The former owner's proof and a read-only identity were denied interactive prompt access. [Claims and handoff](claims.json) |
| Future start | Alice closed the scheduling tab. After a real Context restart she refreshed the replacement tab and rebound. The scheduler claimed the relative booking 61 ms after the resolved time. The native Run was observed 4.679 s after the resolved time. The booking and kernel witness identified one execution. Single-use workers that had never accepted an execution recovered automatically. [Booking history and requests](future-bound.json) · [Native results](native-satellite-a.json) |
| Resolver | Two ten-minute bookings on a cross-satellite service moved the lower priority user ten minutes within tolerance. A fixed-time request reported the occupied interval. The 22 scenarios and 107 records replayed through the server. Scenario 1.4 and 7.2 retain conflicts under their supplied bounds. The pinned resolver, Three.js and DragControls loaded from the installed wheel in a separate container with networking disabled. [Planning receipts](planning.json) · [Offline hashes](offline-wheel.json) |
| Capacity and contention | Ten distinct absolute UTC bookings on SAT-B ran at the same time and all ten settled. Of 100 immediate starts for one procedure, one was booked and 99 reported Conflict. A due booking held its resource through an actual overrun while an independent procedure ran. [Ten executions](capacity.json) · [100 requests](race.json) · [Overlap and overrun](contention.json) · [Native SAT-B ASRUN hashes](native-satellite-b.json) |
| Schedule and simulator recovery | A stale edit was rejected. Losing the controller produced Waiting for controller and then Missed with zero native executions. SAT-A supported pause and step, and SAT-B resumed its automatic clock. During a real DSS stop, a command returned an uncertain outcome. Its epoch, tick and revision matched after restoration. [Recovery receipt](recovery.json) · [DSS browser requests](operator.json) |
| Revoked grant and lost acknowledgment | The fault lab removed Bob's real scheduling permission after booking. It then dropped Alice's acknowledgment immediately after the normal native admission committed. The portal showed Uncertain. After another Context restart the audit and database still held exactly one execution. The lab mounted the test hook only in its own Context. [Browser and native receipt](faults.json) · [Fault hook](fault_context.py) |

The receipts use the actual Edge and Chrome executables with isolated headless browser profiles and separate client certificates. A separate HTTPS probe validated the deployment CA and host address. The browser profiles used the automation TLS exception. Ordinary operator profiles use the Windows certificate store. [Environment](environment.json) · [Portal](screenshots/portal.png) · [Controller prompt](screenshots/controller-prompt.png) · [Monitor](screenshots/monitor.png) · [Simulator](screenshots/dss.png) · [Uncertain schedule](screenshots/uncertain.png)

The qualification receipts record completed executions. A subsequent native endurance retry interrupted access to the shared Docker Linux engine. The inventory immediately before that retry showed both operator Contexts had two unused workers and zero procedures run. The post-test endpoint check is recorded separately. [Workstation availability](workstation-availability.json)

### Legacy contract coverage

| SPELL reference | December scope |
| --- | --- |
| GUI User Manual 2.4.4, pp. 39–42 | Native prompts and execution controls, immediate start, absolute UTC start and relative-delay start. The scheduler stores requested, resolved, claimed, observed Run and terminal times. Telemetry-conditioned legacy starts remain a separate compatibility requirement. |
| GUI User Manual 2.4.4, pp. 48–50 | One current controller, read-only monitoring, controller loss, reconnection and explicit Continue. The new two-monitor admission limit applies to one execution across HTTPS and WSS. |
| Server Manual 2.4.4, pp. 8–9 | The selected satellite resolves to a configured Context, approved source revision, worker pool and independent DSS. |
| Language, language reference, driver and development manuals, source archive and conformance suite | The native-family and original 763-ID acceptance matrix remain the contract for language behavior, debugger behavior and driver effects. The operator fixture uses the context-audit driver. The four legacy adapter checks use the archived GENERIC driver fixture. All seven manual hashes and the 2.6.10 archive hash are in the machine ledger. |

## Reproduce

From the IDE checkout with its sibling SPELL checkout, start the preserved local image. This command installs Alice's simulator certificate into the current user's profile and opens Edge.

```powershell
$image = 'sha256:77579c771e97a6d523ecb8c147270b54cd3bbe1f7e3de473085a051d232b8ca2'
.\scripts\start_spell_portal.ps1 -UseImage $image -Identity alice -InstallIdentity -OpenBrowser Edge
```

Open **https://127.0.0.1:19443/workspace/**. Use separate Windows profiles for distinct operators. The default deployment has two single-use native workers per satellite. The ten-worker acceptance rig uses a separate project and volume. Following multiple starts, choose a fresh qualification project to repeat the capacity cases. The finite pool and host witness are operational constraints of this candidate.

```powershell
.\scripts\start_spell_portal.ps1 -Project spell-portal-delivery -Port 19843 -NetworkPrefix 10.231.84 -UseImage $image -SlotsPerSatellite 10 -QualificationProcedures
foreach ($who in 'alice','bob','carol','dana') {
    .\scripts\export_spell_portal_identity.ps1 -Identity $who -Project spell-portal-delivery -Destination .qualification/delivery-certs -ForAutomation
}
$settings = @('--project','spell-portal-delivery','--origin','https://127.0.0.1:19843','--credentials','.qualification/delivery-certs')
python scripts/qualify_spell_portal.py @settings --check immediate --seat-race --handoff --output .qualification/delivery-immediate
python scripts/qualify_spell_portal.py @settings --check future --restart-scheduler --output .qualification/delivery-future-bound
python scripts/qualify_spell_portal.py @settings --check planning --output .qualification/delivery-planning
foreach ($check in 'capacity','recovery','race','contention') {
    python scripts/qualify_spell_portal_load.py @settings --check $check --output ".qualification/delivery-$check"
}
python scripts/qualify_spell_portal.py @settings --check immediate --handoff --claim-decisions --output .qualification/delivery-claims
```

Use a Python environment with Playwright and locally installed Edge and Chrome. The following dedicated rig runs the loss and revocation cases. It preserves the service image and normal worker.

The extended test commands are in IDE commit `d349c52d57a79992c6e227a531af54f9c9a603d4`. The service image retains the product revisions listed above.

```powershell
.\scripts\start_spell_portal.ps1 -Project spell-portal-fault-lab -Port 19943 -NetworkPrefix 10.231.85 -UseImage $image
$env:SPELL_PORTAL_IMAGE = $image
$env:SPELL_PORTAL_NET = '10.231.85'
$env:SPELL_PORTAL_PORT = '19943'
docker compose -p spell-portal-fault-lab -f compose.spell-portal.yaml -f compose.spell-portal-witness.yaml -f ../openbexi_spell_plugin/docs/v0.8/evidence/browser-portal-20261212/fault-compose.yaml up -d --no-deps --no-build context-a
foreach ($who in 'alice','bob') {
    .\scripts\export_spell_portal_identity.ps1 -Project spell-portal-fault-lab -Identity $who -Destination .qualification/fault-certs -ForAutomation
}
python scripts/qualify_spell_portal_load.py --project spell-portal-fault-lab --origin https://127.0.0.1:19943 --credentials .qualification/fault-certs --check faults --output .qualification/delivery-faults
```

## Full release

| Gate | Verdict | Evidence or remaining condition |
| --- | --- | --- |
| Services | NOT RUN | The remaining Listener partition, stale-registry and source alias/version cases need a complete run. |
| Native family | FAIL | Original sanitizer/native acceptance has failed prerequisites. The 64 MiB growth, 1,792 MiB peak, 2 GiB cgroup and zero-swap criteria remain binding. Both complete original hours depend on passing five-minute tests. [Current reruns](native-endurance.json) |
| Legacy compatibility | FAIL | All 241 portable checks passed. Named limits, ranging, memory and scheduled-command cases each failed their original native assertions on the delivered worker. The historical matrix covers 763 IDs, including 332 complete passes across dated builds, 27 failed and 404 incomplete. The November frozen pair directly evidenced 159. [New four-case result](native-compatibility.json) · [Portable results](portable-compatibility.json) |
| Driver faults | FAIL | Two- and three-second command bursts failed during the complete run. Two two-second checks also failed in the focused rerun. [Exact failing test names](regressions.json) |
| IDE and browser | BLOCKED | The local operator workflow passed. The Windows IDE suite returned 303 passes and 31 skips. Complete the outstanding IntelliJ IDEA and PyCharm project Run/Debug acceptance. [Windows results](ide-windows.xml) |
| Compose | NOT RUN | Native capacity, admission and targeted outages passed. The remaining deployment-wide worker and Listener losses, egress denials, storage restoration and TC-effect settlement need complete receipts. |
| Kubernetes | BLOCKED | The available KinD nodes run on one workstation. The representative multi-host cluster, admission, enforced network policy, drains and rollback remain outstanding. [Host inventory](environment.json) |
| Recovery | BLOCKED | Local scheduler and DSS faults passed. Independent multi-host storage and authority restoration remain open. |
| Security | BLOCKED | An independent implemented-system reviewer and release-owner disposition of the outstanding advisories are required. |
| CI | FAIL | The complete Linux regression returned 1,838 passes, six failures and one setup error in 1,064 s against the 600 s foundation limit. Exact-pair hosted acceptance remains open. [Regression results](regressions.json) |
| Packaging | BLOCKED | The two installed wheels and their packaged assets were verified. The fresh stable-download and publication gates depend on the remaining release criteria. |

The machine ledger maps the underlying requirements to commands, subjects, receipts and closure conditions. The November measurements retain their original artifact attribution. [December ledger](qualification.json) · [November results](../qualification-20261122/README.md)

### Original regression commands

Run the foundation script in this directory with `-Suite full`, `-Suite deadlines` or `-Suite recovery`. It supplies the recorded Linux build image, an offline browser wheel directory and the sibling IDE sources. The scheduled dispatch tests exercise the real worker grant path and durable authority records. [Runner](run_foundation.ps1) · [Dispatch, browser and admission results](dispatch-recovery.xml)

For the offline installation test, pipe `verify_installed_resolver.py` into `docker run --rm -i --network none --read-only --entrypoint python $image -I -`. Run `python scripts/qualify_v08_compatibility.py` from the SPELL checkout for the 241 portable checks. The four original native adapter checks used the archived limitprobe inputs and simulator fixture with the delivered wheels, client and worker. Their raw four-case results have exactly the same SHA-256 as the November reproduction. [Offline verifier](verify_installed_resolver.py) · [Four-case replay](replay_inherited.py)

Both 300-second native jobs were invoked as `python scripts/qualify_v08_memory_comparison.py --profile asan-noswap --scenario handoff --soak-seconds 300` and the equivalent `--scenario ide` on a non-root Linux Docker host. The offline archive passed the original size and SHA-256 checks. This host used explicit unused IPv4 subnets for the harness-created networks after the default pool was exhausted. The completed handoff attempt failed before the native child reached RUNNING. The installed IDE attempt failed before native readiness. Neither produced a valid 300-second memory measurement. [Native receipts](native-endurance.json) · [Test-host subnet selection](lab_networks.py)
