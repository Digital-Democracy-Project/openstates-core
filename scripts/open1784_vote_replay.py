#!/usr/bin/env python
"""OPEN-1784 rung 2: replay the vote importer, OLD rule against NEW rule, on the same snapshot and the same emitted JSON.

The importer change under test is openstates-core #361 (merge commit 19e0dc1c): a seen bill's stored vote events are
deleted only for the chambers the run emitted at least one vote event for. OLD = the first parent of that merge
(d928eaab), NEW = the merge. Nothing here reads or writes production: every snapshot is SYNTHETIC, built from shape
parameters (bills, chambers, events, keyed or unkeyed, voters per event) sized from the vote-count baseline, never from
rows of a real database. `--voters-scale` and the `SCENARIOS` table are the knobs; a real dump on the Mac's own database
could be replayed by writing a `seed` that reads it (not built; see docs in the PR).

    python3 scripts/open1784_vote_replay.py run --old-core DIR --new-core DIR --out OUT [--mutant-core DIR]
        [--scenarios a,b] [--voters-scale 1.0] [--baseline-script vote-count-baseline.py] [--project NAME]

DIR is a core checkout (`git worktree add ../core-old <first parent>`, `... ../core-new 19e0dc1c`). The driver (stdlib
only, Python 3.9+) needs the TEST Docker VM: it REFUSES unless `docker context show` and `docker info` both say
`colima-test` (`unset DOCKER_HOST; export DOCKER_CONTEXT=colima-test`; `eval "$(deployment/scripts/colima-test.sh env)"`
alone leaves the context named `default`). It starts its own compose project (a throwaway postgis with its data in tmpfs,
a runner container; no published ports), copies the two cores in, runs the scenarios inside the runner, optionally runs
Research Questions' vote-count-baseline.py on every database (docker exec, read-only), and removes everything at the end.

PASS rule (per scenario, `compare`): identical report counters (insert/update/noop and the ids of updated/unchanged
rows); NEW never deletes a row OLD kept (`new_deleted` is a subset of `old_deleted`); every row OLD deleted and NEW kept is a stored event of a chamber the run did not emit for that bill and
is untouched; every other row (ids, keys, updated_at, counts, person votes, sources) is equal; NEW's warnings are OLD's
plus exactly the `vote_events_fewer_than_stored` lines an independent oracle computes from snapshot and emission. A
scenario declares `expect`: "same" (no row may differ) or "survivors" (some may, and must). Complete-emit scenarios
therefore have to produce identical dumps.
"""
import argparse
import collections
import json
import os
import subprocess
import sys
import tempfile
import time
import uuid

NS = uuid.UUID("a1784a17-84a1-4784-a178-4a1784a17840")
SEED_TS = "2020-01-01T00:00:00+00:00"
WARN = "vote_events_fewer_than_stored"
DB_USER = "replay"
DB_PASS = "replay"  # a throwaway database in tmpfs inside a compose project that publishes no port


def stable_id(kind, *parts):
    return "ocd-%s/%s" % (kind, uuid.uuid5(NS, "|".join(str(p) for p in parts)))


# ---------------------------------------------------------------------------------------------------------------------
# Scenarios: pure python, no Django. An event spec is a dict; a scenario is stored specs + emitted specs.
# ---------------------------------------------------------------------------------------------------------------------
def mk(
    bill,
    chamber,
    n,
    style,
    voters,
    state="xx",
    votes_variant=0,
    motion=None,
    date="2026-02-10",
):
    """One event spec. style: dedupe (a dedupe_key), identifier (an identifier, no key) or motion (neither: the
    importer matches by motion text, date and chamber)."""
    key = "%s-%s-%d-%s-%d" % (state, "s", bill, chamber, n)
    e = {
        "bill": bill,
        "chamber": chamber,
        "n": n,
        "style": style,
        "identifier": "%s%dV%d" % (chamber[0].upper(), bill, n)
        if style == "identifier"
        else "",
        "dedupe_key": key if style == "dedupe" else None,
        "motion": motion or "Passage of bill %d (%s vote %d)" % (bill, chamber, n),
        "date": date,
        "result": "pass",
        "voters": voters,
        "variant": votes_variant,
        "source": "https://example.invalid/%s/%d/%d" % (chamber, bill, n),
    }
    return e


def votes_of(e):
    """(option, name) pairs of an event: yes for most, no for every third voter; variant shifts who votes no."""
    return [
        (
            "yes" if (i + e["variant"]) % 3 else "no",
            "%s-Member %03d" % (e["chamber"][0].upper(), i),
        )
        for i in range(e["voters"])
    ]


def spread(n_events, bills):
    """n_events spread over bills round-robin: [(bill, k)] with k the event number within the bill."""
    per = collections.Counter()
    out = []
    for i in range(n_events):
        b = bills[i % len(bills)]
        per[b] += 1
        out.append((b, per[b]))
    return out


def events(bills, n_events, chamber, style, voters, state, **kw):
    return [
        mk(b, chamber, k, style, voters, state, **kw)
        for b, k in spread(n_events, bills)
    ]


def sc_voters(n, scale):
    return max(1, int(round(n * scale)))


