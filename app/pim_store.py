# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""PIM Store: Manages raw vendor submission facts, standardization/validation,
and canonicalization into Golden Product Records.
"""

from __future__ import annotations

import datetime
from typing import Any, Dict, List, Optional

# Vendor priority ranking for canonicalization rules (higher score = higher priority)
VENDOR_PRIORITY = {
    "merchandiser_override": 100,
    "Vendor-Primary-Manufacturer": 90,
    "Vendor-Apex": 80,
    "Vendor-North": 70,
    "Vendor-Global": 60,
}


class VendorSubmissionFact:
    def __init__(
        self,
        vendor_id: str,
        sku: str,
        attribute: str,
        value: Any,
        timestamp: str | None = None,
        confidence: float = 0.9,
        source_type: str = "api",
    ):
        self.vendor_id = vendor_id
        self.sku = sku
        self.attribute = attribute
        self.value = value
        self.timestamp = timestamp or datetime.datetime.now(datetime.timezone.utc).isoformat()
        self.confidence = confidence
        self.source_type = source_type

    def to_dict(self) -> dict[str, Any]:
        return {
            "vendor_id": self.vendor_id,
            "sku": self.sku,
            "attribute": self.attribute,
            "value": self.value,
            "timestamp": self.timestamp,
            "confidence": self.confidence,
            "source_type": self.source_type,
        }


# In-memory storage for raw vendor facts and golden records
_VENDOR_SUBMISSIONS: list[VendorSubmissionFact] = []
_GOLDEN_RECORDS: dict[str, dict[str, Any]] = {}
_INVENTORY_STORE: dict[str, dict[str, Any]] = {}


def _init_mock_data():
    """Initializes mock SKU data and vendor submission history."""
    if _VENDOR_SUBMISSIONS:
        return

    # Mock SKU 1001: Summer Linen Shirt
    _VENDOR_SUBMISSIONS.extend([
        VendorSubmissionFact("Vendor-North", "SKU-1001", "title", "Linen Summer Shirt - Blue", "2026-08-01T10:00:00Z", 0.85),
        VendorSubmissionFact("Vendor-North", "SKU-1001", "category", "Summer Apparel", "2026-08-01T10:00:00Z", 0.90),
        VendorSubmissionFact("Vendor-North", "SKU-1001", "price", 49.99, "2026-08-01T10:00:00Z", 0.90),
        VendorSubmissionFact("Vendor-North", "SKU-1001", "color", "Light Blue", "2026-08-01T10:00:00Z", 0.85),
        VendorSubmissionFact("Vendor-Apex", "SKU-1001", "title", "Breathable Premium Summer Linen Shirt", "2026-08-05T12:00:00Z", 0.95),
        VendorSubmissionFact("Vendor-Apex", "SKU-1001", "price", 45.00, "2026-08-05T12:00:00Z", 0.95),
        VendorSubmissionFact("Vendor-Apex", "SKU-1001", "material", "100% Organic Linen", "2026-08-05T12:00:00Z", 0.95),
    ])

    # Mock SKU 1002: Eco Denim Jacket
    _VENDOR_SUBMISSIONS.extend([
        VendorSubmissionFact("Vendor-Global", "SKU-1002", "title", "Denim Jacket", "2026-08-02T09:00:00Z", 0.75),
        VendorSubmissionFact("Vendor-Global", "SKU-1002", "category", "Summer Apparel", "2026-08-02T09:00:00Z", 0.80),
        VendorSubmissionFact("Vendor-Global", "SKU-1002", "price", 89.99, "2026-08-02T09:00:00Z", 0.80),
        VendorSubmissionFact("Vendor-Primary-Manufacturer", "SKU-1002", "title", "Eco-Friendly Recycled Denim Jacket", "2026-08-06T14:00:00Z", 0.98),
        VendorSubmissionFact("Vendor-Primary-Manufacturer", "SKU-1002", "price", 79.99, "2026-08-06T14:00:00Z", 0.98),
        VendorSubmissionFact("Vendor-Primary-Manufacturer", "SKU-1002", "sustainability", "100% Recycled Cotton", "2026-08-06T14:00:00Z", 0.98),
    ])

    _INVENTORY_STORE["SKU-1001"] = {"sku": "SKU-1001", "stock_qty": 15, "location": "Warehouse-East", "status": "Low Stock"}
    _INVENTORY_STORE["SKU-1002"] = {"sku": "SKU-1002", "stock_qty": 18, "location": "Warehouse-West", "status": "Low Stock"}
    _INVENTORY_STORE["SKU-1003"] = {"sku": "SKU-1003", "stock_qty": 120, "location": "Warehouse-Central", "status": "In Stock"}

    # Canonicalize initial mock SKUs
    canonicalize_sku_record("SKU-1001")
    canonicalize_sku_record("SKU-1002")


ATTRIBUTE_DATA_TYPES = {
    "activity": "LOV",
    "age": "LOV",
    "age_recommendation_kids_products": "Text",
    "application_area": "LOV",
    "theme": "LOV",
    "baby_gear_feature": "LOV",
    "baby_gear_safety_details": "Text",
    "baby_gear_seat_details": "Text",
    "bag_feature": "LOV",
    "bag_interior_capacity": "LOV",
    "bag_style": "LOV",
    "batteries_included": "LOV",
    "battery_chemistry": "LOV",
    "battery_type": "LOV",
    "beauty_product_packaging_feature": "LOV",
    "beverage_type": "LOV",
    "boot_calf_width_range": "LOV",
    "boot_calf_width_range_sequence": "Integer",
    "boot_shaft_height_description": "LOV",
    "bracelet_style": "LOV",
    "center_gemstone_carat_weight": "Decimal",
    "closure": "LOV",
    "clothing_feature": "LOV",
    "coat_style": "LOV",
    "collection": "LOV",
}

LOV_ENUM_MAPPINGS: dict[str, dict[str, list[str]]] = {
    "activity": {
        "Running": ["running", "jogging", "marathon", "track"],
        "Hiking": ["hiking", "trekking", "trail walking", "outdoor hike"],
        "Yoga": ["yoga", "pilates", "stretching"],
        "Casual": ["casual", "everyday", "lifestyle", "daily wear"],
        "Fitness": ["fitness", "gym", "crossfit", "workout", "training"],
    },
    "age": {
        "Infant": ["infant", "baby", "0-12 months", "newborn"],
        "Toddler": ["toddler", "1-3 years", "toddlers"],
        "Kids": ["kids", "children", "child", "4-12 years"],
        "Teens": ["teens", "teenager", "youth", "13-17 years"],
        "Adult": ["adult", "adults", "unisex adult", "men", "women"],
    },
    "application_area": {
        "Face": ["face", "facial", "forehead", "cheeks"],
        "Body": ["body", "full body", "skin"],
        "Hair": ["hair", "scalp"],
        "Eyes": ["eyes", "eye contour", "under eye"],
        "Lips": ["lips", "lip area"],
    },
    "theme": {
        "Floral": ["floral", "flowers", "botanical"],
        "Minimalist": ["minimalist", "minimal", "sleek", "modern"],
        "Vintage": ["vintage", "retro", "classic", "antique"],
        "Sports": ["sports", "athletic", "sporty"],
        "Summer": ["summer", "tropical", "beach", "vacation"],
    },
    "baby_gear_feature": {
        "Lightweight Stroller": ["lightweight", "lightweight stroller", "compact stroller"],
        "Foldable": ["foldable", "easy fold", "one-hand fold"],
        "Reversible Seat": ["reversible seat", "2-in-1 seat"],
        "All-Terrain Wheels": ["all terrain", "all-terrain wheels", "air filled tires"],
    },
    "bag_feature": {
        "Water Resistant": ["waterproof", "water resistant", "repellent"],
        "Padded Laptop Sleeve": ["laptop compartment", "padded laptop sleeve", "laptop pocket"],
        "RFID Blocking": ["rfid blocking", "rfid protection"],
        "Expandable": ["expandable", "extensible"],
    },
    "bag_interior_capacity": {
        "Compact (< 10L)": ["compact", "small", "under 10l", "mini", "<10l"],
        "Medium (10L - 25L)": ["medium", "10-25l", "10l-25l", "standard"],
        "Large (25L - 40L)": ["large", "25-40l", "25l-40l", "spacious"],
        "Extra Large (> 40L)": ["extra large", "xl", "over 40l", "oversized", ">40l"],
    },
    "bag_style": {
        "Tote": ["tote", "tote bag", "handbag tote", "shopper"],
        "Backpack": ["backpack", "rucksack", "knapsack", "bookbag"],
        "Crossbody": ["crossbody", "messenger", "sling bag"],
        "Duffle": ["duffle", "duffel", "holdall", "gym bag"],
        "Clutch": ["clutch", "evening bag", "pouch"],
    },
    "batteries_included": {
        "Yes": ["true", "yes", "included", "batteries included", "1", "with batteries"],
        "No": ["false", "no", "not included", "batteries required", "0", "without batteries"],
    },
    "battery_chemistry": {
        "Lithium-Ion": ["lithium ion", "li-ion", "lithium", "liion"],
        "Alkaline": ["alkaline", "standard alkaline"],
        "NiMH": ["nickel metal hydride", "nimh", "rechargeable nimh"],
        "Lead Acid": ["lead acid", "pb"],
    },
    "battery_type": {
        "AA": ["aa", "double a"],
        "AAA": ["aaa", "triple a"],
        "CR2032": ["cr2032", "coin cell", "button cell"],
        "Rechargeable Pack": ["rechargeable pack", "built-in battery", "internal lithium"],
    },
    "beauty_product_packaging_feature": {
        "Pump Dispenser": ["pump", "pump dispenser", "press pump"],
        "Dropper": ["dropper", "pipette", "eye dropper"],
        "Airless Bottle": ["airless", "airless bottle", "vacuum pump"],
        "Recyclable Tube": ["tube", "squeezable tube", "recyclable tube"],
    },
    "beverage_type": {
        "Sparkling Water": ["sparkling water", "seltzer", "fizzy water", "carbonated water"],
        "Energy Drink": ["energy drink", "energy beverage"],
        "Organic Tea": ["tea", "organic tea", "herbal tea", "iced tea"],
        "Cold Brew Coffee": ["coffee", "cold brew", "iced coffee", "espresso"],
    },
    "boot_calf_width_range": {
        "Narrow": ["narrow", "slim calf"],
        "Standard": ["standard", "regular calf", "medium calf"],
        "Wide": ["wide", "wide calf", "plus width"],
        "Extra Wide": ["extra wide", "xl calf"],
    },
    "boot_shaft_height_description": {
        "Ankle": ["ankle", "ankle boot", "bootie"],
        "Mid-Calf": ["mid-calf", "mid calf"],
        "Knee-High": ["knee-high", "knee high", "over the calf"],
        "Over-The-Knee": ["over-the-knee", "otk", "thigh high"],
    },
    "bracelet_style": {
        "Tennis": ["tennis", "diamond tennis", "gemstone tennis"],
        "Cuff": ["cuff", "open cuff"],
        "Bangle": ["bangle", "stackable bangle"],
        "Chain Link": ["chain", "chain link", "link bracelet"],
    },
    "closure": {
        "Zipper": ["zipper", "zip", "zip closure"],
        "Button": ["button", "buttons", "snap button"],
        "Lobster Claw": ["lobster claw", "lobster clasp"],
        "Drawstring": ["drawstring", "cinch"],
        "Buckle": ["buckle", "belt buckle"],
    },
    "clothing_feature": {
        "Wrinkle Resistant": ["wrinkle free", "wrinkle resistant", "non-iron"],
        "Moisture Wicking": ["moisture wicking", "quick dry", "sweat wicking"],
        "UV Protection": ["uv protection", "upf 50+", "sun protection"],
        "Breathable": ["breathable", "vented", "lightweight"],
    },
    "coat_style": {
        "Trench": ["trench", "trench coat", "double breasted trench"],
        "Parka": ["parka", "winter parka", "hooded parka"],
        "Puffer": ["puffer", "down jacket", "quilted puffer"],
        "Peacoat": ["peacoat", "wool peacoat"],
    },
    "collection": {
        "Summer Essentials": ["summer", "summer 2026", "summer essentials"],
        "Heritage Classic": ["heritage", "classic collection", "timeless"],
        "Active Performance": ["active", "performance line", "athletic series"],
    },
}


def normalize_lov_enum(attr_key: str, raw_value: Any) -> tuple[Any, bool, str | None]:
    """Normalizes raw input for LOV attributes to their canonical enum value.

    Returns:
        (canonical_enum_val, is_matched, correction_note)
    """
    if attr_key not in LOV_ENUM_MAPPINGS:
        return str(raw_value).strip().title(), True, None

    clean_str = str(raw_value).strip().lower()
    mapping = LOV_ENUM_MAPPINGS[attr_key]

    for canonical_name, aliases in mapping.items():
        if clean_str == canonical_name.lower():
            return canonical_name, True, None
        for alias in aliases:
            if clean_str == alias.lower() or alias.lower() in clean_str or clean_str in alias.lower():
                note = f"Corrected vendor input '{raw_value}' to canonical enum value '{canonical_name}' for attribute '{attr_key}'."
                return canonical_name, True, note

    fallback_val = str(raw_value).strip().title()
    return fallback_val, False, f"Unrecognized LOV enum value '{raw_value}' for attribute '{attr_key}'. Preserved as '{fallback_val}'."


def validate_and_standardize_submission(vendor_id: str, sku: str, attributes: dict[str, Any]) -> dict[str, Any]:
    """Validates and standardizes raw vendor submission fields before ingestion.

    Performs key normalization (snake_case conversion), LOV enum fuzzy matching/correction,
    integer parsing, decimal formatting, and type checking.
    """
    standardized: dict[str, Any] = {}
    validation_warnings: list[str] = []

    for attr, val in attributes.items():
        # Normalize key name to lower_snake_case
        norm_key = attr.strip().lower().replace(" ", "_").replace("(", "").replace(")", "").replace("-", "_")

        # Check data type specification
        data_type = ATTRIBUTE_DATA_TYPES.get(norm_key)

        if data_type == "LOV":
            canonical_val, is_matched, note = normalize_lov_enum(norm_key, val)
            standardized[norm_key] = canonical_val
            if note:
                validation_warnings.append(note)

        elif data_type == "Integer":
            try:
                standardized[norm_key] = int(val)
            except (ValueError, TypeError):
                standardized[norm_key] = val
                validation_warnings.append(f"Non-integer value '{val}' for Integer attribute '{norm_key}' on SKU {sku}.")

        elif data_type == "Decimal":
            try:
                standardized[norm_key] = round(float(val), 2)
            except (ValueError, TypeError):
                standardized[norm_key] = val
                validation_warnings.append(f"Non-decimal value '{val}' for Decimal attribute '{norm_key}' on SKU {sku}.")

        elif data_type == "Text":
            standardized[norm_key] = str(val).strip()

        # Title / Name
        elif norm_key in ("title", "name", "product_name"):
            standardized["title"] = str(val).strip().title()

        # Price validation & standardization
        elif norm_key in ("price", "msrp", "unit_price"):
            try:
                price_num = float(val)
                if price_num <= 0:
                    validation_warnings.append(f"Invalid price value '{val}' for SKU {sku}. Must be > 0.")
                else:
                    standardized["price"] = round(price_num, 2)
            except (ValueError, TypeError):
                validation_warnings.append(f"Non-numeric price format '{val}' for SKU {sku}.")

        else:
            standardized[norm_key] = str(val).strip().title() if isinstance(val, str) else val

    return {
        "status": "VALIDATED" if not validation_warnings else "VALIDATED_WITH_WARNINGS",
        "vendor_id": vendor_id,
        "sku": sku,
        "standardized_attributes": standardized,
        "warnings": validation_warnings,
    }


def submit_vendor_sku_data(
    vendor_id: str,
    sku: str,
    attributes: dict[str, Any],
    confidence: float = 0.9,
    source_type: str = "api",
) -> dict[str, Any]:
    """Ingests raw SKU data from a vendor, standardizes it, and appends immutable fact records.

    Then triggers canonicalization to update the Golden Record.
    """
    _init_mock_data()
    validation_res = validate_and_standardize_submission(vendor_id, sku, attributes)
    std_attrs = validation_res["standardized_attributes"]

    created_facts: list[dict[str, Any]] = []
    timestamp = datetime.datetime.now(datetime.timezone.utc).isoformat()

    for attr, val in std_attrs.items():
        fact = VendorSubmissionFact(
            vendor_id=vendor_id,
            sku=sku,
            attribute=attr,
            value=val,
            timestamp=timestamp,
            confidence=confidence,
            source_type=source_type,
        )
        _VENDOR_SUBMISSIONS.append(fact)
        created_facts.append(fact.to_dict())

    # Re-run canonicalization for the SKU
    golden_record = canonicalize_sku_record(sku)

    return {
        "status": "SUCCESS",
        "message": f"Successfully ingested {len(created_facts)} attribute facts from {vendor_id} for SKU {sku}.",
        "vendor_id": vendor_id,
        "sku": sku,
        "submitted_facts": created_facts,
        "warnings": validation_res["warnings"],
        "golden_record": golden_record,
    }


# Vendor Tier Definitions
VENDOR_TIER_SCORES = {
    "T1": 100,  # Brand / Manufacturer (owns physical product truth)
    "T2": 90,   # Primary Supplier / Distributor (structured spec feeds)
    "T3": 80,   # Marketplace Aggregator (broad but shallow)
    "T4": 70,   # Third-party Enrichment Vendor (fills gaps, lowest trust)
}

# Alias mapping for vendor IDs to Tiers
VENDOR_TIER_MAPPINGS = {
    "merchandiser_override": "T1",
    "Vendor-Primary-Manufacturer": "T1",
    "Vendor-Apex": "T2",
    "Vendor-North": "T3",
    "Vendor-Global": "T4",
    "T1": "T1",
    "T2": "T2",
    "T3": "T3",
    "T4": "T4",
}

# Field-Specific Tier Priority Orders
ATTRIBUTE_PRIORITY_ORDER: dict[str, list[str]] = {
    "activity": ["T1", "T2", "T3", "T4"],
    "age": ["T1", "T2", "T4", "T3"],
    "age_recommendation_kids_products": ["T1", "T2", "T4", "T3"],
    "application_area": ["T2", "T1", "T3", "T4"],
    "theme": ["T3", "T1", "T2", "T4"],
    "baby_gear_feature": ["T1", "T2", "T3", "T4"],
    "baby_gear_safety_details": ["T1", "T2", "T4", "T3"],
    "baby_gear_seat_details": ["T1", "T2", "T3", "T4"],
    "bag_feature": ["T2", "T1", "T4", "T3"],
    "bag_interior_capacity": ["T2", "T1", "T3", "T4"],
    "bag_style": ["T1", "T3", "T2", "T4"],
    "batteries_included": ["T2", "T1", "T4", "T3"],
    "battery_chemistry": ["T1", "T2", "T4", "T3"],
    "battery_type": ["T1", "T2", "T4", "T3"],
    "beauty_product_packaging_feature": ["T1", "T3", "T2", "T4"],
    "beverage_type": ["T1", "T2", "T3", "T4"],
    "boot_calf_width_range": ["T2", "T1", "T4", "T3"],
    "boot_calf_width_range_sequence": ["T2", "T1", "T4", "T3"],
    "boot_shaft_height_description": ["T2", "T1", "T3", "T4"],
    "bracelet_style": ["T1", "T3", "T2", "T4"],
    "center_gemstone_carat_weight": ["T1", "T2", "T4", "T3"],
}

# Field-Specific Tie-break Rules
ATTRIBUTE_TIE_BREAK_RULES: dict[str, str] = {
    "activity": "Most recent submission",
    "age": "Highest historical accuracy score",
    "age_recommendation_kids_products": "Route to manual review (safety-sensitive)",
    "application_area": "Most recent submission",
    "theme": "Highest completeness score",
    "baby_gear_feature": "Most recent submission",
    "baby_gear_safety_details": "Route to manual review (safety-sensitive)",
    "baby_gear_seat_details": "Highest confidence score",
    "bag_feature": "Most recent submission",
    "bag_interior_capacity": "Highest confidence score",
    "bag_style": "Most recent submission",
    "batteries_included": "Route to manual review (compliance-relevant)",
    "battery_chemistry": "Route to manual review (compliance-relevant)",
    "battery_type": "Highest confidence score",
    "beauty_product_packaging_feature": "Most recent submission",
    "beverage_type": "Highest confidence score",
    "boot_calf_width_range": "Highest confidence score",
    "boot_calf_width_range_sequence": "Value nearest prior published sequence",
    "boot_shaft_height_description": "Most recent submission",
    "bracelet_style": "Most recent submission",
    "center_gemstone_carat_weight": "Route to manual review (high-value attribute)",
}


def get_field_vendor_score(vendor_id: str, attribute: str) -> int:
    """Calculates field-specific priority score for a vendor based on attribute tier ranking."""
    tier = VENDOR_TIER_MAPPINGS.get(vendor_id, "T4")
    priority_order = ATTRIBUTE_PRIORITY_ORDER.get(attribute, ["T1", "T2", "T3", "T4"])

    if tier in priority_order:
        rank_idx = priority_order.index(tier)
        return 100 - (rank_idx * 20)
    return 40


def canonicalize_sku_record(sku: str) -> dict[str, Any]:
    """Executes field-by-field canonicalization rules using Tier priority and tie-breaker rulesets.

    Evaluation Process:
    1. Evaluate Field-Specific Vendor Tier Priority (e.g. T2 > T1 > T3 > T4)
    2. Evaluate Tie-Break Rules (Most Recent, Highest Confidence, Historical Accuracy, or Route to Manual Review)
    """
    _init_mock_data()
    sku_facts = [f for f in _VENDOR_SUBMISSIONS if f.sku == sku]

    if not sku_facts:
        return {"sku": sku, "status": "NOT_FOUND", "attributes": {}}

    # Group facts by attribute
    attr_facts: dict[str, list[VendorSubmissionFact]] = {}
    for fact in sku_facts:
        attr_facts.setdefault(fact.attribute, []).append(fact)

    golden_attributes: dict[str, Any] = {}
    field_audit_trail: dict[str, dict[str, Any]] = {}

    for attr, facts in attr_facts.items():
        # Score each fact using field-level priority
        fact_scores = []
        for f in facts:
            tier_score = get_field_vendor_score(f.vendor_id, attr)
            fact_scores.append((f, tier_score))

        # Find maximum tier score
        max_score = max(score for _, score in fact_scores)
        top_tier_facts = [f for f, score in fact_scores if score == max_score]

        tie_breaker_rule = ATTRIBUTE_TIE_BREAK_RULES.get(attr, "Most recent submission")
        winning_fact: VendorSubmissionFact
        requires_manual_review = False
        review_reason = None

        if len(top_tier_facts) == 1:
            winning_fact = top_tier_facts[0]
        else:
            # Check if tie-break rule dictates manual review
            if "manual review" in tie_breaker_rule.lower():
                # Check if claims differ in value
                values_set = {f.value for f in top_tier_facts}
                if len(values_set) > 1:
                    requires_manual_review = True
                    review_reason = f"Tie among top tier vendors on safety/compliance/high-value field '{attr}'. Rule: '{tie_breaker_rule}'."
                winning_fact = sorted(top_tier_facts, key=lambda f: f.timestamp, reverse=True)[0]
            elif "confidence" in tie_breaker_rule.lower():
                winning_fact = sorted(top_tier_facts, key=lambda f: (f.confidence, f.timestamp), reverse=True)[0]
            else:  # Most recent submission
                winning_fact = sorted(top_tier_facts, key=lambda f: f.timestamp, reverse=True)[0]

        golden_attributes[attr] = winning_fact.value
        vendor_tier = VENDOR_TIER_MAPPINGS.get(winning_fact.vendor_id, "T4")

        audit_entry = {
            "selected_value": winning_fact.value,
            "winning_vendor": winning_fact.vendor_id,
            "winning_vendor_tier": vendor_tier,
            "tier_priority_order": ATTRIBUTE_PRIORITY_ORDER.get(attr, ["T1", "T2", "T3", "T4"]),
            "tie_break_rule": tie_breaker_rule,
            "confidence": winning_fact.confidence,
            "timestamp": winning_fact.timestamp,
            "total_candidate_claims": len(facts),
        }

        if requires_manual_review:
            audit_entry["flag"] = "MANUAL_REVIEW_REQUIRED"
            audit_entry["review_reason"] = review_reason

        field_audit_trail[attr] = audit_entry

    inventory = _INVENTORY_STORE.get(sku, {"stock_qty": 0, "status": "Unknown", "location": "Unassigned"})

    golden_record = {
        "sku": sku,
        "attributes": golden_attributes,
        "inventory": inventory,
        "last_canonicalized_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "audit_trail": field_audit_trail,
    }

    _GOLDEN_RECORDS[sku] = golden_record
    return golden_record


def get_product_details(sku: str, include_raw_vendor_facts: bool = False) -> dict[str, Any]:
    """Retrieves the canonical Golden Product Record for a SKU, with optional raw vendor submission audit history."""
    _init_mock_data()
    golden = _GOLDEN_RECORDS.get(sku) or canonicalize_sku_record(sku)

    if golden.get("status") == "NOT_FOUND":
        return {"error": f"SKU '{sku}' not found in PIM catalog."}

    result = {
        "sku": sku,
        "golden_record": golden,
    }

    if include_raw_vendor_facts:
        raw_facts = [f.to_dict() for f in _VENDOR_SUBMISSIONS if f.sku == sku]
        result["raw_vendor_submissions"] = raw_facts

    return result


def check_inventory(sku: str) -> dict[str, Any]:
    """Queries inventory stock levels and location details for a given SKU."""
    _init_mock_data()
    if sku in _INVENTORY_STORE:
        return _INVENTORY_STORE[sku]
    
    # Check if SKU exists in golden records
    if sku in _GOLDEN_RECORDS:
        return {"sku": sku, "stock_qty": 0, "status": "Out of Stock", "location": "Main Warehouse"}
    
    return {"error": f"Inventory details for SKU '{sku}' not found."}


def update_product_attribute(
    sku: str,
    attribute: str,
    value: Any,
    merchandiser_id: str = "merchandiser_admin",
) -> dict[str, Any]:
    """Allows an authorized merchandiser to apply an authoritative override on a SKU attribute."""
    _init_mock_data()
    fact = VendorSubmissionFact(
        vendor_id="merchandiser_override",
        sku=sku,
        attribute=attribute,
        value=value,
        confidence=1.0,
        source_type="merchandiser_manual_override",
    )
    _VENDOR_SUBMISSIONS.append(fact)
    golden = canonicalize_sku_record(sku)
    return {
        "status": "SUCCESS",
        "message": f"Successfully applied merchandiser override for attribute '{attribute}' on SKU {sku}.",
        "golden_record": golden,
    }


def list_vendor_submissions(sku: str | None = None, vendor_id: str | None = None) -> list[dict[str, Any]]:
    """Lists raw vendor submission facts with optional filtering by SKU or vendor ID."""
    _init_mock_data()
    facts = _VENDOR_SUBMISSIONS
    if sku:
        facts = [f for f in facts if f.sku == sku]
    if vendor_id:
        facts = [f for f in facts if f.vendor_id == vendor_id]
    return [f.to_dict() for f in facts]
