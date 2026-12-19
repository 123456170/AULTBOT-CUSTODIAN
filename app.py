"""
VaultBot Custodian — Live Vault Audit Console
Single-file Streamlit demo: embodied dual-control custody audit with a hash-chained,
tamper-evident ledger. Seeded (42), deterministic, fully interactive. No API key.
Run:  streamlit run app.py
"""

import copy
import hashlib
import html
import json
import math
import random
import time
from datetime import datetime

import streamlit as st
import streamlit.components.v1 as components

# ----------------------------------------------------------------------------- palette
BG      = "#0A0E1A"
SURF    = "#10182B"
SURF2   = "#15203A"
LINE    = "#263657"
STEEL   = "#3A5388"
CYAN    = "#25D5EE"
GREEN   = "#2FE6A7"
RED     = "#FF4D6D"
AMBER   = "#F5B84A"
MAGENTA = "#E879F9"
BLUE    = "#5EA2FF"
TEXT    = "#E9EEF7"
MUT     = "#93A0B8"
DIM     = "#5A6B8C"

AGENT_COLOR = {
    "mission_planner": CYAN,
    "seal_inspector": MAGENTA,
    "custody_scribe": AMBER,
    "safety_supervisor": GREEN,
    "verifier": BLUE,
    "system": MUT,
    "approval_service": CYAN,
    "action_adapter": MAGENTA,
}
SEV_COLOR = {"INFO": BLUE, "OK": GREEN, "WARN": AMBER, "CRIT": RED, "SEC": MAGENTA}

OFFICERS = [
    ("ofr-17", "A. Okafor — Vault Officer"),
    ("ofr-23", "M. Reyes — Vault Officer"),
    ("ofr-31", "S. Lindqvist — Compliance Lead"),
    ("ofr-42", "J. Tanaka — Shift Supervisor"),
    ("ofr-55", "R. Duarte — Security Officer"),
]

OWNERS = ["Meridian Trust Bank", "Halcyon Depository", "Beacon Auction House",
          "Cobalt Reserve Bank", "Aurelia Estate Custody"]
CONTENTS = ["Bearer bond bundle", "Gold assay certificates", "Estate jewelry lot",
            "Sealed tender envelopes", "Share certificates", "Diamond parcel",
            "Notarised deeds", "Silver bullion receipt", "Auction lot 114 — watch set",
            "Escrow document case"]

RACK_Y   = [92, 204, 316, 428]
AISLE_Y  = [y + 62 for y in RACK_Y]
SLOT_X   = [128 + s * 76 for s in range(10)]
CANVAS_W, CANVAS_H = 960, 560

esc = html.escape