def _edit(
    emit,
    state_bills_multi,
    n_vote,
    n_remove,
    n_new_bills,
    chamber_new,
    style,
    voters,
    state,
):
    """Complete-run edits that stay inside emitted chambers: some voter lists changed (person-vote replacement), some
    events dropped (only from bills with 2+ events of that chamber, so the chamber is still emitted), some new events."""
    emit = [dict(e) for e in emit]
    by = collections.defaultdict(list)
    for i, e in enumerate(emit):
        by[(e["bill"], e["chamber"])].append(i)
    for i in range(0, min(len(emit), n_vote * 7), 7):
        emit[i]["variant"] = 1
    multi = [ix for ix in by.values() if len(ix) >= 2]
    drop = set(ix[-1] for ix in multi[:n_remove])
    emit = [e for i, e in enumerate(emit) if i not in drop]
    top = max(e["bill"] for e in emit)
    for j in range(n_new_bills):
        emit.append(
            mk(
                top - j,
                chamber_new,
                90 + j,
                style,
                voters,
                state,
                motion="New roll call %d" % j,
            )
        )
    return emit


def build(name, scale=1.0, tn_scale=0.1):
    """-> dict(name, state, session, n_bills, stored, emit, expect, note)."""
    s = lambda n: sc_voters(n, scale)  # noqa: E731
    if name.startswith("mn-"):
        state, session, n_bills = "mn", "2025-2026", 200
        nonres, res = list(range(0, 143)), list(range(143, 187))
        # stored before call 1: House 465 keyed on the 143 non-resolution bills; Senate 243 UNKEYED: 199 on those
        # same 143 bills, 44 on resolutions (the 44 left after the loss); real voters per event: House 133, Senate 65
        house = events(nonres, 465, "lower", "dedupe", s(133), state)
        senate = events(nonres, 199, "upper", "motion", s(65), state) + events(
            res, 44, "upper", "motion", s(65), state
        )
        stored = house + senate
        if name == "mn-call1":
            return dict(
                name=name,
                state=state,
                session=session,
                n_bills=n_bills,
                stored=stored,
                emit=list(house),
                expect="survivors",
                note="call 1: bills narrowed to resolutions, House votes for the whole session; Senate of the "
                "143 non-resolution bills is stored but not emitted",
            )
        if name == "mn-complete":
            emit = _edit(stored, None, 6, 4, 4, "lower", "dedupe", s(133), state)
            # three Senate unkeyed events get a new motion text (rekey inside an emitted chamber)
            k = 0
            for e in emit:
                if e["chamber"] == "upper" and e["n"] == 1 and k < 3:
                    e["motion"] = e["motion"] + " (amended)"
                    k += 1
            return dict(
                name=name,
                state=state,
                session=session,
                n_bills=n_bills,
                stored=stored,
                emit=emit,
                expect="same",
                note="complete run, both chambers, with voter changes, drops, new events, rekeys",
            )
        if name == "mn-rekey-unkeyed-to-keyed":
            # the named case: old UNKEYED Senate events (243) replaced by KEYED events in the same chamber; 20 bills'
            # second event is not re-emitted (lost under the old rule too; the new rule only adds the warning)
            sen = events(nonres, 199, "upper", "dedupe", s(65), state) + events(
                res, 44, "upper", "dedupe", s(65), state
            )
            by = collections.defaultdict(list)
            for i, e in enumerate(sen):
                by[e["bill"]].append(i)
            drop = set(ix[-1] for ix in list(by.values()) if len(ix) >= 2)
            drop = set(sorted(drop)[:20])
            sen = [e for i, e in enumerate(sen) if i not in drop]
            return dict(
                name=name,
                state=state,
                session=session,
                n_bills=n_bills,
                stored=stored,
                emit=house + sen,
                expect="same",
                note="unkeyed-old vs keyed-new in the same chamber: rows as the old rule; the new rule only "
                "adds the warning for the 20 bills that came back with fewer events",
            )
    if name.startswith("ut-"):
        state, session, n_bills = "ut", "2026", 1000
        bills = list(range(n_bills))
        lower = events(bills, 827, "lower", "identifier", s(75), state)
        upper = events(bills, 1080, "upper", "identifier", s(29), state)
        stored = lower + upper
        if name == "ut-complete":
            emit = _edit(stored, None, 10, 5, 5, "upper", "identifier", s(29), state)
            return dict(
                name=name,
                state=state,
                session=session,
                n_bills=n_bills,
                stored=stored,
                emit=emit,
                expect="same",
                note="complete run, identifier-keyed events (no dedupe_key)",
            )
        if name == "ut-skip-one-vote":
            # bill 0 has two upper events; one vote page is skipped but the other upper event is emitted
            emit = [
                e
                for e in stored
                if not (e["bill"] == 0 and e["chamber"] == "upper" and e["n"] == 2)
            ]
            return dict(
                name=name,
                state=state,
                session=session,
                n_bills=n_bills,
                stored=stored,
                emit=emit,
                expect="same",
                note="one vote skipped, its chamber still emitted for the bill: as old, plus "
                "the new warning",
            )
        if name == "ut-skip-chamber":
            # bill 100 has one lower and exactly one upper event; the upper one is skipped, the lower one emitted
            target = 100
            emit = [
                e
                for e in stored
                if not (e["bill"] == target and e["chamber"] == "upper")
            ]
            return dict(
                name=name,
                state=state,
                session=session,
                n_bills=n_bills,
                stored=stored,
                emit=emit,
                expect="survivors",
                note="the only upper vote of a bill skipped, lower still emitted: the "
                "chamber is not emitted at all, so the new rule keeps it",
            )
    if name.startswith("md-"):
        state, session, n_bills = "md", "2026", 600
        bills = list(range(n_bills))
        lower = events(bills, 1464, "lower", "dedupe", s(141), state)
        upper = events(bills, 1235, "upper", "dedupe", s(47), state)
        stored = lower + upper
        if name == "md-complete":
            return dict(
                name=name,
                state=state,
                session=session,
                n_bills=n_bills,
                stored=stored,
                emit=_edit(stored, None, 8, 4, 4, "lower", "dedupe", s(141), state),
                expect="same",
                note="bills.py and votes.py both run: both chambers emitted",
            )
        if name == "md-bills-only":
            return dict(
                name=name,
                state=state,
                session=session,
                n_bills=n_bills,
                stored=stored,
                emit=list(upper),
                expect="survivors",
                note="only bills.py ran: it emits the Senate votes; House kept",
            )
        if name == "md-votes-only":
            return dict(
                name=name,
                state=state,
                session=session,
                n_bills=n_bills,
                stored=stored,
                emit=list(lower),
                expect="survivors",
                note="only votes.py ran: it emits the House votes; Senate kept",
            )
    if name.startswith("tn-"):
        state, session, n_bills = "tn", "114", 800
        bills = list(range(n_bills))
        lo, up = max(2, int(8787 * tn_scale)), max(2, int(6500 * tn_scale))
        lower = events(bills, lo, "lower", "motion", s(55), state)
        upper = events(bills, up, "upper", "motion", s(25), state)
        stored = lower + upper
        if name == "tn-complete":
            return dict(
                name=name,
                state=state,
                session=session,
                n_bills=n_bills,
                stored=stored,
                emit=_edit(stored, None, 6, 4, 4, "lower", "motion", s(55), state),
                expect="same",
                note="unkeyed (motion text + date + chamber) complete run, at tn_scale of the real size",
            )
        if name == "tn-chamber-absent":
            absent = set(range(0, 60))  # the upper panel is absent for 60 bills
            emit = [
                e
                for e in stored
                if not (e["chamber"] == "upper" and e["bill"] in absent)
            ]
            return dict(
                name=name,
                state=state,
                session=session,
                n_bills=n_bills,
                stored=stored,
                emit=emit,
                expect="survivors",
                note="one chamber's vote panel absent for 60 bills",
            )
    if name == "pv-replace":
        state, session, n_bills = "xx", "2026", 30
        bills = list(range(n_bills))
        stored = events(bills, 60, "lower", "dedupe", 80, state) + events(
            bills, 60, "upper", "dedupe", 40, state
        )
        emit = [dict(e, variant=2) for e in stored]
        return dict(
            name=name,
            state=state,
            session=session,
            n_bills=n_bills,
            stored=stored,
            emit=emit,
            expect="same",
            note="every event re-emitted with different voters: person votes replaced",
        )
    raise SystemExit("unknown scenario %r" % name)


