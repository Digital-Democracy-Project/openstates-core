from django.db import models
from django.contrib.postgres.fields import ArrayField
from django.contrib.postgres.search import SearchVectorField
from django.contrib.postgres.indexes import GinIndex


from .base import (
    OCDBase,
    LinkBase,
    OCDIDField,
    RelatedBase,
    RelatedEntityBase,
    MimetypeLinkBase,
)
from .people_orgs import Organization
from .jurisdiction import LegislativeSession
from .. import common


class Bill(OCDBase):
    id = OCDIDField(ocd_type="bill")
    legislative_session = models.ForeignKey(
        LegislativeSession,
        related_name="bills",
        # sessions should be hard to delete
        on_delete=models.PROTECT,
    )
    identifier = models.CharField(max_length=100)

    title = models.TextField()

    from_organization = models.ForeignKey(
        Organization,
        related_name="bills",
        null=True,
        # chambers should be hard to delete
        on_delete=models.PROTECT,
    )
    # check that array values are in enum?
    classification = ArrayField(base_field=models.TextField(), blank=True, default=list)
    subject = ArrayField(base_field=models.TextField(), blank=True, default=list)
    citations = models.JSONField(default=dict, blank=True)

    # computed fields
    first_action_date = models.CharField(max_length=25, default=None, null=True)
    latest_action_date = models.CharField(max_length=25, default=None, null=True)
    latest_action_description = models.TextField(default="")
    latest_passage_date = models.CharField(max_length=25, default=None, null=True)
    # BROKER-539: the bill's stage, from its actions (utils/bill_stage.py has the contract); NULL until computed
    stage = models.CharField(max_length=20, default=None, null=True)
    stage_number = models.SmallIntegerField(default=None, null=True)
    stage_group = models.CharField(max_length=20, default=None, null=True)
    stopped_in = models.CharField(max_length=20, default=None, null=True)

    def __str__(self):
        return "{} in {}".format(self.identifier, self.legislative_session)

    class Meta:
        db_table = "opencivicdata_bill"
        index_together = [["from_organization", "legislative_session", "identifier"]]
        indexes = [
            models.Index(
                fields=["latest_action_date"],
                name="opencivicdata_bill_latest_action_idx",
            ),
            models.Index(
                fields=["updated_at"],
                name="opencivicdata_bill_updated_at_idx",
            ),
            # BROKER-539: api-v3's six-way stage_group filter (migration 0054, built CONCURRENTLY)
            models.Index(fields=["stage_group"], name="opencivicdata_bill_stage_idx"),
        ]


class BillAbstract(RelatedBase):
    bill = models.ForeignKey(Bill, related_name="abstracts", on_delete=models.CASCADE)
    abstract = models.TextField()
    note = models.TextField(blank=True)

    def __str__(self):
        return "{0} abstract".format(self.bill.identifier)

    class Meta:
        db_table = "opencivicdata_billabstract"


class BillTitle(RelatedBase):
    bill = models.ForeignKey(
        Bill, related_name="other_titles", on_delete=models.CASCADE
    )
    title = models.TextField()
    note = models.TextField(blank=True)

    def __str__(self):
        return "{0} ({1})".format(self.title, self.bill.identifier)

    class Meta:
        db_table = "opencivicdata_billtitle"


class BillIdentifier(RelatedBase):
    bill = models.ForeignKey(
        Bill, related_name="other_identifiers", on_delete=models.CASCADE
    )
    identifier = models.CharField(
        max_length=300,
        help_text="A unique identifier developed by an upstream or third party source.",
    )

    class Meta:
        db_table = "opencivicdata_billidentifier"


class BillAction(RelatedBase):
    bill = models.ForeignKey(Bill, related_name="actions", on_delete=models.CASCADE)
    organization = models.ForeignKey(
        Organization,
        related_name="actions",
        # don't let an org delete wipe out a bunch of bill actions
        on_delete=models.PROTECT,
    )
    description = models.TextField()
    date = models.CharField(max_length=25)  # YYYY-MM-DD HH:MM:SS+HH:MM
    classification = ArrayField(
        base_field=models.TextField(), blank=True, default=list
    )  # enum
    order = models.PositiveIntegerField()

    class Meta:
        db_table = "opencivicdata_billaction"
        ordering = ["order"]

    def __str__(self):
        return "{0} action on {1}".format(self.bill.identifier, self.date)


class BillActionRelatedEntity(RelatedEntityBase):
    action = models.ForeignKey(
        BillAction, related_name="related_entities", on_delete=models.CASCADE
    )

    def __str__(self):
        return "{0} related to {1}".format(self.entity_name, self.action)

    class Meta:
        db_table = "opencivicdata_billactionrelatedentity"


