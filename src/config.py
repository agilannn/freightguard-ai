"""Central configuration and domain constants for FreightGuard AI."""

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
PACKETS_DIR = DATA_DIR / "packets"
UPLOADS_DIR = DATA_DIR / "uploads"
ARTIFACTS_DIR = BASE_DIR / "artifacts"
PLOTS_DIR = ARTIFACTS_DIR / "plots"

RATE_CARDS_PATH = DATA_DIR / "rate_cards.json"
DATASET_PATH = DATA_DIR / "freight_dataset.csv"
MANIFEST_PATH = DATA_DIR / "pdf_manifest.json"
MODELS_PATH = ARTIFACTS_DIR / "anomaly_models.joblib"
BENCHMARK_JSON_PATH = ARTIFACTS_DIR / "benchmark_report.json"
BENCHMARK_MD_PATH = ARTIFACTS_DIR / "benchmark_summary.md"

RANDOM_SEED = 42

# Ensure core directories exist at runtime
for _dir in (DATA_DIR, PACKETS_DIR, UPLOADS_DIR, ARTIFACTS_DIR, PLOTS_DIR):
    _dir.mkdir(parents=True, exist_ok=True)

# Audit cost assumptions (INR) for cost-weighted evaluation
FALSE_POSITIVE_REVIEW_COST = 350.0  # Manual auditor review time per flagged invoice
FALSE_NEGATIVE_LEAKAGE_MULTIPLIER = 1.0  # Full unrecovered overcharge lost
WEIGHT_TOLERANCE_PCT = 0.03  # 3% legitimate scale variance
RATE_TOLERANCE_PCT = 0.01  # 1% rounding/currency tolerance
FSC_TOLERANCE_ABS = 0.012  # 1.2 percentage-point index tolerance

# Canonical logistics hubs & aliases (used to simulate messy real-world BoL/Invoice text)
HUB_ALIASES = {
    "INNSA": ["INNSA", "JNPT Nhava Sheva", "Nhava Sheva Port", "Mumbai JNPT"],
    "INMAA": ["INMAA", "Chennai Port", "MAA Freight Hub", "Chennai Harbour"],
    "INDEL": ["INDEL", "Delhi ICD Tughlakabad", "NCR Hub Delhi", "TKD ICD"],
    "INBLR": ["INBLR", "Bengaluru ICD", "BLR Whitefield Hub", "Bangalore Logistics Park"],
    "INCCU": ["INCCU", "Kolkata Haldia Port", "CCU Dock Complex", "Kolkata Freight Hub"],
    "INHYD": ["INHYD", "Hyderabad Shamshabad Hub", "HYD Inland Depot", "Hyderabad Cargo"],
    "INPNQ": ["INPNQ", "Pune Chakan Hub", "PNQ Auto Park", "Pune Freight Terminal"],
    "INAMD": ["INAMD", "Ahmedabad Sanand Hub", "AMD ICD Khodiyar", "Ahmedabad Depot"],
}

CARRIER_PROFILES = [
    {
        "carrier_id": "CAR-01",
        "name": "Apex Cargo Lines",
        "aliases": ["Apex Cargo Lines", "APEX CARGO PVT LTD", "Apex Cargo"],
        "reliability": 0.94,
        "base_multiplier": 1.00,
    },
    {
        "carrier_id": "CAR-02",
        "name": "Bharat Freightways",
        "aliases": ["Bharat Freightways", "BHARAT FREIGHTWAYS LLP", "BFW Logistics"],
        "reliability": 0.89,
        "base_multiplier": 0.96,
    },
    {
        "carrier_id": "CAR-03",
        "name": "Coastal Express Logistics",
        "aliases": ["Coastal Express Logistics", "COASTAL EXPRESS", "CEL Freight"],
        "reliability": 0.86,
        "base_multiplier": 1.03,
    },
    {
        "carrier_id": "CAR-04",
        "name": "Deccan Haulage Corp",
        "aliases": ["Deccan Haulage Corp", "DECCAN HAULAGE", "Deccan Roadways"],
        "reliability": 0.91,
        "base_multiplier": 0.98,
    },
    {
        "carrier_id": "CAR-05",
        "name": "Meridian Cold Chain",
        "aliases": ["Meridian Cold Chain", "MERIDIAN REEFER PVT LTD", "Meridian Logistics"],
        "reliability": 0.95,
        "base_multiplier": 1.12,
    },
    {
        "carrier_id": "CAR-06",
        "name": "SwiftLine Multimodal",
        "aliases": ["SwiftLine Multimodal", "SWIFTLINE INDIA", "SwiftLine Cargo"],
        "reliability": 0.82,
        "base_multiplier": 0.94,
    },
]

ERROR_TYPES = [
    "CLEAN",
    "RATE_OVERCHARGE",
    "FSC_DRIFT",
    "WEIGHT_INFLATION",
    "DUPLICATE_INVOICE",
    "PHANTOM_DETENTION",
    "QTY_MISMATCH",
    "UNCONTRACTED_ACCESSORIAL",
    "SUBTLE_MARGIN_CREEP",  # Small stacked overcharges below individual rule thresholds
]