SCENARIOS = [
    "mn-call1",
    "mn-complete",
    "mn-rekey-unkeyed-to-keyed",
    "ut-complete",
    "ut-skip-one-vote",
    "ut-skip-chamber",
    "md-complete",
    "md-bills-only",
    "md-votes-only",
    "pv-replace",
    "tn-complete",
    "tn-chamber-absent",
]


# ---------------------------------------------------------------------------------------------------------------------
# Canonical comparison: pure python.
# ---------------------------------------------------------------------------------------------------------------------
def canonicalize(dump, snap):
    """Row key -> record. A row that was in the snapshot keeps its id; a new row gets a key from its natural key (its id
    is random). updated_at becomes SEED (untouched) or TOUCHED; the person votes are reduced to their sorted list."""
    out = {}
    # rows new to the snapshot are visited in a content order, so two rows with the same natural key get their
    # "#2" suffix in the same order whatever order the database returned them in
    items = sorted(
        dump["events"].items(),
        key=lambda kv: (
            kv[0] in snap["events"],
            json.dumps(
                {f: v for f, v in kv[1].items() if f != "updated_at"}, sort_keys=True
            ),
            kv[0] if kv[0] in snap["events"] else "",
        ),
    )
    for id_, rec in items:
        r = dict(rec)
        if id_ in snap["events"]:
            key = id_
            r["updated_at"] = (
                "SEED"
                if rec["updated_at"] == snap["events"][id_]["updated_at"]
                else "TOUCHED"
            )
        else:
            natural = (
                rec["dedupe_key"]
                or rec["identifier"]
                or "%s|%s" % (rec["motion_text"], rec["start_date"])
            )
            key = "NEW|%s|%s|%s" % (rec["bill_id"], rec["chamber"], natural)
            n = 2
            base = key
            while key in out:
                key = "%s#%d" % (base, n)
                n += 1
            r["updated_at"] = "NEW"
        r["counts"] = sorted(map(list, r["counts"]))
        r["votes"] = sorted(map(list, r["votes"]))
        r["sources"] = sorted(map(list, r["sources"]))
        out[key] = r
    return out


def oracle_warnings(snap, emitted):
    """The warning lines the NEW rule must print, from the snapshot and the emission alone. emitted:
    {bill_id: {chamber: n_events}}."""
    stored = collections.defaultdict(lambda: collections.Counter())
    for rec in snap["events"].values():
        stored[rec["bill_id"]][rec["chamber"]] += 1
    lines = []
    for bill_id, ch in emitted.items():
        parts = []
        for chamber, n_stored in stored.get(bill_id, {}).items():
            n_emit = ch.get(chamber, 0)
            if n_emit < n_stored:
                parts.append("%s:%d/%d" % (chamber, n_stored, n_emit))
        if parts:
            lines.append(
                "%s bill=%s chambers=%s" % (WARN, bill_id, ",".join(sorted(parts)))
            )
    return sorted(lines)


