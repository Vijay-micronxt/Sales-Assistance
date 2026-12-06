"""App-wide names. Nothing here may name an industry, product or policy."""

MODULE = "AI Sales"

ROLE_ADMIN = "AIS Administrator"
ROLE_MANAGER = "AIS Campaign Manager"
ROLE_REVIEWER = "AIS Reviewer"
ROLE_SALES = "AIS Sales User"
ROLE_AUDITOR = "AIS Auditor"
ROLES = (ROLE_ADMIN, ROLE_MANAGER, ROLE_REVIEWER, ROLE_SALES, ROLE_AUDITOR)

# Roles that may change configuration content while a record is a Draft.
EDITOR_ROLES = frozenset({ROLE_ADMIN, ROLE_MANAGER})
# Roles that may approve claims and move records through review.
REVIEW_ROLES = frozenset({ROLE_ADMIN, ROLE_REVIEWER})
# Roles that see configuration in every workflow state.
FULL_VIEW_ROLES = frozenset({ROLE_ADMIN, ROLE_MANAGER, ROLE_REVIEWER, ROLE_AUDITOR, "System Manager"})

STATUS_FIELD = "ais_status"
DRAFT, IN_REVIEW, PUBLISHED, RETIRED = "Draft", "In Review", "Published", "Retired"
STATES = (DRAFT, IN_REVIEW, PUBLISHED, RETIRED)

# Versioned, workflow-controlled configuration DocTypes.
CONFIG_DOCTYPES = (
	"AIS Industry Profile",
	"AIS Business Category",
	"AIS Pain Point",
	"AIS Product",
	"AIS Solution Mapping",
	"AIS Scoring Model",
	"AIS Communication Policy",
	"AIS Lead Source",
	"AIS Follow-up Policy",
)

# Roles that manage campaigns, data-quality findings and everyone's lists.
MANAGER_ROLES = frozenset({ROLE_ADMIN, ROLE_MANAGER})
# Roles that see every campaign, prospect and follow-up item.
ALL_CAMPAIGNS_ROLES = frozenset({ROLE_ADMIN, ROLE_MANAGER, ROLE_AUDITOR, "System Manager"})

OPEN_LEAD_STATUSES = ("Lead", "Open", "Replied", "Interested")
CLOSED_PROSPECT_STAGES = ("Disqualified", "Converted")

VERSION_DOCTYPE = "AIS Config Version"
VERSION_PUBLISHED, VERSION_SUPERSEDED, VERSION_RETIRED = "Published", "Superseded", "Retired"
