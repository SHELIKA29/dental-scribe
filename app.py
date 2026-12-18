from datetime import datetime
import difflib
from io import BytesIO
import json
import os
from openai import OpenAI
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
import pandas as pd
import streamlit as st

# 1. Page Configuration & Custom Dark Grey / Royal Blue / Amber Gold Branding
LOGO_PATH = os.path.join(os.path.dirname(__file__), "logo.png")

st.set_page_config(
    page_title="implaNotes | Surgical Scribe & Torque-It™ Inventory Agent",
    page_icon="🦷",
    layout="wide",
)

if os.path.exists(LOGO_PATH):
    st.logo(LOGO_PATH)

# Load Google Handwriting Font ('Caveat') for Pen-Ink 'Notes' Styling
st.markdown(
    """
    <link href="https://googleapis.com" rel="stylesheet">
    """,
    unsafe_allow_html=True,
)

# Executive Header Banner
header_left, header_right = st.columns([4, 1])
with header_left:
    st.markdown(
        """
        <div style="background-color:#1F2937; padding:20px 25px; border-radius:10px; border-left: 6px solid #2563EB; border-top: 1px solid #374151; border-right: 1px solid #374151; border-bottom: 1px solid #374151; margin-bottom:15px;">
            <h1 style="color:#F9FAFB; margin:0; font-size:32px; letter-spacing:-0.5px;">
                🦷 impla<span style="font-family: 'Caveat', cursive; color:#FBBF24; font-size:48px; font-weight:700; margin-left:2px;">Notes</span>
                <span style="font-size:15px; color:#93C5FD; font-weight:normal; margin-left:10px;">| Powered by Torque-It™ Inventory Sync</span>
            </h1>
            <p style="color:#9CA3AF; margin:4px 0 0 0; font-size:15px;">
                Multi-Implant Chairside Voice Scribe • Dynamic Clinic Catalog Matching • Closed-Loop Stock Sync
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )
with header_right:
    st.markdown(
        """
        <div style="background-color:#1F2937; padding:15px; border-radius:10px; border:1px solid #374151; text-align:center;">
            <p style="margin:0; font-size:11px; color:#9CA3AF; font-weight:bold; letter-spacing:1px;">CLINICAL ARCHITECT</p>
            <p style="margin:4px 0 0 0; font-size:15px; color:#F9FAFB; font-weight:bold;">Dr. Shelika Merchant</p>
            <p style="margin:3px 0 0 0; font-size:12px; color:#FBBF24; font-weight:600;">25+ Yrs Dental Surgeon • Healthcare AI</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

# 2. Initialize OpenAI Client securely
client = OpenAI(api_key=st.secrets["API_KEY"])
INVENTORY_PATH = os.path.join(
    os.path.dirname(__file__), "dental_inventory.csv"
)

# 3. Initialize Session State Variables
if "inventory_df" not in st.session_state:
    if os.path.exists(INVENTORY_PATH):
        st.session_state.inventory_df = pd.read_csv(INVENTORY_PATH)
    else:
        st.session_state.inventory_df = pd.DataFrame(
            {
                "Item_Name": [
                    "dentium 4.5/10",
                    "dentium cover screw",
                    "dentium healing abutment",
                    "straumann 4.1/10",
                    "straumann cover screw",
                    "straumann healing abutment",
                ],
                "Stock_Count": [5, 10, 8, 6, 9, 8],
            }
        )

if "surgical_log_df" not in st.session_state:
    st.session_state.surgical_log_df = pd.DataFrame(
        columns=[
            "Date_Time",
            "Patient_Case",
            "Implant_No",
            "Site_FDI",
            "Anesthesia",
            "Extraction",
            "Flap",
            "Osteotomy",
            "Implant",
            "Prosthetic_Component",
            "Torque_Ncm",
            "Graft",
            "Closure",
            "Follow_up",
            "Raw_Transcript",
        ]
    )

if "patient_counter" not in st.session_state:
    st.session_state.patient_counter = 1

if "active_transcript" not in st.session_state:
    st.session_state.active_transcript = ""

# Maps site key (e.g., "46", "21") -> row index in surgical_log_df for the current patient
if "active_site_rows" not in st.session_state:
    st.session_state.active_site_rows = {}

# Tracks (site_key, canonical_item_name) pairs already deducted for this patient
if "deducted_site_items" not in st.session_state:
    st.session_state.deducted_site_items = set()

if "latest_result" not in st.session_state:
    st.session_state.latest_result = None

if "audio_key" not in st.session_state:
    st.session_state.audio_key = 0

if "editor_key" not in st.session_state:
    st.session_state.editor_key = 0

# 4. Torque-It™ Site-Aware Multi-Item Inventory Lookup & Deduction Engine
def process_single_item(item_name, action_type, site_label="General"):
    """Checks or deducts a single inventory item per implant site against the live custom table"""
    try:
        df = st.session_state.inventory_df
        if df.empty or len(df.columns) < 2:
            return "warning", "⚠️ Your inventory table is empty. Add items on the left first."

        item_col = df.columns[0]
        stock_col = df.columns[1]

        cleaned_items = df[item_col].map(lambda x: str(x).strip().lower())
        search_target = str(item_name).strip().lower()

        # Layer 1: Exact string match
        match_indices = df.index[cleaned_items == search_target].tolist()

        # Layer 2: Fuzzy string fallback
        if not match_indices:
            valid_items = [x for x in cleaned_items.tolist() if x and x != "nan"]
            close_matches = difflib.get_close_matches(
                search_target, valid_items, n=1, cutoff=0.80
            )
            if close_matches:
                match_indices = df.index[cleaned_items == close_matches[0]].tolist()

        if match_indices:
            idx = match_indices[0]
            matched_catalog_name = str(df.at[idx, item_col]).strip()
            canonical_key = matched_catalog_name.lower()
            deduction_tuple = (str(site_label).strip().lower(), canonical_key)

            raw_stock = df.at[idx, stock_col]
            current_stock = int(float(raw_stock)) if pd.notna(raw_stock) else 0

            # ACTION 1: DEDUCT STOCK
            if action_type == "DEDUCT":
                if deduction_tuple in st.session_state.deducted_site_items:
                    return (
                        "success",
                        f"✅ [Site {site_label}] TORQUE-IT™ SYNCED: **{matched_catalog_name.title()}** already deducted — **{current_stock} units remaining**",
                    )

                if current_stock > 0:
                    new_stock = current_stock - 1
                    st.session_state.inventory_df.at[idx, stock_col] = new_stock
                    st.session_state.deducted_site_items.add(deduction_tuple)
                    st.session_state.editor_key += 1

                    if new_stock == 0:
                        return (
                            "warning",
                            f"📉 [Site {site_label}] DEDUCTED 1x **{matched_catalog_name.title()}** — **0 remaining! REORDER IMMEDIATELY.**",
                        )
                    return (
                        "success",
                        f"📉 [Site {site_label}] DEDUCTED 1x **{matched_catalog_name.title()}** — **{new_stock} units remaining** (was {current_stock})",
                    )
                else:
                    return (
                        "error",
                        f"🚨 [Site {site_label}] CANNOT DEDUCT: **{matched_catalog_name.title()}** is already at **0 stock**! Verify physical package.",
                    )

            # ACTION 2: CHECK STOCK ONLY
            else:
                if current_stock > 0:
                    return (
                        "success",
                        f"✅ [Site {site_label}] STOCK CHECK: **{matched_catalog_name.title()} — {current_stock} units available**",
                    )
                else:
                    return (
                        "error",
                        f"🚨 [Site {site_label}] ALERT: **{matched_catalog_name.title()} — Stock is completely DEPLETED (0)**",
                    )
        else:
            available_list = [x for x in cleaned_items.unique() if x and x != "nan"]
            return (
                "warning",
                f"❌ [Site {site_label}] NOT MATCHED: '{search_target}' is not in your custom catalog. Items in table: {available_list}",
            )

    except Exception as e:
        return "error", f"Database Error: {str(e)}"

# Helper: Generate Clean, Readable, Wrapped Excel Workbook (.xlsx)
def create_styled_excel(df):
    """Formats the surgical log into a spacious, presentation-ready Excel spreadsheet"""
    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Surgical_Operative_Log")
        worksheet = writer.sheets["Surgical_Operative_Log"]

        header_fill = PatternFill(start_color="1F2937", end_color="1F2937", fill_type="solid")
        header_font = Font(color="FFFFFF", bold=True, size=11)
        zebra_fill = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
        thin_border_side = Side(border_style="thin", color="CBD5E1")
        cell_border = Border(
            left=thin_border_side,
            right=thin_border_side,
            top=thin_border_side,
            bottom=thin_border_side,
        )

        custom_widths = {
            "A": 20,  # Date_Time
            "B": 14,  # Patient_Case
            "C": 14,  # Implant_No
            "D": 18,  # Site_FDI
            "E": 34,  # Anesthesia
            "F": 30,  # Extraction
            "G": 22,  # Flap
            "H": 40,  # Osteotomy
            "I": 32,  # Implant
            "J": 30,  # Prosthetic_Component
            "K": 16,  # Torque_Ncm
            "L": 30,  # Graft
            "M": 26,  # Closure
            "N": 22,  # Follow_up
            "O": 48,  # Raw_Transcript
        }

        for col_letter, width in custom_widths.items():
            worksheet.column_dimensions[col_letter].width = width

        worksheet.row_dimensions[1].height = 28
        for cell in worksheet[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
            cell.border = cell_border

        for row_idx in range(2, worksheet.max_row + 1):
            worksheet.row_dimensions[row_idx].height = 55
            for cell in worksheet[row_idx]:
                cell.alignment = Alignment(horizontal="left", vertical="top", wrap_text=True)
                cell.border = cell_border
                if row_idx % 2 == 1:
                    cell.fill = zebra_fill

        worksheet.freeze_panes = "A2"

    return output.getvalue()

# 5. Two-Column Product Dashboard Layout
col1, col2 = st.columns([1, 1])

with col1:
    header_col1, header_col2 = st.columns([2, 1])
    with header_col1:
        st.subheader(f"1. Chairside Dictation (Patient #{st.session_state.patient_counter})")
    with header_col2:
        if st.button("🆕 Start Next Patient", type="primary", use_container_width=True):
            st.session_state.patient_counter += 1
            st.session_state.active_transcript = ""
            st.session_state.active_site_rows = {}
            st.session_state.deducted_site_items = set()
            st.session_state.latest_result = None
            st.session_state.audio_key += 1
            st.rerun()

    st.caption(
        "Dictate one or multiple implant sites for the same patient (e.g., *Site 46* then *Site 21*). Each site gets its own row (`Implant 1`, `Implant 2`)."
    )

    audio_value = st.audio_input(
        "🎙️ Record Snippet (Adds to current patient)",
        key=f"audio_recorder_{st.session_state.audio_key}",
    )
    text_override = st.text_area(
        "Or type/paste next dictation snippet:",
        height=90,
        placeholder="Snippet 1: 'Site 46, standard local, flapless, drilled 4.5 to 10 mm, placed Dentium 4.5 by 10 at 35 Ncm with healing abutment.'\nSnippet 2: 'Now moving to site 21, immediate implant, placed Straumann 4.1 by 10 at 30 Ncm with cover screw, sutured 4-0 Vicryl.'",
    )

    run_btn = st.button("➕ Add to Current Patient & Execute", type="primary")

    if st.session_state.active_transcript:
        st.markdown("#### 📝 Active Patient Running Transcript:")
        st.info(st.session_state.active_transcript)

    st.markdown("---")
    inv_head1, inv_head2 = st.columns([2, 1])
    with inv_head1:
        st.markdown("### 📊 Live Custom Clinic Inventory")
    with inv_head2:
        if st.button("🧹 Clear Table (Start Blank)", use_container_width=True):
            st.session_state.inventory_df = pd.DataFrame(
                {"Item_Name": [""], "Stock_Count": [0]}
            )
            st.session_state.editor_key += 1
            st.rerun()

    st.caption(
        "Double-click any cell to type your clinic's brands/sizes, click **+** at bottom to add rows, or upload a CSV below."
    )

    uploaded_csv = st.file_uploader(
        "Or upload your clinic's inventory CSV (Columns: Item_Name, Stock_Count)",
        type=["csv"],
        label_visibility="collapsed",
    )
    if uploaded_csv is not None:
        try:
            custom_df = pd.read_csv(uploaded_csv)
            if len(custom_df.columns) >= 2:
                st.session_state.inventory_df = custom_df.iloc[:, :2]
                st.session_state.inventory_df.columns = ["Item_Name", "Stock_Count"]
                st.session_state.editor_key += 1
                st.success("✅ Custom clinic inventory loaded!")
            else:
                st.error("CSV must have at least 2 columns: Item_Name and Stock_Count.")
        except Exception as e:
            st.error(f"Error reading CSV: {str(e)}")

    edited_df = st.data_editor(
        st.session_state.inventory_df,
        use_container_width=True,
        num_rows="dynamic",
        key=f"inventory_editor_{st.session_state.editor_key}",
    )
    st.session_state.inventory_df = edited_df

with col2:
    st.subheader("2. Agent Execution & Database Output")

    if run_btn:
        new_snippet = ""

        # STEP A: Audio Transcription via Whisper or Text Fallback
        if audio_value is not None:
            with st.spinner("Transcribing chairside snippet via Whisper-1..."):
                transcript_response = client.audio.transcriptions.create(
                    model="whisper-1",
                    file=("dictation.wav", audio_value.getvalue()),
                )
                new_snippet = transcript_response.text
        elif text_override.strip():
            new_snippet = text_override.strip()
        else:
            st.warning(
                "Please record a voice snippet or enter text on the left first."
            )
            st.stop()

        # APPEND new snippet to ongoing patient transcript
        if st.session_state.active_transcript:
            st.session_state.active_transcript += f" {new_snippet.strip()}"
        else:
            st.session_state.active_transcript = new_snippet.strip()

        full_case_text = st.session_state.active_transcript

        live_catalog_items = [
            str(x).strip().lower()
            for x in st.session_state.inventory_df.iloc[:, 0].dropna().tolist()
            if str(x).strip() != ""
        ]

        # STEP B: Multi-Implant Site-Splitting & Dynamic Catalog Prompt
        system_prompt = (
            "You are an intelligent clinical dental informatics translation agent operating inside a surgery office.\n"
            "You are receiving a CONTINUOUS, multi-part surgical dictation for a SINGLE PATIENT who may receive ONE OR MULTIPLE IMPLANTS at different tooth sites (e.g., Site 46 and Site 21).\n\n"
            f"LIVE CLINIC INVENTORY CATALOG (DYNAMIC):\n{live_catalog_items}\n\n"
            "MULTI-IMPLANT SEPARATION RULES:\n"
            "- Separate each distinct tooth/implant site into its own object inside the 'implant_sites' array, in the order dictated.\n"
            "- If general details (like Anesthesia or Follow_up) apply to the whole appointment, apply them appropriately to each site unless site-specific anesthesia was stated.\n"
            "- If only one implant site is mentioned, return a 1-element 'implant_sites' array.\n\n"
            "CRITICAL MAPPING & DYNAMIC CATALOG MATCHING RULES:\n"
            "1. Map spoken implant brands and phonetic variations to the exact brand spelling in the LIVE CLINIC INVENTORY CATALOG above:\n"
            "   - 'denshium'/'densium' -> 'dentium'; 'aden'/'aidin' -> 'adin'; 'biohorizon'/'biomorizon' -> 'biohorizon'; 'strauman'/'strawman'/'strowman' -> 'straumann'; 'austem'/'ostem' -> 'osstem'; 'no bell'/'nobel' -> 'nobel'; 'neo dent' -> 'neodent'.\n"
            "2. Match items directly to the exact string format in the LIVE CLINIC INVENTORY CATALOG above (e.g., 'dentium 4.5/10', 'straumann 4.1/10', 'dentium cover screw', 'straumann healing abutment').\n"
            "   - Healing abutments / healing caps: ALWAYS format without diameter/height numbers ('[brand] healing abutment').\n"
            "   - Infer the brand of a cover screw or healing abutment from the implant placed at that same site.\n\n"
            "OUTPUT JSON STRUCTURE (RETURN VALID JSON ONLY):\n"
            "{\n"
            '  "implant_sites": [\n'
            "    {\n"
            '      "site_number": "46",\n'
            '      "inventory_actions": [\n'
            '        {"action": "DEDUCT" or "CHECK", "item": "exact catalog item name"}\n'
            "      ],\n"
            '      "operative_note": {\n'
            '        "Site_FDI": "",\n'
            '        "Anesthesia": "",\n'
            '        "Extraction": "",\n'
            '        "Flap": "",\n'
            '        "Osteotomy": "",\n'
            '        "Implant": "",\n'
            '        "Prosthetic_Component": "",\n'
            '        "Torque_Ncm": "",\n'
            '        "Graft": "",\n'
            '        "Closure": "",\n'
            '        "Follow_up": ""\n'
            "      }\n"
            "    }\n"
            "  ]\n"
            "}\n\n"
            "INVENTORY INTENT RULES (PER SITE):\n"
            "- Use 'DEDUCT' if the item was PLACED, inserted, torqued, or seated at that site.\n"
            "- PROSTHETIC COMPONENT MUTUAL EXCLUSIVITY: Per single implant site, ONLY ONE closure component (either cover screw OR healing abutment) can be deducted—never both. If switched mid-surgery, output ONLY the final component left in place.\n"
            "- Use 'CHECK' if only checking stock without confirming placement.\n\n"
            "CLINICAL RULES FOR 'operative_note' VALUES (CRITICAL):\n"
            "- Never invent missing clinical numbers. If missing, output '[Not Dictated - Verify]' followed by a brief clinical prompt in parentheses when relevant.\n"
            "- Anesthesia: If 'standard local' is mentioned without details, output: 'Local infiltration, lidocaine with epinephrine 1:100,000 (default applied). Volume: [Not Dictated - Verify]'.\n"
            "- Osteotomy: State flap approach, final drill size, and depth. Append 'Preceding drill sequence: [Not Dictated - Verify]' if not stated.\n"
            "- Implant: Format as '[Brand] [Width] x [Length] mm'. Append '(Inventory check requested; placement not yet dictated)' if placement is unconfirmed.\n"
            "- Prosthetic_Component: State whether Cover Screw or Healing Abutment was placed. If implant placed without closure component dictated, output '[Not Dictated - Verify] (confirm cover screw vs. healing abutment)'."
        )

        # STEP C: Generate Response via GPT-4o with Native JSON Object Mode
        with st.spinner(
            "Parsing implant sites, updating operative records & syncing Torque-It™ inventory..."
        ):
            gpt_response = client.chat.completions.create(
                model="gpt-4o",
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": system_prompt},
                    {
                        "role": "user",
                        "content": f"Here is the complete ongoing surgical transcript for this patient: {full_case_text}",
                    },
                ],
                temperature=0.1,
            )

            ai_output = gpt_response.choices[0].message.content

            try:
                parsed_response = json.loads(ai_output)
                sites_list = parsed_response.get("implant_sites", [])

                inventory_alerts = []
                rendered_site_tables = []

                for idx_site, site_obj in enumerate(sites_list, start=1):
                    site_num = str(site_obj.get("site_number", f"Site_{idx_site}")).strip()
                    site_key = site_num.lower()
                    inv_actions = site_obj.get("inventory_actions", [])
                    structured_data = site_obj.get("operative_note", {})

                    # STEP D: Site-Specific Inventory Deduction
                    has_implant_deduction = False
                    has_component_deduction = False

                    for entry in inv_actions:
                        if isinstance(entry, dict):
                            act = str(entry.get("action", "CHECK")).upper()
                            itm = str(entry.get("item", "")).strip().lower()
                            if itm:
                                status, msg = process_single_item(
                                    itm, act, site_label=site_num
                                )
                                inventory_alerts.append((status, msg))
                                if act == "DEDUCT":
                                    if "cover screw" in itm or "healing" in itm:
                                        has_component_deduction = True
                                    else:
                                        has_implant_deduction = True

                    if has_implant_deduction and not has_component_deduction:
                        inventory_alerts.append(
                            (
                                "warning",
                                f"⚠️ **[Site {site_num}] Clinical Omission Alert:** Implant placement logged, but **no Cover Screw or Healing Abutment** was deducted.",
                            )
                        )

                    # STEP E: Build Display Table & Update/Create Dedicated Row in Spreadsheet
                    implant_label = f"Implant {idx_site}"
                    display_rows = [
                        {"Field": "Implant # / Site (FDI)", "Entry": f"{implant_label} — {structured_data.get('Site_FDI', site_num)}"},
                        {"Field": "Anesthesia", "Entry": structured_data.get("Anesthesia", "")},
                        {"Field": "Extraction", "Entry": structured_data.get("Extraction", "")},
                        {"Field": "Flap", "Entry": structured_data.get("Flap", "")},
                        {"Field": "Osteotomy", "Entry": structured_data.get("Osteotomy", "")},
                        {"Field": "Implant brand/size", "Entry": structured_data.get("Implant", "")},
                        {"Field": "Cover screw / Healing abutment", "Entry": structured_data.get("Prosthetic_Component", "")},
                        {"Field": "Torque (Ncm)", "Entry": structured_data.get("Torque_Ncm", "")},
                        {"Field": "Graft", "Entry": structured_data.get("Graft", "")},
                        {"Field": "Closure", "Entry": structured_data.get("Closure", "")},
                        {"Field": "Follow-up", "Entry": structured_data.get("Follow_up", "")},
                    ]
                    rendered_site_tables.append(
                        (f"{implant_label} (Site {site_num})", pd.DataFrame(display_rows))
                    )

                    log_entry = structured_data.copy()
                    log_entry["Date_Time"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    log_entry["Patient_Case"] = f"Patient #{st.session_state.patient_counter}"
                    log_entry["Implant_No"] = implant_label
                    log_entry["Raw_Transcript"] = full_case_text

                    # Check if this site already has a row for the current patient; if not, create a new row!
                    if site_key not in st.session_state.active_site_rows:
                        new_row_df = pd.DataFrame([log_entry])
                        st.session_state.surgical_log_df = pd.concat(
                            [st.session_state.surgical_log_df, new_row_df],
                            ignore_index=True,
                        )
                        st.session_state.active_site_rows[site_key] = (
                            len(st.session_state.surgical_log_df) - 1
                        )
                    else:
                        row_idx = st.session_state.active_site_rows[site_key]
                        for col_name, val in log_entry.items():
                            st.session_state.surgical_log_df.at[row_idx, col_name] = val

                if not inventory_alerts:
                    inventory_alerts.append(
                        ("info", "No inventory actions were triggered in this dictation yet.")
                    )

                st.session_state.audio_key += 1

                st.session_state.latest_result = {
                    "inventory_alerts": inventory_alerts,
                    "rendered_site_tables": rendered_site_tables,
                }
                st.rerun()

            except Exception as e:
                st.error(f"Could not parse structured table: {str(e)}")
                st.write(ai_output)

    if st.session_state.latest_result is not None:
        res = st.session_state.latest_result

        st.markdown("### 📦 Torque-It™ Database Action Status")
        for status, msg in res["inventory_alerts"]:
            if status == "success":
                st.success(msg)
            elif status == "error":
                st.error(msg)
            elif status == "warning":
                st.warning(msg)
            else:
                st.info(msg)

        st.markdown("### 📋 Live Structured Operative Notes")
        for site_heading, df_table in res["rendered_site_tables"]:
            st.markdown(f"#### 🦷 {site_heading}")
            st.table(df_table)

# 6. Full-Width Master Surgical Log Spreadsheet at the Bottom
st.markdown("---")
st.subheader("📑 Master Surgical Operative Log (Live Spreadsheet)")
st.caption(
    "Multi-implant surgeries automatically create separate rows (`Implant 1`, `Implant 2`) under the same `Patient_Case`. Click 'Start Next Patient' when ready for a new patient."
)

st.dataframe(st.session_state.surgical_log_df, use_container_width=True)

excel_export = create_styled_excel(st.session_state.surgical_log_df)
st.download_button(
    label="⬇️ Download Formatted Surgical Report (.xlsx)",
    data=excel_export,
    file_name=f"implaNotes_Surgical_Report_{datetime.now().strftime('%Y%m%d')}.xlsx",
    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    type="primary",
)