def compare(snap, emitted, old, new, expect):
    """-> dict(ok, fails, facts). old/new: {"dump", "report", "warnings"}."""
    fails = []
    co, cn = canonicalize(old["dump"], snap), canonicalize(new["dump"], snap)
    snap_ids = set(snap["events"])
    old_deleted = snap_ids - set(old["dump"]["events"])
    new_deleted = snap_ids - set(new["dump"]["events"])
    if old["report"] != new["report"]:
        fails.append(
            "report counters differ: old %s new %s"
            % (_short(old["report"]), _short(new["report"]))
        )
    more = new_deleted - old_deleted
    if more:
        fails.append(
            "NEW deleted %d row(s) OLD kept, e.g. %s" % (len(more), sorted(more)[:3])
        )
    extra = old_deleted - new_deleted
    # exactly the rows of a (bill, chamber) the run emitted nothing for, in a bill it saw, are kept: OLD deletes every
    # stored row of a seen bill that was not re-emitted, so those are OLD's deletions in an unemitted chamber
    must_keep = {
        i
        for i in old_deleted
        if snap["events"][i]["bill_id"] in emitted
        and not emitted[snap["events"][i]["bill_id"]].get(
            snap["events"][i]["chamber"], 0
        )
    }
    if extra != must_keep:
        fails.append(
            "NEW kept the wrong rows of the chambers the run did not emit: missing %d (e.g. %s), unexpected %d"
            % (
                len(must_keep - extra),
                sorted(must_keep - extra)[:3],
                len(extra - must_keep),
            )
        )
    for id_ in sorted(extra):
        rec = snap["events"][id_]
        if emitted.get(rec["bill_id"], {}).get(rec["chamber"], 0):
            fails.append(
                "NEW kept %s although the run emitted its chamber (%s) for the bill"
                % (id_, rec["chamber"])
            )
    only_old = set(co) - set(cn)
    if only_old:
        fails.append(
            "%d row(s) only in OLD's dump, e.g. %s"
            % (len(only_old), sorted(only_old)[:3])
        )
    only_new = set(cn) - set(co)
    if only_new - extra:
        fails.append(
            "%d row(s) only in NEW's dump that are not kept stored rows, e.g. %s"
            % (len(only_new - extra), sorted(only_new - extra)[:3])
        )
    for key in sorted(set(co) & set(cn)):
        if co[key] != cn[key]:
            fails.append(
                "row %s differs: %s"
                % (key, [f for f in co[key] if co[key][f] != cn[key][f]])
            )
    for id_ in extra:
        if id_ in cn and cn[id_]["updated_at"] != "SEED":
            fails.append("kept row %s was touched" % id_)
        elif id_ in cn:
            kept = dict(snap["events"][id_], updated_at="SEED")
            kept["counts"], kept["votes"], kept["sources"] = (
                sorted(map(list, kept[k])) for k in ("counts", "votes", "sources")
            )
            if kept != cn[id_]:
                fails.append("kept row %s is not the stored row" % id_)
    expect_lines = sorted(old["warnings"] + oracle_warnings(snap, emitted))
    if sorted(new["warnings"]) != expect_lines:
        gone = collections.Counter(expect_lines) - collections.Counter(new["warnings"])
        added = collections.Counter(new["warnings"]) - collections.Counter(expect_lines)
        fails.append(
            "warnings differ from old + oracle: missing %d (e.g. %s), unexpected %d (e.g. %s)"
            % (sum(gone.values()), list(gone)[:1], sum(added.values()), list(added)[:1])
        )
    if any(WARN in w for w in old["warnings"]):
        fails.append(
            "OLD printed the new warning: the old checkout is not the old importer"
        )
    if expect == "same" and extra:
        fails.append(
            "UNEXPECTED difference: NEW kept %d row(s) OLD deleted in a scenario that must be identical"
            % len(extra)
        )
    if expect == "survivors" and not extra:
        fails.append(
            "scenario did not exercise the new rule: NEW kept nothing OLD deleted"
        )
    snap_c = {i: {k: v for k, v in r.items()} for i, r in snap["events"].items()}
    facts = {
        "old_deleted": len(old_deleted),
        "new_deleted": len(new_deleted),
        "kept_by_new": len(extra),
        "updated_rows": sum(1 for k, r in cn.items() if r["updated_at"] == "TOUCHED"),
        "inserted_rows": sum(1 for k in cn if k.startswith("NEW|")),
        "person_votes_changed": sum(
            1
            for k, r in cn.items()
            if k in snap_c and sorted(map(list, snap_c[k]["votes"])) != r["votes"]
        ),
        "new_warning_lines": len([w for w in new["warnings"] if WARN in w]),
        "rows_identical": not extra and not fails,
    }
    return {"ok": not fails, "fails": fails, "facts": facts}


def _short(report):
    return {k: v for k, v in report.items() if not isinstance(v, list)}


# ---------------------------------------------------------------------------------------------------------------------
# Django side: seed, emit, import, dump. Everything imports Django lazily so the driver stays stdlib only.
# ---------------------------------------------------------------------------------------------------------------------
def jurisdiction_id(state):
    return "ocd-jurisdiction/country:us/state:%s/government" % state


