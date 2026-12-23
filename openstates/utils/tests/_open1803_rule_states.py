# The 14 jurisdictions that get (or will get) their own version tie rule in the OPEN-1803 family,
# by the jurisdiction names the frozen fixtures use. Each state's own tests cover its own keys, so the
# frozen "other states keep the whole key" tests skip these: a later PR re-keying one of them must
# not break an earlier PR's fixture. Add a state here in the PR that gives it a rule.
RULE_STATES = (
    "Michigan",
    "New Hampshire",
    "Wisconsin",
    "Florida",
    "Illinois",
    "Oregon",
    "Minnesota",
    "Vermont",
    "New Jersey",
    "North Dakota",
    "United States",
    "New Mexico",
    "Iowa",
    "West Virginia",
)
