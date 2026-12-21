"""
DDP's per-state normalizing rules, one module per state (`openstates/ddp_states/<state>.py`, lower-case postal code;
PLAN-state-specific-handling §4.2). A DDP-owned directory upstream does not have, so upstream merges never touch it.

A state module defines only the functions it needs; a missing one means "standard data, nothing to do". Each runs in
exactly two places: core's bill importer on every action it imports (`BillImporter.prepare_for_db`, OPEN-550), and
`os-text-extract relabel` on the stored history (§4.4, §6 Phase 3). Both read an action the same way (its text, its
labels, its organization's classification as the chamber, its date string), so a relabelled state's re-scrape keeps
the new labels instead of bringing the old ones back. The importer applies `classify_action` only; `classify_bill` is
applied by `relabel` alone so far. The labels two functions answer (OPEN-546):

* ``classify_action(*, description, classification, chamber, date) -> list[str]``: an action's labels, given its
  text, the labels the scraper's categorizer gave it, its chamber (the organization's classification: ``upper``,
  ``lower``, ``legislature``, ``executive``) and its date.
* ``classify_bill(*, identifier, title, classification) -> list[str]``: a bill's labels, given the same.

Both return the whole label list, and must give the same answer when called again on their own answer (the re-label
pass refuses to write otherwise), so a second run, or a re-scrape of a re-labelled bill, changes nothing.

A state whose rule needs the bill an action belongs to defines ``classify_bill_action(*, identifier, description,
classification, chamber, date) -> list[str]`` (OPEN-1244): the same, given the bill's identifier too. It runs after
``classify_action``, in the same two places, on that function's answer, and must also give the same answer when called
again on its own answer. It reads the one action and its bill's identifier, never the other actions.

A state can also switch on one flag (OPEN-971): ``WORDWISE_DIFF = True`` makes its stored comparison the word-level one
(`text_extract._word_diff`, marked by the lines ``--- words`` / ``+++ words``) in the archiver and `recompute-diff-order`.
No state sets it; absent means the line diff, as before.

A state whose PDFs include scans (pictures of paper, no text layer) can switch on one more flag (OPEN-1642):
``OCR_IMAGE_ONLY_PDF = True`` makes the text step (archiver, `reextract`, `refresh-extraction`) read a PDF with Tesseract
(`fulltext/ocr.py`) when the state's own reader finds next to nothing in it for its page count. The row is stored with
`ocr_applied` and `ocr_version` set and takes no comparison. Colorado and Massachusetts set it; absent means no OCR, as before.

A state can switch on the same-chamber sponsor tie-break (OPEN-1792): ``SPONSOR_SAME_CHAMBER_TIEBREAK = True`` makes the bill
importer settle a bare-surname sponsor that fits members of both chambers by the bill's own chamber (taken only if exactly one
member of it fits). Only North Carolina sets it, because only there is no sponsor of a bill a member of the other chamber;
absent means the plain session lookup, as before. Before a state sets it, measure how many of its resolved sponsorships are
single-chamber members of the other chamber than the bill (a cross-chamber sponsor with a shared surname would be taken for
the bill's own chamber's member instead of staying blank).
"""

import importlib
import pkgutil
import typing

# What `os-text-extract relabel-non-bills` calls an amendment paper (OPEN-517); kept here (OPEN-554) so a state's
# rules can name it without importing the generic code that reads them.
NON_BILL_AMENDMENT = "amendment"


def state_rule(state: str, name: str) -> typing.Optional[typing.Callable]:
    """The function `name` of the state's module, or None when the state has no module or the module has no such
    function."""
    module_name = f"{__name__}.{state.lower()}"
    try:
        module = importlib.import_module(module_name)
    except ModuleNotFoundError as e:
        if e.name != module_name:  # the module exists but one of its own imports is missing: say so
            raise
        return None
    return getattr(module, name, None)


def apply_action_rules(
    classify_action: typing.Optional[typing.Callable],
    classify_bill_action: typing.Optional[typing.Callable],
    *,
    identifier: typing.Optional[str],
    **context: typing.Any,
) -> typing.List[str]:
    """OPEN-1244: an action's labels after the state's `classify_action` and then its `classify_bill_action` (either
    may be None). `context` is description, classification, chamber and date, as both rules take them."""
    labels = list(classify_action(**context)) if classify_action else list(context["classification"])
    if classify_bill_action:
        labels = list(classify_bill_action(identifier=identifier, **{**context, "classification": labels}))
    return labels


def state_rule_for_name(jurisdiction_name: typing.Optional[str], name: str) -> typing.Optional[typing.Callable]:
    """`state_rule` for a state given by its name (`Jurisdiction.name`, e.g. "North Carolina"), as the text step and
    the version rules receive it (OPEN-554). None for a name that is not a state (a test jurisdiction, the federal
    one) or a state without that function."""
    from openstates.metadata import lookup

    if not jurisdiction_name:
        return None
    try:
        state = lookup(name=jurisdiction_name)
    except KeyError:
        return None
    if state.name != jurisdiction_name:  # lookup ignores case; the generic code always matched the exact name
        return None
    return state_rule(state.abbr, name)


def state_values(attr: str) -> typing.Dict[str, typing.Any]:
    """{state code: value} for every state module that defines `attr` (OPEN-554). The tables the generic code keeps
    (not-a-version notes, version order, readers) are built from these, so a state's rule lives only in its file and
    there is no list of states to keep. Modules whose name starts with "_" are shared helpers, not states."""
    values = {}
    for info in sorted(pkgutil.iter_modules(__path__), key=lambda i: i.name):
        if info.name.startswith("_"):
            continue
        module = importlib.import_module(f"{__name__}.{info.name}")
        if hasattr(module, attr):
            values[info.name] = getattr(module, attr)
    return values


def state_values_by_name(attr: str) -> typing.Dict[str, typing.Any]:
    """`state_values` keyed by the state's name (`Jurisdiction.name`, e.g. "North Carolina"), the key the version
    rules use."""
    from openstates.metadata import lookup

    return {lookup(abbr=code).name: value for code, value in state_values(attr).items()}