def seed(spec):
    """Create the snapshot rows for a scenario spec in the current database (no row from any real database)."""
    from openstates.data.models import (
        Bill,
        Division,
        Jurisdiction,
        LegislativeSession,
        Organization,
        PersonVote,
        VoteCount,
        VoteEvent,
        VoteSource,
    )

    state = spec["state"]
    div = Division.objects.create(
        id="ocd-division/country:us/state:%s" % state, name=state.upper()
    )
    j = Jurisdiction.objects.create(
        id=jurisdiction_id(state), division=div, name=state.upper()
    )
    session = LegislativeSession.objects.create(
        jurisdiction=j, name=spec["session"], identifier=spec["session"]
    )
    orgs = {
        c: Organization.objects.create(name=c, classification=c, jurisdiction=j)
        for c in ("lower", "upper")
    }
    Bill.objects.bulk_create(
        [
            Bill(
                id=bill_id(state, i),
                identifier=bill_identifier(i),
                legislative_session=session,
                from_organization=orgs[bill_chamber(i)],
            )
            for i in range(spec["n_bills"])
        ]
    )
    evs, counts, pvs, srcs = [], [], [], []
    for e in spec["stored"]:
        eid = event_id(state, e)
        evs.append(
            VoteEvent(
                id=eid,
                identifier=e["identifier"],
                motion_text=e["motion"],
                motion_classification=["passage:bill"],
                start_date=e["date"],
                result=e["result"],
                organization=orgs[e["chamber"]],
                legislative_session=session,
                bill_id=bill_id(state, e["bill"]),
                dedupe_key=e["dedupe_key"],
            )
        )
        v = votes_of(e)
        for opt in ("yes", "no"):
            counts.append(
                VoteCount(
                    vote_event_id=eid,
                    option=opt,
                    value=sum(1 for o, _ in v if o == opt),
                )
            )
        pvs.extend(PersonVote(vote_event_id=eid, option=o, voter_name=n) for o, n in v)
        srcs.append(VoteSource(vote_event_id=eid, url=e["source"]))
    VoteEvent.objects.bulk_create(evs, batch_size=1000)
    VoteCount.objects.bulk_create(counts, batch_size=2000)
    PersonVote.objects.bulk_create(pvs, batch_size=5000)
    VoteSource.objects.bulk_create(srcs, batch_size=2000)
    VoteEvent.objects.update(created_at=SEED_TS, updated_at=SEED_TS)


def bill_identifier(i):
    return ("HF %d" if bill_chamber(i) == "lower" else "SF %d") % i


def bill_chamber(i):
    return "lower" if i % 2 == 0 else "upper"


def bill_id(state, i):
    return stable_id("bill", state, i)


def event_id(state, e):
    return stable_id(
        "vote", state, e["bill"], e["chamber"], e["n"], e["style"], e["motion"]
    )


def emit_json(spec):
    """The scraper-side JSON of the emitted events (what the importer reads), as dicts."""
    from openstates.scrape import VoteEvent as ScrapeVoteEvent

    out = []
    for e in spec["emit"]:
        ev = ScrapeVoteEvent(
            legislative_session=spec["session"],
            start_date=e["date"],
            classification="passage:bill",
            result=e["result"],
            motion_text=e["motion"],
            bill=bill_identifier(e["bill"]),
            bill_chamber=bill_chamber(e["bill"]),
            chamber=e["chamber"],
            identifier=e["identifier"],
        )
        if e["dedupe_key"]:
            ev.dedupe_key = e["dedupe_key"]
        v = votes_of(e)
        for o, n in v:
            ev.vote(o, n)
        for opt in ("yes", "no"):
            ev.set_count(opt, sum(1 for o, _ in v if o == opt))
        ev.add_source(e["source"])
        out.append(ev.as_dict())
    return out


def emitted_counts(spec):
    out = collections.defaultdict(dict)
    for e in spec["emit"]:
        b = bill_id(spec["state"], e["bill"])
        out[b][e["chamber"]] = out[b].get(e["chamber"], 0) + 1
    return {b: dict(c) for b, c in out.items()}


def dump_db():
    from openstates.data.models import PersonVote, VoteCount, VoteEvent, VoteSource

    events = {}
    for v in VoteEvent.objects.order_by("id").values(
        "id",
        "bill_id",
        "organization__classification",
        "identifier",
        "dedupe_key",
        "motion_text",
        "start_date",
        "result",
        "motion_classification",
        "order",
        "updated_at",
        "legislative_session__identifier",
    ):
        events[v["id"]] = {
            "bill_id": v["bill_id"],
            "chamber": v["organization__classification"],
            "identifier": v["identifier"],
            "dedupe_key": v["dedupe_key"],
            "motion_text": v["motion_text"],
            "start_date": v["start_date"],
            "result": v["result"],
            "classification": v["motion_classification"],
            "order": v["order"],
            "session": v["legislative_session__identifier"],
            "updated_at": v["updated_at"].isoformat(),
            "counts": [],
            "votes": [],
            "sources": [],
        }
    for eid, opt, val in VoteCount.objects.values_list(
        "vote_event_id", "option", "value"
    ).iterator():
        events[eid]["counts"].append([opt, val])
    for eid, opt, name, voter, note in PersonVote.objects.values_list(
        "vote_event_id", "option", "voter_name", "voter_id", "note"
    ).iterator():
        events[eid]["votes"].append([opt, name, voter, note])
    for eid, url, note in VoteSource.objects.values_list(
        "vote_event_id", "url", "note"
    ).iterator():
        events[eid]["sources"].append([url, note])
    return {"events": events}


