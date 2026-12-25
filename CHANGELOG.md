# Changelog

## Unreleased
- A scrape that skipped items because the source refused them leaves a marker, and an import of that run deletes no stored vote event (OPEN-1823, `utils/scrape_incomplete.py`, `Scraper.note_skipped_item`, `VoteEventImporter.postimport`): Michigan and Florida skip a blocked roll call when fewer than 3 blocks come in a row, the run exits 0 and is published, and `postimport` deleted every stored vote event of that bill and chamber that the run did not re-emit (the only trace was the `vote_events_fewer_than_stored` warning). A scraper calls `self.note_skipped_item(label)` (or the module function where no scraper object is in reach); `do_scrape` then writes `scrape_incomplete_<uuid>.json` beside the scraped objects (no importer reads that name, so nothing else changes, and the collector's manifest and the loader carry every file of the run), and `VoteEventImporter.import_directory` reads the markers: with any, new and updated vote events are written as before, nothing is deleted, and one line `vote_events_kept_scrape_incomplete kept=<n> scrape_skipped_items=<n>` says how many were kept. A run with no marker deletes exactly as before (a vote removed at the source still goes). Exposure on the Mac replica (2026-09 copy, SELECT only): (bill, chamber) pairs holding two or more stored vote events, the only ones OPEN-1784's per-chamber rule does not already keep when a skip leaves the chamber with none: Florida 3,251 pairs (10,186 vote events), Michigan 122 pairs (250). Core only; the scrapers must call it (openstates-scrapers) and the image is a separate production step.
- New Mexico's "SFC Amendment for HB2" scan (`HB0002FCS.pdf`, 285 pages with no text layer, stored as 285 form feeds under the note "FC substitute") is not a bill version (OPEN-1815, `ddp_states/nm.py` `AMENDMENT_TEXT_OPENING = \A\s*\Z`, read by `version_ordering.is_bill_version`, the hook Alabama, Georgia, Illinois, Iowa, New Hampshire and Wisconsin already use): on the Mac replica (2026-12-23) 1 of 1,113 stored New Mexico documents has whitespace-only text (the only `is_error` row, 1 of the 9 "FC substitute" papers), so HB 2 drops from two substitutes to the one the site shows (AF); no sort key changes, no other state changes (1,695 jurisdictions checked). No ordering rule is added for the substitute ties of SB 261, SB 151, HB 153 and SB 20: `version_sort_key` already ranks same-stage versions by the stored date (the version `date`, which is empty for every New Mexico version today; the scraper change is OPEN-1817), and `version_rank` cannot see the date; `test_open1815_nm_substitute_dates.py` pins that, with the site's dates simulated for the five bills in forward, reversed and shuffled read orders. Until OPEN-1817 is live and New Mexico is rescraped, SB 261's JU and RU still tie.
- Vermont's "(Official)" print is not a bill version when the same bill also has its "(Unofficial)" twin (OPEN-1816, `NOT_A_VERSION_WHEN_SIBLING` in `ddp_states/vt.py`, read by `is_bill_version` / `is_procedural_document` through `sibling_notes`, Iowa's OPEN-1533 mechanism, exact names, five stems: "As Passed by Both House and Senate", "As Passed By the House", "As Passed By the Senate", "Senate Proposal of Amendment", "House Proposal of Amendment"): the Official PDF is the introduced bill with each superseded passage struck out by drawn lines, then the unnumbered replacement, and the line-numbered reader keeps the struck text and drops the replacement (S 230 passed both: 423 stored words against the Unofficial copy's 1,110). Mac replica 2026-12-23 (SELECT only; 1,718 bills): 609 of the 1,013 Official papers have a twin and stop being versions (they take no diff, are no baseline; 112 of them stored under 80% of the twin's words, 39 under 50%); the other 404 are resolutions' "As Adopted By the House|Senate (Official)" with no twin and stay versions (362 of the 364 that sit beside "As Adopted" hold 80% to 120% of its words). The sort key of every Vermont note is unchanged. Of the 57 bills whose top tied (OPEN-1808): on core before #373 this rule alone un-ties 44 and leaves 13 (the four-paper bills, a "Both" paper against a one-chamber Unofficial paper, which is #373's other half); on core with #373 merged (Unofficial over Official, Both after one) no Vermont bill ties at the top, the latest is the same in both read orders, and this rule changes the latest of none of the 1,718 bills (the twin it drops was already below). Stored texts are not changed (the documents stay archived); stored comparisons of 248 bills (609 Official papers with a diff, 609 Unofficial papers diffed against an Official one) need `recompute-diff-order vt`, and the lossy stored Official texts a re-extract, both separate production steps on Ramon's word. Tests in `test_open1816_vt_official_print_not_a_version.py`.
- A New Hampshire amendment paper whose stored text is the "A PDF is not on file" notice is not a bill version (OPEN-1814, `ddp_states/nh.py` `AMENDMENT_TEXT_OPENING`, read by `version_ordering.is_bill_version`, the hook Alabama, Georgia, Illinois, Iowa and Wisconsin already use for a paper whose text says what it is): the archive stored the legislature's notice (149 characters, "New Bill Status Search / A PDF is not on file for this bill -- the text is shown below instead.") for 243 amendment papers, all flagged a version, and an "Amendment: <year>-<nnnn><letter>" note ranks by its year, so such a paper was the latest of 122 bills and 42 of them tied at the top on the Mac replica (2026-12-23). Measured there (select only, the way api-v3 picks): tied tops 45 to 6 (the 42 notice-only bills, 39 now decided; the 3 still tied are HB 1130, HB 1542 and HB 1571, left tied on purpose by OPEN-1806, plus HB 155, HB 266 and HB 639, whose notice papers hid a tie between two real committee-report papers, "Ought to Pass with Amendment" and "... Amendments"); the latest version changes for 122 bills in replica row order and in reversed order, always from a 149-character notice to a real paper (1,681 characters or more); no bill's order changes except the 243 papers leaving it; every one of the 387,916 versions of the other states has the same whole key. The text appears in no other jurisdiction (0 of the replica's documents outside New Hampshire). A paper with real text, filed later or read again by the OPEN-1790 reader, no longer opens like the notice and counts again. The flag is stored when a document is archived; the 243 stored documents change only by `recompute-diff-order nh` (a later production step on its own go).
- New Mexico's "PP substitute" (nmlegis.gov's Proposed Committee Substitute, a discussion draft posted before the committee acts) ranks below the committee's own substitute when the two tie (OPEN-1813, `version_rank` in `ddp_states/nm.py`, read by `version_sort_key`): SB 283, SB 274 and HB 371 held a PP paper and a committee substitute (CT, FC, AF) both at (AMENDMENT, 0.0) with no date, so "latest" followed row order (in the replica's order it was the PP draft for all three); SB 261 held PP, RU and JU. The PP paper keeps its stage and moves to ordinal -0.5 (every other New Mexico substitute is 0.0, the stage part still puts it above "introduced version"). Mac replica 2026-12-23, SELECT only, all 812 New Mexico bills: tied tops 4 to 1 (SB 283, SB 274, HB 371 resolved; SB 261 stays tied between its two committee substitutes JU and RU, which this rule does not order); the latest of 3 bills changes in the replica's row order and of none if the rows are read backwards; the sorted order of only the 5 bills that hold a PP paper next to another substitute moves (those 4 and SB 273, a lower tie), every other New Mexico bill and the whole key of every stored version of the other 1,694 jurisdictions in the replica is identical. Tests in `test_open1813_nm_pp_substitute_tie.py`.
- New Hampshire's "As Amended by the House/Senate" (and "(2nd)") papers and Wisconsin's "Senate/Assembly Substitute Amendment N" papers are ordered by the bill's origin chamber (OPEN-1806, `ddp_states/nh.py` and `wi.py` `version_rank`, read by `version_sort_key` for those two states only): they were all one stage and ordinal, so 75 New Hampshire bills and 1 Wisconsin bill (SB 248) had two versions tied at the top and "latest" was whichever row the database listed last. The origin chamber's paper ranks first, the other chamber's after it, a "(2nd)" paper after its own chamber's first. Measured on the Mac replica (2026-12-23, SELECT only, api-v3's way): tied tops 76 -> 45 (31 fixed: 30 NH, SB 248; the other 45 are 42 NH bills holding only stub-text "Amendment: <year>-<nnnn><letter>" papers, and HB 1130, HB 1542, HB 1571 whose names do not say whether a chamber's "(2nd)" paper is before the other chamber's first, left level on purpose); the latest of those 31 changes in 0 bills in the replica's own row order and in all 31 when rows are read backwards; no other NH/WI bill's order changes, and all 88,255 distinct (state, note, origin) of the other 48 jurisdictions give the same key. SB 557 (both chambers' two papers) ends with the House's "(2nd)" by convention. Core only; the image, api-v3 rebuild and `recompute-diff-order` are separate production steps.
- North Dakota and United States versions that tied on the whole sort key are ordered by a per-state rule (OPEN-1810, `version_rank` in `ddp_states/nd.py` and `us.py`, read by `version_sort_key`): ND "<N> ENGROSSMENT with House|Senate Amendments" 0.1 above the plain engrossment (still below "... with Conference Committee Amendments", which `note_stage` already puts 0.25 above), US "Considered and Passed Senate" and "Agreed to Senate" 0.5 below "Engrossed in Senate" (the text as introduced before the engrossed, passed copy; all 27 pairs' texts read); each keeps the note's stage and only moves the ordinal. Mac replica 2026-12-23: tied tops ND 30 to 0, US 27 to 0; bills with any tie ND 246 to 1 (SB 2011: House and Senate amendments of one engrossment, undecidable), US 76 to 16 (all House "Engrossed in House" / "Received in Senate", not touched); the latest version no longer depends on row order for any of the 57; against replica row order it changes for ND 0 of 30, US 26 of 27; no bill without a tie changes order, the whole key of every other state is unchanged; tests in `test_open1810_nd_us_version_tie.py`.
- New Jersey committee substitutes and their reprints that tied on the whole sort key are ordered by the date in the note, then the reprint number (OPEN-1809, `version_rank` in `ddp_states/nj.py`, read by `version_sort_key`): "Assembly|Senate Committee Substitute <committee> <date> ..." and "Reprint of Substitute <committee> <date> <N>R ..." had the same (stage, ordinal) and no stored date, so "latest" followed the database's row order (A 3980: the 12/10/26 reprint or the 6/4/26 substitute, by row order). The rule keeps the note's stage and moves the ordinal into [0, 1) by date (then reprint number), below the plain "Reprint <committee> <date> <N>R" papers (ordinal N); a note with no date, and every other note, keeps `note_stage`'s. Mac replica 2026-12-23 (11,761 bills with a classifiable version): tied tops 31 to 4 (the 4 left are "Introduced Version" vs "Introduced Version <committee> <date> TR", only one note dated, not ruled); of the 27 fixed bills the latest changes for 25 in the replica's row order and for 13 in the reversed order; no pair of versions main ordered changes order except A 4085's three reprints (main read the "A4523" in their notes as ordinal 4523); the whole key of the 378,478 other-state versions is unchanged; tests in `test_open1809_nj_version_tie.py`.
- Iowa's governor's signed copy of a joint resolution ranks below "Enrolled" when the two tie (OPEN-1811, `version_rank` in `ddp_states/ia.py`, read by `version_sort_key`): SJR 9 and SJR 11 (2025) hold "Enrolled" and "Signed Enrolled Bill (PDF)" (the Secretary of the Senate's transmittal letter plus the same resolution; 149 and 169 words only in the signed copy, 12 and 8 only in the enrolled), both (FINAL_PASSAGE, 0.0) with no date, so "latest" followed row order. The signed copy keeps its stage and moves to ordinal -1.0; OPEN-1533's not-a-version rule is unchanged. Mac replica 2026-12-23: Iowa tied tops 2 to 0; the latest of both changes in the replica's row order (it was the signed copy), no other Iowa bill changes order, and the whole key of every stored version of the other 50 jurisdictions is identical. New Mexico (4 bills) and West Virginia (HCR 3, SB 927) stay tied: not decidable from the stored data (the SB 927 papers are a filter gap, not an order); tests in `test_open1811_ia_signed_enrolled_tie.py`.
- Vermont versions that tied on the whole sort key are ordered by a per-state rule (OPEN-1808, `version_rank` in `ddp_states/vt.py`, read by `version_sort_key`): "As Passed by Both House and Senate" ranks after the one-chamber paper (+0.05) and an "(Unofficial)" print one step above its "(Official)" print (+0.01), each keeping `note_stage`'s stage. Ramon decided Unofficial wins (2026-12-23, "Unofficial wins, plus fix the reader"): the Unofficial print is the clean text as it passed, while the Official PDF is the introduced bill struck through with the replacement unnumbered, which our reader drops (S 230 stores 342 of 2,103 words; reading the Official print is OPEN-1816). Mac replica 2026-12-23 (1,718 Vermont bills): tied tops 57 to 0; the latest version changes for 0 bills against the replica's row order (it already picked Unofficial) and for 57 against the reversed order; the Unofficial print is longer than its Official twin for 28 of the 57 and shorter for 29; lower Official/Unofficial ties 248 bills to 1 (H 266, two Unofficial proposals of amendment, a different pair); 0 untied bills change order and no pair main ordered changes order; every other state's whole key is unchanged; tests in `test_open1808_vt_version_tie.py`.
- Florida, Illinois, Oregon and Minnesota versions that tied on the whole sort key are ordered by a per-state rule (OPEN-1807, `version_rank` in `ddp_states/fl.py`, `il.py`, `or.py`, `mn.py`, read by `version_sort_key`): FL "<bill> pb" (proposed committee bill) before "Filed", IL "Re-Enrolled" after "Enrolled", OR "<letter>-Engrossed" by letter (B after A), MN "<n> Unofficial Engrossment" below the official engrossments; each keeps the note's stage and only moves the ordinal. Mac replica 2026-12-23: tied tops 64 to 0 (FL 60, IL 1, OR 1, MN 2), lower ties FL 150 to 0 and OR 39 to 0, no pair main ordered changes order; tests in `test_open1807_fl_il_or_mn_version_tie.py`.
- Michigan versions that tie on the sort key are ordered by a state rule (OPEN-1805, `ddp_states/mi.py` `version_rank`, read by `version_ordering.version_sort_key` for Michigan only): a "Public Act" ranks a step after "House/Senate Concurred Bill", and the chamber that is not the bill's origin ranks a step after the origin's for "As Passed by ..." and "As Adopted by ..." (stage unchanged, ordinal +0.01); 169 Michigan bills had two versions tied at the top, so "latest" followed the database's row order; now 0 (Mac replica 2026-12-23: no other Michigan bill changes order, no other state's key changes; tests `test_open1805_mi_version_ties.py`).
- New Hampshire amendment text is read from the page's body, not the page's notice (OPEN-1790, `ddp_states/nh.py` `readers()`): the legislature's page for a paper it holds no PDF of (every amendment, `billText.aspx?...&txtFormat=amend&id=2025-0366s`) is a notice ("A PDF is not on file for this bill -- the text is shown below instead.") followed by the paper in `<main id="text"><pre>`, and upstream's HTML reader takes every `<p>` of a page, so it stored only the notice: the 243 amendment documents the archive created on 2026-12-23 are all the same 149 characters, none the amendment. The new `text/html` reader reads a page that carries that notice from the body of `<main id="text">` (line ends normalised), and a notice with no body is no text (an empty read, a gap), never the notice; every page without the notice goes to upstream's reader unchanged, and the PDF reader and every other state's reader are unchanged (the reader table differs for `nh` `text/html` only). Replayed on the 472 archived NH HTML pages on the Mac (the old reader reproduces all 472 stored texts exactly): exactly the 18 amendment pages present change (149 characters to 196 to 42,365), the other 454 are identical. Stored texts change only by `os-text-extract refresh-extraction nh` on a task running a scrapers image that carries this (it re-reads the archived page, no site fetch; Ramon's go).
- Ohio versions that tie at the same stage are ordered by the legislature's own version number in the address (OPEN-1802, `utils/version_ordering.py` `document_number`, read by `version_sort_key`): most Ohio notes tie on stage and ordinal ("As Reported by ...", "As Passed by ...", "As Re-Referred ..." are all chamber passage 0.25) and no Ohio version has a date, so "latest version" was whichever row the database listed last (Ohio SB 120 judged by LegBot `skipped_empty_bill: no_text`). Every Ohio address carries the legislature's sequence (`.../legislation/sb120/03_RH/pdf/`: 00_IN, 01_RS, 02_PS, 03_RH ... 06_PH), so `document_number` now returns that number (`03_RH` -> 3; the pdf and html links of a version give the same number; a version that holds two issues of one note, such as SB 306 "As Reported by the House Insurance Committee" with 03_RH and 05_RH, takes the larger, as Virginia's). It is chosen by the address, as Arizona's, Georgia's and Virginia's are: exactly `https://search-prod.lis.state.oh.us/api/v<N>/general_assembly_<N>/legislation/<bill>/<NN>_<CODE>/(pdf|html)/`, which all 10,520 stored links of that host have and no link of any other state matches (all 385,164 non-Ohio versions: `document_number` and the whole key identical before and after); any other address gives 0. The stage and ordinal part of the key is untouched, so OPEN-1452's adoption (0.3) still follows the reports. Measured on every stored Ohio version (Mac replica 2026-12-22: 2,738 bills, 5,254 versions): the top of 205 bills was a tie (CAMS' count); now none is, and the legislature's order 00, 01, 02 ... is reproduced for 2,717 bills; the other 21 are decided by the stage part, not this change (10 with "As Concurred by the <chamber>", a stage after "As Enrolled" although the legislature numbers it before; 11 resolutions whose adoptions rank after both committee reports). The latest version of 203 of the 205 changes if the database lists its rows backwards; in the replica's own row order it changes for 2 (HB 392, HB 687). No data is rewritten (the order is computed on read); it takes effect in a scrapers image carrying this and an api-v3 built on that core, and stored comparisons of any Ohio bill whose order changes need `recompute-diff-order oh` (its own go).
- Alaska "(fld H)" / "(fld S)" copies of a resolution read as introduced (OPEN-1794, `ddp_states/ak.py` `version_note_stage`, read by `version_ordering.version_stage` for Alaska only): HCR 7, HCR 12, SCR 3 and SCR 15 each have two stored versions, the bare name and the "(fld H|S)" copy (the same text with the chamber's note in its header; the stored text is 7 characters longer and nothing else differs; no amendment or substitute exists for the four), and the copy had no stage: 4 of Alaska's 1,529 versions, now 0 (the bare sibling reads as introduced, as do all 850 bare names). The rule is one exact shape, a bare bill name whose only note is "(fld H)" or "(fld S)": every other bracketed note on a bare name, and every "CS", "SS", "am", chamber-prefixed or conference name ("CCS HB 381(fld H)" stays conference), keeps its stage; on all 1,529 stored names exactly those 4 change. `version_name_kind` and `note_stage` are unchanged, and no other state reads the note (the same name under another state is still unstaged). Stored stages change only after a scrapers image carrying this and the stage recompute for Alaska (its own go).
- The same-chamber sponsor tie-break (OPEN-1792, merged in #364) now applies ONLY to a state whose ETL module declares it (`SPONSOR_SAME_CHAMBER_TIEBREAK = True` in `ddp_states/<st>.py`, read once by `BillImporter.__init__` through `state_rule`, the loader `classify_action` uses): North Carolina only (`ddp_states/nc.py`). Every other state, and a jurisdiction that is not a state, is exactly as before #364: a surname that fits members of both chambers goes to OPEN-809's and OPEN-1700's day rules and otherwise stays blank. Why: a bill's real sponsor can be a member of the OTHER chamber (resolved single-chamber sponsors in the other chamber than the bill, Mac replica 2026-12-21: Wisconsin 23,175 of 54,921, Delaware 6,210 of 14,914, Illinois 5,942 of 45,148, Massachusetts 4,488 of 37,539, Colorado 4,414 of 16,950, California 3,774 of 37,167, Connecticut 2,371 of 6,898, Oklahoma 2,305 of 8,397, Maine 2,178 of 11,420, Louisiana 1,879 of 10,606), so an ambiguous surname there would be silently taken for the bill's own chamber's member instead of staying blank; in North Carolina there are 0 such sponsors (House bills: 19,933 lower-only and 321 two-chamber people; Senate bills: 4,135 upper-only and 1,101 two-chamber people), so the rule cannot pick the wrong same-chamber person. Another state opts in by adding the one line to its module, with its own cross-chamber rate measured first (the query is in the PR). The module docstring in `ddp_states/__init__.py` names the flag. No stored data changes; takes effect only in an image carrying this.
- A bare-surname sponsor that fits members of both chambers is settled by the bill's own chamber (OPEN-1792, `importers/bills.py` `prepare_for_db`, `_resolve_sponsor_in_bill_chamber`): North Carolina prints only the surname ("Smith"), the session's members of both chambers share it, and the plain session lookup left 710 of 26,208 stored sponsorships without a person (SB Smith 326, HB Johnson 184, SB Johnson 92, SB Jones 74, SB Jackson 33, a few more). Now, only for a name the session lookup left blank for being ambiguous, the lookup is made again among the members of the bill's own chamber (upper or lower, the bill's `from_organization`) in the same session window, and taken only if it finds exactly one person; a name two members of that chamber share, or none fits, stays blank exactly as before, and a name that already resolves is never re-decided (a House member sponsoring a Senate bill under a surname unique to the session still resolves by the plain lookup). It goes BEFORE OPEN-809's and OPEN-1700's day rules (the chamber is printed on the bill; a day match can pick a member of the other chamber) and a blank it leaves still goes through them unchanged. A state with no ambiguous name is bit-for-bit unchanged (the second lookup is never made). The same-chamber duplicates (House Smith: three members) stay blank: only the member id on the legislature's page settles those (a larger follow-up). Takes effect for new data only in a scrapers image carrying this; stored rows are fixed by `rematch-sponsor-chamber.py` (ddp-open-states), which calls the same method.
- Sponsorship words are mapped to `primary` / `cosponsor` for every state when a bill is imported (OPEN-1791, `utils/sponsor_words.py` `normalize_sponsorship`, `importers/bills.py` `prepare_for_db`): California (`author`, `coauthor`, `principal coauthor`), Indiana (`author`, `sponsor`, `coauthor`), Colorado and Nevada (`sponsor`) stored the legislature's own words, so a sponsored-bills list and a role filter that count `primary` / `cosponsor` found 0 for them (about 45,950 stored rows). One generic rule: `primary` / `cosponsor` are left exactly as they are; a co-author word (`coauthor`, `principal coauthor`, `co-author`, `co-sponsor`, ...) -> `cosponsor` with the flag false; any other word (`author`, `sponsor`, ...) follows the row's own `primary` flag (true -> `primary`, false -> `cosponsor`: California's 645 `author` rows with the flag false). The original word of each changed row is kept in the bill's extras under `ddp_sponsor_original_words` (a list of name/word; `BillImporter.keep_extras_keys`); the sponsorship table has no extras column and no migration is added. A re-read of the same bill replaces no sponsorship row. Stored rows are fixed by `fix-sponsor-words.py` (ddp-open-states), which imports the same function.
- `scripts/open1784_vote_replay.py` (OPEN-1784 rung 2, tests in `importers/tests/test_open1784_vote_replay_harness.py`): a replay harness that runs the OLD vote importer (core before #361, the merge's first parent) and the NEW one (19e0dc1c) on the same SYNTHETIC snapshot and the same emitted JSON in a throwaway postgis on the TEST VM (its own compose project, no published port, removed at the end), and compares a canonical dump of `vote_event`, `vote_count`, `person_vote` and `vote_source` (ids, keys, `updated_at`, deleted ids, person votes), the importer's report counters and the `vote_events_fewer_than_stored` lines against an oracle computed from snapshot and emission; optionally runs Research Questions' `vote-count-baseline.py --out/--diff` on every database. Complete-emit scenarios (mn, ut, md, tn, person-vote replacement) must give identical dumps; partial shapes (the Minnesota call-1 shape, one scraper of two, a chamber absent) may differ only by rows the new rule keeps and the new warning. Synthetic shapes sized from the 12-21 count baseline, not real rows: a replay of real rows needs a dump on the Mac's own database (never the test VM). Dev tooling only: nothing imports it, nothing runs it by itself.
- Vote import deletes a seen bill's stored vote events only for the chambers the run emitted for it, and warns when a run emits fewer than are stored (OPEN-1784, `importers/vote_events.py`): the importer put ALL stored vote events of a bill on its delete list the first time the bill appeared in a run and `postimport` deleted every one not re-emitted, so a run that reached only some of a bill's vote events (Minnesota call 1: the House votes scraper walks the whole session, the Senate votes come only from the bills scraper, which was narrowed to resolutions) deleted the rest: 199 Senate events on 143 bills. Now a (bill, chamber) is replaced only if the run emitted at least one vote event for that chamber of that bill; a chamber it did not emit keeps its stored events. Inside an emitted chamber nothing changes: a vote event the run no longer emits, or emits under a changed key (motion text, identifier, dedupe_key), is deleted and the new one created; an event it re-emits is updated with its person votes, counts and sources replaced as before. One warning line per bill whose run emitted fewer vote events than are stored, for the chambers concerned: `vote_events_fewer_than_stored bill=<bill id> chambers=<classification>:<stored>/<emitted>[,...]` (for example `chambers=upper:1/0`; it also fires for a chamber that was kept because it was not emitted). A bill with no emitted vote event is untouched, as before. An old UNKEYED stored event (no dedupe_key, no identifier; Minnesota 243 to 44 on the replica) in a chamber the run emits is still deleted: replaced one for one when the run emits a keyed event for it, lost when it does not (the warning names it). No setting, no state-specific code. Takes effect only in a core release and a scrapers image carrying it (a production use needs Ramon's go); it restores nothing already lost.
- `os-text-extract reextract <state> [--ocr-page-timeout SECONDS] [--ids id1,id2,...]` and a printed reason for every document left as an error (OPEN-1783, `text_extract.reextract`, `fulltext/ocr.py`): three Massachusetts scans (HD6030 58 pages, SD2914 5, SD4236 7; documents 32766, 148328, 212191) stayed `still_error` after three production runs and the run printed no reason; offline they read with real text at about 52 to 83 s a page, against the 120 s per-page Tesseract limit (HD6030 failed at page 5 on that limit on a starved machine, then read whole with the limit lifted). `--ocr-page-timeout` (1 to 1800, default none = the usual 120) sets the per-page limit for that run only (`ocr.page_timeout_override`, restored when the run ends); no other run, default or caller changes. `--ids` (comma-separated, at most 20) restricts the run to the named documents; each must be an error row of the state, else it aborts before reading or writing anything. After the unchanged summary line (`<st>: [DRY RUN|COMMITTED] N errored docs checked | now_fixed=X still_error=Y skipped=Z`), one line per document left as an error or skipped: `  still_error id=<id> <address> : <ExceptionClass>: extraction raised: <message>` (a timed-out page now reads `tesseract timed out after 120 seconds on page 5 of 58`; still a `subprocess.TimeoutExpired`) or `  skipped id=<id> <address> : <reason>`, every one printed, each on a single line; the grouped `skipped (Nx)` lines are as before. The dry run (default) and `--commit` do what they did. Takes effect only when run (a throwaway core on PYTHONPATH, no image needed) and the run needs Ramon's go; it cannot prove the cause: only a run with a higher limit shows whether the three then read.
- Nevada text keeps the bill's SUMMARY and FISCAL NOTE cover block (OPEN-1776, `ddp_states/nv.py` `read_nevada_pdf`): a numbered Nevada PDF was read by upstream's line-numbered reader, which keeps only lines that start with a printed line number, so the cover above the Legislative Counsel's Digest ("SUMMARY—<one sentence>. (BDR ...)", "FISCAL NOTE: Effect on Local Government: ... Effect on the State: ...", and any "CONTAINS UNFUNDED MANDATE" lines) was left out: 0 of the 248 stored "As Introduced" texts and 0 of the 22 "Reprint <N>" texts held it, though their PDFs print it. The cover (from the SUMMARY line to the EXPLANATION or "~" line) is now put in front of the same numbered text. Replayed on all 319 archived Nevada PDFs (Mac copy): the old reader reproduces the 319 stored texts exactly; 270 change (248 introduced, 22 reprints), each by the cover lines in front and nothing else; the 23 "As Enrolled" (already read whole) and 26 amendment papers do not change. The pre-diff cleaner (`_drop_nv_front_matter`) also drops a prefix that opens with the cover, so the comparison text of all 319 is identical to before. Stored text changes only by a Nevada re-extract on an image carrying this (Ramon's go; the comparison recompute follows).
- `os-text-extract check-live <state> [--session S] [-n N] [--delay SECONDS]` (OPEN-1778, `text_extract.check_live`): a READ-ONLY report of archived documents whose live file no longer matches the stored `sha256_hash`. The archive never fetches an address it already holds (`archive_bill_versions` skips a row that has an `archive_location`), so a PDF the legislature re-issues later keeps our old copy (Idaho H 503, H 685, S 1276 differ in bytes; Arkansas's 7 papers differ by the sponsor initial "J."). The command fetches each address once (the archive's own `_fetch_bytes`: WAF profiles, rate limits, the OPEN-323 stop after five connection failures in a row), hashes the bytes and prints a summary line (`unchanged`, `changed`, of those `text_same` / `text_differs` / `text_unread`, `fetch_errors`, `blocked`, `no_live_address`) and one line per changed document: id, bill, address, 12-character stored and live hashes, and whether the words differ ("text differs: 0 stored words gone, 1 live words new"). It reads the same way for any state (the state is only an argument). It writes nothing: no row, no archive object, no file; nothing schedules it, and it replaces nothing. Replacing a changed paper stays a separate, explicit step (today: `delete-documents` then `archive`, a production step that needs Ramon's go). Takes effect only when run.
- `os-text-extract delete-documents <state> --orphans --host <host> --ids ... --expect N` (OPEN-1762, `text_extract.delete_documents`): an explicit orphan mode for rows the version-link state proof cannot reach. Michigan's 68 leftover empty error rows had an address (a legislature.mi.gov committee page) that no version link holds since the bills were reloaded, so the command refused them (prod report b6aa3a0f; nothing was written). In orphan mode the state proof by links is replaced by the host the operator names, and every listed row must be an error row (`is_error`) with empty `raw_text`, on exactly that host (parsed host, no sub-domain or look-alike), and its address must be held by no version link of ANY state; the run also aborts if any OTHER jurisdiction links an address on that host (measured in a SELECT; the dry run prints how many addresses this state links there). The host is still the operator's word: nothing looks it up. Up to 100 ids in orphan mode (the default mode keeps 50); `--orphans` and `--host` need each other; `--expect`, every-id-found, no referencing row, one transaction with row locks and a re-read, the JSON copy (`--record`, now also naming the host) and the dry-run default are unchanged. Without `--orphans` the command behaves exactly as before. Takes effect only when run (a throwaway core on PYTHONPATH, no image) and the run needs Ramon's go.
- `os-text-extract delete-documents <state> --ids id1,id2,... --expect N` (OPEN-1762, `text_extract.delete_documents`): deletes exactly the listed `ddp_bill_version_document` rows, at most 50 a call, in one transaction. A dry run is the default and prints each row (id, address, media type, `is_error`, `raw_text` length and md5, archive location) and every row that refers to one (`diff_baseline_id` of another document, any foreign key declared to the table); `--commit` re-reads the rows inside the transaction with them locked and aborts, writing nothing, unless the count is exactly `--expect`, every id exists, every address resolves through the version links (`opencivicdata_billversionlink.url = source_url`) to this state alone, and nothing refers to them; it prints the JSON copy of the rows before deleting (to stdout, or `--record FILE`, never overwritten) and `deleted N`. It touches no bill, version, link or archive object and reads the table by named fields (production's table has no `bill` column). `remove-stale-documents` does not fit: it only removes rows whose version note is no longer on the bill. Needed for Arkansas's 7 re-issued papers; takes effect only when run (a throwaway core on PYTHONPATH in ddp-sync's container, no image needed) and the run needs Ramon's go.
- archive: `gc.nh.gov` (New Hampshire) is fetched at 10 requests a minute (a `BrowserClientProfile` entry `nh-gc`, OPEN-1771): the host closed the connection after a burst of about 24 a minute and OPEN-323's guard stopped the run at 5 in a row, so about 888 documents took weeks. `BrowserClientProfile.user_agent` may now be `None`: the host keeps the plain client name, retries and connect limit and only gets the pace (NH was never measured with the Chrome name); California and Indiana are unchanged. NH now also counts HTTP 403s in the archive's 403 breaker (3 in a row abort the run), as California and Indiana do. Takes effect only in a scrapers image carrying this; no manifest change.
- South Carolina reader drops `<style>` and `<script>` (OPEN-1742, `fulltext/sc.py` `_NOT_TEXT`): the newer scstatehouse page carries Word's `<meta>` and a `<style>` block inside `<div class="document">`, and the reader stored the CSS text (H 3054, 3367, 3388, 3584: Current and the 12/10/2026 printing, 8 documents, 3,033 to 3,548 characters each). Of 17,518 archived SC pages exactly those 8 read differently; stored text changes only by a production `refresh-extraction sc` (Ramon's go).
- A District of Columbia line that reports a failed emergency declaration loses `failure` (OPEN-1070, `ddp_states/dc.py` `classify_action`): "Not Considered; Emergency Declaration Failed" and "Agendized; not considered at the request of CM ... EME Declaration Failed." mean the bill was not taken up as an emergency measure and stays "Retained by the Council", not that it failed; 4 bills (B 26-0355, B 26-0520, B 26-0539, B 26-0540) carry `failure` only through such a line, so the stage fill would have stored them Failed (they read Introduced now). Of 14,066 stored D.C. actions exactly those 4 lines change (`failure` to none); no other bill's stage changes. Stored rows change only by `relabel dc` (expect `actions changed=4`); the stage fill reads stored labels. The importer applies the rule to new scrapes.
- Florida "Allowed to become Law without Governor's Signature" gains `became-law` (OPEN-1076, `ddp_states/fl.py` `classify_action`): the line was stored with no label (3 lines on HB 1219, HB 6503 and HB 677 of 2025, all of Florida's stored lines of that shape), so the stage rule stopped at Sent to governor; they now read Signed into law. Stored rows change only by `relabel fl`; the stage fill reads stored labels. The importer applies the rule to new scrapes.
- Florida "Substituted ..." action lines lose `executive-*` labels (OPEN-1076, `ddp_states/fl.py` `classify_action`): "Substituted HB 385 (Vetoed by Governor)" is the House companion's veto copied onto the Senate bill's own line; 20 Senate bills (2023 to 2026) read as Vetoed only through it, so the stage fill would have stored them Vetoed. Of 117,046 stored Florida actions exactly those 20 lines change (`executive-veto` to none); the 42 real "Vetoed by Governor" lines and every other line keep their labels. Stored rows change only by `relabel fl`; the stage fill reads stored labels. The importer applies the rule to new scrapes.
- `refresh-extraction` runs in slices, for every state (OPEN-1747, `text_extract.refresh_extraction`, `fulltext/utils.pdfdata_to_text`): bills are walked in id order; `--after-id <bill id>` and `-n` cut a slice or resume (the last line prints the next `--after-id`); a progress line every `--progress-every` bills (default 100) gives bills done of total, documents, stale count, elapsed time, the slowest document id and its seconds; `--doc-timeout <seconds>` skips a document whose extraction, or a bill whose comparison, runs over (listed by id; the bill is skipped whole, never half refreshed; 0 = no limit, the default); `--skip-error-docs` leaves documents stored as errors (scans) alone and counts them. The final summary line keeps every older field in place and appends `bills_seen`, `docs_error_skipped`, `timeout_docs`, `timeout_bills`, `elapsed_s`, `slowest_doc`, `last_bill`. With no new flag the run does what it did, in id order. `pdfdata_to_text` now kills and reaps its `pdftotext` when the read is interrupted. The time limit is a SIGALRM timer (main thread, Unix): it interrupts the diff, the line regexes and the `pdftotext` read, not one long call inside C (a blocking database query runs to its end, then the limit fires with the transaction intact). Stored data changes only on a `--commit` run, which needs its own go.
- Massachusetts scanned PDFs are read with Tesseract OCR (OPEN-68, `ddp_states/ma.py` `OCR_IMAGE_ONLY_PDF = True`, the OPEN-1642 reader): 97 of the 194th's PDFs have no text layer (0 characters from pdftotext): 95 HD/SD dockets and 2 numbered House bills (H 18, H 5608). Only a PDF whose own text is under 25 characters per page is read; a Massachusetts PDF with a text layer, line-numbered or not, reads as before. The row carries `ocr_applied` and `ocr_version` and takes no comparison; OCR text is search-grade. The stored-text cleaner (rule C6) also runs on the OCR text and can only drop whole `Page N of M` / `of N` lines. Stored rows change only after a scrapers image carrying this and `os-text-extract reextract ma --session 194th --commit` on a task with `tesseract-ocr`.
- West Virginia bill text is read without the page's `<style>` and `<script>` elements (OPEN-1729, `ddp_states/wv.py` `_read_text_container`): the reader took the whole `textcontainer` element, whose first child is the page's generated style block, so 4,012 of the 4,543 stored 2026 texts opened with 8 to 109 rules ".csXXXXXXXX{...}" (about 2,700 characters, 864 to 16,692) before the bill. The reader now drops every `<style>` and `<script>` in the container and keeps the rest unchanged (same one-match check, `text_content()` and `clean()`, so line breaks stay as they were); on 4 real pages the new text is the old text minus the style element's text, byte for byte. `wv.clean_text` (OPEN-1451) is unchanged and is idempotent on the new text. Stored texts change only after a West Virginia re-archive on an image carrying this (a production step, not part of this change; the same re-archive-or-waive choice as Texas).
- Texas comparison cleaner recognises "90(R)" titles (OPEN-1730, `ddp_states/tx.py` `_TX_TITLE_RE`): OPEN-1355's title pattern needed a digit session ("89(2)"), so on a 90R text the title, CSS, filing code ("90R2483 KRM-F") and "By:" line stayed in the cleaned comparison text. The session is now `\d+\(\w+\)`, and the filing-code pattern takes one to five digits and then a space (319 stored 90R texts carry a short code such as "90R128 DNC-D", which the four-digit minimum left behind). On all 3,090 stored Texas texts only 90R texts change (2,006 of 2,010, wrapper lines only; session 892: none); stored data is not touched.
- Texas bill text is read from the page's `<body>` only (OPEN-1728, `ddp_states/tx.py` `_read_body`): the OPEN-1128 reader took `//html`, so the page's title line and CSS opened all 3,090 stored Texas texts (about 310 characters, 127 non-blank, before the bill; six Word-HTML pages carry longer CSS). The reader now drops `<head>` and any `<style>`, `<script>` or `<title>` element and keeps the body's text unchanged (same `text_content()` and `clean()`, so line breaks are as before; only the whitespace between `</head>` and `<body>` and after `</body>` is gone). `tx.clean_text` (OPEN-1355) is unchanged. Stored texts change only after a Texas re-archive on an image carrying this (a production step, not part of this change).
- Connecticut "File No. <n>" versions are ordered by file number (OPEN-1658, `ddp_states/ct.py` `version_note_stage`): every file copy had the same place (amendment, 0.5), so a bill's copies tied and came out in database order, reversed on all 62 bills of the 2026 session that have two or more (HB 5572 served File No. 758 before 673, while its dated actions say FILE NO. 673 on 04-16 and 758 on 05-01), and a changelog compared them backwards. The number is now part of the ordinal; on all 62 bills ascending file number is the dated-action order. 62 of 1,283 bills change order, none with fewer than two file copies. Stored order and changelogs change only after a scrapers image carrying this and `recompute-diff-order ct`.
- Scanned (image-only) PDFs are read with Tesseract OCR in the text step for a state that sets `OCR_IMAGE_ONLY_PDF = True` (OPEN-1642, `fulltext/ocr.py`, `text_extract._extract_text`): when a state's reader finds under 25 characters per page in a PDF, the pages are drawn at 300 dpi and read; the row is stored with `ocr_applied` and `ocr_version` set, and an OCR text takes and gives no comparison. Colorado sets it: its 273 "Signed Act" copier scans (2,484 pages) stored no text. On five real scans 89 to 99% of the words of the same law's text-layer version were found in order. Needs `tesseract-ocr` in the image (ddp-open-states Dockerfile); stored rows change only after `os-text-extract reextract co --commit` on an image carrying this.
- Kansas amended versions are ordered by chamber and step (OPEN-1617, `ddp_states/ks.py` `version_rank`): the bill's own chamber's committee text, its Committee of the Whole, an amendment on final action, then the other chamber's, then Enrolled; before, every amended text tied and came out in name order (HB 2522 served Senate Committee before House Committee of the Whole). On all 1,483 stored 2025-2026 bills the order agrees with the dated actions on 192 of 192 bills with two or more matched amended texts (name order: 110); 82 bills change order. Stored order changes only after `recompute-diff-order ks` and a scrapers image carrying this.
- New Hampshire floor votes lose `committee-passage-favorable` (OPEN-1603, `ddp_states/nh.py` `classify_action`): "Ought to Pass ..." floor votes in either chamber (1,274 stored lines on 702 of 1,386 session 2026 bills) carried both `passage` and `committee-passage-favorable`, which the broker reads first (In committee), so no New Hampshire bill ever read as passed by a chamber or both. An action with `passage` now keeps only that; committee reports (1,514 lines) keep their committee label, every other label is as given. Stored labels change only after a scrapers image carrying this and a New Hampshire re-scrape or `os-text-extract relabel`.
- D.C. "Final Reading" and "Final Reading, CC" actions gain `passage` (OPEN-1590, `ddp_states/dc.py` `classify_action`): they keep `reading-3`; 1,354 stored lines on 1,351 bills (session 26) carried no `passage`, so no D.C. bill ever read as passed by a chamber or both. Every other D.C. action keeps its labels. Stored labels change only after a scrapers image carrying this and a D.C. re-scrape.
- New York resolution version names read as introduced (OPEN-1586, `ddp_states/ny.py` `version_note_stage`): a bare `J`, `K`, `R`, `E`, `C` or `B` number (Senate and Assembly resolutions, procedural resolutions, concurrent resolutions) is the introduced text, stage 0; 3,977 of 30,336 stored New York versions (13.1%) had no stage, now 0, and the 25 `E`/`C` names that `note_stage` read as engrossed or committee-substitute are introduced too. A resolution name with a letter stays unstaged.
- New Hampshire "Version adopted by both bodies" reads as the final-passage stage (OPEN-1573, `ddp_states/nh.py` `version_note_stage`): 320 of 2,343 stored New Hampshire versions (13.7%) had no stage, now 0; every other New Hampshire note keeps its stage.
- text_extract: the archive removes a saved document in the same transaction as the row that supersedes it (same bill, address and `sha256_hash` under a note or date that is no longer a version of the bill; a different text hash stays, the last copy), and `recompute-diff-order` keeps a document under a stale (note, date) out of the lineage for every state, not only Alabama and South Carolina (OPEN-1534).
- Colorado version names read as their stage (OPEN-1560, `ddp_states/co.py` `version_note_stage`): `Revised` and `Rerevised` (the second chamber's amended texts, after `Reengrossed`) are chamber passage ordinals 1 and 2, `Final Act` and `Resolution/Memorial` final passage, `Signed Act` enacted; 1,971 of 3,712 stored versions (53.1%) had no stage, now 0.
- `refresh-extraction` dry run reads each bill's documents in id order, as the `--commit` recompute does (OPEN-1557); before, its `diffs_would_change` moved with the database's row order (Connecticut: 666, 667 or 653). Only the dry-run print changes; stored data does not.
- Vermont's third-reading passage is labelled `passage` (OPEN-1548, `ddp_states/vt.py` `classify_action`): "Read third time and passed" and "Read 3rd time & passed" gain `passage` (239 stored lines); the concurrence lines keep their labels. Stored labels change only after `os-text-extract relabel vt`.
- New Jersey reprint names read as the amendment stage (OPEN-1535, `ddp_states/nj.py` `version_note_stage`): `Reprint SBA 6/28/26 1R` is amendment 1 (ordinal N for `<N>R`); the substitutes and every other shape keep their stage.
- Iowa PDFs are read without their struck-out words (OPEN-1532, `ddp_states/ia.py`): Iowa's extractor is wrapped with Alabama's strike-line reader `read_without_struck_text`, as Oklahoma's is (OPEN-1246); `scripts/open560_compare_struck_text.py` takes `ia`. Stored text changes only after `refresh-extraction ia`.
- New York version names read as their stage (OPEN-1529, `ddp_states/ny.py` `version_note_stage`): a plain bill number (`S77`) is introduced, a trailing letter (`S88A`) is amendment 1, 2, 3 (A, B, C); other shapes stay unstaged.
- archive: `iga.in.gov` (Indiana) is fetched with a browser client name at 20 requests a minute (a `BrowserClientProfile`, like California's, OPEN-1524); the plain client name "Mozilla" was answered with an HTML page instead of the PDF.
- people lint: `--date` is now used (it was accepted and ignored); a legislator whose only role starts after the lint date is a note ("pending: starts DATE"), not an error, and waives one missing seat in their chamber and district; new `--lookahead-days N` re-checks roles and seats on every upcoming date within N days where a role starts or ends or a vacancy runs out. Default behaviour without the flags is unchanged for data without future-dated legislators.
- `TimeScoped.is_active()` takes an optional `as_of` date.
- D.C. "Signed Act" version reads as the enacted stage (OPEN-1562, `ddp_states/dc.py` `version_note_stage`): 495 of 4,116 stored D.C. versions (12.0%) had no stage, now 0; Introduction, Engrossment and Enrollment keep their stage.

## 6.26.5 - Oct 28, 2026
- Add `non-concurrence` to `BILL_ACTION_CLASSIFICATION_CHOICES` (DATA-5822)

## 6.26.4 - Oct 23, 2026

* Support multiple jurisdictions in param in people-to-database command
* Address certificate authority vulnerability in dependencies

## 6.26.3 - Oct 8, 2026

* Add path filter to release workflow so openstates_metadata only publishes when metadata files change

## 6.26.2 - Oct 7, 2026

- Make people-to-database "purge" error more explicit that the operation failed
- Fix bug in people CSV generation handling of adddress/contact info

## 6.26.1 - Sep 30, 2026

- Fix openstates_metadata PyPI publish failure by updating version in pyproject.toml.sample from 2024.10.3 to 2026.9.1

## 6.26.0 - Sep 28, 2026

- Upgrade Python support from 3.9 to 3.13.
- Update flake8 and fix related lint/test issues.

## 6.25.6 - Sep 15, 2026
* Fixes case/punctuation-sensitive committee matching for USA events

## 6.25.5 - Aug 12, 2026
* Disable session report generation to reduce database load

## 6.25.4 - Aug 12, 2026
* Adds indices to opencivicdata_bill on latest_action_date and updated_at to improve sort query
  performance
* Adds logic to avoid unnecessary UPDATE queries on legislative sessions that have not changed.

## 6.25.3 - Jul 16, 2026
* Fixes a resolve_person matching bug when scraper forgets to strip whitespace from person name

## 6.25.2 - Jun 3, 2026
* Adds an --ignore-role-warnings flag to people lint CLI to reduce verbosity

## 6.25.1 - May 5, 2026
* Fixes a syntax error that caused a bug when POSTing data in http-resilience mode, if
  supplying headers or other kwargs.

## 6.25.0 - Apr 14, 2026
* Adds multiple elected official role types for executive branch: treasurer, auditor,
  attorney general, etc..
* Adds RoleType.COUNCILOR legislative role type

## 6.24.7 - Jan 30, 2026
* Add Houlton Band of Indians district to Maine jurisdiction metadata
* Changes to get CI test workflow working again: package/python updates mostly

## 6.24.6 - Dec 15, 2025
* Add generate_bill_namespace() method to standardize bill namespace construction
  based on jurisdiction, legislative session, and identifier.

## 6.24.5 - Sep 5, 2025
* Fix NEW bug introduced by messing with proxy/realtime (python, why would
  you retrieve a value for an env var that you can't encode back to an env var?)

## 6.24.4 - Sep 5, 2025
* Fix same bug but with interaction between archive mode and HTTP proxy

## 6.24.3 - Sep 5, 2025
* Fix bug caused by interaction between usage of 3rd party HTTP proxy and
  realtime storage of output to GCS.
* Fix bug where request output is returned as None in some cases, when using
  --http-resilience mode

## 6.24.2 - Jun 24, 2025
* Change real-time mode to be non-exclusive while we work on refactoring it.
  The --realtime flag will no longer prevent normal import nor prevent the
  --archive logic from working.

## 6.24.1 - Jun 22, 2025
* Update file path for real-time upload. 

## 6.24.0 - Jun 17, 2025
* Incrementally saving scrape output to GCS, if `--realtime` flag is used.
  Uses a default interval of 15 minutes to upload a JSONL file by data class.
  Data classes can be jurisdiction, organization, bill, event, and vote event.

## 6.23.0 - May 21, 2025
* Introduces --http-resilience flag for the os-update command which runs a scraper with techniques to avoid getting
  disconnected from a source server.

## 6.22.3 - May 14, 2025
* Use DAG run start time for archiving scrape output

## 6.22.2 - Apr 25, 2025
* Bug fix due to metadata error during import

## 6.22.1 - Apr 24, 2025
* Add Forward Party as a political party option
* Update PR senate to 28 seats incl 12 at-large
* Update PR senate to 53 seats incl 13 at-large
* Update ND house district to merge 9A and 9B into district 9
* Stop restricting multiple capitol offices

## 6.22.0 - Apr 22, 2025
* Add metadata to scraper output

## 6.21.6 - Apr 21, 2025
* Add informal passage to bill action classification

## 6.21.5 - Apr 9, 2025
* Add to Docker workflow to publish to internal repo as well

## 6.21.4 - Mar 11, 2025
* Remove extra whitespace from query value

## 6.21.3 - Mar 3, 2025

* Purge Committees to database by default

## 6.21.2 - Mar 3, 2025

* Catch Django Settings already configures exception

## 6.21.1 - Mar 1, 2025

* Update people repo cli usage

## 6.21.0 - Feb 28, 2025

* Install git for gitPython dependencies usage

## 6.20.16 - Feb 26, 2025

* Add CLI script to ingest into database from people repo 

## 6.20.15 - Feb 14, 2025

* Committee yaml-to-database cli should be able to update committee name 

## 6.20.14 - Jan 27, 2025

* Allow duplicate items to be imported in import via new runtime flag --allow_duplicates

## 6.20.13 - Dec 27, 2024

* Sanitize phone number for US people scrape.

## 6.20.12 - Nov 22, 2024

* Use transformers to trim incoming strings at import that are too long for DB columns:
    * Bill: document note, version note
    * Event: media note

## 6.20.11 - Nov 15, 2024

* This release was yanked. It involved a database migration that operationally failed,
  and was reverted.

## 6.20.10 - Nov 7, 2024

* Add additional log info re: archiving scrape files to cloud storage

## 6.20.9 - Nov 4, 2024

* Fix bug with import caused by newish "extras" field on scraper

## 6.20.8 - Oct 18, 2024

* Improve resolve bill to capture at least the most recent session

## 6.20.7 - Oct 10, 2024

* Fix matching committee organizations when chamber is specified for an organizational bill sponsor

## 6.20.6 - Sept 18, 2024

* Add steps to publish lightweight openstates-metadata

## 6.20.5 - Sept 18, 2024

* Improve Event to Person matching

## 6.20.4 - Sept 16, 2024

* Add Chamber on Bill Sponsorship matches for people
* Improve Event to Bill matching for Events on last day of session

## 6.20.3 - Aug 27, 2024

* Improve query for searching committee other_names

## 6.20.2 - Aug 14, 2024

* Prevent failure in Google Cloud Storage archiving from failing a scrape/update operation

## 6.20.1 - Aug 2, 2024

* Fix permissions issue caused by slightly wrong usage of GCP storage client code

## 6.20.0 - Aug 1, 2024

* Adds support for --archive flag on os-update to archive a full scrape to google cloud storage bucket

## 6.19.3 - Jul 8, 2024

* Add instructions on DB migrations to docs
* Change schema to fix two DB issues:
    * Event Document `note` changed to Text type to avoid character limit errors
    * Vote Event `dedupe_key` index added to improve performance on Vote Event lookups during import

## 6.19.2 - Jun 7, 2024

* Turn off archiving processed realtime bills by default.

## 6.19.0 - April 5, 2024

* Adds a new CLI tool that can be called to resolve unresolved bill-to-bill relationships in the openstates DB

## 6.18.5 - March 29, 2024

* other_name in committee matching
* swap getargspec for getfullargspec on Update

## 6.18.4 - March 25, 2024

* Rollback on committee matching

## 6.18.3 - March 25, 2024

* Add other_names to committee matching for Event Imports

## 6.18.2

* Maine (ME): add a tribal representative district to the jurisdiction metadata

## 6.18.1 - January 24, 2024

* Stop validating the repeated use of the same phone number in People offices data

## 6.18.0 - January 24, 2024

* People: add distinct mailing classification options (district-mail, capitol-mail) and home classification to offices
* Docs: Add debug instructions for the update command by @jessemortenson in #119

## 6.17.9 - October 26, 2023

* allow postimport hook to be skipped in os-update command

## 6.17.8 - October 16, 2023

* set application_name for better performance monitoring

## 6.17.5 - August 9, 2023

* Add new bill statuses to validation

## 6.17.4 - August 2, 2023

* Small territory fixes

## 6.17.3 - August 1, 2023

* update pyyaml dependency

## 6.17.2 - August 1, 2023

* Support additional territories in db init

## 6.17.0 - July 14, 2023

* Add additional US territory support#113

## 6.16.5 - May 16, 2023

* update logs on import

## 6.16.4 - April 12, 2023

* check abbr on division creation

## 6.16.3 - April 12, 2023

* change name lookup

## 6.16.2 - April 11, 2023

* Correct initdb for ZA

## 6.16.1 - April 11, 2023

* Init metadata for ZA

## 6.16.0 - April 7, 2023

* Add metadata for ZA

## 6.15.4 - February 21, 2023

* Update bill action classification options

## 6.15.3 - February 14, 2023

* Update MA metadata

## 6.15.2.3 - February 13, 2023

* Change to force deploy

## 6.15.2.2 - February 13, 2023

* Bump version correctly

## 6.15.2.1 - February 13, 2023

* Fix CI bug

## 6.15.2 - February 13, 2023

* Update legacy district ids & seats
* Add database migrations & metadata updates to release steps

## 6.15.1 - February 6, 2023

* Fix boto3 library usage for realtime consumption
* Add CLI tool for manual JSON schema validation

## 6.15.0 - February 1, 2023

* Updated Districts for NH

## 6.14.9 - January 31, 2023

* Updated Districts for PR, MD, MA, NH, ID, ND, VT

## 6.14.8 - January 30, 2023

* Realtime Bills Metrics Update

## 6.14.7 - January 30, 2023

* Updated Districts for MA and VT

## 6.14.6 - January 25, 2023

* skip bad tags

## 6.14.3.1 - January 25, 2023

* revert nomination event type

## 6.14.2 - January 24, 2023

* add nomination as valid event type

## 6.14.1 - January 20, 2023

* update to metadata for MD

## 6.14.0 - January 11, 2023

* update to metadata for MA, MD, ND, NH, US, VT, WV, WY

## 6.13.9 - January 10, 2023

* add SQS for batching

## 6.13.8 - January 9, 2023

* update us legacy districts

## 6.13.7 - January 9, 2023

* update us district numbers

## 6.13.5 - January 4, 2023

* check for congress bio info existing before assigning values

## 6.13.4 - January 3, 2023

* properly handle bad UUIDs in event objects

## 6.13.3 - December 28, 2022

* session key bug fix

## 6.13.2 - December 22, 2022

* Actually set timeout on JWT tokens
* clean up instrumentation endpoint

## 6.13.1 - December 21, 2022

* fix import bug

## 6.13.0 - December 20, 2022

* emit stat data as scrapers run

## 6.12.0 - December 15, 2022

* adds realtime bill yield

## 6.11.1 - July 11, 2022

* update dependency
* decrease size of dockerfile

## 6.11.0 - June 30, 2022

* update dependency
* add additional parties for NY senate
* allow returning None objects in scrapes
* skip objects with unresolved ID error

## 6.10.12 - April 25, 2022

* update django dependency

## 6.10.11 - March 14, 2022

* FL: Fix text extraction
* move scrapelib dependency to Civic Eagle forked repo

## 6.10.10 - March 8, 2022

* add wikidata to people ids

## 6.10.9 - February 16 2022

* test for rylie

## 6.10.8 - February 10 2022

* loosen version requirements for spatula

## 6.10.7 - February 3 2022

* fix https://github.com/openstates/issues/issues/598, committees with duplicate names

## 6.10.6 - January 31 2022

* update click dependency

## 6.10.5 - January 21 2022

* US text extraction enabled
* fix for openstates/issues#608

## 6.10.4 - January 11 2022

* fix typo in 6.10.3 release

## 6.10.3 - January 11 2022

* fix for subcommittee memberships not being ignored on person import
* special case fix for extracting bill text from California (openstates/issues#147)

## 6.10.2 - January 3 2022

* fixes for people merging
* handle null committees in committee merge/scrape
* allow executives to have inactive roles too for linting purposes

## 6.10.1 - December 20 2021

* add committees to os-scrape command
* improve committee merging

## 6.10.0 - December 15 2021

* add prototype os-scrape command to help with people updates
* people model fix for empty URL validation
* people model fix for new suffixes
* add --reset-offices flag for people merging when office data has changed significantly
* lots of improvements to os-people merge's automation

## 6.9.2 - November 29 2021

* improve committee membership validation
* add migration to os-initdb

## 6.9.1 - November 17 2021

* fix for bad phone numbers in update-us

## 6.9.0 - November 9 2021

* OSEP #2: add citation support to Bill
* several test fixes for OS committee changes
* fix for update-us

## 6.8.2 - November 8 2021

* os-committee linting improvements
* os-committee merge avoids duplicates

## 6.8.1 - November 4 2021

* fix for circular import in openstates.metadata

## 6.8.0 - October 26 2021

* OSEP #8: add LegislativeSession.active flags
* running a scraper without a session will now run active sessions instead of "latest"
* removal of BillScraper.latest_session in favor of new session injection
* replace scrape.Jurisdiction with scrape.State, which was formerly in scrapers.utils

## 6.7.0 - October 13 2021

* remove PersonContactDetail entirely, completing OSEP #6

## 6.6.1 - October 12 2021

* bugfix for openstates.data django app with new PersonOffice model
* bugfix for us-to-yaml addresses missing names

## 6.6.0 - October 8 2021

* implement core parts of OSEP #6: switch to Person.offices from Person.contact_details
* bugfixes for committee merge with joint committees & case-insensitive matching

## 6.5.3 - September 24 2021

* bugfix for EventImporter.postimport being called after bill-only scrapes

## 6.5.2 - September 23 2021

* bugfix for duplicates on Event importer
* fix for bill matching on Event importer
* speed up imports when there are no bills in import

## 6.5.1 - September 22 2021

* import fix for committee_id on scraped events
* enable import of events by default in os-update

## 6.5.0 - September 21 2021

* allow raising `EmptyScrape` to end a scrape without 'no objects returned' error
* added `upstream_id` to Event model
* add classification parameter to `Event.add_document`
* fix up `Event.add_media_link` parameters to be uniform (including classification)
* added `Event.add_bill` helper method
* `os-people-to-yaml` is now part of `os-people merge`
* Events imports now include soft-deletion of events that are not included in latest scrape

## 6.4.1 - August 19 2021

* committee merge bugfix for parent committees
* normalize whitespace in committee names/members
* add --fix flag to committee lint

## 6.4.0 - August 2 2021

* fix os-us-to-yaml phone numbers
* added latest_bill_update and latest_people_update to Jurisdiction table
  (these fields are now automatically updated when os-update or os-people
  update the relevant tables)
* moved openstates.reports into openstates.data

## 6.3.4 - August 2 2021

* fix os-us-to-yaml with no office details

## 6.3.3 - August 1 2021

* fix for OS_PEOPLE_DIRECTORY setting detection
* fix committee import to include extras

## 6.3.2 - July 20 2021

* stop auto-purging committees

## 6.3.1 - July 19 2021

* add linting check for committee homepages
* committees will always have classification in file
* fix committee linting/import/etc. to set parent key to an ocd-organization ID

## 6.3.0 - July 14 2021

* fix for committee parent/subcommittee in ScrapeCommittee
* committees in os-us-to-yaml
* committees linting includes warnings now

## 6.2.1 - July 7 2021

* refactor openstates.people into openstates.models and openstates.utils

## 6.2.0 - July 5 2021

* refactor openstates.people into openstates.models and openstates.utils

## 6.1.0 - July 2 2021

* committee database imports
* add support for scraping subcommittees
* set charset on CSV uploads

## 6.0.3 - June 3 2021

* fix for ScrapeCommittee add_link/add_source

## 6.0.2 - June 2 2021

* improved use of typing, which will now be enforced going forward
* added --save-all flag to os-people lint
* us legislators script fixes
* fix boto being initialized if not used

## 6.0.1 - May 25 2021

* bugfix for os-people's get_all_abbreviations()

## 6.0.0 - May 25 2021

* bump to Python 3.9
* move openstates/text-extraction repository into openstates.fulltext
* move openstates/people tools into openstates.cli and openstates.people

## 5.11.1 - May 10 2021

* add obsolete US districts to metadata

## 5.11.0 - May 10 2021

* add US territories to metadata

## 5.10.0 - April 27 2021

* backwards incompatible migration needed: Organization fields JSON-ized (part of OSEP #4)
* updates to work with Django 3.2
* warnings on duplicate sponsors

## 5.9.4 - April 13 2021

* case-insensitive person matching

## 5.9.3 - April 12 2021

* improvement for person matching to restrict to legislative roles

## 5.9.2 - April 12 2021

* fix for organization sponsors on import

## 5.9.1 - April 12 2021

* fix for get_seen_sessions error introduced in 5.9.0

## 5.9.0 - April 12 2021

* improved Person resolution in importers
* added typing to openstates.metadata
* added typing to openstates.importers

## 5.8.2 - April 7 2021

* fix for microsecond replacement on date

## 5.8.1 - April 6 2021

* fix_bill_id fixed for US bills
* strip microseconds from datetimes in JSON output

## 5.8.0 - April 5 2021

* remaining implementation of OSEP #5
    * remove pupa_id backwards compatibility
    * migration: drop reports.Identifier
* Add veto and veto-override vote classifications

## 5.7.1 - April 5 2021

* bugfix for typo in scrape schema in 5.7.0

## 5.7.0 - April 2 2021

* Implementation of OSEP #5
    * migration: added dedupe_key to replace pupa_id
    * added dedupe_key to replace pupa_id in scrape as well
    * alter import logic to stop using reports.Identifier

## 5.6.0 - March 23 2021

* add support for US jurisdiction

## 5.5.3 - February 10 2021

* add 'related' as additional bill relation type (openstates/issues#181)

## 5.5.2 - February 8 2021

* subjects are now sorted automatically in output JSON

## 5.5.1 - February 4 2021

* classifications are now sorted automatically in output JSON

## 5.5.0 - February 3 2021

* EventAgendaItem.order converted to be an integer (migration required)

## 5.4.1 - February 3 2021

* bugfix for openstates/issues#171 where updated_at is churning
  when there are two identical actions

## 5.4.0 - January 20 2021

* update PR senate at-large, 11 senators again

## 5.3.0 - December 30 2020

* update MA district metadata, openstates-core#18
* AZ & NM timezone updates from upstream python-us

## 5.2.1 - November 30 2020

* set Django time zone to UTC by default
* remove unused OrderVoteEvent class

## 5.2.0 - October 28 2020

* add top-level email field to Person

## 5.2.0 - October 28 2020

* add top-level email field to Person

## 5.1.0 - September 23 2020

* disallow bill duplicates that are in opposite chambers
* correct issues with jurisdiction and organization enums
* schema change: add BillDocument and BillVersion classification options
* fix Django 3.1 warnings

## 5.0.3 - September 21 2020

* fix Jurisdiction creation classification

## 5.0.2 - September 14 2020

* fix typo in admin.py for bills
* removed some bad field references

## 5.0.0 - September 14 2020

* merge openstates_metadata into openstates.metadata
* large database cleanup:
    * remove unused fields:
        * BillAbstract.date
        * BillAction.extras
        * BillIdentifier.scheme & note
        * Jurisdiction.feature_flags
        * Membership.label
        * Organization.image, founding_date, dissolution_date
        * Person.summary
        * PersonContactDetail.label
        * Post.start_date & end_date
        * VoteEvent.end_date
        * BillDocumentLink & BillVersionLink.text
        * *.locked_fields
    * add VoteEvent.order

## 4.8.0 - August 21 2020

* remove GIS dependency, alter (unused) EventLocation model accordingly

## 4.7.1 - August 5 2020

* remove person_role_division_id
* fix Person.objects.active()

## 4.7.0 - August 4 2020

* make os-initdb idempotent (and test it!)
* schema change: add Person.current_jurisdiction_id & Person.current_role

## 4.6.0 - July 22 2020

* schema change: allow Jurisdictions to exist without Divisions

## 4.5.1 - June 23 2020

* fix clean_whitespace type issues

## 4.5.0 - June 22 2020

* add 'warn' behavior, now default, to add_version_link/add_document_link
* strip whitespace from all data when being saved
* re-enable VoteEvent classification validation
* start & end date required on legislative_sessions

## 4.4.3 - June 16 2020

* bugfix for member_of with post

## 4.4.2 - May 1 2020

* bugfix for os-update importer crashing

## 4.4.1 - April 30 2020

* bugfix for Person.member_of returning duplicates

## 4.4.0 - April 29 2020

* simplify org and person import code as part of refactor
* add Person.current_state
* alter Bill computed fields to be null if unset
* update Person queries to make use of new computed fields
* bugfix for os-update-computed
* bugfix for LegislativeSession in admin

## 4.3.2 - April 25 2020

* improve update computed command
* add BaseImporter.update_computed_fields
* fix return code

## 4.3.1 - April 23 2020

* make new fields temporarily nullable
* fix updated-computed init_django bug

## 4.3.0 - April 23 2020

* add computed fields on Person model
* add computed fields on Bill model
* Person.current_role no longer requires database lookups
* add os-updated-computed command that updates computed fields

## 4.2.0 - April 22 2020

* remove some completely unused fields & models
* add Person current_role, active, current_legislators_with_roles, and search helpers
* remove some unused importer code for Memberships and Posts

## 4.1.1 - April 14 2020

* create executive org on initdb
* allow for dynamic module to handle scrape output instead of JSON dump

## 4.1.0 - April 8 2020

* add os-initdb to get a database with core models in place
* remove old loaddivisions management command
* bugfixes for admin view URLs

## 4.0.1 - April 6 2020

* fix reports tablenames to match old pupa tablenames for now to keep backwards compatibility

## 4.0.0 - April 2 2020

* first release of combined project - essentially without changes

  Prior to 4.0, was two projects:
    * https://github.com/opencivicdata/python-opencivicdata/blob/master/CHANGELOG.md
    * https://github.com/opencivicdata/pupa/blob/master/CHANGELOG.md

  Code in those projects is subject to the license files in the root of the repository.
