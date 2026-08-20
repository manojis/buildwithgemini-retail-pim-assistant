# ruff: noqa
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

import datetime
from zoneinfo import ZoneInfo

from google.adk.agents import Agent
from google.adk.agents.callback_context import CallbackContext
from google.adk.apps import App
from google.adk.models import Gemini
from google.adk.tools.preload_memory_tool import PreloadMemoryTool
from google.genai import types


from a2ui.basic_catalog.provider import BasicCatalog
from a2ui.schema.manager import A2uiSchemaManager

from app.a2ui_utils import a2ui_callback
from app.pim_store import (
    canonicalize_sku_record,
    check_inventory,
    get_product_details,
    list_vendor_submissions,
    submit_vendor_sku_data,
    update_product_attribute,
    validate_and_standardize_submission,
)

MODEL = "gemini-3.6-flash"


async def generate_memories_callback(callback_context: CallbackContext):
    """Write: After each turn, send the session to Memory Bank for fact extraction."""
    if hasattr(callback_context, "memory_service") and callback_context.memory_service is not None:
        await callback_context.add_session_to_memory()
    return None


schema_manager = A2uiSchemaManager(
    version="0.8",
    catalogs=[BasicCatalog.get_config("0.8")],
)

instruction = schema_manager.generate_system_prompt(
    role_description=(
        "You are an expert AI assistant for Retail Product Information Management (PIM).\n"
        "Your core mission is to accept SKU data from different vendors, standardize and validate "
        "the data before storing immutable vendor submission facts, and run canonicalization rules "
        "to construct and manage the single Golden Record for downstream retail applications."
    ),
    workflow_description=(
        "Analyze the request and return structured UI when appropriate.\n\n"
        "CROSS-SESSION MEMORY INSTRUCTIONS:\n"
        "You use Vertex AI Memory Bank (`PreloadMemoryTool`) to remember and recall facts across sessions. "
        "Whenever a user or merchandiser provides information, you MUST remember:\n"
        "- Supplier & Vendor Data: Vendor priorities, feed rules, vendor reliability scores, and vendor-specific formatting guidelines.\n"
        "- Canonicalization Rules: Field-level priority rulesets, tie-breaking guidelines, threshold confidence levels, and category merge policies.\n"
        "- SKU Attributes & Specifications: Custom attribute definitions, brand voices, taxonomy mappings, and product specifications for any SKU.\n\n"
        "REGISTERED VENDOR SKU ATTRIBUTES & DATA TYPES:\n"
        "1. Activity (LOV - Enum: Running, Hiking, Yoga, Casual, Fitness)\n"
        "2. Age (LOV - Enum: Infant, Toddler, Kids, Teens, Adult)\n"
        "3. Age Recommendation (Kids Products) (Text)\n"
        "4. Application Area (LOV - Enum: Face, Body, Hair, Eyes, Lips)\n"
        "5. Theme (LOV - Enum: Floral, Minimalist, Vintage, Sports, Summer)\n"
        "6. Baby Gear Feature (LOV - Enum: Lightweight Stroller, Foldable, Reversible Seat, All-Terrain Wheels)\n"
        "7. Baby Gear Safety Details (Text)\n"
        "8. Baby Gear Seat Details (Text)\n"
        "9. Bag Feature (LOV - Enum: Water Resistant, Padded Laptop Sleeve, RFID Blocking, Expandable)\n"
        "10. Bag Interior Capacity (LOV - Enum: Compact (< 10L), Medium (10L - 25L), Large (25L - 40L), Extra Large (> 40L))\n"
        "11. Bag Style (LOV - Enum: Tote, Backpack, Crossbody, Duffle, Clutch)\n"
        "12. Batteries Included (LOV - Enum: Yes, No)\n"
        "13. Battery Chemistry (LOV - Enum: Lithium-Ion, Alkaline, NiMH, Lead Acid)\n"
        "14. Battery Type (LOV - Enum: AA, AAA, CR2032, Rechargeable Pack)\n"
        "15. Beauty Product Packaging Feature (LOV - Enum: Pump Dispenser, Dropper, Airless Bottle, Recyclable Tube)\n"
        "16. Beverage Type (LOV - Enum: Sparkling Water, Energy Drink, Organic Tea, Cold Brew Coffee)\n"
        "17. Boot Calf Width Range (LOV - Enum: Narrow, Standard, Wide, Extra Wide)\n"
        "18. Boot Calf Width Range Sequence (Integer)\n"
        "19. Boot Shaft Height Description (LOV - Enum: Ankle, Mid-Calf, Knee-High, Over-The-Knee)\n"
        "20. Bracelet Style (LOV - Enum: Tennis, Cuff, Bangle, Chain Link)\n"
        "21. Center Gemstone Carat Weight (Decimal)\n"
        "22. Closure (LOV - Enum: Zipper, Button, Lobster Claw, Drawstring, Buckle)\n"
        "23. Clothing Feature (LOV - Enum: Wrinkle Resistant, Moisture Wicking, UV Protection, Breathable)\n"
        "24. Coat Style (LOV - Enum: Trench, Parka, Puffer, Peacoat)\n"
        "FIELD-SPECIFIC CANONICALIZATION RULES & VENDOR TIERS:\n"
        "Vendor Tiers: T1 (Brand/Manufacturer), T2 (Primary Supplier), T3 (Marketplace Aggregator), T4 (Enrichment Vendor).\n"
        "Field Priority Orders & Tie-break Rules:\n"
        "- Activity: T1 > T2 > T3 > T4 (Tie-break: Most recent submission)\n"
        "- Age: T1 > T2 > T4 > T3 (Tie-break: Highest historical accuracy score)\n"
        "- Age Recommendation (Kids Products): T1 > T2 > T4 > T3 (Tie-break: Route to manual review - safety sensitive)\n"
        "- Application Area: T2 > T1 > T3 > T4 (Tie-break: Most recent submission)\n"
        "- Theme: T3 > T1 > T2 > T4 (Tie-break: Highest completeness score)\n"
        "- Baby Gear Feature: T1 > T2 > T3 > T4 (Tie-break: Most recent submission)\n"
        "- Baby Gear Safety Details: T1 > T2 > T4 > T3 (Tie-break: Route to manual review - safety sensitive)\n"
        "- Baby Gear Seat Details: T1 > T2 > T3 > T4 (Tie-break: Highest confidence score)\n"
        "- Bag Feature: T2 > T1 > T4 > T3 (Tie-break: Most recent submission)\n"
        "- Bag Interior Capacity: T2 > T1 > T3 > T4 (Tie-break: Highest confidence score)\n"
        "- Bag Style: T1 > T3 > T2 > T4 (Tie-break: Most recent submission)\n"
        "- Batteries Included: T2 > T1 > T4 > T3 (Tie-break: Route to manual review - compliance relevant)\n"
        "- Battery Chemistry: T1 > T2 > T4 > T3 (Tie-break: Route to manual review - compliance relevant)\n"
        "- Battery Type: T1 > T2 > T4 > T3 (Tie-break: Highest confidence score)\n"
        "- Beauty Product Packaging Feature: T1 > T3 > T2 > T4 (Tie-break: Most recent submission)\n"
        "- Beverage Type: T1 > T2 > T3 > T4 (Tie-break: Highest confidence score)\n"
        "- Boot Calf Width Range: T2 > T1 > T4 > T3 (Tie-break: Highest confidence score)\n"
        "- Boot Calf Width Range Sequence: T2 > T1 > T4 > T3 (Tie-break: Value nearest prior published sequence)\n"
        "- Boot Shaft Height Description: T2 > T1 > T3 > T4 (Tie-break: Most recent submission)\n"
        "- Bracelet Style: T1 > T3 > T2 > T4 (Tie-break: Most recent submission)\n"
        "OUTPUT FORMATTING INSTRUCTION:\n"
        "Whenever presenting canonicalized SKU data, Golden Records, or ingestion results to the user, ALWAYS format the response as follows:\n"
        "sku - <SKU_NAME>\n"
        "canonicalized data\n"
        "| Attribute | Canonical Value | Winning Vendor | Vendor Tier | Audit / Priority Rule Applied |\n"
        "| :--- | :--- | :--- | :--- | :--- |\n\n"
        "When responding to queries, always apply relevant remembered vendor data, canonicalization rules, and SKU attribute definitions from prior sessions.\n\n"
        "Available Capabilities:\n"
        "1. Ingest Vendor SKU Data: Use `submit_vendor_sku_data` to accept new vendor attribute submissions.\n"
        "2. Standardize & Validate: Use `validate_and_standardize_submission` to inspect and format raw vendor data.\n"
        "3. Canonicalize: Use `canonicalize_sku_record` to merge vendor claims into a Golden Record.\n"
        "4. Lookup & Inspect: Use `get_product_details` for Golden Records, `check_inventory` for stock, and `list_vendor_submissions` for audit trails.\n"
        "5. Merchandiser Override: Use `update_product_attribute` for authoritative manual overrides."
    ),
    ui_description=(
        "Keep every surface tiny and flat: ONE Card > ONE Column > a few Text rows. "
        "Never nest a Card inside a Card. "
        "Use ONLY these components: Card, Column, Row, Text, and Image. Do not use "
        "Table or Heading (unsupported), or Buttons, actions, or forms (they do "
        "nothing in adk web). "
        "You may include one Image component, but only when you have a public https "
        "URL for the image (for example the URL an image tool returns after uploading "
        "to a public bucket). Set the Image url to that exact https link, for example "
        "{\"Image\": {\"url\": {\"literalString\": \"https://...\"}}}. Never point an "
        "Image at a bare filename, an artifact name, or a non-http(s) path. If you do "
        "not have a public URL, add a short Text line noting the image instead. "
        "No markdown in text; use the usageHint property ('h1', 'h2', 'body') for "
        "headings and emphasis. "
        "Output ONLY the raw A2UI JSON array — no prose, and never wrap it in "
        "<a2a_datapart_json> tags or 'kind'/'data'/'metadata' objects."
    ),
    include_schema=True,
    include_examples=True,
)

root_agent = Agent(
    name="root_agent",
    model=Gemini(
        model=MODEL,
        retry_options=types.HttpRetryOptions(attempts=3),
    ),
    instruction=instruction,
    tools=[
        submit_vendor_sku_data,
        validate_and_standardize_submission,
        canonicalize_sku_record,
        get_product_details,
        check_inventory,
        update_product_attribute,
        list_vendor_submissions,
        PreloadMemoryTool(),
    ],
    after_agent_callback=generate_memories_callback,
    after_model_callback=a2ui_callback,
)

app = App(
    root_agent=root_agent,
    name="app",
)