def run_import(importer_cls, state, emitted_events):
    """Run an importer class over the emitted events with postimport: -> (report, warning lines)."""
    import logging
    from openstates.importers import BillImporter

    lines = []

    class Capture(logging.Handler):
        def emit(self, record):
            if record.levelno >= logging.WARNING:
                lines.append(record.getMessage())

    log = logging.getLogger("openstates")
    handler = Capture()
    log.addHandler(handler)
    try:
        res = importer_cls(
            jurisdiction_id(state), BillImporter(jurisdiction_id(state))
        ).import_data(emitted_events)
    finally:
        log.removeHandler(handler)
    r = res["vote_event"]
    report = {
        "insert": r["insert"],
        "update": r["update"],
        "noop": r["noop"],
        "update_ids": sorted(r["records"]["update"]),
        "noop_ids": sorted(r["records"]["noop"]),
        "insert_ids": len(r["records"]["insert"]),
    }
    return report, lines


def worker_env(core_root, db):
    env = dict(os.environ)
    env["PYTHONPATH"] = core_root
    env["DJANGO_SETTINGS_MODULE"] = "openstates.test_settings"
    env["OVERRIDE_DATABASE_URL"] = "postgres://%s:%s@%s/%s" % (
        DB_USER,
        DB_PASS,
        os.environ.get("REPLAY_PGHOST", "db"),
        db,
    )
    return env


def sql_admin(statements):
    import psycopg2

    for attempt in range(
        40
    ):  # the image's entrypoint restarts the server once after its first start
        try:
            conn = psycopg2.connect(
                host=os.environ.get("REPLAY_PGHOST", "db"),
                user=DB_USER,
                password=DB_PASS,
                dbname="postgres",
            )
            break
        except psycopg2.OperationalError:
            if attempt == 39:
                raise
            time.sleep(2)
    conn.autocommit = True
    with conn.cursor() as cur:
        for s in statements:
            cur.execute(s)
    conn.close()


def sub(args, core_root, db):
    r = subprocess.run(
        [sys.executable, os.path.abspath(__file__), "worker"] + args,
        env=worker_env(core_root, db),
        capture_output=True,
        text=True,
    )
    if r.returncode != 0:
        raise SystemExit(
            "worker %s failed:\n%s\n%s" % (args[:2], r.stdout[-2000:], r.stderr[-4000:])
        )
    return r.stdout


def worker_main(argv):
    """In-container entry: `worker seed|run|all ...` (Django is set up here, once per process)."""
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["seed", "run", "migrate", "all"])
    ap.add_argument("--scenario")
    ap.add_argument("--work", default="/tmp/replay/out")
    ap.add_argument("--old")
    ap.add_argument("--new")
    ap.add_argument("--mutant")
    ap.add_argument("--voters-scale", type=float, default=1.0)
    ap.add_argument("--tn-scale", type=float, default=0.1)
    ap.add_argument("--scenarios")
    ap.add_argument("--importer")
    a = ap.parse_args(argv)
    if a.cmd == "all":
        return worker_all(a)
    import django

    django.setup()
    if a.cmd == "migrate":
        from django.core.management import call_command

        call_command("migrate", verbosity=0)
        return 0
    from openstates.importers import VoteEventImporter

    spec = build(a.scenario, a.voters_scale, a.tn_scale)
    if a.cmd == "seed":
        t = time.time()
        seed(spec)
        snap = dump_db()
        d = os.path.join(a.work, a.scenario)
        os.makedirs(d, exist_ok=True)
        json.dump(snap, open(os.path.join(d, "snap.json"), "w"))
        json.dump(emit_json(spec), open(os.path.join(d, "emit.json"), "w"))
        json.dump(
            {
                "emitted": emitted_counts(spec),
                "expect": spec["expect"],
                "note": spec["note"],
                "stored_events": len(spec["stored"]),
                "emitted_events": len(spec["emit"]),
                "seed_seconds": round(time.time() - t, 1),
            },
            open(os.path.join(d, "meta.json"), "w"),
        )
        return 0
    # run
    d = os.path.join(a.work, a.scenario)
    emitted = json.load(open(os.path.join(d, "emit.json")))
    t = time.time()
    report, lines = run_import(VoteEventImporter, spec["state"], emitted)
    dump = dump_db()
    json.dump(
        {
            "report": report,
            "warnings": lines,
            "dump": dump,
            "seconds": round(time.time() - t, 1),
        },
        open(os.path.join(d, "run-%s.json" % a.importer), "w"),
    )
    return 0