class RelatedBill(RelatedBase):
    bill = models.ForeignKey(
        Bill, related_name="related_bills", on_delete=models.CASCADE
    )
    related_bill = models.ForeignKey(
        Bill,
        related_name="related_bills_reverse",
        null=True,
        # if related bill goes away, just unlink the relationship
        on_delete=models.SET_NULL,
    )
    identifier = models.CharField(max_length=100)
    # not a FK in case we don't know the session yet
    legislative_session = models.CharField(max_length=100)
    relation_type = models.CharField(
        max_length=100, choices=common.BILL_RELATION_TYPE_CHOICES
    )
    ddp_relation_label = models.CharField(
        max_length=100,
        null=True,
        blank=True,
        help_text=(
            "OPEN-640: the legislature's own word for this link, as its site shows it (\"Identical bill\", \"Similar\", "
            "\"Compare\", \"companion bill(s) passed\"), kept beside relation_type, which stays DDP's two-value rule "
            "(only what the legislature calls a companion is a companion). Written by a scraper that passes "
            "add_related_bill(..., label=); null when the scraper has none, and on rows saved before this column existed."
        ),
    )

    def __str__(self):
        return "relationship of {} to {} ({})".format(
            self.bill, self.related_bill, self.relation_type
        )

    class Meta:
        db_table = "opencivicdata_relatedbill"


class BillSponsorship(RelatedEntityBase):
    bill = models.ForeignKey(
        Bill, related_name="sponsorships", on_delete=models.CASCADE
    )
    primary = models.BooleanField(default=False)
    classification = models.CharField(max_length=100)  # enum?

    def __str__(self):
        return "{} ({}) sponsorship of {}".format(
            self.name, self.entity_type, self.bill
        )

    class Meta:
        db_table = "opencivicdata_billsponsorship"


class BillDocument(RelatedBase):
    bill = models.ForeignKey(Bill, related_name="documents", on_delete=models.CASCADE)
    note = models.CharField(max_length=300)
    date = models.CharField(max_length=10)  # YYYY[-MM[-DD]]
    classification = models.CharField(
        max_length=100, choices=common.BILL_DOCUMENT_CHOICES, blank=True
    )
    extras = models.JSONField(default=dict, blank=True)

    def __str__(self):
        return "{0} document of {1}".format(self.date, self.bill)

    class Meta:
        db_table = "opencivicdata_billdocument"


class BillVersion(RelatedBase):
    bill = models.ForeignKey(Bill, related_name="versions", on_delete=models.CASCADE)
    note = models.CharField(max_length=300)
    date = models.CharField(max_length=10)  # YYYY[-MM[-DD]]
    classification = models.CharField(
        max_length=100, choices=common.BILL_VERSION_CHOICES, blank=True
    )
    extras = models.JSONField(default=dict, blank=True)

    def __str__(self):
        return "{0} version of {1}".format(self.date, self.bill)

    class Meta:
        db_table = "opencivicdata_billversion"


class BillDocumentLink(MimetypeLinkBase):
    document = models.ForeignKey(
        BillDocument, related_name="links", on_delete=models.CASCADE
    )

    def __str__(self):
        return "{0} for {1}".format(self.url, self.document.bill)

    class Meta:
        db_table = "opencivicdata_billdocumentlink"


class BillVersionLink(MimetypeLinkBase):
    version = models.ForeignKey(
        BillVersion, related_name="links", on_delete=models.CASCADE
    )

    def __str__(self):
        return "{0} for {1}".format(self.url, self.version)

    class Meta:
        db_table = "opencivicdata_billversionlink"


class BillSource(LinkBase):
    bill = models.ForeignKey(Bill, related_name="sources", on_delete=models.CASCADE)

    class Meta:
        db_table = "opencivicdata_billsource"


class SearchableBill(models.Model):
    """
    This model associates a single version's text with a given bill.

    This is done for a few reasons:
        * bills with multiple versions aren't weighted more heavily than others
        * this makes querying quite a bit more efficient (no need to deduplicate results)

    We'll also store error results, assuming that they're somewhat persistent.

    Superseded by `BillVersionDocument` for permanent per-version archival (PLAN-bill-document-
    provenance.md, Phase 1) — this model is a `OneToOneField(Bill)` and structurally can't hold
    more than one retained version per bill, and its `version_link` FK cascades to delete this
    row whenever the importer wipes/recreates `BillVersionLink` rows (i.e. on any amendment).
    Kept as-is (still populated by the existing `sample`/`test`/`update` CLI commands) until the
    new pipeline is validated on one jurisdiction and this is safe to retire.
    """

    bill = models.OneToOneField(
        Bill, related_name="searchable", null=True, on_delete=models.CASCADE
    )
    version_link = models.OneToOneField(
        BillVersionLink, related_name="searchable", null=True, on_delete=models.CASCADE
    )

    search_vector = SearchVectorField(default=None)
    all_titles = models.TextField(default="")
    raw_text = models.TextField(default="")
    is_error = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "opencivicdata_searchablebill"
        indexes = [GinIndex(name="search_index", fields=["search_vector"])]


