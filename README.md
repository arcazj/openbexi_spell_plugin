# OpenBEXI SPELL plugin

**[LATEST RELEASE · v0.8.0-rc.3](https://github.com/arcazj/openbexi_spell_plugin/releases/tag/v0.8.0-rc.3)** · **[RELEASE NOTES](docs/RELEASE_NOTES.md)** · **[INSTALLATION GUIDE](docs/INSTALL.md)** · **[LIVE DEMO](https://arcazj.github.io/openbexi_ide/)**

**DOWNLOAD APPLICATION** · [Portal + Compose](https://github.com/arcazj/openbexi_spell_plugin/releases/download/v0.8.0-rc.3/OpenBEXI-SPELL-Portal-0.8.0-rc.3.zip) · [Docker images](https://github.com/arcazj/openbexi_spell_plugin/releases/download/v0.8.0-rc.3/OpenBEXI-SPELL-Docker-0.8.0-rc.3-linux-amd64.tar.gz) · [JetBrains plugin](https://github.com/arcazj/openbexi_spell_plugin/releases/download/v0.8.0-rc.3/openbexi-spell-0.8.0.zip) · [SHA-256](https://github.com/arcazj/openbexi_spell_plugin/releases/download/v0.8.0-rc.3/SHA256SUMS.txt)

For a desktop installation with the Python dependencies, choose [Windows x64](https://github.com/arcazj/openbexi_ide/releases/download/v1.2.2-rc.2/OpenBEXI-IDE-1.2.2-rc.2-windows-x64.zip) or [Linux x86-64](https://github.com/arcazj/openbexi_ide/releases/download/v1.2.2-rc.2/OpenBEXI-IDE-1.2.2-rc.2-linux-x86_64.zip). Native simulation requires both the portal ZIP and Docker archive. **Prerelease for local simulation.** Production qualification remains open.

[![LAUNCH LIVE DEMO](docs/v0.8/screenshots/launch-demo.svg)](https://arcazj.github.io/openbexi_ide/)

**[Open the SPELL portal](https://arcazj.github.io/openbexi_ide/)** · [Demo guide](https://github.com/arcazj/openbexi_ide/blob/main/docs/LIVE_DEMO.md) · [Download the offline ZIP](https://arcazj.github.io/openbexi_ide/OpenBEXI-SPELL-demo.zip) · [SHA-256](https://arcazj.github.io/openbexi_ide/SHA256SUMS.txt)

The demo opens as **Flight-01 · Controller** without a login. Open **Timeline**, select `maneuver_checkout` on SAT-A and choose **Control**. Pin `TM.AOCS.PROGRESS`, select **Resume** and answer the return prompt.

The **DEMO** badge identifies browser playback. **Reset demo** restores the sample schedule in every open demo tab. All commands and readings stay in your browser. [Companion IDE](https://github.com/arcazj/openbexi_ide) · [Version history](docs/RELEASE_TAGS.md)

OpenBEXI SPELL integrates native procedure execution with OpenBEXI IDE, IntelliJ IDEA and PyCharm. This candidate pairs the **SPELL 0.8.0 server** and GENERIC simulator driver with the **OpenBEXI IDE 1.2.2** portal. The root Python package remains the separate 0.1.0 simulator SDK.

![Flight-01 controlling the paused pointing maneuver with the telemetry trace and execution events](docs/v0.8/screenshots/live-executor.png)

## Explore the simulator

| Workspace | Try it in the browser | With the local server |
| --- | --- | --- |
| [Timeline](https://arcazj.github.io/openbexi_ide/?page=timeline) | Explore three satellites, add a booking and inspect a finished run’s history. | Preview, book, change the start mode or open the execution history. |
| [Development](https://arcazj.github.io/openbexi_ide/?page=development) | Browse 51 examples and edit a local draft. | Check against the DSS catalog, test in isolation and submit for another engineer’s review. |
| Executor and Monitor via [Timeline](https://arcazj.github.io/openbexi_ide/?page=timeline) | Step, pause, resume or abort a session. For a timeout, open SAT-C’s `lock_recovery`, acknowledge the warning and resume. | Take control, answer prompts, review recovery status and inspect recorded telemetry. |
| [DSS](https://arcazj.github.io/openbexi_ide/?page=dss) | Follow pointing and payload readings from the same playback and inspect command receipts. | Inspect the assigned simulator and manage its command and telemetry database. |
| [Admin](https://arcazj.github.io/openbexi_ide/?page=admin) | Browse read-only sample records. | Manage access, satellites, simulators, monitor limits and timeline styles. |

## Run the portal locally

For native simulation, place this repository and [OpenBEXI IDE](https://github.com/arcazj/openbexi_ide/tree/main) in sibling directories named `openbexi_spell_plugin` and `openbexi_ide`. Use CPython 3.13 and Docker with Linux containers. Load the [two required images](https://github.com/arcazj/openbexi_ide/blob/main/docs/SPELL_PORTAL_SIMULATION.md#launch) before starting the portal. The launcher uses local images by digest. To try the browser demo offline, extract the [ZIP](https://arcazj.github.io/openbexi_ide/OpenBEXI-SPELL-demo.zip) and open `index.html` in Chrome or Edge.

From the plugin checkout in PowerShell, run the following commands.

```powershell
Set-Location ..\openbexi_ide
py -3.13 scripts\portal_compose.py up
py -3.13 scripts\portal_compose.py ps
```

Open the [local portal](http://127.0.0.1:19444/workspace/) and follow the [operator guide](https://github.com/arcazj/openbexi_ide/blob/main/docs/SPELL_PORTAL_SIMULATION.md). The local server still requires sign-in for controller access and shows **SIMULATION** once connected. Keep this simulation on loopback. After active procedures finish, use `py -3.13 scripts\portal_compose.py stop` to stop services and retain their data.

![Timeline showing procedures grouped by satellite and the booking controls](docs/v0.8/screenshots/timeline.png)

## How the two repositories work together

The IDE supplies the portal, timeline resolver, development tools and Docker launcher. The SPELL server supplies execution services and the GENERIC simulator. A shared Listener routes sessions to one Context per satellite. Each Context assigns an isolated native Executor and routes development tests to the test DSS. The portal tracks the controller, monitors, prompts, command receipts and recovery state. See the [implemented architecture and deployment gaps](https://github.com/arcazj/openbexi_ide/blob/main/docs/SPELL_PORTAL_ARCHITECTURE.md).

## Current status

**SPELL v0.8 is a simulation prerelease. Production qualification remains on hold.**

- The [installed reference runtime](conformance/evidence/v08-d031c3054a3ca961/gate.json) passed 763 SPELL 2.4.4 requirements. All [47 reports](conformance/evidence/v08-d031c3054a3ca961/renewal.json) passed revalidation across 3,052 positive, boundary, failure and recovery assignments.
- The [integrated portal](https://github.com/arcazj/openbexi_ide/tree/86c020935b28f37afb1482d4bacf4f174d4f8976/docs/evidence/spell-portal-coverage-20261213) exercised all 763 requirements through 141 procedures. Four separate delivered-worker checks remain open for named limits, ranging, memory images and scheduled commands.
- All 1,853 Linux server tests passed in 888.54 seconds against a 600-second limit. Of 40 deep scenarios, 37 passed locally. Independent host recovery, deployment architecture and approval remain open. The [release preflight](docs/v0.8/CURRENT_STATUS.md) still accepts 0 of 11 groups.

### Earlier December browser candidate

The December Docker candidate runs SPELL 0.8.0 with the IDE 1.2.2 timeline resolver. Edge and Chrome passed the simulator operator workflow on the same image available in the local deployment. The full release remains on hold. [Browser workflow and release verdict](docs/v0.8/evidence/browser-portal-20261212/README.md)

### November joint candidate

**Joint release on hold.** The tested candidate pairs IDE **1.2.2** (`fadac70d`) with SPELL **0.8.0** (`47e0cb37`) and simulator SDK **0.1.0**. Windows uses online installation. Published IDE 1.2.1 passed ordinary Python Run/Debug and stopped at native reservation. The candidate passed installed Windows native execution and browser handoff. Sustained memory, driver deadlines and inherited compatibility still block stable publication. [Qualification results](docs/v0.8/evidence/qualification-20261122/README.md)

Both five-minute sanitizer workloads exceeded the approved 64 MiB growth limit on the review rerun. Controller handoff grew by **296.55 MiB** and the installed IDE by **300.16 MiB**, with zero swap. The one-hour checks are gated on both five-minute passes. [Qualification status](docs/v0.8/CURRENT_STATUS.md) · [Roadmap](ROADMAP.md)

## Use and develop

[Installation and recovery](docs/V07_INSTALLATION.md) · [native host](docs/HOST_RUNTIME.md) · [JetBrains setup](docs/JETBRAINS_HOST.md) · [v0.8 implementation](docs/v0.8/README.md)

The existing local desktop at `http://127.0.0.1:6088` uses the v0.7 native baseline. Follow the setup guide for the matching release; desktop health does not establish v0.8 qualification. [Development dependencies and retained tooling](docs/DEPENDENCIES.md) describe fresh-checkout verification.

## Architecture reference

[Supplied ZIP, provenance and scope](docs/v0.8/reference/README.md). Both images below are unchanged extracts of the user-supplied architecture release package. They describe design intent; [current status](docs/v0.8/CURRENT_STATUS.md) defines implemented and qualified scope.

**Historical comparison (non-normative)**

![Historical SPELL and OpenBEXI v0.8 architecture comparison](docs/v0.8/diagrams/release-package/previous_comparison.png)

**Proposed v0.8 server architecture**

![Proposed OpenBEXI SPELL v0.8 server architecture](docs/v0.8/diagrams/release-package/v08_server.png)

[Documentation index](docs/README.md) links to setup, detailed evidence and historical records.