def worker_all(a):
    names = a.scenarios.split(",") if a.scenarios else SCENARIOS
    roots = {"old": a.old, "new": a.new}
    if a.mutant:
        roots["mutant"] = a.mutant
    sql_admin(["DROP DATABASE IF EXISTS tpl_schema", "CREATE DATABASE tpl_schema"])
    sub(["migrate"], a.new, "tpl_schema")
    common = [
        "--work",
        a.work,
        "--voters-scale",
        str(a.voters_scale),
        "--tn-scale",
        str(a.tn_scale),
    ]
    summary = {}
    for name in names:
        t0 = time.time()
        sql_admin(
            [
                "DROP DATABASE IF EXISTS snap_%s" % _db(name),
                "CREATE DATABASE snap_%s TEMPLATE tpl_schema" % _db(name),
            ]
        )
        sub(["seed", "--scenario", name] + common, a.new, "snap_" + _db(name))
        d = os.path.join(a.work, name)
        snap = json.load(open(os.path.join(d, "snap.json")))
        meta = json.load(open(os.path.join(d, "meta.json")))
        runs = {}
        for imp, root in roots.items():
            db = "run_%s_%s" % (_db(name), imp)
            sql_admin(
                [
                    "DROP DATABASE IF EXISTS %s" % db,
                    "CREATE DATABASE %s TEMPLATE snap_%s" % (db, _db(name)),
                ]
            )
            sub(["run", "--scenario", name, "--importer", imp] + common, root, db)
            runs[imp] = json.load(open(os.path.join(d, "run-%s.json" % imp)))
        verdicts = {
            "old_vs_new": compare(
                snap, meta["emitted"], runs["old"], runs["new"], meta["expect"]
            )
        }
        if "mutant" in runs:
            verdicts["old_vs_mutant"] = compare(
                snap, meta["emitted"], runs["old"], runs["mutant"], meta["expect"]
            )
        out = {
            "scenario": name,
            "note": meta["note"],
            "expect": meta["expect"],
            "stored_events": meta["stored_events"],
            "emitted_events": meta["emitted_events"],
            "snapshot_rows": len(snap["events"]),
            "seconds": {
                "seed": meta["seed_seconds"],
                **{k: v["seconds"] for k, v in runs.items()},
                "total": round(time.time() - t0, 1),
            },
            "report": {k: _short(v["report"]) for k, v in runs.items()},
            "new_warning_lines": len([w for w in runs["new"]["warnings"] if WARN in w]),
            "old_warning_lines": len(runs["old"]["warnings"]),
            "verdicts": verdicts,
        }
        json.dump(out, open(os.path.join(d, "result.json"), "w"), indent=1)
        summary[name] = out
        print(
            "%s: old_vs_new %s %s (%.0fs)"
            % (
                name,
                "PASS" if verdicts["old_vs_new"]["ok"] else "FAIL",
                verdicts["old_vs_new"]["facts"],
                out["seconds"]["total"],
            ),
            flush=True,
        )
        for f in verdicts["old_vs_new"]["fails"][:5]:
            print("   -", f, flush=True)
        if "old_vs_mutant" in verdicts:
            print(
                "   mutant: %s"
                % (
                    "FAIL (caught)"
                    if not verdicts["old_vs_mutant"]["ok"]
                    else "PASS (NOT caught)"
                ),
                flush=True,
            )
    json.dump(summary, open(os.path.join(a.work, "summary.json"), "w"), indent=1)
    return 0


def _db(name):
    return name.replace("-", "_")


# ---------------------------------------------------------------------------------------------------------------------
# Driver: the throwaway stack on the TEST VM. Host side, stdlib only.
# ---------------------------------------------------------------------------------------------------------------------
def docker(*args, check=True, capture=True, input_=None):
    r = subprocess.run(
        ["docker"] + list(args), capture_output=capture, text=True, input=input_
    )
    if check and r.returncode != 0:
        raise SystemExit(
            "docker %s failed: %s" % (" ".join(args[:3]), (r.stderr or "")[-1500:])
        )
    return r


def require_test_vm():
    """Refuse unless docker context AND the daemon are the test VM (HOUSE-RULES rule 20)."""
    ctx = docker("context", "show").stdout.strip()
    name = docker("info", "--format", "{{.Name}}", check=False).stdout.strip()
    if ctx != "colima-test" or name != "colima-test":
        raise SystemExit(
            "REFUSING: docker context is %r and the daemon is %r, both must be 'colima-test'. Run: unset DOCKER_HOST; "
            'export DOCKER_CONTEXT=colima-test (after eval "$(deployment/scripts/colima-test.sh env)" the context '
            "still reads 'default'). Nothing was started." % (ctx, name)
        )
    return ctx, name


COMPOSE = """name: {project}
services:
  db:
    image: {pg_image}
    environment: {{POSTGRES_USER: {user}, POSTGRES_PASSWORD: {pw}, POSTGRES_DB: postgres}}
    command: ["postgres", "-c", "fsync=off", "-c", "synchronous_commit=off", "-c", "full_page_writes=off", "-c", "max_connections=60"]
    tmpfs: [/var/lib/postgresql/data]
    healthcheck: {{test: ["CMD-SHELL", "pg_isready -U {user}"], interval: 2s, timeout: 3s, retries: 30}}
  runner:
    image: {image}
    entrypoint: ["sleep", "infinity"]
    environment: {{REPLAY_PGHOST: db}}
    depends_on: {{db: {{condition: service_healthy}}}}
"""


def driver_main(argv):
    ap = argparse.ArgumentParser(prog="open1784_vote_replay.py run")
    ap.add_argument("--old-core", required=True)
    ap.add_argument("--new-core", required=True)
    ap.add_argument("--mutant-core")
    ap.add_argument("--out", required=True)
    ap.add_argument("--scenarios")
    ap.add_argument("--voters-scale", type=float, default=1.0)
    ap.add_argument("--tn-scale", type=float, default=0.1)
    ap.add_argument(
        "--baseline-script",
        help="Research Questions' vote-count-baseline.py (read-only counter)",
    )
    ap.add_argument("--project", default="open1784-replay-%d" % os.getpid())
    ap.add_argument(
        "--image",
        default="350941939790.dkr.ecr.us-east-1.amazonaws.com/ddp-scrapers:v231",
        help="Python 3.13 + Django + psycopg2 + the core's dependencies (the documented v231 image)",
    )
    ap.add_argument("--pg-image", default="postgis/postgis:15-3.3")
    a = ap.parse_args(argv)
    ctx, vm = require_test_vm()
    print("docker context=%s daemon=%s" % (ctx, vm), flush=True)
    os.makedirs(a.out, exist_ok=True)
    t0 = time.time()
    names = a.scenarios.split(",") if a.scenarios else SCENARIOS
    summary = {}
    ok = True
    # ONE heavy job at a time: a stack per scenario, started, used and removed (containers, network, tmpfs data)
    # before the next one starts, so the test VM never holds more than one scenario's databases.
    for name in names:
        part = run_stack(a, name)
        if part is None:
            ok = False
            continue
        summary.update(part)
        ok = ok and all(v["verdicts"]["old_vs_new"]["ok"] for v in part.values())
    json.dump(summary, open(os.path.join(a.out, "summary.json"), "w"), indent=1)
    write_report(a.out, summary, time.time() - t0)
    return 0 if ok and summary else 1


