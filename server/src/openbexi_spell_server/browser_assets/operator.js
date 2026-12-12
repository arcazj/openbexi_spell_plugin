const el = (id) => document.getElementById(id);
const utc = (ms) =>
  ms == null
    ? "—"
    : new Date(ms).toISOString().replace("T", " ").replace(".000Z", "Z");
const minute = 60000;
function options(select, values) {
  const saved = select.value;
  select.replaceChildren(...values.map((v) => new Option(v, v)));
  if (values.includes(saved)) select.value = saved;
}
function cells(row, values) {
  for (const value of values) {
    const td = document.createElement("td");
    td.textContent = value;
    row.append(td);
  }
}
async function hash(secret) {
  const bytes = await crypto.subtle.digest(
    "SHA-256",
    new TextEncoder().encode(secret),
  );
  return [...new Uint8Array(bytes)]
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}
function download(name, text, type) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function operatorPortal(api) {
  let view = "portal",
    active = null,
    edit = null,
    dss = null,
    chart = null,
    chartLoading = false,
    bookingList = [],
    pending = false;
  let fit = true,
    today = false,
    draft = [],
    scenarios = null,
    latestDetail = null,
    scope = "";
  let submission = null,
    saving = false,
    offer = null;
  const pickups = new Map();
  let dateRange = null;
  const state = api.snapshot;
  const can = (p) => state().health.permissions?.includes(p);
  const request = (method, payload = {}) =>
    api.call(state().context, method, payload);
  const guarded =
    (fn) =>
    async (...args) => {
      try {
        await fn(...args);
      } catch (e) {
        el("notice").textContent = e.message;
        if (el("booking-dialog").open)
          el("preview-result").textContent = e.message;
      }
    };
  const click = (id, fn) => {
    el(id).onclick = guarded(fn);
  };
  const button = (label, fn) => {
    const b = document.createElement("button");
    b.textContent = label;
    b.onclick = guarded(fn);
    return b;
  };
  function render() {
    const { connected, health, row, context } = state(),
      enabled = connected && !!health.portal;
    el("portal-nav").hidden = !enabled;
    el("reserve").hidden = enabled;
    el("start").hidden = enabled;
    el("portal-home").hidden = !connected || (enabled && view !== "portal");
    el("spell-panel").hidden = !connected || (enabled && view !== "spell");
    el("timeline-panel").hidden = !enabled || view !== "timeline";
    el("dss-panel").hidden = !enabled || view !== "dss";
    el("now").hidden = el("schedule").hidden = !enabled;
    el("now").disabled = el("schedule").disabled =
      !can("schedule:write") || !state().catalog.length;
    el("new-booking").disabled = !can("schedule:write");
    el("to-dss").disabled = !can("dss:read");
    el("open-views").hidden = !enabled;
    el("open-monitor").disabled =
      !row || (row.finished && !row.monitoring) || row.owner === health.subject;
    el("open-control").disabled = !row || !can("execution:control");
    el("leave-monitor").hidden = !active || active.mode !== "MON";
    if (!enabled) return;
    if (scope !== context) {
      scope = context;
      bookingList = [];
      dss = null;
      latestDetail = null;
      el("telemetry").replaceChildren();
      el("asrun").textContent = "";
      el("source-code").textContent = "";
    }
    for (const [id, target] of [
      ["to-portal", "portal"],
      ["to-timeline", "timeline"],
      ["to-dss", "dss"],
    ])
      el(id).setAttribute("aria-current", view === target ? "page" : "false");
    el("procedure-title").textContent = active
      ? active.context + " / " + (row?.procedure_id || "SPELL")
      : "SPELL controls";
    el("exec-role").textContent = active
      ? [active.mode, active.context, row?.procedure_id]
          .filter(Boolean)
          .join(" · ")
      : "";
  }
  async function depart() {
    const old = active;
    active = null;
    view = "portal";
    latestDetail = null;
    if (old?.mode === "MON")
      await api
        .call(old.context, "monitor.leave", { execution_id: old.id })
        .catch(() => {});
    render();
  }
  async function open(row, mode) {
    if (!row) return;
    await depart();
    const s = state(),
      context = s.context;
    if (mode === "MON" && !row.finished)
      await api.call(context, "monitor.join", { execution_id: row.id });
    else if (mode === "CTRL" && row.owner !== s.health.subject) {
      api.setSelected(row.id);
      await api.act("claim");
      el("notice").textContent =
        "Control requested. The current controller must accept.";
      return;
    }
    active = { context, id: row.id, mode, renewAt: Date.now() + 8000 };
    view = "spell";
    api.setSelected(row.id);
    render();
    await detail();
  }
  async function detail() {
    const target = active;
    if (!target) return;
    const row = state().executions.find((r) => r.id === target.id);
    if (row && target.mode === "MON" && row.owner === state().health.subject)
      target.mode = "CTRL";
    if (row && target.mode === "CTRL" && row.owner !== state().health.subject)
      target.mode = "MON";
    if (
      target.mode === "MON" &&
      !row?.finished &&
      Date.now() > target.renewAt
    ) {
      await api.call(target.context, "monitor.renew", {
        execution_id: target.id,
      });
      target.renewAt = Date.now() + 8000;
    }
    const payload = { execution_id: target.id };
    if (latestDetail?.id === target.id && el("source-file").value)
      payload.source = el("source-file").value;
    if (latestDetail?.id === target.id && el("audit-file").value)
      payload.file = el("audit-file").value;
    const data = await api.call(target.context, "execution.detail", payload);
    if (active !== target) return;
    latestDetail = data;
    el("exec-role").textContent =
      data.role + " · " + target.context + " · " + data.procedure;
    const status = [...data.asrun.text.matchAll(/\tSTATUS\t+([^\r\n]+)/g)].at(
      -1,
    )?.[1];
    const children = data.members
      .filter((m) => m.target_id)
      .map((m) => m.instance_id);
    el("native-progress").textContent = [
      status,
      data.current_line ? "Line " + data.current_line : null,
      children.length ? "Child procedures · " + children.join(", ") : null,
    ]
      .filter(Boolean)
      .join(" · ");
    el("monitor-prompt").textContent = data.prompt
      ? "Prompt · " + data.prompt.text
      : "";
    options(el("source-file"), data.sources || []);
    el("source-label").hidden = !data.sources?.length;
    options(el("audit-file"), data.asrun.files);
    el("audit-label").hidden = !data.asrun.files.length;
    el("audit-file").value = data.asrun.file;
    el("source-file").value = data.source;
    el("asrun").textContent = data.asrun.text;
    el("export-asrun").hidden = !data.asrun.file;
    el("source-code").replaceChildren(
      ...(data.source_text || "").split("\n").map((line, i) => {
        const span = document.createElement("span");
        span.className =
          data.current_line === i + 1 ? "current-line" : "source-line";
        span.textContent = String(i + 1).padStart(3) + "   " + line + "\n";
        return span;
      }),
    );
    el("activity").replaceChildren(
      ...data.events
        .slice(-12)
        .reverse()
        .map((e) => {
          const li = document.createElement("li");
          li.textContent = e.type;
          return li;
        }),
    );
    render();
  }
  async function dssState() {
    const ctx = state().context;
    dss = null;
    el("dss-status").textContent = "Connecting…";
    let data;
    try {
      data = await api.call(ctx, "dss.state", {});
    } catch (error) {
      if (view === "dss" && state().context === ctx) {
        el("dss-status").textContent = ctx + " · " + error.message;
        el("telemetry").replaceChildren();
        for (const action of ["pause", "step", "resume"])
          el("dss-" + action).disabled = true;
      }
      throw error;
    }
    if (view !== "dss" || state().context !== ctx) return;
    dss = data;
    el("dss-title").textContent = ctx + " / DSS";
    el("dss-status").textContent = [
      data.satellite_id,
      data.transport,
      data.scenario_id,
      data.running ? "Clock running" : "Clock paused",
      "Tick " + data.tick,
      "Revision " + data.revision,
    ].join(" · ");
    for (const action of ["pause", "step", "resume"])
      el("dss-" + action).disabled =
        !can("dss:control") ||
        (action === "resume" && (!data.automatic_clock || data.running)) ||
        (action === "step" && data.running);
    el("telemetry").replaceChildren(
      ...data.telemetry.map((x) => {
        const tr = document.createElement("tr");
        cells(tr, [x.item_id, x.engineering?.value ?? "—", x.unit, x.quality]);
        return tr;
      }),
    );
  }
  function form(row = null, time = null, mode = "at") {
    const s = state();
    edit = row;
    submission = null;
    offer = null;
    el("plan-next").hidden = true;
    options(
      el("plan-procedure"),
      s.catalog.map((p) => p.procedure_id),
    );
    el("plan-procedure").value = row?.procedure || el("procedures").value;
    options(el("plan-service"), s.health.portal.service);
    options(el("plan-resource"), s.health.portal.resource);
    el("plan-mode").value = mode;
    el("plan-time").value = new Date(
      time ?? row?.start ?? Date.now() + 5 * minute,
    )
      .toISOString()
      .slice(0, 19);
    el("plan-duration").value = (row?.duration || 10 * minute) / minute;
    el("plan-tolerance").value = (row?.tolerance || 0) / minute;
    el("plan-priority").value = row?.priority || 50;
    el("plan-type").value = row?.type || "CMD";
    if (row) {
      el("plan-service").value = row.service;
      el("plan-resource").value = row.resource;
    }
    el("plan-exclusive").checked = row?.exclusive ?? true;
    el("plan-auto").checked = row?.auto_adjust ?? true;
    const predecessors = bookingList.filter(
      (b) =>
        b.id !== row?.id &&
        !["Conflict", "Revoked", "Missed", "Cancelled", "Blocked"].includes(
          b.state,
        ),
    );
    el("plan-after").replaceChildren(
      new Option("None", ""),
      ...predecessors.map(
        (b) => new Option(b.procedure + " · " + utc(b.start), b.id),
      ),
    );
    el("plan-after").value = row?.after || "";
    for (const [id, field] of [
      ["plan-end", "latest_end"],
      ["plan-earliest", "earliest_start"],
      ["plan-latest", "latest_start"],
    ])
      el(id).value =
        row?.[field] && time === null
          ? new Date(row[field]).toISOString().slice(0, 19)
          : "";
    el("booking-title").textContent =
      (row ? "Edit booking" : "Schedule procedure") + " · " + s.context;
    el("preview-result").textContent = "";
    el("booking-dialog").showModal();
  }
  function readPlan() {
    const mode = el("plan-mode").value,
      source = state().catalog.find(
        (p) => p.procedure_id === el("plan-procedure").value,
      );
    return {
      procedure: source.procedure_id,
      source_revision: source.source_revision,
      mode,
      time:
        mode === "at"
          ? Date.parse(el("plan-time").value + "Z")
          : mode === "delay"
            ? Math.round(Number(el("plan-delay").value) * minute)
            : 0,
      duration: Math.round(Number(el("plan-duration").value) * minute),
      tolerance: Math.round(Number(el("plan-tolerance").value) * minute),
      latest_end: el("plan-end").value
        ? Date.parse(el("plan-end").value + "Z")
        : null,
      earliest_start: el("plan-earliest").value
        ? Date.parse(el("plan-earliest").value + "Z")
        : null,
      latest_start: el("plan-latest").value
        ? Date.parse(el("plan-latest").value + "Z")
        : null,
      auto_adjust: el("plan-auto").checked,
      after: el("plan-after").value || null,
      priority: Number(el("plan-priority").value),
      type: el("plan-type").value,
      service: el("plan-service").value,
      resource: el("plan-resource").value,
      exclusive: el("plan-exclusive").checked,
    };
  }
  async function bindInput(context) {
    const secret = crypto.randomUUID() + crypto.randomUUID();
    return {
      secret,
      connection: await api.session(context),
      pickup: await hash(secret),
    };
  }
  async function savePlan() {
    if (saving) return;
    saving = true;
    try {
      const ctx = state().context,
        plan = readPlan(),
        signature = JSON.stringify([ctx, edit?.id, edit?.revision, plan]);
      if (submission?.signature !== signature)
        submission = {
          signature,
          binding: await bindInput(ctx),
          key: crypto.randomUUID(),
        };
      const { binding, key } = submission,
        args = { plan, connection: binding.connection, pickup: binding.pickup };
      if (edit) Object.assign(args, { id: edit.id, revision: edit.revision });
      const saved = await api.call(
        ctx,
        edit ? "schedule.edit" : "schedule.create",
        args,
        key,
      );
      if (saved.conflict) {
        if (saved.id) edit = saved;
        showConflict(saved.conflict);
        el("notice").textContent = el("preview-result").textContent;
        return;
      }
      pickups.set(saved.id, { ctx, ...binding });
      el("booking-dialog").close();
      view = "timeline";
      render();
      el("notice").textContent =
        "Booked " + saved.procedure + " for " + utc(saved.start);
      await schedules();
    } finally {
      saving = false;
    }
  }
  function showConflict(issue) {
    offer = issue.end;
    el("plan-next").hidden = !offer;
    el("preview-result").textContent = issue.resource
      ? "Conflict · " +
        issue.resource +
        " is occupied from " +
        utc(issue.start) +
        " to " +
        utc(issue.end)
      : "Conflict · No slot fits the requested window.";
  }
  click("plan-next", () => {
    if (offer) {
      el("plan-mode").value = "at";
      el("plan-time").value = new Date(Math.ceil(offer / 1000) * 1000)
        .toISOString()
        .slice(0, 19);
      el("plan-next").hidden = true;
    }
  });
  async function schedules() {
    const s = state(),
      ctx = s.context;
    const bookings = [];
    let cursor = 0;
    do {
      const page = await api.call(ctx, "schedule.list", { cursor });
      bookings.push(...page.bookings);
      if (!page.next) break;
      if (page.next <= cursor) throw Error("Schedule cursor did not advance");
      cursor = page.next;
    } while (ctx === state().context);
    if (ctx !== state().context) return;
    bookingList = bookings;
    el("bookings").replaceChildren(
      ...bookingList.map((r) => {
        const tr = document.createElement("tr"),
          actions = document.createElement("td");
        cells(tr, [
          r.procedure,
          utc(r.requested),
          utc(r.start),
          utc(r.actual_start),
          r.state,
        ]);
        actions.append(
          button("History", async () => {
            const h = await request("schedule.history", { id: r.id });
            el("booking-history").textContent = [
              r.procedure + " · " + r.id,
              ...h.changes.map(
                (x) => utc(x.at) + "  " + x.state + "  " + x.note,
              ),
            ].join("\n");
          }),
        );
        const mutable = [
          "Booked",
          "Conflict",
          "Waiting for controller",
          "Waiting for resource",
        ].includes(r.state);
        if (r.owner === s.health.subject && mutable) {
          actions.append(
            button("Edit", () => form(r)),
            button("Cancel", async () => {
              await request("schedule.cancel", {
                id: r.id,
                revision: r.revision,
              });
              await schedules();
            }),
          );
          if (!pickups.has(r.id) || r.state === "Waiting for controller")
            actions.append(
              button("Bind controller", async () => {
                const b = await bindInput(ctx);
                await request("schedule.bind", {
                  id: r.id,
                  revision: r.revision,
                  connection: b.connection,
                  pickup: b.pickup,
                });
                pickups.set(r.id, { ctx, ...b });
                await schedules();
              }),
            );
        }
        if (r.execution_id)
          actions.append(
            button("Open SPELL", async () => {
              const row = state().executions.find(
                (x) => x.id === r.execution_id,
              );
              if (row)
                await open(
                  row,
                  row.owner === s.health.subject ? "CTRL" : "MON",
                );
            }),
          );
        tr.append(actions);
        return tr;
      }),
    );
    for (const r of bookingList) {
      const b = pickups.get(r.id);
      if (
        b &&
        r.execution_id &&
        ["Starting", "Running"].includes(r.state) &&
        !api.hasProof(ctx, r.execution_id)
      ) {
        const value = await api.call(ctx, "schedule.controls", {
          id: r.id,
          connection: b.connection,
          secret: b.secret,
        });
        if (value.control) {
          api.remember(ctx, value.control);
          api.setSelected(r.execution_id);
          if (!active && view === "timeline") {
            active = { context: ctx, id: r.execution_id, mode: "CTRL" };
            view = "spell";
            render();
          }
        }
      }
    }
    if (view === "timeline") {
      if (!chart && !chartLoading) {
        chartLoading = true;
        try {
          const module = await import("./timeline.js");
          chart = await module.timeline(
            el("timeline-chart"),
            (r) => {
              if (r.execution_id) {
                const x = state().executions.find(
                  (x) => x.id === r.execution_id,
                );
                if (x)
                  guarded(open)(
                    x,
                    x.owner === state().health.subject ? "CTRL" : "MON",
                  );
              } else if (r.owner === state().health.subject) form(r);
            },
            (r, ms) => form(r, ms),
          );
        } finally {
          chartLoading = false;
        }
      }
      chart?.draw(
        bookingList,
        Number(el("timeline-zoom").value),
        fit,
        today,
        Number(el("timeline-snap").value),
        can("schedule:write") ? s.health.subject : null,
        dateRange,
      );
    }
  }
  function drafts(values) {
    draft = values.filter((v) => v && typeof v === "object").slice(0, 128);
    el("draft").textContent = JSON.stringify(draft, null, 2);
    options(
      el("draft-row"),
      draft.map(
        (r, i) => i + " · " + (r.procedure || r.dsmTemplateName || r.type),
      ),
    );
    el("use-draft").disabled = !draft.length || !can("schedule:write");
  }
  click("scenario-load", async () => {
    const name = el("scenario-choice").value;
    if (!name) return;
    drafts(scenarios.get(name));
    const simulated = await request("schedule.simulate", {
      name: name.split("-")[0].trim(),
    });
    el("draft").textContent = JSON.stringify(simulated.drafts, null, 2);
  });
  el("scenario-choice").onfocus = guarded(async () => {
    if (scenarios) return;
    const raw = await (await fetch("/workspace/scenarios.json")).json();
    scenarios = new Map();
    let name = "";
    for (const value of raw) {
      if (typeof value === "string") {
        name = value;
        scenarios.set(name, []);
      } else scenarios.get(name)?.push(value);
    }
    options(el("scenario-choice"), [...scenarios.keys()]);
  });
  click("scenario-generate", () =>
    drafts(
      ["CMD", "RNG", "INFO"].map((type, i) => ({
        type,
        durationMinutes: 5 + i * 5,
        priorityLevel: 10 + i * 20,
        toleranceMinutes: i * 10,
      })),
    ),
  );
  el("import-plan").onchange = guarded(async (e) => {
    const file = e.target.files[0];
    if (!file || file.size > 1048576)
      throw Error("Select a JSON file under 1 MiB");
    const data = JSON.parse(await file.text());
    if (!Array.isArray(data)) throw Error("Expected a list of schedule drafts");
    drafts(data);
  });
  click("use-draft", () => {
    const r = draft[el("draft-row").selectedIndex];
    form();
    if (
      r.procedure &&
      state().catalog.some((x) => x.procedure_id === r.procedure)
    )
      el("plan-procedure").value = r.procedure;
    el("plan-duration").value =
      r.durationMinutes ?? (r.duration / minute || 10);
    el("plan-tolerance").value =
      r.toleranceMinutes ?? (r.tolerance / minute || 0);
    el("plan-priority").value = r.priorityLevel ?? r.priority ?? 50;
    el("plan-type").value = r.type || "CMD";
    if (state().health.portal.service.includes(r.service || r.DNMService))
      el("plan-service").value = r.service || r.DNMService;
    if (state().health.portal.resource.includes(r.resource || r.unaryResource))
      el("plan-resource").value = r.resource || r.unaryResource;
    el("plan-exclusive").checked =
      r.exclusive ?? r.unaryResourceCompatibility ?? true;
  });
  click("export-plan", () =>
    download(
      "procedure-schedule.json",
      JSON.stringify(bookingList, null, 2),
      "application/json",
    ),
  );
  click("to-portal", async () => {
    await depart();
    render();
  });
  click("to-timeline", async () => {
    await depart();
    view = "timeline";
    render();
    await schedules();
  });
  click("to-dss", async () => {
    await depart();
    view = "dss";
    render();
    await dssState();
  });
  click("dss-refresh", dssState);
  for (const name of ["pause", "step", "resume"])
    click("dss-" + name, async () => {
      if (!dss) throw Error("Refresh DSS first");
      await request("dss.control", {
        action: name.toUpperCase(),
        expected_epoch: dss.epoch,
        expected_revision: dss.revision,
      });
      await dssState();
    });
  click("open-control", () => open(state().row, "CTRL"));
  click("open-monitor", () => open(state().row, "MON"));
  click("leave-monitor", depart);
  click("schedule", () => form());
  click("new-booking", () => form());
  click("now", async () => {
    form(null, null, "now");
    await savePlan();
  });
  click("cancel-form", () => el("booking-dialog").close());
  click("preview", async () => {
    const payload = { plan: readPlan() };
    if (edit) Object.assign(payload, { id: edit.id, revision: edit.revision });
    const result = await request("schedule.preview", payload);
    if (result.conflict) showConflict(result.conflict);
    else {
      el("plan-next").hidden = true;
      el("preview-result").textContent =
        "Requested " +
        utc(result.requested) +
        " → Proposed " +
        utc(result.proposed) +
        " · " +
        JSON.stringify(result.adjustments);
    }
  });
  el("booking-form").onsubmit = guarded(async (e) => {
    e.preventDefault();
    await savePlan();
  });
  click("timeline-fit", async () => {
    dateRange = null;
    fit = true;
    today = false;
    await schedules();
  });
  click("timeline-today", async () => {
    dateRange = null;
    fit = false;
    today = true;
    await schedules();
  });
  el("timeline-zoom").onchange = guarded(async () => {
    dateRange = null;
    fit = false;
    await schedules();
  });
  click("range-apply", async () => {
    const from = Date.parse(el("range-from").value + "Z"),
      to = Date.parse(el("range-to").value + "Z");
    if (!Number.isFinite(from) || !Number.isFinite(to) || from >= to)
      throw Error("Choose an end time after the start time in UTC.");
    dateRange = [from, to];
    await schedules();
  });
  el("source-file").onchange = el("audit-file").onchange = guarded(detail);
  click("export-asrun", async () => {
    const target = active,
      file = el("audit-file").value;
    let offset = 0;
    const parts = [];
    do {
      const v = await api.call(target.context, "execution.detail", {
        execution_id: target.id,
        file,
        offset,
      });
      parts.push(Uint8Array.from(atob(v.asrun.bytes), (c) => c.charCodeAt(0)));
      if (v.asrun.next_offset <= offset || v.asrun.next_offset >= v.asrun.size)
        break;
      offset = v.asrun.next_offset;
    } while (active === target);
    if (active === target)
      download(file, new Blob(parts), "application/octet-stream");
  });
  setInterval(async () => {
    if (pending || !state().connected || !state().health.portal) return;
    pending = true;
    try {
      await api.refresh();
      await schedules();
      if (active) await detail();
    } catch (e) {
      el("notice").textContent = e.message;
    } finally {
      pending = false;
    }
  }, 1500);
  return { render, depart };
}
