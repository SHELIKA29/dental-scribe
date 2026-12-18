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
                Multi-Stage Chairside Voice Scribe • Dynamic Clinic Catalog Matching • Closed-Loop Stock Sync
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

if "active_transcript" not in st.session_state:
    st.session_state.active_transcript = ""

if "active_row_index" not in st.session_state:
    st.session_state.active_row_index = None

if "deducted_items" not in st.session_state:
    st.session_state.deducted_items = set()

if "latest_result" not in st.session_state:
    st.session_state.latest_result = None

if "audio_key" not in st.session_state:
    st.session_state.audio_key = 0

if "editor_key" not in st.session_state:
    st.session_state.editor_key = 0

# 4. Torque-It™ Multi-Item Inventory Lookup & Deduction Engine (with Fuzzy Matching)
def process_single_item(item_name, action_type):
    """Checks or deducts a single inventory item against the live custom table"""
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

        # Layer 2: Fuzzy string fallback (catches formatting variations like '4.3x10' vs '4.3/10')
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
            raw_stock = df.at[idx, stock_col]
            current_stock = int(float(raw_stock)) if pd.notna(raw_stock) else 0

            # ACTION 1: DEDUCT STOCK
            if action_type == "DEDUCT":
                if canonical_key in st.session_state.deducted_items:
                    return (
                        "success",
                        f"✅ TORQUE-IT™ SYNCED: **{matched_catalog_name.title()}** already deducted for this case — **{current_stock} units remaining**",
                    )

                if current_stock > 0:
                    new_stock = current_stock - 1
                    st.session_state.inventory_df.at[idx, stock_col] = new_stock
                    st.session_state.deducted_items.add(canonical_key)
                    st.session_state.editor_key += 1

                    if new_stock == 0:
                        return (
                            "warning",
                            f"📉 TORQUE-IT™ DEDUCTED 1x **{matched_catalog_name.title()}** — **0 remaining! REORDER IMMEDIATELY.**",
                        )
                    return (
                        "success",
                        f"📉 TORQUE-IT™ DEDUCTED 1x **{matched_catalog_name.title()}** — **{new_stock} units remaining** (was {current_stock})",
                    )
                else:
                    return (
                        "error",
                        f"🚨 CANNOT DEDUCT: **{matched_catalog_name.title()}** is already at **0 stock**! Verify physical package.",
                    )

            # ACTION 2: CHECK STOCK ONLY
            else:
                if current_stock > 0:
                    return (
                        "success",
                        f"✅ STOCK CHECK: **{matched_catalog_name.title()} — {current_stock} units available**",
                    )
                else:
                    return (
                        "error",
                        f"🚨 ALERT: **{matched_catalog_name.title()} — Stock is completely DEPLETED (0)**",
                    )
        else:
            available_list = [x for x in cleaned_items.unique() if x and x != "nan"]
            return (
                "warning",
                f"❌ NOT MATCHED: '{search_target}' is not in your custom catalog. Items currently in table: {available_list}",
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
            "B": 18,  # Site_FDI
            "C": 36,  # Anesthesia
            "D": 32,  # Extraction
            "E": 24,  # Flap
            "F": 42,  # Osteotomy
            "G": 34,  # Implant
            "H": 32,  # Prosthetic_Component
            "I": 18,  # Torque_Ncm
            "J": 32,  # Graft
            "K": 28,  # Closure
            "L": 24,  # Follow_up
            "M": 48,  # Raw_Transcript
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
        st.subheader("1. Chairside Dictation Input")
    with header_col2:
        if st.button("🆕 Start Next Patient", type="primary", use_container_width=True):
            st.session_state.active_transcript = ""
            st.session_state.active_row_index = None
            st.session_state.deducted_items = set()
            st.session_state.latest_result = None
            st.session_state.audio_key += 1
            st.rerun()

    st.caption(
        "Pause anytime to check stock, then resume dictating **implant placement + cover screw or healing abutment** to auto-deduct both."
    )

    audio_value = st.audio_input(
        "🎙️ Record Snippet (Adds to current case)",
        key=f"audio_recorder_{st.session_state.audio_key}",
    )
    text_override = st.text_area(
        "Or type/paste next dictation snippet:",
        height=90,
        placeholder="Step 1: 'Site 21 immediate implant, standard local, flapless, drilled 4.3 to 10 mm. Check inventory for Nobel 4.3 by 10.'\nStep 2: 'Placed Nobel 4.3 by 10 at 35 Ncm, placed healing abutment, sutured 4-0 Vicryl.'",
    )

    run_btn = st.button("➕ Add to Current Case & Execute", type="primary")

    if st.session_state.active_transcript:
        st.markdown("#### 📝 Active Surgery Running Transcript:")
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
        "Double-click any cell to type your own clinic's brands/sizes (e.g., *nobel 4.3/10*, *osstem 4.5/10*, *neodent cover screw*), click **+** at bottom to add rows, or upload a CSV below."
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

        # APPEND new snippet to ongoing case transcript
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

        # STEP B: Dynamic Catalog Matching & Native JSON Schema Prompt
        system_prompt = (
            "You are an intelligent clinical dental informatics translation agent operating inside a surgery office.\n"
            "You are receiving a CONTINUOUS, multi-part surgical dictation that is being updated step-by-step.\n\n"
            f"LIVE CLINIC INVENTORY CATALOG (DYNAMIC):\n{live_catalog_items}\n\n"
            "CRITICAL MAPPING & DYNAMIC CATALOG MATCHING RULES:\n"
            "1. Map spoken implant brands and phonetic speech-to-text variations to the exact brand spelling used in the LIVE CLINIC INVENTORY CATALOG above:\n"
            "   - Common phonetic examples: 'denshium'/'densium' -> 'dentium'; 'aden'/'aidin' -> 'adin'; 'biohorizon'/'biomorizon' -> 'biohorizon'; 'strauman'/'strawman'/'strowman' -> 'straumann'; 'austem'/'ostem' -> 'osstem'; 'no bell'/'nobel' -> 'nobel'; 'neo dent' -> 'neodent'; 'mega gen' -> 'megagen'.\n"
            "2. Match items directly to the exact string format present in the LIVE CLINIC INVENTORY CATALOG above:\n"
            "   - If the catalog contains a matching item (e.g., 'nobel 4.3/10', 'osstem 4.5/10', 'neodent cover screw', 'osstem healing abutment'), output that EXACT string from the catalog.\n"
            "   - If the dentist dictates an item that is NOT in the catalog, still output its clean standardized form ('[brand] [width]/[length]', '[brand] cover screw', or '[brand] healing abutment') so the system can flag that it is not in stock.\n"
            "   - Healing abutments / healing caps: ALWAYS format without diameter/height numbers ('[brand] healing abutment').\n"
            "   - If a cover screw or healing abutment is mentioned without repeating the brand, infer the brand from the implant used in the same surgery.\n\n"
            "OUTPUT JSON STRUCTURE (RETURN VALID JSON ONLY):\n"
            "Return a single JSON object with exactly two top-level keys: 'inventory_actions' and 'operative_note'.\n"
            "{\n"
            '  "inventory_actions": [\n'
            '    {"action": "DEDUCT" or "CHECK", "item": "exact catalog item name"}\n'
            "  ],\n"
            '  "operative_note": {\n'
            '    "Site_FDI": "",\n'
            '    "Anesthesia": "",\n'
            '    "Extraction": "",\n'
            '    "Flap": "",\n'
            '    "Osteotomy": "",\n'
            '    "Implant": "",\n'
            '    "Prosthetic_Component": "",\n'
            '    "Torque_Ncm": "",\n'
            '    "Graft": "",\n'
            '    "Closure": "",\n'
            '    "Follow_up": ""\n'
            "  }\n"
            "}\n\n"
            "INVENTORY INTENT RULES:\n"
            "- Use 'DEDUCT' if the item (implant, cover screw, or healing abutment) was PLACED, inserted, torqued, or seated.\n"
            "- PROSTHETIC COMPONENT MUTUAL EXCLUSIVITY: Per single implant, ONLY ONE closure component (either cover screw OR healing abutment) can be deducted—never both. If the surgeon switches from a cover screw to a healing abutment (or vice versa) during the same surgery, output ONLY the final component placed.\n"
            "- Use 'CHECK' if the dentist only asked to check stock or pull the item without confirming placement.\n"
            "- Use an empty list [] for 'inventory_actions' if no inventory items are mentioned.\n\n"
            "CLINICAL RULES FOR 'operative_note' VALUES (CRITICAL):\n"
            "- Never invent missing clinical numbers. If a detail is missing, output '[Not Dictated - Verify]' followed by a brief clinical prompt in parentheses when relevant.\n"
            "- Anesthesia: If 'standard local' is mentioned without details, output: 'Local infiltration, lidocaine with epinephrine 1:100,000 (default applied). Volume: [Not Dictated - Verify]'.\n"
            "- Osteotomy: State flap approach, final drill size (add '(confirm it is the diameter)' if ambiguous), and depth. Append 'Preceding drill sequence: [Not Dictated - Verify]' if not stated.\n"
            "- Implant: Format as '[Brand] [Width] x [Length] mm'. If only checking stock, append '(Inventory check requested; placement not yet dictated)'. If osteotomy depth exceeds implant length, add a verification note.\n"
            "- Prosthetic_Component: State whether Cover Screw or Healing Abutment was placed (never both for a single implant). If an implant was placed but neither cover screw nor healing abutment was dictated, output '[Not Dictated - Verify] (confirm cover screw vs. healing abutment)'."
        )

        # STEP C: Generate Response via GPT-4o with Native JSON Object Mode
        with st.spinner(
            "Merging dictation snippets, matching custom catalog & syncing Torque-It™ inventory..."
        ):
            gpt_response = client.chat.completions.create(
                model="gpt-4o",
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": system_prompt},
                    {
                        "role": "user",
                        "content": f"Here is the complete ongoing surgical transcript so far: {full_case_text}",
                    },
                ],
                temperature=0.1,
            )

            ai_output = gpt_response.choices[0].message.content

            try:
                parsed_response = json.loads(ai_output)
                inv_actions = parsed_response.get("inventory_actions", [])
                structured_data = parsed_response.get("operative_note", {})

                # STEP D: Autonomous Multi-Item Inventory Check or Deduction
                inventory_alerts = []
                has_implant_deduction = False
                has_component_deduction = False

                if not inv_actions:
                    inventory_alerts.append(
                        ("info", "No inventory actions were triggered in this dictation yet.")
                    )
                else:
                    for entry in inv_actions:
                        if isinstance(entry, dict):
                            act = str(entry.get("action", "CHECK")).upper()
                            itm = str(entry.get("item", "")).strip().lower()
                            if itm:
                                status, msg = process_single_item(itm, act)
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
                            "⚠️ **Clinical Omission Alert:** Implant placement logged, but **no Cover Screw or Healing Abutment** was deducted — dictate closure component to sync stock.",
                        )
                    )

                # STEP E: Render 11-Field Table & Update/Create Row in Spreadsheet
                display_rows = [
                    {"Field": "Site (FDI)", "Entry": structured_data.get("Site_FDI", "")},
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

                log_entry = structured_data.copy()
                log_entry["Date_Time"] = datetime.now().strftime(
                    "%Y-%m-%d %H:%M:%S"
                )
                log_entry["Raw_Transcript"] = full_case_text

                if st.session_state.active_row_index is None:
                    new_row_df = pd.DataFrame([log_entry])
                    st.session_state.surgical_log_df = pd.concat(
                        [st.session_state.surgical_log_df, new_row_df],
                        ignore_index=True,
                    )
                    st.session_state.active_row_index = (
                        len(st.session_state.surgical_log_df) - 1
                    )
                else:
                    for col_name, val in log_entry.items():
                        st.session_state.surgical_log_df.at[
                            st.session_state.active_row_index, col_name
                        ] = val

                st.session_state.audio_key += 1

                st.session_state.latest_result = {
                    "inventory_alerts": inventory_alerts,
                    "table_df": pd.DataFrame(display_rows),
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

        st.markdown("### 📋 Live Structured Operative Note")
        st.table(res["table_df"])

# 6. Full-Width Master Surgical Log Spreadsheet at the Bottom
st.markdown("---")
st.subheader("📑 Master Surgical Operative Log (Live Spreadsheet)")
st.caption(
    "Updates live as you add snippets to the active surgery. Click 'Start Next Patient' above when ready to log a new row."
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