class BillVersionDocument(models.Model):
    """
    Permanent, per-version archive of a bill's original document and extracted text
    (PLAN-bill-document-provenance.md, Phase 1).

    Deliberately NOT a FK to `BillVersion`/`BillVersionLink` — those rows get deleted and
    recreated with new primary keys every time a bill's version list changes at all (the
    importer's default wipe-and-recreate behavior for any related collection not listed in
    `merge_related`), so they aren't a stable identity to key archival data off of. Identified
    instead by content: the bill (stable) plus `version_note` + `version_date` + `source_url`,
    matching the in-run link-dedup logic scrapers already use (`scrape/base.py`'s
    `_add_associated_link`). A single logical version (e.g. "Introduced") can have more than one
    row here if the legislature publishes more than one file for it (e.g. a PDF and an HTML
    copy) — that's expected, not a conflict.
    """

    bill = models.ForeignKey(
        Bill, related_name="version_documents", on_delete=models.CASCADE
    )
    version_note = models.CharField(max_length=300)
    version_date = models.CharField(
        max_length=10
    )  # YYYY[-MM[-DD]], matches BillVersion.date
    source_url = models.URLField(max_length=2000)
    media_type = models.CharField(max_length=100, blank=True)

    raw_text = models.TextField(default="")
    is_error = models.BooleanField(default=False)

    sha256_hash = models.CharField(max_length=64, null=True, blank=True)
    archive_location = models.CharField(
        max_length=500,
        null=True,
        blank=True,
        help_text="S3 URI once uploaded to Glacier Deep Archive (Phase 2). Null until archived.",
    )
    archived_at = models.DateTimeField(null=True, blank=True)

    ocr_applied = models.BooleanField(default=False)
    ocr_version = models.CharField(max_length=100, null=True, blank=True)

    diff_from_previous_version = models.TextField(
        null=True,
        blank=True,
        help_text=(
            "difflib.unified_diff() of this version's raw_text against the immediately-"
            "preceding version's raw_text (added 2026-07-20). Null if no prior version exists "
            "to diff against (first version ever archived, or a gap predating this pipeline "
            "going live), or if that preceding version's position in the lineage couldn't be "
            "determined with confidence (OPEN-34 -- see archive_bill_versions()'s "
            "_version_sort_key()/_STAGE_UNKNOWN in openstates/cli/text_extract.py). 'Previous' "
            "is defined by that content-based ordering, never by bill.versions.all()'s own "
            "(unreliable) row order."
        ),
    )

    is_bill_version = models.BooleanField(
        null=True,
        blank=True,
        help_text=(
            "OPEN-492: whether this document is a real bill version (True) or a procedural paper "
            "such as an amendment list or comparison sheet (False), decided once by the archiver "
            "from openstates/utils/version_ordering.py's per-state rules "
            "(is_bill_version()) and stored here so readers never keep a list of their own. "
            "Null means not decided yet (a row saved before this column existed, until "
            "`recompute-diff-order <state> --commit` fills it)."
        ),
    )

    diff_baseline_id = models.IntegerField(
        null=True,
        blank=True,
        help_text=(
            "OPEN-539: the id of the ddp_bill_version_document row this row's "
            "diff_from_previous_version was actually computed against (same bill), written in "
            "the same statement as the comparison by the archiver and by "
            "`recompute-diff-order`. Null when there is no stored comparison (a bill's first "
            "version, a not-a-version paper, an unknown stage), and on a comparison stored "
            "before this column existed until `recompute-diff-order <state> --baseline-only "
            "--commit` stamps it. A plain id, not a foreign key: no constraint or index on "
            "the table; a removed baseline row clears it (archiver retry, "
            "remove-stale-documents)."
        ),
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.version_note} ({self.version_date}) of {self.bill.identifier}"

    class Meta:
        db_table = "ddp_bill_version_document"
        constraints = [
            models.UniqueConstraint(
                fields=["bill", "version_note", "version_date", "source_url"],
                name="unique_bill_version_document",
            )
        ]
        indexes = [
            models.Index(fields=["bill", "version_note", "version_date"]),
        ]


class BillDocumentNotFound(models.Model):
    """
    OPEN-506: a bill document address the site answered "not found" (HTTP 404), so the archiver
    stops asking for it on every run.

    Only jurisdictions that opt in (`_REMEMBERS_NOT_FOUND` in openstates/cli/text_extract.py)
    write or read these rows. Massachusetts lists about 20 bill PDFs that never existed on
    malegislature.gov; on most days the site answers 404 at once, but on some days it does not
    answer at all for them, and five of those no-answers in a row ended the whole archive run
    (OPEN-323's guard) with nothing saved. A remembered address is skipped and asked again only
    after `last_checked_at` is old enough; a successful fetch deletes the row.
    """

    source_url = models.URLField(max_length=2000, unique=True)
    first_not_found_at = models.DateTimeField()
    last_checked_at = models.DateTimeField()

    def __str__(self):
        return self.source_url

    class Meta:
        db_table = "ddp_bill_document_not_found"
