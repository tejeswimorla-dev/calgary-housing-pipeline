"""Central settings: API endpoints, series IDs and defaults.

Keeping these in one place means tests and the CLI share the same values,
and changing a dataset ID never requires touching pipeline logic.
"""

from pathlib import Path

# City of Calgary Open Data (Socrata SODA API) - Building Permits
PERMITS_URL = "https://data.calgary.ca/resource/c2es-76ed.json"
PERMITS_PAGE_SIZE = 10_000

# Columns we keep. We deliberately drop applicant/contractor names (personal
# data we do not need) and the large geometry text columns.
PERMIT_COLUMNS = [
    "permitnum",
    "statuscurrent",
    "applieddate",
    "issueddate",
    "completeddate",
    "permittype",
    "permitclassmapped",
    "workclassgroup",
    "housingunits",
    "estprojectcost",
    "totalsqft",
    "communitycode",
    "communityname",
    "latitude",
    "longitude",
    ":updated_at",  # Socrata system field: when this row last changed
]

# Bank of Canada Valet API
BOC_URL = "https://www.bankofcanada.ca/valet/observations/{series}/json"
BOC_SERIES = {
    "V39079": "Target for the overnight rate",
    "V80691311": "Prime rate",
    "V80691335": "Conventional mortgage, 5-year",
}

# Pipeline defaults
DEFAULT_DB_PATH = Path("data/housing.db")
DEFAULT_REPORT_DIR = Path("reports")
DEFAULT_START_DATE = "2024-01-01"  # first-run backfill window
HTTP_TIMEOUT_SECONDS = 60