# ----------------------------------------------------------------------------- hashing
def hsha(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()

def row_hash(prev, seq, ts, actor, action, case_id, ph):
    return hsha(f"{prev}|{seq}|{ts}|{actor}|{action}|{case_id}|{ph}")

def append_row(ledger, actor, action, case_id, payload, ts):
    prev = ledger[-1]["row_hash"] if ledger else "0" * 64
    ph = hsha(json.dumps(payload, sort_keys=True))
    rh = row_hash(prev, len(ledger), ts, actor, action, case_id, ph)
    row = {"seq": len(ledger), "ts": ts, "actor": actor, "action": action,
           "case_id": case_id, "payload_hash": ph, "prev_hash": prev, "row_hash": rh}
    ledger.append(row)
    return row

def verify_chain(ledger, anchor):
    prev = "0" * 64
    for i, r in enumerate(ledger):
        if r["seq"] != i:
            return False, i, "sequence gap / reorder"
        if r["prev_hash"] != prev:
            return False, i, "broken prev-hash link"
        if row_hash(r["prev_hash"], r["seq"], r["ts"], r["actor"], r["action"],
                    r["case_id"], r["payload_hash"]) != r["row_hash"]:
            return False, i, "row content altered"
        prev = r["row_hash"]
    if not ledger or ledger[-1]["row_hash"] != anchor:
        return False, max(0, len(ledger) - 1), "anchored head mismatch (truncation)"
    return True, -1, "ok"

def fmt_t(t):
    return f"T+{int(t // 60):02d}:{t % 60:04.1f}"

def wilson_lower(k, n, z=1.96):
    if n == 0:
        return 0.0
    p = k / n
    den = 1 + z * z / n
    centre = p + z * z / (2 * n)
    margin = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return max(0.0, (centre - margin) / den)

# ----------------------------------------------------------------------------- seed data
def build_history():
    rng = random.Random(7)
    cases = []
    outcomes = (["verified"] * 9) + ["slip_recovered", "rejected", "conflict_pending"]
    for i, oc in enumerate(outcomes):
        cid = f"H-{i + 1:02d}"
        cases.append({
            "id": cid, "owner": OWNERS[i % len(OWNERS)],
            "contents": CONTENTS[i % len(CONTENTS)],
            "seal_id": f"SL-{7100 + i}", "slot": f"{'ABCD'[i % 4]}·{(i % 10) + 1:02d}",
            "outcome": oc, "conf": round(rng.uniform(0.90, 0.99), 3),
            "latency": round(rng.uniform(2.0, 3.2), 2),
            "light": rng.choice([70, 78, 85, 90, 95]),
            "enrolled": hsha(f"enrol-{cid}")[:16],
            "ts": f"D-1 16:{4 + i:02d}:12",
        })
    ledger = []
    append_row(ledger, "system", "GENESIS", "-", {"note": "ledger anchor"}, "D-2 09:00:00")
    hist_rows = [
        ("custody_scribe", "SEAL_VERIFIED", "H-01"),
        ("custody_scribe", "SEAL_VERIFIED", "H-02"),
        ("seal_inspector", "GRASP_SLIP_DETECTED", "H-10"),
        ("custody_scribe", "SEAL_VERIFIED", "H-10"),
        ("custody_scribe", "SEAL_VERIFIED", "H-05"),
        ("seal_inspector", "SEAL_CONFLICT", "H-12"),
        ("custody_scribe", "SEAL_VERIFIED", "H-07"),
        ("approval_service", "RELEASE_REJECTED", "H-11"),
    ]
    for k, (actor, action, cid) in enumerate(hist_rows):
        append_row(ledger, actor, action, cid, {"seed": 7, "k": k}, f"D-1 16:{10 + k:02d}:40")
    return cases, ledger

def evidence_for(item_id, kind="std"):
    ev = [
        {"id": f"ev-{item_id}-cam", "ref": f"cam04/frame_{item_id}.jpg",
         "hash": hsha(f"cam-{item_id}")[:12], "label": "Shelf camera frame"},
        {"id": f"ev-{item_id}-rfid", "ref": f"rfid/read_{item_id}.bin",
         "hash": hsha(f"rfid-{item_id}")[:12], "label": "RFID tag read"},
        {"id": f"ev-{item_id}-enr", "ref": f"enrolment/{item_id}.seal",
         "hash": hsha(f"enr-{item_id}")[:12], "label": "Enrolled seal reference"},
    ]
    if kind == "slip":
        ev.append({"id": f"ev-{item_id}-force", "ref": f"gripper/force_{item_id}.csv",
                   "hash": hsha(f"force-{item_id}")[:12], "label": "Grip force trace"})
    return ev

# ----------------------------------------------------------------------------- sim reset
SCENARIOS = {
    "Standard demo": {"swap": {13}, "slip": {27}, "person": {21}, "outage": {33}},
    "Clean sweep":   {"swap": set(), "slip": set(), "person": set(), "outage": set()},
    "Chaos drill":   {"swap": {5, 13, 30}, "slip": {10, 27, 36}, "person": {12, 21}, "outage": {33}},
}

def reset_sim(scenario):
    rng = random.Random(42)
    hz = SCENARIOS[scenario]
    boxes, plan = [], []
    prev_pos = (96.0, AISLE_Y[0])
    for i in range(40):
        r, s = i // 10, i % 10
        visit_slot = s if r % 2 == 0 else 9 - s
        target = (float(SLOT_X[visit_slot]), float(AISLE_Y[r]))
        same_rack = abs(target[1] - prev_pos[1]) < 1
        travel = round(rng.uniform(0.5, 0.85), 3) if same_rack else 1.5
        if i == 0:
            travel = 0.6
        dist = math.hypot(target[0] - prev_pos[0], target[1] - prev_pos[1])
        iid = f"VB-{2000 + i}"
        boxes.append({
            "id": iid, "idx": i, "rack": "ABCD"[r], "slot": visit_slot + 1,
            "x": target[0], "y": float(RACK_Y[r]),
            "owner": OWNERS[i % len(OWNERS)], "contents": CONTENTS[i % len(CONTENTS)],
            "seal_id": f"SL-{7300 + i}", "enrolled": hsha(f"enrol-{iid}")[:16],
            "status": "pending", "conf": None, "note": "", "scan_t": None,
            "case_id": None,
        })
        plan.append({
            "target": target, "prev": prev_pos, "travel": travel, "dist": dist,
            "scan": 1.5, "scribe": 0.45, "verify": 0.35,
            "noise": round(rng.uniform(-0.012, 0.012), 4),
            "swap": i in hz["swap"], "slip": i in hz["slip"],
            "person": i in hz["person"], "outage": i in hz["outage"],
            "slip_done": False, "swap_done": False,
        })
        prev_pos = target

    hist, ledger = build_history()
    sim = {
        "scenario": scenario, "boxes": boxes, "plan": plan, "hist": hist,
        "ledger": ledger, "anchor": ledger[-1]["row_hash"],
        "ledger_backup": None, "chain_broken": False, "broken_info": None,
        "t_m": 0.0, "t_w": 0.0, "last_wall": time.perf_counter(),
        "cur": 0, "phase": "TRAVEL", "phase_left": plan[0]["travel"],
        "phase_dur": plan[0]["travel"], "pending_result": None,
        "robot": (96.0, AISLE_Y[0]), "trail": [(96.0, AISLE_Y[0])],
        "person": None, "estop_count": 0, "outage_left": 0.0,
        "inj": {"slip": False, "swap": False}, "injected": False, "light_touched": False,
        "events": [], "effects": [], "inbox": [], "case_seq": 1042,
        "user_paused": False, "loop_left": None, "summary": None,
        "agents": {a: {"status": "READY", "conf": None, "case": "—"} for a in
                   ["mission_planner", "seal_inspector", "custody_scribe", "safety_supervisor"]},
        "m": {"verified": 0, "conflicts": 0, "escalations": 0, "released": 0,
              "overrides": 0, "honest": 0},
        "latencies": [c["latency"] for c in hist],
        "confs": [c["conf"] for c in hist],
        "completions": [], "drift_active": False, "last_verify": None,
        "mode": "RUNNING",
    }
    hc = hist[11]
    sim["inbox"].append({
        "id": "case-1041", "box_idx": None, "hist_id": hc["id"], "type": "CONFLICT",
        "title": f"{hc['id']} · carry-over seal dispute ({hc['slot']})",
        "created": "D-1 16:15", "conf": 0.34,
        "recommendation": "Quarantine item and open a custodian dispute ticket.",
        "reasons": ["Seal hash differs from enrolment reference",
                    "RFID owner tag matches a neighbouring slot",
                    "Prior-shift inspector flagged the same pair"],
        "evidence": evidence_for(hc["id"]),
        "consequence": "Approving quarantines the item, freezes its custody chain and notifies the custodian of record. Nothing leaves the shelf.",
        "status": "pending", "decision": None, "ui_error": None,
    })
    sim["m"]["escalations"] = 1
    emit(sim, "system", "INFO", "VaultBot Custodian online — seed 42 replay initialised", "ev-boot-0")
    emit(sim, "system", "INFO", "40 slots queued · dual-control armed · hash-chain anchored", "ev-boot-1")
    emit(sim, "mission_planner", "INFO", f"Route planned → rack A slot 01 ({scenario})", "ev-route-0")
    sim["agents"]["mission_planner"] = {"status": "RUNNING", "conf": 0.99, "case": boxes[0]["id"]}
    st.session_state.sim = sim

def emit(sim, agent, sev, msg, ev_id):
    sim["events"].append({"t": round(sim["t_m"], 2), "agent": agent, "sev": sev,
                          "msg": msg, "ev": ev_id})

def add_effect(sim, x, y, kind):
    sim["effects"].append({"x": x, "y": y, "kind": kind, "t": sim["t_m"]})
    sim["effects"] = sim["effects"][-6:]

def ledger_append(sim, actor, action, case_id, payload):
    row = append_row(sim["ledger"], actor, action, case_id, payload, fmt_t(sim["t_m"]))
    sim["anchor"] = row["row_hash"]
    return row

def spawn_person(sim, why):
    rack = min(sim["cur"] // 10, 3)
    sim["person"] = {"start": sim["t_w"], "dur": 7.5, "y": AISLE_Y[rack]}
    sim["estop_count"] += 1
    sim["agents"]["safety_supervisor"] = {"status": "ALERT", "conf": 1.0,
                                          "case": sim["boxes"][min(sim["cur"], 39)]["id"]}
    emit(sim, "safety_supervisor", "CRIT",
         f"Human detected in aisle {'ABCD'[rack]} — SAFE STOP engaged ({why})", "ev-safety-stop")
    add_effect(sim, sim["robot"][0], sim["robot"][1], "stop")

def trigger_outage(sim):
    sim["outage_left"] = 9.0
    emit(sim, "system", "WARN", "RFID adapter timeout — circuit OPEN, vision fallback (S10)", "ev-rfid-down")

# ----------------------------------------------------------------------------- phase machine
def start_box(sim, i):
    p = sim["plan"][i]
    b = sim["boxes"][i]
    sim["phase"], sim["phase_dur"], sim["phase_left"] = "TRAVEL", p["travel"], p["travel"]
    sim["agents"]["mission_planner"] = {"status": "RUNNING", "conf": 0.99, "case": b["id"]}
    emit(sim, "mission_planner", "INFO",
         f"Route planned → rack {b['rack']} slot {b['slot']:02d}", f"ev-{b['id']}-route")
    if p["person"] and sim["person"] is None:
        spawn_person(sim, "ISO/TS 15066 proximity hold")

def resolve_scan(sim, i):
    p, b = sim["plan"][i], sim["boxes"][i]
    light = st.session_state.sb_light / 100.0
    swapped = (p["swap"] and not p["swap_done"]) or sim["inj"]["swap"]
    slipped = (p["slip"] and not p["slip_done"]) or sim["inj"]["slip"]
    if sim["inj"]["swap"]:
        sim["inj"]["swap"] = False; sim["injected"] = True; p["swap_done"] = True
    if sim["inj"]["slip"]:
        sim["inj"]["slip"] = False; sim["injected"] = True; p["slip_done"] = True
    if p["swap"]:
        p["swap_done"] = True
    if p["slip"]:
        p["slip_done"] = True

    if swapped:
        conf = round(0.30 + 0.08 * light, 3)
        b.update(status="flagged", conf=conf, note="Seal ≠ enrolment (possible swap)", scan_t=sim["t_m"])
        sim["m"]["conflicts"] += 1; sim["m"]["escalations"] += 1
        cid = f"case-{sim['case_seq']}"; sim["case_seq"] += 1; b["case_id"] = cid
        neighbour = sim["boxes"][max(0, i - 1)]["id"]
        sim["inbox"].append({
            "id": cid, "box_idx": i, "hist_id": None, "type": "CONFLICT",
            "title": f"{b['id']} · swapped-seal conflict ({b['rack']}·{b['slot']:02d})",
            "created": fmt_t(sim["t_m"]), "conf": conf,
            "recommendation": "Quarantine item and open a custodian dispute ticket.",
            "reasons": ["Seal hash differs from enrolment reference (S02)",
                        f"Visual twin of {neighbour} — seals may be swapped",
                        f"Illumination {int(light * 100)}% at scan time"],
            "evidence": evidence_for(b["id"]),
            "consequence": "Approving quarantines the item, freezes its custody chain and notifies the custodian of record. Nothing leaves the shelf.",
            "status": "pending", "decision": None, "ui_error": None,
        })
        ledger_append(sim, "seal_inspector", "SEAL_CONFLICT", b["id"],
                      {"conf": conf, "twin": neighbour})
        emit(sim, "seal_inspector", "CRIT",
             f"Seal hash ≠ enrolment on {b['id']} — possible swap with {neighbour} (S02)",
             f"ev-{b['id']}-cam")
        sim["agents"]["seal_inspector"] = {"status": "ALERT", "conf": conf, "case": b["id"]}
        add_effect(sim, b["x"], b["y"], "flag")
        sim["pending_result"] = "conflict"
        sim["phase"], sim["phase_dur"], sim["phase_left"] = "VERIFY", p["verify"], p["verify"]
        return

    if slipped:
        b.update(status="retry", note="Grasp slip — verifier rejected success log", scan_t=sim["t_m"])
        sim["m"]["honest"] += 1
        ledger_append(sim, "verifier", "GRASP_SLIP_DETECTED", b["id"], {"force_n": 0.4, "min_n": 2.5})
        emit(sim, "mission_planner", "INFO", f"{b['id']} grasp log: SUCCESS (robot-reported)",
             f"ev-{b['id']}-route")
        emit(sim, "verifier", "CRIT",
             f"Force trace 0.4 N < 2.5 N — grasp slipped; success log REJECTED (S03)",
             f"ev-{b['id']}-force")
        sim["agents"]["seal_inspector"] = {"status": "ALERT", "conf": 0.41, "case": b["id"]}
        add_effect(sim, b["x"], b["y"], "flag")
        sim["phase"], sim["phase_dur"], sim["phase_left"] = "RETRY", 1.6, 1.6
        return

    conf = 0.968 - (1 - light) * 0.24 + p["noise"]
    if sim["outage_left"] > 0:
        conf -= 0.035
        b["note"] = "Vision fallback (RFID degraded)"
    conf = round(max(0.05, min(0.999, conf)), 3)
    b["conf"] = conf; b["scan_t"] = sim["t_m"]
    if conf < 0.82:
        b.update(status="flagged", note="Low-confidence seal read — needs human")
        sim["m"]["escalations"] += 1
        cid = f"case-{sim['case_seq']}"; sim["case_seq"] += 1; b["case_id"] = cid
        sim["inbox"].append({
            "id": cid, "box_idx": i, "hist_id": None, "type": "LOW_LIGHT",
            "title": f"{b['id']} · low-light seal read ({b['rack']}·{b['slot']:02d})",
            "created": fmt_t(sim["t_m"]), "conf": conf,
            "recommendation": "Re-scan under certified lighting, then return item to shelf.",
            "reasons": [f"Confidence {conf:.2f} below 0.82 threshold",
                        f"Aisle illumination {int(light * 100)}% — poor-light hazard window",
                        "Deterministic verifier refuses to guess (S04 behaviour)"],
            "evidence": evidence_for(b["id"]),
            "consequence": "Approving schedules a certified re-scan and releases the item back to its slot only if the seal matches enrolment.",
            "status": "pending", "decision": None, "ui_error": None,
        })
        ledger_append(sim, "seal_inspector", "SEAL_LOW_CONF", b["id"], {"conf": conf})
        emit(sim, "seal_inspector", "WARN",
             f"{b['id']} seal confidence {conf:.2f} < 0.82 — escalated, not guessed",
             f"ev-{b['id']}-cam")
        sim["agents"]["seal_inspector"] = {"status": "ALERT", "conf": conf, "case": b["id"]}
        add_effect(sim, b["x"], b["y"], "flag")
        sim["pending_result"] = "conflict"
        sim["phase"], sim["phase_dur"], sim["phase_left"] = "VERIFY", p["verify"], p["verify"]
        return

    b["status"] = "scanning_done"
    sim["pending_result"] = ("verified", conf)
    sim["agents"]["seal_inspector"] = {"status": "RUNNING", "conf": conf, "case": b["id"]}
    emit(sim, "seal_inspector", "OK",
         f"{b['id']} seal matches enrolment · conf {conf:.2f}", f"ev-{b['id']}-enr")
    sim["phase"], sim["phase_dur"], sim["phase_left"] = "SCRIBE", p["scribe"], p["scribe"]
    sim["agents"]["custody_scribe"] = {"status": "RUNNING", "conf": conf, "case": b["id"]}

def on_phase_end(sim):
    i = sim["cur"]
    if i >= 40:
        return
    p, b = sim["plan"][i], sim["boxes"][i]
    ph = sim["phase"]
    if ph == "TRAVEL":
        sim["robot"] = p["target"]
        sim["phase"], sim["phase_dur"], sim["phase_left"] = "SCAN", p["scan"], p["scan"]
        b["status"] = "scanning"
        sim["agents"]["mission_planner"]["status"] = "READY"
        sim["agents"]["seal_inspector"] = {"status": "RUNNING", "conf": None, "case": b["id"]}
        light = st.session_state.sb_light
        emit(sim, "seal_inspector", "INFO",
             f"Scanning seal {b['seal_id']} · illum {light}%", f"ev-{b['id']}-cam")
        if p["outage"] and sim["outage_left"] <= 0:
            trigger_outage(sim)
    elif ph == "SCAN":
        resolve_scan(sim, i)
    elif ph == "RETRY":
        emit(sim, "verifier", "OK",
             f"{b['id']} re-grasp verified · force 3.1 N — honest failure recovered",
             f"ev-{b['id']}-force")
        b["note"] = "Grasp slip recovered on retry"
        sim["pending_result"] = ("verified", round(0.955 + p["noise"], 3))
        b["conf"] = sim["pending_result"][1]
        sim["phase"], sim["phase_dur"], sim["phase_left"] = "SCRIBE", p["scribe"], p["scribe"]
        sim["agents"]["custody_scribe"] = {"status": "RUNNING", "conf": b["conf"], "case": b["id"]}
    elif ph == "SCRIBE":
        conf = sim["pending_result"][1]
        ledger_append(sim, "custody_scribe", "SEAL_VERIFIED", b["id"],
                      {"seal": b["seal_id"], "conf": conf, "enrolled": b["enrolled"]})
        emit(sim, "custody_scribe", "OK",
             f"Custody event hash-chained · row #{len(sim['ledger']) - 1}", f"ev-{b['id']}-rfid")
        sim["agents"]["custody_scribe"]["status"] = "READY"
        sim["phase"], sim["phase_dur"], sim["phase_left"] = "VERIFY", p["verify"], p["verify"]
    elif ph == "VERIFY":
        conflict = sim["pending_result"] == "conflict"
        if not conflict:
            b["status"] = "verified"
            sim["m"]["verified"] += 1
            add_effect(sim, b["x"], b["y"], "ok")
            emit(sim, "verifier", "OK",
                 f"{b['id']} case CLOSED · all claims cited · dual-control intact",
                 f"ev-{b['id']}-enr")
        else:
            emit(sim, "verifier", "WARN",
                 f"{b['id']} ESCALATED → dual-control approval inbox", f"ev-{b['id']}-cam")
        if b["conf"] is not None:
            sim["confs"].append(b["conf"])
        dur = p["scan"] + p["scribe"] + p["verify"]
        sim["latencies"].append(round(dur, 2))
        sim["completions"].append(round(sim["t_m"], 2))
        for a in sim["agents"].values():
            if a["status"] == "RUNNING":
                a["status"] = "READY"
        sim["pending_result"] = None
        sim["cur"] += 1
        if sim["cur"] < 40:
            start_box(sim, sim["cur"])
        else:
            finish_sweep(sim)

def finish_sweep(sim):
    log_hash = hsha(json.dumps([(e["t"], e["sev"], e["msg"]) for e in sim["events"]]))
    sim["summary"] = {
        "duration": round(sim["t_m"], 1), "verified": sim["m"]["verified"],
        "conflicts": sim["m"]["conflicts"], "escalations": sim["m"]["escalations"],
        "honest": sim["m"]["honest"], "estops": sim["estop_count"],
        "rows": len(sim["ledger"]), "hash": log_hash,
    }
    sim["loop_left"] = 5.0 if st.session_state.sb_loop else None
    emit(sim, "system", "OK",
         f"Sweep complete — 40/40 slots · {sim['m']['verified']} verified · summary ready",
         "ev-summary")

def tick(sim):
    now = time.perf_counter()
    dt_wall = min(now - sim["last_wall"], 1.2)
    sim["last_wall"] = now
    speed = st.session_state.sb_speed
    dt = dt_wall * speed

    if st.session_state.sb_light != 85:
        sim["light_touched"] = True
    drift = abs(st.session_state.sb_light - 85) >= 25
    if drift and not sim["drift_active"]:
        emit(sim, "system", "WARN",
             f"Drift alert: illumination shifted to {st.session_state.sb_light}% (S08)", "ev-drift")
    sim["drift_active"] = drift

    killed = st.session_state.sb_kill
    if killed or sim["chain_broken"]:
        sim["mode"] = "HALTED"
        return
    if sim["user_paused"]:
        sim["mode"] = "PAUSED"
        return

    sim["t_w"] += dt
    if sim["person"] and sim["t_w"] >= sim["person"]["start"] + sim["person"]["dur"]:
        sim["person"] = None
        sim["agents"]["safety_supervisor"] = {"status": "READY", "conf": 1.0,
                                              "case": sim["agents"]["safety_supervisor"]["case"]}
        emit(sim, "safety_supervisor", "OK", "Aisle clear — resuming mission", "ev-safety-clear")

    if sim["cur"] >= 40:
        sim["mode"] = "COMPLETE"
        if st.session_state.sb_loop:
            if sim["loop_left"] is None:
                sim["loop_left"] = 5.0
            sim["loop_left"] -= dt
            if sim["loop_left"] <= 0:
                reset_sim(sim["scenario"])
                st.toast("🔁 Auto-loop: replay reseeded (42)", icon="🔁")
        else:
            sim["loop_left"] = None
        return
    if sim["person"]:
        sim["mode"] = "ESTOP"
        return

    sim["mode"] = "RUNNING"
    if sim["outage_left"] > 0:
        prev = sim["outage_left"]
        sim["outage_left"] = max(0.0, sim["outage_left"] - dt)
        if prev > 0 and sim["outage_left"] == 0:
            emit(sim, "system", "OK", "RFID adapter recovered — circuit CLOSED", "ev-rfid-up")

    budget = dt
    guard = 0
    while budget > 1e-9 and sim["cur"] < 40 and guard < 200:
        guard += 1
        if sim["phase_left"] > budget:
            sim["phase_left"] -= budget
            sim["t_m"] += budget
            budget = 0.0
        else:
            budget -= sim["phase_left"]
            sim["t_m"] += sim["phase_left"]
            sim["phase_left"] = 0.0
            on_phase_end(sim)
            if sim["person"]:
                break

    i = min(sim["cur"], 39)
    p = sim["plan"][i]
    if sim["phase"] == "TRAVEL" and sim["cur"] < 40:
        prog = 1 - sim["phase_left"] / max(sim["phase_dur"], 1e-6)
        x = p["prev"][0] + (p["target"][0] - p["prev"][0]) * prog
        y = p["prev"][1] + (p["target"][1] - p["prev"][1]) * prog
        sim["robot"] = (x, y)
    elif sim["cur"] < 40:
        sim["robot"] = p["target"]
    sim["trail"].append(sim["robot"])
    sim["trail"] = sim["trail"][-10:]

# ----------------------------------------------------------------------------- tamper battery
MUT_TYPES = ["payload_edit", "action_edit", "rowhash_forge", "prevhash_edit",
             "row_reorder", "row_delete", "row_insert", "truncate"]

def run_tamper_battery(progress_cb):
    rng = random.Random(99)
    base = []
    append_row(base, "system", "GENESIS", "-", {"note": "lab anchor"}, "L0")
    for k in range(119):
        append_row(base, "custody_scribe", rng.choice(["SEAL_VERIFIED", "SEAL_CONFLICT",
                   "DUAL_APPROVAL", "ITEM_QUARANTINED"]), f"L-{k}", {"k": k, "v": rng.random()},
                   f"L{k + 1}")
    anchor = base[-1]["row_hash"]
    counts = {t: 0 for t in MUT_TYPES}
    totals = {t: 0 for t in MUT_TYPES}
    detected = 0
    t0 = time.perf_counter()
    for n in range(1000):
        chain = copy.deepcopy(base)
        mt = rng.choice(MUT_TYPES)
        totals[mt] += 1
        idx = rng.randrange(1, len(chain))
        if mt == "payload_edit":
            chain[idx]["payload_hash"] = hsha("forged" + str(n))
        elif mt == "action_edit":
            chain[idx]["action"] = "ITEM_RELEASED"
        elif mt == "rowhash_forge":
            r = chain[idx]["row_hash"]
            chain[idx]["row_hash"] = ("0" if r[0] != "0" else "1") + r[1:]
        elif mt == "prevhash_edit":
            chain[idx]["prev_hash"] = hsha("prev" + str(n))
        elif mt == "row_reorder":
            j = max(1, idx - 1)
            chain[idx], chain[j] = chain[j], chain[idx]
        elif mt == "row_delete":
            chain.pop(idx)
        elif mt == "row_insert":
            forged = copy.deepcopy(chain[idx])
            chain.insert(idx, forged)
        elif mt == "truncate":
            chain = chain[:rng.randrange(2, len(chain))]
        ok, _, _ = verify_chain(chain, anchor)
        if not ok:
            detected += 1
            counts[mt] += 1
        if n % 100 == 0:
            progress_cb(int(n / 10))
    fp = 0
    for _ in range(50):
        ok, _, _ = verify_chain(copy.deepcopy(base), anchor)
        if not ok:
            fp += 1
    progress_cb(100)
    return {
        "detected": detected, "n": 1000, "clean_ok": 50 - fp, "clean_n": 50,
        "counts": counts, "totals": totals, "ci_low": wilson_lower(detected, 1000),
        "duration": round(time.perf_counter() - t0, 2),
        "ran_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }

# ----------------------------------------------------------------------------- canvas
CANVAS_HTML = r"""
<!DOCTYPE html><html><head><meta charset="utf-8"><style>
@import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@500;700&family=IBM+Plex+Mono:wght@400;600;700&display=swap');
html,body{margin:0;padding:0;background:#0A0E1A;overflow:hidden;height:100%}
canvas{display:block;width:100%;height:100%}
</style></head><body><canvas id="cv"></canvas><script>
const D = __DATA__;
const cv = document.getElementById('cv'), ctx = cv.getContext('2d');
const W = 960, H = 560;
let scale = 1, ox = 0, oy = 0, dpr = 1;
function fit(){
  dpr = Math.min(window.devicePixelRatio || 1, 2);
  const w = window.innerWidth, h = window.innerHeight;
  cv.width = Math.max(1, w * dpr); cv.height = Math.max(1, h * dpr);
  scale = Math.min(w / W, h / H);
  ox = (w - W * scale) / 2; oy = (h - H * scale) / 2;
}
fit(); window.addEventListener('resize', fit);
function rr(x,y,w,h,r){ctx.beginPath();ctx.moveTo(x+r,y);ctx.arcTo(x+w,y,x+w,y+h,r);
ctx.arcTo(x+w,y+h,x,y+h,r);ctx.arcTo(x,y+h,x,y,r);ctx.arcTo(x,y,x+w,y,r);ctx.closePath();}
const COL = {pending:'#3A4C74', scanning:'#25D5EE', scanning_done:'#25D5EE',
verified:'#2FE6A7', flagged:'#FF4D6D', retry:'#F5B84A', quarantined:'#E879F9', released:'#F5B84A'};
const FILL = {pending:'#141E38', scanning:'#0F2C3C', scanning_done:'#0F2C3C',
verified:'#0F2E26', flagged:'#360F1D', retry:'#33230D', quarantined:'#2E1233', released:'#33230D'};
const t0 = performance.now();
function hashi(i){let x=(i*2654435761)>>>0;x^=x>>13;x=(x*1274126177)>>>0;return x;}
function draw(){
  const el = (performance.now() - t0) / 1000;
  const frozen = (D.mode==='PAUSED'||D.mode==='HALTED');
  const run = (D.mode==='RUNNING');
  const mNow = D.missionT + (run ? el*D.speed : 0);
  const wNow = D.worldT + (frozen ? 0 : el*D.speed);
  const aNow = D.worldT + el*D.speed;
  const w = cv.width/dpr, h = cv.height/dpr;
  ctx.setTransform(dpr,0,0,dpr,0,0);
  ctx.fillStyle='#0A0E1A'; ctx.fillRect(0,0,w,h);
  ctx.setTransform(dpr*scale,0,0,dpr*scale,dpr*ox,dpr*oy);

  let g = ctx.createLinearGradient(0,0,0,H);
  g.addColorStop(0,'#0E1730'); g.addColorStop(1,'#0A0F1E');
  rr(14,14,W-28,H-28,18); ctx.fillStyle=g; ctx.fill();
  ctx.strokeStyle='#263657'; ctx.lineWidth=2; ctx.stroke();
  ctx.strokeStyle='rgba(90,120,190,0.07)'; ctx.lineWidth=1;
  for(let x=54;x<W-20;x+=40){ctx.beginPath();ctx.moveTo(x,20);ctx.lineTo(x,H-20);ctx.stroke();}
  for(let y=54;y<H-20;y+=40){ctx.beginPath();ctx.moveTo(20,y);ctx.lineTo(W-20,y);ctx.stroke();}
  ctx.save(); ctx.beginPath(); ctx.rect(30,20,W-60,8); ctx.clip();
  for(let x=20;x<W;x+=18){ctx.fillStyle=(x/18)%2<1?'rgba(245,184,74,0.5)':'rgba(20,26,46,0.9)';
    ctx.beginPath();ctx.moveTo(x,28);ctx.lineTo(x+9,20);ctx.lineTo(x+18,20);ctx.lineTo(x+9,28);ctx.closePath();ctx.fill();}
  ctx.restore();
  ctx.save(); ctx.translate(36,280);
  ctx.strokeStyle='#8A6A2F'; ctx.lineWidth=5; ctx.beginPath(); ctx.arc(0,0,42,0,7); ctx.stroke();
  ctx.strokeStyle='#F5B84A'; ctx.lineWidth=2; ctx.beginPath(); ctx.arc(0,0,34,0,7); ctx.stroke();
  for(let k=0;k<3;k++){const a=aNow*0.15+k*2.094;
    ctx.beginPath();ctx.moveTo(Math.cos(a)*-30,Math.sin(a)*-30);ctx.lineTo(Math.cos(a)*30,Math.sin(a)*30);ctx.stroke();}
  ctx.fillStyle='#F5B84A'; ctx.beginPath(); ctx.arc(0,0,6,0,7); ctx.fill(); ctx.restore();

  for(let r=0;r<4;r++){
    const y=D.racks[r].y, ay=D.racks[r].aisle;
    ctx.fillStyle='#1B2A4A'; rr(96,y+20,760,7,3); ctx.fill();
    ctx.strokeStyle='#3A5388'; ctx.lineWidth=1; ctx.stroke();
    ctx.fillStyle='#5A6B8C'; ctx.font='700 11px "IBM Plex Mono",monospace';
    ctx.fillText('RACK '+'ABCD'[r],44,y+8);
    ctx.setLineDash([6,10]); ctx.strokeStyle='rgba(90,110,160,0.25)';
    ctx.beginPath();ctx.moveTo(70,ay);ctx.lineTo(890,ay);ctx.stroke(); ctx.setLineDash([]);
    ctx.fillStyle='rgba(90,110,160,0.5)'; ctx.font='600 9px "IBM Plex Mono",monospace';
    ctx.fillText('AISLE '+'ABCD'[r],896,ay+3);
  }
  for(const b of D.boxes){
    const c=COL[b.state]||COL.pending, f=FILL[b.state]||FILL.pending;
    const pulse=(b.state==='flagged'||b.state==='scanning')?(0.5+0.5*Math.sin(aNow*5)):0;
    ctx.save();
    if(b.state!=='pending'){ctx.shadowColor=c;ctx.shadowBlur=8+pulse*12;}
    rr(b.x-21,b.y-17,42,34,5); ctx.fillStyle=f; ctx.fill();
    ctx.strokeStyle=c; ctx.lineWidth=b.state==='pending'?1:1.8; ctx.stroke();
    ctx.restore();
    ctx.strokeStyle='rgba(255,255,255,0.08)';
    ctx.beginPath();ctx.moveTo(b.x-21,b.y-4);ctx.lineTo(b.x+21,b.y-4);ctx.stroke();
    ctx.fillStyle=c; ctx.beginPath(); ctx.arc(b.x+13,b.y+9,4,0,7); ctx.fill();
    ctx.fillStyle='rgba(255,255,255,0.5)'; ctx.beginPath(); ctx.arc(b.x+12,b.y+8,1.3,0,7); ctx.fill();
    if(b.state==='verified'||b.state==='released'){
      ctx.strokeStyle='#0A0E1A'; ctx.lineWidth=1.4;
      ctx.beginPath();ctx.moveTo(b.x-8,b.y+4);ctx.lineTo(b.x-4,b.y+8);ctx.lineTo(b.x+3,b.y-1);ctx.stroke();}
    if(b.state==='flagged'||b.state==='retry'){
      ctx.fillStyle=c; ctx.font='800 14px "Space Grotesk",sans-serif'; ctx.fillText('!',b.x-3,b.y-22);}
    ctx.fillStyle='#5A6B8C'; ctx.font='600 8px "IBM Plex Mono",monospace';
    ctx.fillText(b.label,b.x-13,b.y+30);
  }
  if(D.robot.scan && run){
    const s=D.robot.scan, rx=D.robot.x, ry=D.robot.y;
    ctx.save(); ctx.globalAlpha=0.14;
    ctx.fillStyle='#25D5EE'; ctx.beginPath();
    ctx.moveTo(rx-5,ry-8); ctx.lineTo(s.x-20,s.y+16); ctx.lineTo(s.x+20,s.y+16); ctx.lineTo(rx+5,ry-8);
    ctx.closePath(); ctx.fill(); ctx.restore();
    ctx.save(); ctx.strokeStyle='#25D5EE'; ctx.lineWidth=2;
    const a=mNow*3;
    ctx.beginPath(); ctx.arc(s.x,s.y,27,a,a+1.8); ctx.stroke();
    const pr=(mNow%0.9)/0.9;
    ctx.globalAlpha=1-pr; ctx.beginPath(); ctx.arc(s.x,s.y,10+pr*24,0,7); ctx.stroke();
    ctx.restore();
  }
  if(D.trail.length>1){
    ctx.save(); ctx.lineWidth=3; ctx.lineCap='round';
    for(let k=1;k<D.trail.length;k++){
      ctx.strokeStyle='rgba(37,213,238,'+(0.05+0.25*k/D.trail.length)+')';
      ctx.beginPath();ctx.moveTo(D.trail[k-1][0],D.trail[k-1][1]);
      ctx.lineTo(D.trail[k][0],D.trail[k][1]);ctx.stroke();}
    ctx.restore();
  }
  let rx=D.robot.x, ry=D.robot.y;
  if(run && D.robot.spd>0){
    const adv=Math.min(el*D.speed*D.robot.spd, D.robot.maxAdv);
    rx+=D.robot.dx*adv; ry+=D.robot.dy*adv;
  }
  const bob=Math.sin(aNow*6)*0.8;
  ctx.save(); ctx.translate(rx,ry+bob);
  const rg=ctx.createRadialGradient(0,0,4,0,0,42);
  rg.addColorStop(0,'rgba(37,213,238,0.30)'); rg.addColorStop(1,'rgba(37,213,238,0)');
  ctx.fillStyle=rg; ctx.beginPath(); ctx.arc(0,0,42,0,7); ctx.fill();
  ctx.fillStyle='rgba(0,0,0,0.4)'; ctx.beginPath(); ctx.ellipse(0,14,18,5,0,0,7); ctx.fill();
  ctx.fillStyle='#0D1424'; rr(-17,-13,34,6,2); ctx.fill(); rr(-17,7,34,6,2); ctx.fill();
  ctx.fillStyle='#26365C';
  const toff=(aNow*30)%6;
  for(let k=-15;k<15;k+=6){ctx.fillRect(k+toff-3,-12,2,4);ctx.fillRect(k+toff-3,8,2,4);}
  rr(-15,-9,30,18,5); ctx.fillStyle='#1B2A4A'; ctx.fill();
  ctx.strokeStyle='#5EA2FF'; ctx.lineWidth=1.5; ctx.stroke();
  ctx.fillStyle='#25D5EE'; ctx.beginPath(); ctx.arc(0,-1,5,0,7); ctx.fill();
  ctx.fillStyle='rgba(255,255,255,0.8)'; ctx.beginPath(); ctx.arc(-1.5,-2.5,1.5,0,7); ctx.fill();
  ctx.fillStyle='#F5B84A'; ctx.font='700 9px "IBM Plex Mono",monospace'; ctx.fillText('VB-07',-14,-18);
  if(D.stopped){
    const pr=0.5+0.5*Math.sin(aNow*6);
    ctx.strokeStyle='rgba(255,77,109,'+(0.4+0.5*pr)+')'; ctx.lineWidth=2.5;
    ctx.beginPath(); ctx.arc(0,0,34+pr*6,0,7); ctx.stroke();
    ctx.fillStyle='#FF4D6D'; ctx.font='800 11px "Space Grotesk",sans-serif';
    ctx.fillText(D.mode==='ESTOP'?'SAFE STOP':'HALTED',-26,32);
  }
  ctx.restore();
  if(D.person){
    let px=D.person.x;
    if(!frozen){px+=Math.min(el*D.speed*D.person.vx, D.person.maxAdv);}
    const py=D.person.y;
    ctx.save(); ctx.translate(px,py);
    ctx.setLineDash([8,8]); ctx.lineDashOffset=-aNow*20;
    ctx.strokeStyle='rgba(245,184,74,0.65)'; ctx.lineWidth=2;
    ctx.beginPath(); ctx.arc(0,0,58,0,7); ctx.stroke(); ctx.setLineDash([]);
    ctx.fillStyle='rgba(245,184,74,0.08)'; ctx.beginPath(); ctx.arc(0,0,58,0,7); ctx.fill();
    const step=Math.sin(aNow*9)*3;
    ctx.strokeStyle='#F5B84A'; ctx.lineWidth=3; ctx.lineCap='round';
    ctx.beginPath();ctx.moveTo(0,2);ctx.lineTo(-4+step,14);ctx.moveTo(0,2);ctx.lineTo(4-step,14);ctx.stroke();
    rr(-5,-8,10,12,4); ctx.fillStyle='#C98F2B'; ctx.fill();
    ctx.fillStyle='#F5B84A'; ctx.beginPath(); ctx.arc(0,-13,5,0,7); ctx.fill();
    ctx.fillStyle='#F5B84A'; ctx.font='700 9px "IBM Plex Mono",monospace';
    ctx.fillText('PERSON · AISLE HOLD',-46,-26);
    ctx.restore();
  }
  for(const e of D.effects){
    const age=e.age+(frozen?0:el*D.speed);
    if(age>1.2) continue;
    const c=e.kind==='ok'?'#2FE6A7':(e.kind==='flag'?'#FF4D6D':'#F5B84A');
    ctx.save(); ctx.globalAlpha=(1-age/1.2)*0.9;
    ctx.strokeStyle=c; ctx.lineWidth=2;
    ctx.beginPath(); ctx.arc(e.x,e.y,8+age*70,0,7); ctx.stroke();
    ctx.fillStyle=c;
    for(let k=0;k<10;k++){const a=k/10*6.283+e.x;
      const r=6+age*85;
      ctx.beginPath();ctx.arc(e.x+Math.cos(a)*r,e.y+Math.sin(a)*r,2.2*(1-age/1.2),0,7);ctx.fill();}
    ctx.restore();
  }
  ctx.save();
  for(let i=0;i<26;i++){
    const s=hashi(i), s2=hashi(i+99);
    const x=((s%1000)/1000*(W+40)+aNow*(6+s2%9))%(W+40)-20;
    const y=((s2%1000)/1000*H+Math.sin(aNow*0.3+i)*18)%H;
    ctx.fillStyle='rgba(150,190,255,'+(0.03+(s%7)*0.012)+')';
    ctx.beginPath();ctx.arc(x,y,1+(s%3)*0.6,0,7);ctx.fill();
  }
  ctx.restore();
  ctx.fillStyle='rgba(0,0,0,'+((1-D.light)*0.5)+')'; rr(14,14,W-28,H-28,18); ctx.fill();
  const vg=ctx.createRadialGradient(W/2,H/2,H*0.35,W/2,H/2,H*0.85);
  vg.addColorStop(0,'rgba(0,0,0,0)'); vg.addColorStop(1,'rgba(0,0,0,0.45)');
  ctx.fillStyle=vg; ctx.fillRect(0,0,W,H);
  const sy=(aNow*36)%H;
  ctx.fillStyle='rgba(37,213,238,0.035)'; ctx.fillRect(14,sy,W-28,3);

  ctx.setTransform(dpr,0,0,dpr,0,0);
  ctx.font='600 12px "IBM Plex Mono",monospace';
  const rec=(aNow%1)<0.55;
  ctx.fillStyle=rec?'#FF4D6D':'rgba(255,77,109,0.25)';
  ctx.beginPath();ctx.arc(16,18,4,0,7);ctx.fill();
  ctx.fillStyle='#93A0B8'; ctx.fillText('REC · CAM-04 — VAULT FLOOR B2',28,22);
  const modeCol={RUNNING:'#2FE6A7',ESTOP:'#FF4D6D',PAUSED:'#F5B84A',HALTED:'#FF4D6D',COMPLETE:'#F5B84A'}[D.mode]||'#93A0B8';
  const rt='T+'+D.clock+'  x'+D.speed+'  '+D.mode;
  ctx.fillStyle=modeCol; ctx.fillText(rt,w-ctx.measureText(rt).width-14,22);
  ctx.fillStyle='#5A6B8C'; ctx.font='600 11px "IBM Plex Mono",monospace';
  ctx.fillText('VB-07 CUSTODY SWEEP · SEED 42 · '+D.scenario.toUpperCase(),14,h-12);
  const br=D.audited+'/'+D.total+' SLOTS · LIGHT '+D.lighting+'%';
  ctx.fillText(br,w-ctx.measureText(br).width-14,h-12);
  requestAnimationFrame(draw);
}
draw();
</script></body></html>
"""

def canvas_payload(sim):
    i = min(sim["cur"], 39)
    p = sim["plan"][i]
    running = sim["mode"] == "RUNNING"
    rx, ry = sim["robot"]
    dx, dy, spd, maxadv = 0.0, 0.0, 0.0, 0.0
    scan = None
    if running and sim["cur"] < 40:
        if sim["phase"] == "TRAVEL":
            dist = max(p["dist"], 1e-6)
            dx = (p["target"][0] - p["prev"][0]) / dist
            dy = (p["target"][1] - p["prev"][1]) / dist
            spd = dist / max(p["travel"], 1e-6)
            maxadv = dist * (sim["phase_left"] / max(p["phase_dur"], 1e-6))
        elif sim["phase"] == "SCAN":
            b = sim["boxes"][i]
            scan = {"x": b["x"], "y": b["y"]}
    person = None
    if sim["person"]:
        pr = (sim["t_w"] - sim["person"]["start"]) / sim["person"]["dur"]
        px = -40 + (CANVAS_W + 80) * min(pr, 1.0)
        person = {"x": px, "y": sim["person"]["y"],
                  "vx": (CANVAS_W + 80) / sim["person"]["dur"],
                  "maxAdv": max(0.0, CANVAS_W + 40 - px)}
    return {
        "missionT": sim["t_m"], "worldT": sim["t_w"], "speed": st.session_state.sb_speed,
        "mode": sim["mode"], "light": st.session_state.sb_light / 100.0,
        "lighting": st.session_state.sb_light, "scenario": sim["scenario"],
        "clock": f"{int(sim['t_m'] // 60):02d}:{int(sim['t_m'] % 60):02d}",
        "audited": sim["cur"], "total": 40,
        "racks": [{"y": RACK_Y[r], "aisle": AISLE_Y[r]} for r in range(4)],
        "boxes": [{"x": b["x"], "y": b["y"], "state": b["status"],
                   "label": f"{b['rack']}·{b['slot']:02d}"} for b in sim["boxes"]],
        "robot": {"x": rx, "y": ry, "dx": dx, "dy": dy, "spd": spd, "maxAdv": maxadv,
                  "scan": scan},
        "trail": sim["trail"], "person": person,
        "stopped": sim["mode"] in ("ESTOP", "HALTED"),
        "effects": [{"x": e["x"], "y": e["y"], "kind": e["kind"],
                     "age": round(sim["t_m"] - e["t"], 3)} for e in sim["effects"]],
    }

# ----------------------------------------------------------------------------- HTML helpers
def chip(txt, color, solid=False):
    if solid:
        return (f'<span style="background:{color};color:#0A0E1A;padding:2px 9px;'
                f'border-radius:99px;font:700 11px Inter,sans-serif;letter-spacing:.4px">{esc(str(txt))}</span>')
    return (f'<span style="color:{color};border:1px solid {color}55;background:{color}14;'
            f'padding:2px 9px;border-radius:99px;font:600 11px Inter,sans-serif;'
            f'letter-spacing:.4px;white-space:nowrap">{esc(str(txt))}</span>')

def kpi(label, value, sub, color):
    return (f'<div class="vb-kpi" style="--acc:{color}"><div class="k-label">{label}</div>'
            f'<div class="k-value">{value}</div><div class="k-sub">{sub}</div></div>')

def conf_bar(conf, color):
    pct = int((conf or 0) * 100)
    return (f'<div class="vb-bar"><div style="width:{pct}%;background:{color}"></div></div>'
            f'<span class="vb-confnum">{pct}%</span>')

ACTION_COLOR = {"GENESIS": MUT, "SEAL_VERIFIED": GREEN, "SEAL_CONFLICT": RED,
                "SEAL_LOW_CONF": AMBER, "GRASP_SLIP_DETECTED": RED, "DUAL_APPROVAL": CYAN,
                "ITEM_QUARANTINED": MAGENTA, "ITEM_RESCAN_VERIFIED": GREEN,
                "ACTION_REJECTED": AMBER, "RELEASE_REJECTED": AMBER}

def ledger_table(rows):
    trs = []
    for r in rows:
        ac = ACTION_COLOR.get(r["action"], BLUE)
        trs.append(
            f'<tr><td class="mono dim">#{r["seq"]}</td><td class="mono">{esc(r["ts"])}</td>'
            f'<td>{chip(r["actor"], AGENT_COLOR.get(r["actor"], BLUE))}</td>'
            f'<td>{chip(r["action"], ac)}</td><td class="mono">{esc(r["case_id"])}</td>'
            f'<td class="mono dim" title="{r["payload_hash"]}">{r["payload_hash"][:8]}…</td>'
            f'<td class="mono" title="prev → row"><span class="dim">{r["prev_hash"][:6]}…</span>'
            f' <span style="color:{CYAN}">→</span> <span style="color:{GREEN}">{r["row_hash"][:6]}…</span></td></tr>')
    return ('<div class="vb-tablewrap"><table class="vb-table"><thead><tr>'
            '<th>seq</th><th>time</th><th>actor</th><th>action</th><th>case</th>'
            '<th>payload</th><th>chain link</th></tr></thead><tbody>'
            + "".join(trs) + '</tbody></table></div>')

def sparkline(vals, w, h, color):
    vals = list(vals)
    if len(vals) < 2:
        vals = vals + vals + [0]
    mx = max(vals) or 1
    pts = " ".join(f"{i / (len(vals) - 1) * w:.1f},{h - (v / mx) * (h - 6) - 3:.1f}"
                   for i, v in enumerate(vals))
    return (f'<svg width="100%" viewBox="0 0 {w} {h}" preserveAspectRatio="none" style="display:block">'
            f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="2.5" '
            f'stroke-linecap="round" stroke-linejoin="round"/>'
            f'<polyline points="0,{h} {pts} {w},{h}" fill="{color}22" stroke="none"/></svg>')

def bars_svg(vals, w, h, color, labels=None):
    mx = max(vals) or 1
    bw = w / max(len(vals), 1)
    rects = []
    for i, v in enumerate(vals):
        bh = (v / mx) * (h - 18)
        rects.append(f'<rect x="{i * bw + 2:.1f}" y="{h - 14 - bh:.1f}" width="{bw - 4:.1f}" '
                     f'height="{max(bh, 1):.1f}" rx="3" fill="{color}"/>')
        if labels:
            rects.append(f'<text x="{i * bw + bw / 2:.1f}" y="{h - 2}" font-size="9" '
                         f'fill="{DIM}" text-anchor="middle" font-family="IBM Plex Mono,monospace">{labels[i]}</text>')
    return (f'<svg width="100%" viewBox="0 0 {w} {h}" preserveAspectRatio="none" '
            f'style="display:block">{"".join(rects)}</svg>')

# ----------------------------------------------------------------------------- exports
def build_report(sim):
    lat = sorted(sim["latencies"])
    p50 = lat[len(lat) // 2]
    p95 = lat[min(len(lat) - 1, int(len(lat) * 0.95))]
    tr = st.session_state.get("tamper_results")
    acc = (f"{tr['detected']}/{tr['n']} tamper mutations detected "
           f"(95% CI lower {tr['ci_low'] * 100:.2f}%)" if tr else "not yet run — open Tamper Lab")
    cited = sum(1 for e in sim["events"] if e["ev"])
    cov = 100 * cited / max(len(sim["events"]), 1)
    lines = [
        "# VaultBot Custodian — One-Page Results Report",
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} · Scenario: {sim['scenario']} · Seed 42 · Simulation only",
        "", "## Acceptance", f"- {acc}", "",
        "## Live sweep",
        f"- Slots audited: {sim['cur']}/40 · Verified: {sim['m']['verified']} · Conflicts: {sim['m']['conflicts']}",
        f"- Escalations: {sim['m']['escalations']} · Approved actions: {sim['m']['released']} · Overrides: {sim['m']['overrides']}",
        f"- Honest failures caught & recovered (grasp-slip S03): {sim['m']['honest']} · Safe stops: {sim['estop_count']}",
        f"- Decision latency p50 {p50:.2f}s · p95 {p95:.2f}s (simulated, rules-only, 0 tokens)",
        f"- Evidence coverage: {cov:.0f}% of claims carry a citation",
        "", "## Tamper-evident ledger",
        f"- Rows: {len(sim['ledger'])} · Anchored head: `{sim['anchor'][:24]}…`",
        f"- Integrity: {'BROKEN — drill active' if sim['chain_broken'] else 'verified OK'}",
        "", "## Honest limitations",
        "- PyBullet/Webots, RFID and access-control adapters are mocked; no real robot or vault hardware.",
        "- Dual-control approvals require two distinct officer identities plus recorded biometric consent.",
        "- No money movement or irreversible action: the system proposes, a human approves.",
        "- Compliance focus: physical security, biometric consent. No certification claimed.",
    ]
    return "\n".join(lines)

# ----------------------------------------------------------------------------- UI actions
def handle_decision(sim, case, approve, off_a, off_b, reason, consent):
    if sim["chain_broken"] or st.session_state.sb_kill:
        case["ui_error"] = "Actions halted — restore the audit chain / release the kill switch first."
        return
    if len(reason.strip()) < 8:
        case["ui_error"] = "A decision reason of at least 8 characters is mandatory (audit requirement)."
        return
    if approve:
        if off_a == off_b:
            case["ui_error"] = "Dual control violated: officer A and officer B must be different identities."
            return
        if not consent:
            case["ui_error"] = "Biometric consent must be recorded for both officers before execution."
            return
        case["status"] = "approved"
        case["decision"] = {"officers": [OFFICERS[off_a][0], OFFICERS[off_b][0]],
                            "reason": reason.strip(), "t": fmt_t(sim["t_m"])}
        row = ledger_append(sim, "approval_service", "DUAL_APPROVAL", case["id"],
                            {"officers": case["decision"]["officers"], "reason": reason.strip(),
                             "biometric_consent": True})
        if case["type"] == "CONFLICT":
            ledger_append(sim, "action_adapter", "ITEM_QUARANTINED", case["id"], {"rec": case["recommendation"]})
            if case["box_idx"] is not None:
                b = sim["boxes"][case["box_idx"]]
                b["status"] = "quarantined"; b["note"] = "Quarantined by dual approval"
                add_effect(sim, b["x"], b["y"], "flag")
        else:
            ledger_append(sim, "action_adapter", "ITEM_RESCAN_VERIFIED", case["id"], {"rec": case["recommendation"]})
            if case["box_idx"] is not None:
                b = sim["boxes"][case["box_idx"]]
                b["status"] = "verified"; b["note"] = "Certified re-scan passed"
                sim["m"]["verified"] += 1
                add_effect(sim, b["x"], b["y"], "ok")
        if case["hist_id"]:
            for h in sim["hist"]:
                if h["id"] == case["hist_id"]:
                    h["outcome"] = "conflict_resolved"
        sim["m"]["released"] += 1
        emit(sim, "custody_scribe", "SEC",
             f"DUAL APPROVAL {case['id']} · {OFFICERS[off_a][0]} + {OFFICERS[off_b][0]} · row #{row['seq']}",
             f"ev-{case['id']}-approve")
        st.toast(f"✅ {case['id']} executed under dual control", icon="🛡️")
    else:
        case["status"] = "rejected"
        case["decision"] = {"reason": reason.strip(), "t": fmt_t(sim["t_m"])}
        ledger_append(sim, "approval_service", "ACTION_REJECTED", case["id"], {"reason": reason.strip()})
        sim["m"]["overrides"] += 1
        emit(sim, "verifier", "WARN", f"Recommendation overridden on {case['id']} — item held for senior review",
             f"ev-{case['id']}-reject")
        st.toast(f"⛔ {case['id']} rejected — override logged", icon="📝")
    case["ui_error"] = None

# ----------------------------------------------------------------------------- dynamic render
def render_dynamic():
    sim = st.session_state.sim
    tick(sim)
    mode = sim["mode"]
    mode_color = {"RUNNING": GREEN, "ESTOP": RED, "PAUSED": AMBER, "HALTED": RED, "COMPLETE": AMBER}[mode]

    st.markdown(
        f'<div class="vb-hero"><div class="vb-hero-l">'
        f'<svg width="46" height="46" viewBox="0 0 48 48"><defs>'
        f'<linearGradient id="lg1" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0" stop-color="{AMBER}"/><stop offset="1" stop-color="#8A5A18"/></linearGradient></defs>'
        f'<path d="M24 3 42 10v12c0 12-8 19-18 23C14 41 6 34 6 22V10Z" fill="none" stroke="url(#lg1)" stroke-width="3"/>'
        f'<circle cx="24" cy="21" r="7" fill="none" stroke="{CYAN}" stroke-width="2.5"/>'
        f'<circle cx="24" cy="21" r="2.5" fill="{CYAN}"/>'
        f'<path d="M13 33h22" stroke="{CYAN}" stroke-width="2" stroke-dasharray="3 3"/></svg>'
        f'<div><div class="vb-title">VAULTBOT <span>CUSTODIAN</span></div>'
        f'<div class="vb-sub">Dual-control vault custody · Mission Planner / Seal Inspector / Custody Scribe / Safety Supervisor</div></div></div>'
        f'<div class="vb-hero-r">'
        f'{chip("● " + mode, mode_color)}'
        f'{chip(fmt_t(sim["t_m"]), MUT)}'
        f'{chip("SEED 42", AMBER)}'
        f'{chip("CHAIN " + ("BROKEN" if sim["chain_broken"] else "OK"), RED if sim["chain_broken"] else GREEN)}'
        f'<span title="Baseline event-log hash — identical across clean replays">'
        f'{chip("REPLAY " + ("· modified" if (sim["injected"] or sim["light_touched"]) else "✓ deterministic"), CYAN if not (sim["injected"] or sim["light_touched"]) else AMBER)}</span>'
        f'</div></div>', unsafe_allow_html=True)

    banners = []
    if sim["chain_broken"]:
        bi = sim["broken_info"] or {}
        banners.append(("🚨", RED, f"AUDIT CHAIN BROKEN — row #{bi.get('seq','?')} ({bi.get('reason','')}). All actions halted. Restore from snapshot in the Audit Ledger tab."))
    if st.session_state.sb_kill:
        banners.append(("⛔", RED, "KILL SWITCH ENGAGED — all agent actions paused by operator."))
    if mode == "ESTOP":
        banners.append(("🧍", RED, "SAFE STOP — human in aisle. Robot frozen; mission resumes automatically when the aisle clears."))
    if sim["outage_left"] > 0:
        banners.append(("📡", AMBER, f"RFID adapter degraded — vision fallback active ({sim['outage_left']:.0f}s). Graceful degradation, no data loss (S10)."))
    if sim["drift_active"]:
        banners.append(("📉", AMBER, f"Drift alert — aisle illumination {st.session_state.sb_light}% differs from baseline 85% (S08). Escalation rate will rise."))
    if mode == "PAUSED":
        banners.append(("⏸", AMBER, "Simulation paused — press Pause/Resume in Mission Control to continue."))
    for icon, col, msg in banners:
        st.markdown(f'<div class="vb-alert" style="--acc:{col}"><span class="a-ic">{icon}</span>'
                    f'<span>{esc(msg)}</span></div>', unsafe_allow_html=True)

    if sim["summary"] and mode == "COMPLETE":
        s = sim["summary"]
        loop_txt = (f' · auto-loop in {max(0, sim["loop_left"]):.0f}s'
                    if sim["loop_left"] is not None else "")
        st.markdown(
            f'<div class="vb-summary"><div class="s-head">🏁 SWEEP COMPLETE — 40/40 SLOTS{loop_txt}</div>'
            f'<div class="s-grid">'
            f'<div><b style="color:{GREEN}">{s["verified"]}</b><span>verified</span></div>'
            f'<div><b style="color:{RED}">{s["conflicts"]}</b><span>conflicts</span></div>'
            f'<div><b style="color:{AMBER}">{s["escalations"]}</b><span>escalations</span></div>'
            f'<div><b style="color:{CYAN}">{s["honest"]}</b><span>honest failures caught</span></div>'
            f'<div><b style="color:{RED}">{s["estops"]}</b><span>safe stops</span></div>'
            f'<div><b style="color:{GREEN}">{s["rows"]}</b><span>ledger rows</span></div>'
            f'<div><b style="color:{TEXT}">{s["duration"]}s</b><span>mission time</span></div>'
            f'<div><b class="mono" style="color:{AMBER};font-size:14px">{s["hash"][:12]}…</b><span>replay hash</span></div>'
            f'</div><div class="s-note">Pending escalations wait in the Approval Inbox — nothing moves without two humans. '
            f'Run the 1000-test tamper battery in the Tamper Lab to validate the acceptance criterion.</div></div>',
            unsafe_allow_html=True)
        if st.button("🔁 Restart replay (seed 42)", key="btn_restart_main", type="primary"):
            reset_sim(sim["scenario"])
            st.toast("Replay reseeded — byte-identical baseline", icon="🔁")
            st.rerun()

    lat = sorted(sim["latencies"])
    p95 = lat[min(len(lat) - 1, int(len(lat) * 0.95))]
    cited = sum(1 for e in sim["events"] if e["ev"])
    cov = 100 * cited / max(len(sim["events"]), 1)
    pct = int(sim["cur"] / 40 * 100)
    st.markdown(
        '<div class="vb-kpis">'
        + kpi("SLOTS AUDITED", f'{sim["cur"]}<span class="k-dim">/40</span>',
              f'<div class="vb-bar sm"><div style="width:{pct}%;background:{CYAN}"></div></div>', CYAN)
        + kpi("VERIFIED", sim["m"]["verified"], "seal matches enrolment", GREEN)
        + kpi("CONFLICTS", sim["m"]["conflicts"], "swapped-seal hazard S02", RED)
        + kpi("ESCALATIONS", sim["m"]["escalations"], "awaiting dual control", AMBER)
        + kpi("APPROVED ACTIONS", sim["m"]["released"], "two officers + consent", CYAN)
        + kpi("LEDGER ROWS", len(sim["ledger"]), "SHA-256 hash-chained", GREEN if not sim["chain_broken"] else RED)
        + kpi("LATENCY P95", f"{p95:.2f}s", "rules-only · 0 tokens", BLUE)
        + kpi("EVIDENCE COVERAGE", f"{cov:.0f}%", "every claim cited", MAGENTA)
        + '</div>', unsafe_allow_html=True)

    tabs = st.tabs(["🎥 Live floor", "📥 Approval inbox", "🧾 Audit ledger",
                    "🧪 Tamper lab", "📈 Analytics", "🗂 Case explorer"])

    # ================================================= LIVE FLOOR
    with tabs[0]:
        components.html(CANVAS_HTML.replace("__DATA__", json.dumps(canvas_payload(sim))),
                        height=560, scrolling=False)
        legend = [("Pending", "#3A4C74"), ("Scanning", CYAN), ("Verified", GREEN),
                  ("Conflict", RED), ("Re-grasp", AMBER), ("Quarantined", MAGENTA),
                  ("Person / hold", AMBER)]
        st.markdown('<div class="vb-legend">' + "".join(
            f'<span class="lg"><i style="background:{c}"></i>{n}</span>' for n, c in legend)
            + '</div>', unsafe_allow_html=True)

        states = ["RECEIVED", "VALIDATED", "PLANNED", "INSPECT", "SCRIBE", "VERIFY", "AWAIT APPROVAL", "CLOSED"]
        cur_state = {"TRAVEL": 2, "SCAN": 3, "RETRY": 3, "SCRIBE": 4, "VERIFY": 5}.get(sim["phase"], 2)
        if mode == "COMPLETE":
            cur_state = 7
        chips_html = []
        for k, sname in enumerate(states):
            cls = "done" if k < cur_state else ("cur" if k == cur_state else "todo")
            col = GREEN if cls == "done" else (AMBER if cls == "cur" else DIM)
            mark = "✓ " if cls == "done" else ("● " if cls == "cur" else "")
            chips_html.append(f'<span class="stp {cls}" style="--acc:{col}">{mark}{sname}</span>')
        st.markdown('<div class="vb-stepper"><span class="stp-l">ORCHESTRATOR</span>'
                    + "".join(chips_html)
                    + '<span class="stp-note">ESCALATED / REJECTED reachable from any state</span></div>',
                    unsafe_allow_html=True)

        col_a, col_b = st.columns([1.15, 1])
        with col_a:
            duties = {"mission_planner": ("🧭", "route shelves"),
                      "seal_inspector": ("🔍", "detect tampering"),
                      "custody_scribe": ("✍️", "hash-chain events"),
                      "safety_supervisor": ("🦺", "stop on human proximity")}
            cards = []
            for ag, a in sim["agents"].items():
                ic, duty = duties[ag]
                scol = {"READY": GREEN, "RUNNING": CYAN, "ALERT": RED}[a["status"]]
                cb = conf_bar(a["conf"], scol) if a["conf"] is not None else '<span class="vb-confnum dim">—</span>'
                cards.append(
                    f'<div class="vb-agent" style="--acc:{scol}"><div class="a-top">'
                    f'<span class="a-ic2">{ic}</span><div><div class="a-name">{ag.replace("_", " ").upper()}</div>'
                    f'<div class="a-duty">{duty} · read-only tools</div></div>'
                    f'<span class="a-status" style="color:{scol}">● {a["status"]}</span></div>'
                    f'<div class="a-bot">{cb}<span class="mono dim">{esc(a["case"])}</span></div></div>')
            st.markdown('<div class="vb-agents">' + "".join(cards) + '</div>', unsafe_allow_html=True)
        with col_b:
            evs = []
            for e in reversed(sim["events"][-18:]):
                sc = SEV_COLOR[e["sev"]]; ac = AGENT_COLOR.get(e["agent"], MUT)
                evs.append(
                    f'<div class="vb-ev"><span class="mono t">{fmt_t(e["t"])}</span>'
                    f'<i class="dot" style="background:{sc}"></i>'
                    f'<span class="ag" style="color:{ac};border-color:{ac}44">{e["agent"].split("_")[0].upper()}</span>'
                    f'<span class="m">{esc(e["msg"])}</span>'
                    f'<span class="mono e" title="{esc(e["ev"])}">{esc(e["ev"][:14])}</span></div>')
            st.markdown('<div class="vb-feedhead">EVENT STREAM <span class="vb-live-dot"></span></div>'
                        '<div class="vb-feed">' + "".join(evs) + '</div>', unsafe_allow_html=True)

    # ================================================= APPROVALS
    with tabs[1]:
        pending = [c for c in sim["inbox"] if c["status"] == "pending"]
        resolved = [c for c in sim["inbox"] if c["status"] != "pending"]
        st.markdown(f'<div class="vb-panelhead">DUAL-CONTROL QUEUE {chip(str(len(pending)) + " pending", AMBER if pending else GREEN)}'
                    f'<span class="dim" style="font:400 12px Inter">Two distinct officer identities + biometric consent + mandatory reason. No item leaves a shelf otherwise.</span></div>',
                    unsafe_allow_html=True)
        if sim["chain_broken"] or st.session_state.sb_kill:
            st.warning("Actions are halted (kill switch / broken chain). Decisions unlock after restore.")
        if not pending:
            st.markdown('<div class="vb-empty">🛡️<div><b>Inbox clear.</b> New escalations — swapped seals, '
                        'low-light reads — land here automatically as the sweep runs.</div></div>',
                        unsafe_allow_html=True)
        for ci, case in enumerate(pending):
            tcol = RED if case["type"] == "CONFLICT" else AMBER
            with st.expander(f'{case["id"]} · {case["title"]} · conf {case["conf"]:.2f}', expanded=(ci == 0)):
                st.markdown(
                    f'<div class="vb-case">{chip(case["type"], tcol)} {chip("created " + case["created"], MUT)}'
                    f'<div class="c-rec"><b>Recommendation:</b> {esc(case["recommendation"])}</div>'
                    f'<ul class="c-reasons">' + "".join(f"<li>{esc(r)}</li>" for r in case["reasons"]) + '</ul>'
                    f'<div class="c-ev">' + "".join(
                        f'<span class="evchip" title="{esc(e["ref"])} · sha {e["hash"]}">📎 {esc(e["id"])}<i>{esc(e["label"])}</i></span>'
                        for e in case["evidence"]) + '</div>'
                    f'<div class="c-conf">Inspector confidence {conf_bar(case["conf"], tcol)}</div>'
                    f'<div class="c-conseq">⚠️ <b>Consequence of approval:</b> {esc(case["consequence"])}</div></div>',
                    unsafe_allow_html=True)
                with st.form(key=f"form_{case['id']}"):
                    fc1, fc2 = st.columns(2)
                    off_a = fc1.selectbox("Officer A (identity 1)", range(len(OFFICERS)),
                                          format_func=lambda k: OFFICERS[k][1], key=f"oa_{case['id']}")
                    off_b = fc2.selectbox("Officer B (identity 2)", range(len(OFFICERS)), index=1,
                                          format_func=lambda k: OFFICERS[k][1], key=f"ob_{case['id']}")
                    reason = st.text_input("Decision reason (mandatory, ≥ 8 chars)",
                                           key=f"rs_{case['id']}",
                                           placeholder="e.g. evidence ev-cam verified against enrolment reference")
                    consent = st.checkbox("Biometric consent recorded for both officers (template match ≥ 0.98)",
                                          key=f"bc_{case['id']}")
                    bc1, bc2 = st.columns(2)
                    do_approve = bc1.form_submit_button("✅ Dual-approve & execute", type="primary",
                                                        use_container_width=True)
                    do_reject = bc2.form_submit_button("⛔ Reject (override)", use_container_width=True)
                if do_approve:
                    handle_decision(sim, case, True, off_a, off_b, reason, consent)
                if do_reject:
                    handle_decision(sim, case, False, off_a, off_b, reason, consent)
                if case["ui_error"]:
                    st.error(case["ui_error"])
        if resolved:
            with st.expander(f"Resolved decisions ({len(resolved)})"):
                for case in resolved:
                    d = case["decision"] or {}
                    scol = GREEN if case["status"] == "approved" else AMBER
                    offs = " + ".join(d.get("officers", [])) or "single-officer override"
                    st.markdown(
                        f'<div class="vb-resolved">{chip(case["status"].upper(), scol)} '
                        f'<b>{esc(case["id"])}</b> · {esc(case["title"])}<br>'
                        f'<span class="dim">{esc(offs)} · {esc(d.get("t",""))} · reason: “{esc(d.get("reason",""))}”</span></div>',
                        unsafe_allow_html=True)

    # ================================================= AUDIT LEDGER
    with tabs[2]:
        if sim["chain_broken"]:
            bi = sim["broken_info"] or {}
            st.markdown(f'<div class="vb-alert" style="--acc:{RED}"><span class="a-ic">🚨</span>'
                        f'<span>Integrity check FAILED at row #{bi.get("seq","?")} — {esc(bi.get("reason",""))}. '
                        f'Anchored head no longer matches. Actions halted until restore.</span></div>',
                        unsafe_allow_html=True)
        else:
            lv = sim["last_verify"]
            extra = f" · last verified {lv}" if lv else ""
            st.markdown(f'<div class="vb-alert ok" style="--acc:{GREEN}"><span class="a-ic">🔗</span>'
                        f'<span>Chain verified — {len(sim["ledger"])} rows · every prev→row link intact · '
                        f'anchored head <span class="mono">{sim["anchor"][:16]}…</span>{extra}</span></div>',
                        unsafe_allow_html=True)
        b1, b2, b3, b4 = st.columns(4)
        if b1.button("🔎 Verify chain", use_container_width=True, key="btn_verify"):
            ok, seq, reason = verify_chain(sim["ledger"], sim["anchor"])
            sim["last_verify"] = fmt_t(sim["t_m"])
            if ok:
                st.toast(f"Chain OK — {len(sim['ledger'])} rows verified", icon="🔗")
            else:
                sim["chain_broken"] = True
                sim["broken_info"] = {"seq": seq, "reason": reason}
                st.toast(f"Chain broken at row #{seq}", icon="🚨")
        if b2.button("🧨 Tamper with a row (drill)", use_container_width=True, key="btn_tamper",
                     disabled=sim["chain_broken"]):
            sim["ledger_backup"] = copy.deepcopy(sim["ledger"])
            rng = random.Random(int(sim["t_m"] * 100) + 5)
            idx = rng.randrange(max(1, len(sim["ledger"]) - 12), len(sim["ledger"]))
            sim["ledger"][idx]["payload_hash"] = hsha("forged-payload-" + str(idx))
            ok, seq, reason = verify_chain(sim["ledger"], sim["anchor"])
            sim["chain_broken"] = not ok
            sim["broken_info"] = {"seq": seq, "reason": reason}
            emit(sim, "system", "CRIT",
                 f"Integrity drill: row #{idx} payload altered — chain verification FAILED", "ev-drill")
            st.toast(f"Row #{idx} silently altered — detected instantly", icon="🧨")
        if b3.button("🛠 Restore from snapshot", use_container_width=True, key="btn_restore",
                     disabled=not sim["chain_broken"]):
            if sim["ledger_backup"]:
                sim["ledger"] = sim["ledger_backup"]
                sim["ledger_backup"] = None
            sim["chain_broken"] = False
            sim["broken_info"] = None
            emit(sim, "system", "OK", "Ledger restored from snapshot — integrity re-verified, actions resumed",
                 "ev-restore")
            st.toast("Ledger restored — chain OK", icon="🛠")
        b4.download_button("⬇ Ledger JSON", data=json.dumps(sim["ledger"], indent=1),
                           file_name="vaultbot_ledger.json", mime="application/json",
                           use_container_width=True, key="dl_ledger")
        st.markdown(ledger_table(list(reversed(sim["ledger"][-14:]))), unsafe_allow_html=True)
        st.caption("Each row hashes the previous row’s hash + its own content (SHA-256). The head is anchored "
                   "separately, so edits, forgeries, reorders, inserts, deletes and truncation are all detectable. "
                   "The tamper drill mutates a live row without recomputing hashes — exactly what an attacker would do.")

    # ================================================= TAMPER LAB
    with tabs[3]:
        st.markdown('<div class="vb-panelhead">ACCEPTANCE BATTERY '
                    '<span class="dim" style="font:400 12px Inter">“No custody event can be altered without detection in 1000 tamper tests.” '
                    'Real computation: a fresh 120-row chain, 1000 seeded mutations, full re-verification each time, plus 50 clean controls.</span></div>',
                    unsafe_allow_html=True)
        tr = st.session_state.get("tamper_results")
        if st.button("🧪 Run 1000 tamper tests", type="primary", key="btn_battery"):
            prog = st.progress(0, text="Mutating & re-verifying chains…")
            res = run_tamper_battery(lambda p: prog.progress(p, text=f"Mutating & re-verifying chains… {p}%"))
            st.session_state.tamper_results = res
            tr = res
            st.toast(f"{res['detected']}/1000 mutations detected", icon="🧪")
        if tr:
            all_ok = tr["detected"] == tr["n"] and tr["clean_ok"] == tr["clean_n"]
            col = GREEN if all_ok else RED
            st.markdown(
                f'<div class="vb-score" style="--acc:{col}"><div class="sc-big">{tr["detected"]}<span>/ {tr["n"]}</span></div>'
                f'<div class="sc-txt"><b>TAMPER MUTATIONS DETECTED</b><br>'
                f'95% CI lower bound {tr["ci_low"] * 100:.2f}% (Wilson) · clean controls accepted {tr["clean_ok"]}/{tr["clean_n"]} '
                f'(zero false alarms) · {tr["duration"]}s wall time · run {tr["ran_at"]}</div></div>',
                unsafe_allow_html=True)
            rows = []
            for t in MUT_TYPES:
                tot = tr["totals"].get(t, 0)
                det = tr["counts"].get(t, 0)
                rate = 100 * det / max(1, tot)
                rows.append(f'<tr><td class="mono">{t}</td><td>{tot}</td>'
                            f'<td style="color:{GREEN}">{det} detected</td>'
                            f'<td style="color:{GREEN}">{rate:.0f}%</td></tr>')
            st.markdown('<div class="vb-tablewrap"><table class="vb-table"><thead><tr>'
                        '<th>mutation type</th><th>trials</th><th>outcome</th><th>rate</th></tr></thead><tbody>'
                        + "".join(rows) + '</tbody></table></div>', unsafe_allow_html=True)
            st.markdown(
                '<div class="vb-matrix">'
                '<div class="mx hd"></div><div class="mx hd">Detected / flagged</div><div class="mx hd">Passed</div>'
                f'<div class="mx hd">Tampered (1000)</div><div class="mx good">{tr["detected"]}</div><div class="mx bad">{1000 - tr["detected"]}</div>'
                f'<div class="mx hd">Clean (50)</div><div class="mx bad">{50 - tr["clean_ok"]}</div><div class="mx good">{tr["clean_ok"]}</div>'
                '</div>', unsafe_allow_html=True)
        else:
            st.markdown('<div class="vb-empty">🧪<div><b>Battery not yet run.</b> Press the button above — '
                        'it edits payloads, forges hashes, reorders, inserts, deletes and truncates rows, '
                        'then re-verifies the whole chain against its anchored head. ~1 second.</div></div>',
                        unsafe_allow_html=True)

    # ================================================= ANALYTICS
    with tabs[4]:
        c1, c2 = st.columns(2)
        with c1:
            buckets = [0] * max(1, int(sim["t_m"] // 10) + 1)
            for t in sim["completions"]:
                buckets[min(int(t // 10), len(buckets) - 1)] += 1
            hist_bins = [0] * 8
            for cf in sim["confs"]:
                hist_bins[min(7, max(0, int((cf - 0.2) / 0.1)))] += 1
            lat = sorted(sim["latencies"])
            p50 = lat[len(lat) // 2]
            p95 = lat[min(len(lat) - 1, int(len(lat) * 0.95))]
            overrides = sim["m"]["overrides"]; released = sim["m"]["released"]
            orate = 100 * overrides / max(1, overrides + released)
            erate = 100 * sim["m"]["escalations"] / max(1, sim["cur"])
            st.markdown(
                '<div class="vb-panel"><div class="p-title">THROUGHPUT — SLOTS AUDITED / 10s</div>'
                f'{bars_svg(buckets, 420, 110, CYAN)}'
                '<div class="p-title" style="margin-top:14px">SEAL CONFIDENCE DISTRIBUTION</div>'
                f'{bars_svg(hist_bins, 420, 110, MAGENTA, ["0.2", "0.3", "0.4", "0.5", "0.6", "0.7", "0.8", "0.9+"])}'
                '<div class="p-note">Bins below 0.82 escalate to humans instead of guessing.</div></div>',
                unsafe_allow_html=True)
            st.markdown(
                '<div class="vb-panel"><div class="p-title">DECISION QUALITY & COST</div>'
                '<div class="vb-statgrid">'
                f'<div><b>{p50:.2f}s</b><span>latency p50</span></div>'
                f'<div><b>{p95:.2f}s</b><span>latency p95</span></div>'
                f'<div><b>{erate:.0f}%</b><span>escalation rate</span></div>'
                f'<div><b>{orate:.0f}%</b><span>override rate</span></div>'
                '<div><b>0</b><span>LLM tokens / case</span></div>'
                '<div><b>rules-only</b><span>backend (deterministic)</span></div>'
                '</div>'
                '<div class="p-title" style="margin-top:12px">RECENT DECISION LATENCY</div>'
                f'{sparkline(sim["latencies"][-40:], 420, 56, BLUE)}'
                '<div class="p-note">The language model may explain, never decide. Latency measured on the '
                'simulated rules pipeline; adapters (PyBullet/Webots, RFID, access control) are mocked.</div></div>',
                unsafe_allow_html=True)
        with c2:
            if tr and tr["detected"] == tr["n"]:
                st.markdown(
                    f'<div class="vb-panel" style="border-color:{GREEN}55"><div class="p-title" style="color:{GREEN}">ACCEPTANCE — PASS</div>'
                    f'<div class="p-big">{tr["detected"]}/{tr["n"]} tamper mutations detected</div>'
                    f'<div class="p-note">95% CI lower {tr["ci_low"] * 100:.2f}% · 50/50 clean chains accepted · '
                    'confusion matrix in Tamper Lab.</div></div>', unsafe_allow_html=True)
            else:
                st.markdown(f'<div class="vb-panel" style="border-color:{AMBER}55"><div class="p-title" style="color:{AMBER}">ACCEPTANCE — PENDING</div>'
                            '<div class="p-note">Run the 1000-test battery in the Tamper Lab to validate the acceptance criterion.</div></div>',
                            unsafe_allow_html=True)
            low = [cf for cf in sim["confs"] if cf < 0.82]
            gap = 100 * len(low) / max(1, len(sim["confs"]))
            st.markdown(
                '<div class="vb-panel"><div class="p-title">FAIRNESS / DRIFT WATCH</div>'
                '<div class="vb-statgrid">'
                f'<div><b>{st.session_state.sb_light}%</b><span>aisle illumination</span></div>'
                f'<div><b>{"ACTIVE" if sim["drift_active"] else "none"}</b><span>drift alert (S08)</span></div>'
                f'<div><b>{gap:.1f}%</b><span>low-confidence share</span></div>'
                f'<div><b>{sim["m"]["honest"]}</b><span>false-success logs caught</span></div>'
                '</div><div class="p-note">Poor lighting is the swapped-seal hazard window: drop the illumination '
                'slider and watch escalations rise — the system asks humans instead of guessing.</div></div>',
                unsafe_allow_html=True)
            hist_rows = "".join(
                f'<tr><td class="mono">{h["id"]}</td><td>{esc(h["owner"])}</td>'
                f'<td>{chip(h["outcome"], GREEN if ("verified" in h["outcome"] or "resolved" in h["outcome"] or "recovered" in h["outcome"]) else (AMBER if h["outcome"] in ("rejected", "conflict_pending") else RED))}</td>'
                f'<td class="mono">{h["conf"]:.2f}</td><td class="mono">{h["light"]}%</td></tr>'
                for h in sim["hist"])
            st.markdown('<div class="vb-panel"><div class="p-title">PRIOR SHIFT — 12 HISTORICAL CASES (SEED 7)</div>'
                        '<div class="vb-tablewrap sm"><table class="vb-table"><thead><tr><th>case</th><th>custodian</th>'
                        '<th>outcome</th><th>conf</th><th>light</th></tr></thead><tbody>'
                        + hist_rows + '</tbody></table></div></div>', unsafe_allow_html=True)
        st.markdown('<div class="vb-panelhead" style="margin-top:10px">EXPORT</div>', unsafe_allow_html=True)
        e1, e2, _ = st.columns([1, 1, 2])
        e1.download_button("⬇ One-page report (.md)", data=build_report(sim),
                           file_name="vaultbot_report.md", mime="text/markdown",
                           use_container_width=True, key="dl_report")
        e2.download_button("⬇ Event log (.json)",
                           data=json.dumps({"seed": 42, "scenario": sim["scenario"],
                                            "events": sim["events"]}, indent=1),
                           file_name="vaultbot_events.json", mime="application/json",
                           use_container_width=True, key="dl_events")

    # ================================================= CASE EXPLORER
    with tabs[5]:
        ids = [b["id"] for b in sim["boxes"]] + [h["id"] for h in sim["hist"]]
        def fmt_case(cid):
            for b in sim["boxes"]:
                if b["id"] == cid:
                    return f"{cid} · {b['rack']}·{b['slot']:02d} · {b['status'].upper()}"
            for h in sim["hist"]:
                if h["id"] == cid:
                    return f"{cid} · prior shift · {h['outcome'].upper()}"
            return cid
        sel = st.selectbox("Select case", ids, format_func=fmt_case, key="case_sel")
        box = next((b for b in sim["boxes"] if b["id"] == sel), None)
        hist = next((h for h in sim["hist"] if h["id"] == sel), None)
        item = box or hist
        status = box["status"] if box else hist["outcome"]
        scol = {"verified": GREEN, "flagged": RED, "quarantined": MAGENTA, "retry": AMBER,
                "scanning": CYAN, "pending": DIM}.get(status, GREEN if ("resolved" in status or "recovered" in status) else AMBER)
        conf = item["conf"]
        slip_kind = (box is not None and "slip" in box["note"].lower()) or (hist is not None and hist["outcome"] == "slip_recovered")
        ev = evidence_for(sel, "slip" if slip_kind else "std")
        slot_label = hist["slot"] if hist else f'{box["rack"]}·{box["slot"]:02d}'
        c1, c2, c3 = st.columns(3)
        with c1:
            st.markdown(
                '<div class="vb-panel"><div class="p-title">INPUTS</div>'
                '<table class="vb-kv">'
                f'<tr><td>item</td><td class="mono">{esc(sel)}</td></tr>'
                f'<tr><td>custodian</td><td>{esc(item["owner"])}</td></tr>'
                f'<tr><td>contents</td><td>{esc(item["contents"])}</td></tr>'
                f'<tr><td>slot</td><td class="mono">{esc(slot_label)}</td></tr>'
                f'<tr><td>seal</td><td class="mono">{esc(item["seal_id"])}</td></tr>'
                f'<tr><td>enrolled hash</td><td class="mono">{esc(item["enrolled"])}…</td></tr>'
                '<tr><td>source</td><td>shelf-cam + RFID (mock)</td></tr>'
                f'<tr><td>status</td><td>{chip(status.upper(), scol)}</td></tr></table></div>',
                unsafe_allow_html=True)
        with c2:
            if box and box["status"] == "pending":
                trace = '<div class="p-note">Awaiting sweep — the robot has not reached this slot yet.</div>'
            else:
                mismatch = status in ("flagged", "quarantined", "conflict_pending")
                rows = [
                    ("mission_planner", "route + grasp plan", 0.99, "route cited, simulator checked"),
                    ("seal_inspector", "seal vs enrolment", conf or 0.9,
                     "MISMATCH — escalated" if mismatch else "match"),
                    ("custody_scribe", "hash-chain append", 1.0, "row linked to anchored head"),
                    ("safety_supervisor", "proximity watch", 1.0,
                     f"{sim['estop_count']} safe stop(s) this sweep"),
                ]
                trace = "".join(
                    f'<div class="vb-trace" style="--acc:{AGENT_COLOR[a]}"><b>{a.replace("_", " ").upper()}</b>'
                    f'<span>{d}</span>{conf_bar(c, AGENT_COLOR[a])}<i>{esc(note)}</i></div>'
                    for a, d, c, note in rows)
                if box and box["note"]:
                    trace += f'<div class="p-note">⚑ {esc(box["note"])}</div>'
            st.markdown(f'<div class="vb-panel"><div class="p-title">AGENT TRACE</div>{trace}</div>',
                        unsafe_allow_html=True)
        with c3:
            evh = "".join(
                f'<div class="vb-evrow"><span class="mono" style="color:{CYAN}">{esc(e["id"])}</span>'
                f'<span>{esc(e["label"])}</span><span class="mono dim">{esc(e["ref"])}</span>'
                f'<span class="mono dim">sha {e["hash"]}…</span></div>' for e in ev)
            chain_rows = [r for r in sim["ledger"] if r["case_id"] == sel]
            ch = "".join(f'<div class="mono dim" style="font-size:11px">#{r["seq"]} {esc(r["action"])} · {r["row_hash"][:10]}…</div>'
                         for r in chain_rows) or '<div class="p-note">No custody rows yet.</div>'
            st.markdown(f'<div class="vb-panel"><div class="p-title">EVIDENCE & CUSTODY</div>{evh}'
                        f'<div class="p-title" style="margin-top:12px">CUSTODY CHAIN</div>{ch}</div>',
                        unsafe_allow_html=True)

    st.caption("Simulation only — PyBullet/Webots, RFID and access-control adapters are mocked; no real vault hardware, "
               "no money movement, no irreversible action. Compliance focus: physical security · biometric consent. "
               "Every action requires human dual approval. Expert Edition · Volume 1.")

# ----------------------------------------------------------------------------- CSS
CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@500;700&family=Inter:wght@400;600;700&family=IBM+Plex+Mono:wght@400;600&display=swap');
:root{--bg:#0A0E1A;--surf:#10182B;--surf2:#15203A;--line:#263657;--text:#E9EEF7;--mut:#93A0B8;--dim:#5A6B8C;--amber:#F5B84A;--cyan:#25D5EE;--green:#2FE6A7;--red:#FF4D6D;}
html,body,[data-testid="stAppViewContainer"]{font-family:Inter,sans-serif;color:var(--text);}
[data-testid="stAppViewContainer"]{background:
 radial-gradient(1100px 560px at 88% -8%, rgba(245,184,74,.08), transparent 60%),
 radial-gradient(950px 640px at -8% 108%, rgba(37,213,238,.07), transparent 55%),
 radial-gradient(700px 400px at 50% 50%, rgba(58,83,136,.10), transparent 70%),
 var(--bg);
 background-size:160% 160%,160% 160%,100% 100%,100% 100%;
 animation:vbAurora 26s ease-in-out infinite alternate;}
@keyframes vbAurora{0%{background-position:0% 0%,100% 100%,0 0,0 0}100%{background-position:60% 30%,40% 60%,0 0,0 0}}
#MainMenu,footer{visibility:hidden}
header[data-testid="stHeader"]{background:transparent}
.block-container{padding-top:1.1rem;padding-bottom:2rem;max-width:1440px}
[data-testid="stSidebar"]{background:linear-gradient(180deg,#0D1424,#0A0F1E);border-right:1px solid var(--line)}
[data-testid="stSidebar"] *{color:var(--text)}
::-webkit-scrollbar{width:10px;height:10px}
::-webkit-scrollbar-track{background:#0B1120}
::-webkit-scrollbar-thumb{background:#2E3F63;border-radius:8px;border:2px solid #0B1120}
::-webkit-scrollbar-thumb:hover{background:#B8863B}
*{scrollbar-width:thin;scrollbar-color:#2E3F63 #0B1120}
.mono{font-family:"IBM Plex Mono",monospace}
.dim{color:var(--dim)}
.vb-hero{display:flex;justify-content:space-between;align-items:center;gap:14px;flex-wrap:wrap;
 background:linear-gradient(120deg,#141F3B 0%,#10182B 55%,rgba(16,24,43,.4) 100%);
 border:1px solid var(--line);border-top:2px solid var(--amber);border-radius:16px;padding:16px 20px;margin-bottom:12px}
.vb-hero-l{display:flex;align-items:center;gap:14px}
.vb-title{font:700 26px "Space Grotesk",sans-serif;letter-spacing:1.5px}
.vb-title span{color:var(--amber)}
.vb-sub{color:var(--mut);font-size:12.5px;margin-top:2px}
.vb-hero-r{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.vb-alert{display:flex;gap:10px;align-items:center;background:color-mix(in srgb,var(--acc) 10%, #10182B);
 border:1px solid color-mix(in srgb,var(--acc) 55%, transparent);border-left:4px solid var(--acc);
 border-radius:12px;padding:10px 14px;margin:8px 0;font-size:13.5px;
 animation:vbGlow .8s ease-in-out infinite}
.vb-alert.ok{animation:none}
@keyframes vbGlow{0%,100%{box-shadow:0 0 0px rgba(0,0,0,0)}50%{box-shadow:0 0 14px color-mix(in srgb,var(--acc) 30%, transparent)}}
.a-ic{font-size:18px}
.vb-summary{background:linear-gradient(120deg,rgba(245,184,74,.10),rgba(16,24,43,.6));border:1px solid rgba(245,184,74,.5);
 border-radius:14px;padding:14px 18px;margin:8px 0}
.s-head{font:700 16px "Space Grotesk";color:var(--amber);letter-spacing:1px;margin-bottom:10px}
.s-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:10px}
.s-grid div{display:flex;flex-direction:column}
.s-grid b{font:700 22px "Space Grotesk"}
.s-grid span{color:var(--mut);font-size:11px}
.s-note{color:var(--mut);font-size:12.5px;margin-top:10px}
.vb-kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:10px 0 14px}
.vb-kpi{background:var(--surf);border:1px solid var(--line);border-left:3px solid var(--acc);border-radius:12px;padding:10px 12px}
.k-label{font:600 10px Inter;letter-spacing:1.2px;color:var(--dim)}
.k-value{font:700 24px "Space Grotesk";color:var(--text);font-variant-numeric:tabular-nums;margin:2px 0}
.k-dim{color:var(--dim);font-size:16px}
.k-sub{color:var(--mut);font-size:11px}
.vb-bar{display:inline-block;width:90px;height:6px;background:#1B2742;border-radius:99px;overflow:hidden;vertical-align:middle}
.vb-bar.sm{width:100%}
.vb-bar>div{height:100%;border-radius:99px}
.vb-confnum{font:600 11px "IBM Plex Mono";color:var(--mut);margin-left:6px}
.vb-legend{display:flex;gap:14px;flex-wrap:wrap;margin:6px 2px 10px;color:var(--mut);font-size:12px}
.lg{display:flex;align-items:center;gap:6px}
.lg i{width:10px;height:10px;border-radius:3px;display:inline-block}
.vb-stepper{display:flex;align-items:center;gap:6px;flex-wrap:wrap;background:var(--surf);border:1px solid var(--line);
 border-radius:12px;padding:9px 12px;margin-bottom:12px}
.stp-l{font:700 10px Inter;letter-spacing:1.4px;color:var(--dim);margin-right:6px}
.stp{font:600 10.5px "IBM Plex Mono";color:var(--acc);border:1px solid color-mix(in srgb,var(--acc) 40%, transparent);
 padding:3px 8px;border-radius:99px;white-space:nowrap}
.stp.cur{background:color-mix(in srgb,var(--acc) 16%, transparent);animation:vbPulse .4s ease-in-out infinite}
@keyframes vbPulse{0%,100%{opacity:.75}50%{opacity:1}}
.stp-note{color:var(--dim);font-size:10.5px;margin-left:auto}
.vb-agents{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.vb-agent{background:var(--surf);border:1px solid var(--line);border-top:2px solid var(--acc);border-radius:12px;padding:10px 12px}
.a-top{display:flex;gap:8px;align-items:flex-start}
.a-ic2{font-size:18px}
.a-name{font:700 12px "Space Grotesk";letter-spacing:.8px}
.a-duty{color:var(--dim);font-size:10.5px}
.a-status{margin-left:auto;font:700 10.5px Inter;white-space:nowrap}
.a-bot{display:flex;align-items:center;justify-content:space-between;margin-top:8px;font-size:11px}
.vb-feedhead{font:700 11px Inter;letter-spacing:1.4px;color:var(--dim);margin-bottom:6px;display:flex;align-items:center;gap:8px}
.vb-live-dot{width:8px;height:8px;border-radius:99px;background:var(--green);animation:vbPulse .4s ease-in-out infinite}
.vb-feed{max-height:308px;overflow-y:auto;background:var(--surf);border:1px solid var(--line);border-radius:12px;padding:6px}
.vb-ev{display:grid;grid-template-columns:70px 8px 74px 1fr 92px;gap:7px;align-items:center;
 padding:6px 8px;border-bottom:1px solid #16203A;font-size:11.5px}
.vb-ev:last-child{border-bottom:none}
.vb-ev .t{color:var(--dim);font-size:10.5px}
.vb-ev .dot{width:7px;height:7px;border-radius:99px}
.vb-ev .ag{font:700 9.5px Inter;border:1px solid;border-radius:99px;padding:1px 6px;text-align:center}
.vb-ev .m{color:var(--text);line-height:1.35}
.vb-ev .e{color:var(--dim);font-size:9.5px;text-align:right;overflow:hidden;text-overflow:ellipsis}
.vb-panelhead{display:flex;gap:10px;align-items:center;flex-wrap:wrap;font:700 13px "Space Grotesk";letter-spacing:1px;margin:6px 0 10px}
.vb-empty{display:flex;gap:14px;align-items:center;background:var(--surf);border:1px dashed var(--line);
 border-radius:14px;padding:22px;color:var(--mut);font-size:13.5px}
.vb-empty>div{max-width:640px}
.vb-case{font-size:13px;margin-bottom:8px}
.c-rec{margin:10px 0 6px}
.c-reasons{margin:4px 0 8px 18px;color:var(--mut)}
.c-ev{display:flex;gap:8px;flex-wrap:wrap;margin:8px 0}
.evchip{display:flex;flex-direction:column;background:var(--surf2);border:1px solid var(--line);border-radius:10px;
 padding:6px 10px;font:600 11px "IBM Plex Mono";color:var(--cyan)}
.evchip i{color:var(--dim);font:400 10px Inter;font-style:normal}
.c-conf{margin:8px 0;color:var(--mut);font-size:12px}
.c-conseq{background:rgba(245,184,74,.08);border:1px solid rgba(245,184,74,.35);border-radius:10px;padding:9px 12px;font-size:12.5px}
.vb-resolved{padding:8px 4px;border-bottom:1px solid #16203A;font-size:13px}
.vb-tablewrap{overflow-x:auto;border:1px solid var(--line);border-radius:12px;background:var(--surf)}
.vb-tablewrap.sm{max-height:280px;overflow-y:auto}
.vb-table{width:100%;border-collapse:collapse;font-size:12px}
.vb-table th{font:600 10px Inter;letter-spacing:1.1px;color:var(--dim);text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);text-transform:uppercase}
.vb-table td{padding:7px 10px;border-bottom:1px solid #16203A;vertical-align:middle}
.vb-table tr:last-child td{border-bottom:none}
.vb-score{display:flex;gap:18px;align-items:center;background:color-mix(in srgb,var(--acc) 8%, #10182B);
 border:1px solid color-mix(in srgb,var(--acc) 50%, transparent);border-radius:14px;padding:16px 20px;margin:10px 0}
.sc-big{font:700 46px "Space Grotesk";color:var(--acc);white-space:nowrap}
.sc-big span{font-size:22px;color:var(--mut)}
.sc-txt{font-size:13px;color:var(--mut);line-height:1.5}
.sc-txt b{color:var(--text);letter-spacing:1px}
.vb-matrix{display:grid;grid-template-columns:150px 1fr 1fr;gap:6px;margin:12px 0;max-width:560px}
.mx{background:var(--surf);border:1px solid var(--line);border-radius:10px;padding:10px;text-align:center;font:600 13px Inter}
.mx.hd{background:transparent;border:none;color:var(--dim);font-size:11px;display:flex;align-items:center;justify-content:center}
.mx.good{color:var(--green);font:700 20px "Space Grotesk"}
.mx.bad{color:var(--red);font:700 20px "Space Grotesk"}
.vb-panel{background:var(--surf);border:1px solid var(--line);border-radius:14px;padding:14px 16px;margin-bottom:12px}
.p-title{font:700 11px Inter;letter-spacing:1.4px;color:var(--dim);margin-bottom:10px}
.p-note{color:var(--mut);font-size:12px;margin-top:8px;line-height:1.5}
.p-big{font:700 22px "Space Grotesk";color:var(--green)}
.vb-statgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(110px,1fr));gap:10px}
.vb-statgrid div{display:flex;flex-direction:column}
.vb-statgrid b{font:700 20px "Space Grotesk";font-variant-numeric:tabular-nums}
.vb-statgrid span{color:var(--dim);font-size:10.5px}
.vb-kv{width:100%;font-size:12.5px;border-collapse:collapse}
.vb-kv td{padding:5px 4px;border-bottom:1px solid #16203A}
.vb-kv td:first-child{color:var(--dim);width:42%}
.vb-trace{border-left:3px solid var(--acc);background:var(--surf2);border-radius:8px;padding:8px 10px;margin-bottom:8px;font-size:12px}
.vb-trace b{font:700 11px "Space Grotesk";letter-spacing:.6px;display:block}
.vb-trace span{color:var(--mut);display:block;margin:2px 0 4px}
.vb-trace i{color:var(--dim);font-size:10.5px;font-style:normal;display:block;margin-top:3px}
.vb-evrow{display:flex;flex-direction:column;background:var(--surf2);border:1px solid var(--line);border-radius:8px;padding:7px 10px;margin-bottom:6px;font-size:11.5px}
.vb-side-h{font:700 10px Inter;letter-spacing:1.6px;color:#B8863B;margin:14px 0 6px}
.vb-side-brand{font:700 17px "Space Grotesk";letter-spacing:1px}
.vb-side-brand span{color:var(--amber)}
.stButton>button,[data-testid="stBaseButton-secondary"],[data-testid="stFormSubmitButton"] button,[data-testid="stBaseButton-secondaryFormSubmit"]{
 background:var(--surf2)!important;border:1px solid #33477A!important;color:var(--text)!important;border-radius:10px!important;
 font:600 13px Inter!important;transition:border-color .15s, box-shadow .15s}
.stButton>button:hover,[data-testid="stBaseButton-secondary"]:hover,[data-testid="stFormSubmitButton"] button:hover{
 border-color:var(--amber)!important;box-shadow:0 0 10px rgba(245,184,74,.25);color:var(--amber)!important}
[data-testid="stBaseButton-primary"],[data-testid="stBaseButton-primaryFormSubmit"]{
 background:linear-gradient(120deg,#F7C566,#B8863B)!important;border:1px solid #F7C566!important;color:#141005!important;
 border-radius:10px!important;font:700 13px Inter!important}
[data-testid="stBaseButton-primary"]:hover,[data-testid="stBaseButton-primaryFormSubmit"]:hover{
 box-shadow:0 0 16px rgba(245,184,74,.45);color:#141005!important}
.stDownloadButton>button,[data-testid="stDownloadButton"]>button{background:var(--surf2)!important;border:1px solid #33477A!important;color:var(--cyan)!important;border-radius:10px!important}
.stDownloadButton>button:hover,[data-testid="stDownloadButton"]>button:hover{border-color:var(--cyan)!important;box-shadow:0 0 10px rgba(37,213,238,.25)}
button[data-baseweb="tab"]{font:600 13px "Space Grotesk"!important;color:var(--mut)!important;letter-spacing:.4px}
button[data-baseweb="tab"][aria-selected="true"]{color:var(--amber)!important}
[data-baseweb="tab-highlight"]{background:var(--amber)!important}
[data-baseweb="tab-border"]{background:var(--line)!important}
[data-baseweb="select"]>div,[data-baseweb="input"],[data-baseweb="base-input"]{
 background:var(--surf2)!important;border-color:#33477A!important;color:var(--text)!important;border-radius:10px!important}
[data-baseweb="select"] input,input,textarea{color:var(--text)!important}
ul[role="listbox"]{background:var(--surf2)!important;border:1px solid var(--line)!important}
li[role="option"]:hover{background:#22304F!important}
[data-testid="stSlider"] div[role="slider"]{background:var(--amber)!important;border-color:var(--amber)!important;box-shadow:0 0 8px rgba(245,184,74,.5)}
[data-testid="stSlider"] [data-testid="stTickBar"]{color:var(--dim)}
[data-baseweb="checkbox"] div[aria-checked="true"]{background:#B8863B!important}
[data-testid="stExpander"] details{background:var(--surf);border:1px solid var(--line);border-radius:12px}
[data-testid="stExpander"] summary{color:var(--text);font:600 13px Inter}
[data-testid="stProgress"] div[role="progressbar"]>div{background:linear-gradient(90deg,var(--amber),var(--cyan))!important}
[data-testid="stAlert"]{background:var(--surf2);border:1px solid var(--line);border-radius:12px;color:var(--text)}
[data-testid="stCaptionContainer"],.stCaption{color:var(--dim)!important}
label[data-testid="stWidgetLabel"] p{color:var(--mut)!important;font-size:12.5px!important}
[data-testid="stToast"]{background:var(--surf2);border:1px solid var(--line);color:var(--text)}
iframe{border-radius:14px;border:1px solid var(--line)}
@media(max-width:900px){.vb-agents{grid-template-columns:1fr}}
@media(max-width:640px){
 [data-testid="stHorizontalBlock"]{flex-wrap:wrap;gap:8px}
 [data-testid="column"],[data-testid="stColumn"]{flex:1 1 100%!important;min-width:100%!important}
 .vb-ev{grid-template-columns:62px 8px 1fr}
 .vb-ev .ag,.vb-ev .e{display:none}
 .vb-title{font-size:20px}
 .vb-hero{padding:12px 14px}
 .sc-big{font-size:34px}
 .vb-matrix{grid-template-columns:110px 1fr 1fr}
 .stp-note{margin-left:0;width:100%}
}
</style>
"""

# ----------------------------------------------------------------------------- main
def main():
    st.set_page_config(page_title="VaultBot Custodian — Live Vault Audit",
                       page_icon="🛡️", layout="wide", initial_sidebar_state="expanded")
    st.markdown(CSS, unsafe_allow_html=True)

    if "sim" not in st.session_state:
        st.session_state.sb_scenario = "Standard demo"
        st.session_state.sb_speed = 2.0
        st.session_state.sb_light = 85
        st.session_state.sb_kill = False
        st.session_state.sb_loop = False
        reset_sim("Standard demo")

    with st.sidebar:
        st.markdown('<div class="vb-side-brand">🛡️ VAULTBOT <span>MISSION CONTROL</span></div>',
                    unsafe_allow_html=True)
        st.caption("Embodied AI for secure logistics · read-only agents · humans approve every action")

        st.markdown('<div class="vb-side-h">REPLAY</div>', unsafe_allow_html=True)
        scen = st.selectbox("Scenario", list(SCENARIOS.keys()), key="sb_scenario")
        if scen != st.session_state.sim["scenario"]:
            reset_sim(scen)
            st.toast(f"Scenario loaded: {scen} — replay restarted", icon="🎬")
        st.slider("Simulation speed ×", 0.5, 8.0, step=0.25, key="sb_speed")
        c1, c2 = st.columns(2)
        if c1.button("⏯ Pause / resume", use_container_width=True, key="btn_pause"):
            s = st.session_state.sim
            s["user_paused"] = not s["user_paused"]
            st.toast("Paused" if s["user_paused"] else "Resumed", icon="⏯")
        if c2.button("🔁 Restart (42)", use_container_width=True, key="btn_restart_side"):
            reset_sim(st.session_state.sim["scenario"])
            st.toast("Replay reseeded — byte-identical baseline", icon="🔁")
        st.checkbox("Auto-loop sweep", key="sb_loop")

        st.markdown('<div class="vb-side-h">ENVIRONMENT</div>', unsafe_allow_html=True)
        st.slider("Aisle lighting %", 20, 100, step=5, key="sb_light",
                  help="Poor lighting opens the swapped-seal hazard window (S02) and raises escalations.")

        st.markdown('<div class="vb-side-h">INJECT SCENARIO EVENTS</div>', unsafe_allow_html=True)
        s = st.session_state.sim
        if st.button("🧍 Person enters aisle", use_container_width=True, key="inj_person"):
            if s["person"] is None:
                spawn_person(s, "operator injection")
                s["injected"] = True
                st.toast("Human in aisle — SAFE STOP", icon="🧍")
            else:
                st.toast("Person already in aisle", icon="🧍")
        if st.button("🤖 Force grasp-slip (S03)", use_container_width=True, key="inj_slip"):
            if s["cur"] < 40:
                s["inj"]["slip"] = True; s["injected"] = True
                st.toast("Next grasp will slip — watch the verifier catch the false success log", icon="🤖")
            else:
                st.toast("Sweep complete — restart to inject", icon="ℹ️")
        if st.button("🔁 Swap next seal (S02)", use_container_width=True, key="inj_swap"):
            if s["cur"] < 40:
                s["inj"]["swap"] = True; s["injected"] = True
                st.toast("Next seal will mismatch enrolment — dual-control escalation incoming", icon="🔁")
            else:
                st.toast("Sweep complete — restart to inject", icon="ℹ️")
        if st.button("📡 RFID adapter outage (S10)", use_container_width=True, key="inj_outage"):
            trigger_outage(s); s["injected"] = True
            st.toast("RFID circuit OPEN — vision fallback, graceful degradation", icon="📡")

        st.markdown('<div class="vb-side-h">SAFETY & INTEGRITY</div>', unsafe_allow_html=True)
        st.toggle("⛔ Kill switch — halt all actions", key="sb_kill")
        st.caption("Ledger tamper / restore drills live in the Audit Ledger tab; the 1000-test acceptance "
                   "battery lives in the Tamper Lab.")
        st.markdown('<div class="vb-side-h">COMPLIANCE</div>', unsafe_allow_html=True)
        st.markdown(chip("physical security", AMBER) + " " + chip("biometric consent", MAGENTA)
                    + " " + chip("dual control", CYAN), unsafe_allow_html=True)
        st.caption("Seed 42 · deterministic replay · event-log hash stable across clean restarts. "
                   "No API key. No external services.")

    if hasattr(st, "fragment"):
        st.fragment(render_dynamic, run_every=0.4)()
    else:
        render_dynamic()
        time.sleep(0.35)
        st.rerun()

if __name__ == "__main__":
    main()