def run_stack(a, name):
    cf = tempfile.NamedTemporaryFile("w", suffix=".yml", delete=False)
    cf.write(
        COMPOSE.format(
            project=a.project,
            pg_image=a.pg_image,
            image=a.image,
            user=DB_USER,
            pw=DB_PASS,
        )
    )
    cf.close()
    comp = ["compose", "-p", a.project, "-f", cf.name]
    try:
        docker(*comp, "up", "-d", "--wait", capture=True)
        runner = docker(*comp, "ps", "-q", "runner").stdout.strip()
        dbc = docker(*comp, "ps", "-q", "db").stdout.strip()
        docker("exec", runner, "mkdir", "-p", "/tmp/replay/out")
        docker("cp", os.path.abspath(__file__), "%s:/tmp/replay/replay.py" % runner)
        roots = [
            ("old", a.old_core, "/tmp/replay/core_old"),
            ("new", a.new_core, "/tmp/replay/core_new"),
        ]
        if a.mutant_core:
            roots.append(("mutant", a.mutant_core, "/tmp/replay/core_mutant"))
        for _, src, dst in roots:
            docker("exec", runner, "mkdir", "-p", dst)
            docker(
                "cp",
                os.path.join(src, "openstates"),
                "%s:%s/openstates" % (runner, dst),
            )
        cmd = [
            "exec",
            runner,
            "python",
            "/tmp/replay/replay.py",
            "worker",
            "all",
            "--old",
            "/tmp/replay/core_old",
            "--new",
            "/tmp/replay/core_new",
            "--voters-scale",
            str(a.voters_scale),
            "--tn-scale",
            str(a.tn_scale),
            "--scenarios",
            name,
        ]
        if a.mutant_core:
            cmd += ["--mutant", "/tmp/replay/core_mutant"]
        r = subprocess.run(["docker"] + cmd)
        docker("cp", "%s:/tmp/replay/out/%s" % (runner, name), a.out, check=False)
        res_path = os.path.join(a.out, name, "result.json")
        if r.returncode != 0 or not os.path.exists(res_path):
            print(
                "%s: worker failed (exit %s); stopping this scenario, no retry"
                % (name, r.returncode),
                flush=True,
            )
            return None
        part = {name: json.load(open(res_path))}
        if a.baseline_script:
            baseline(a, dbc, part)
        return part
    finally:
        docker(*comp, "down", "-v", "--remove-orphans", check=False)
        os.unlink(cf.name)


def baseline(a, dbc, summary):
    """Research Questions' counter on the snapshot and each importer's result; its --diff lines go in the result."""
    for name, res in summary.items():
        key = _db(name)
        dbs = {
            "snap": "snap_" + key,
            "old": "run_%s_old" % key,
            "new": "run_%s_new" % key,
        }
        paths = {}
        for lab, db in dbs.items():
            paths[lab] = os.path.join(a.out, name, "baseline-%s.csv" % lab)
            subprocess.run(
                [
                    sys.executable,
                    "-I",
                    a.baseline_script,
                    "--container",
                    dbc,
                    "--db",
                    db,
                    "--out",
                    paths[lab],
                ],
                capture_output=True,
                text=True,
                check=True,
            )
        res["baseline"] = {}
        for lab, (earlier, later) in {
            "snap_to_old": ("snap", "old"),
            "snap_to_new": ("snap", "new"),
            "old_to_new": ("old", "new"),
        }.items():
            r = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    a.baseline_script,
                    "--container",
                    dbc,
                    "--db",
                    dbs[later],
                    "--out",
                    paths[later] + ".diff.csv",
                    "--diff",
                    paths[earlier],
                ],
                capture_output=True,
                text=True,
            )
            res["baseline"][lab] = [
                ln for ln in r.stdout.splitlines() if not ln.startswith("wrote ")
            ]
        json.dump(res, open(os.path.join(a.out, name, "result.json"), "w"), indent=1)


def write_report(out, summary, seconds):
    lines = [
        "| scenario | expect | stored/emitted | old del | new del | kept by new | new warn lines | verdict |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for name, r in summary.items():
        v = r["verdicts"]["old_vs_new"]
        f = v["facts"]
        lines.append(
            "| %s | %s | %d/%d | %d | %d | %d | %d | %s |"
            % (
                name,
                r["expect"],
                r["stored_events"],
                r["emitted_events"],
                f["old_deleted"],
                f["new_deleted"],
                f["kept_by_new"],
                f["new_warning_lines"],
                "PASS" if v["ok"] else "FAIL: " + "; ".join(v["fails"][:2]),
            )
        )
    lines.append("")
    lines.append("total %.0f s" % seconds)
    open(os.path.join(out, "results.md"), "w").write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "worker":
        sys.exit(worker_main(sys.argv[2:]) or 0)
    if len(sys.argv) > 1 and sys.argv[1] == "run":
        sys.exit(driver_main(sys.argv[2:]))
    sys.exit(__doc__)
