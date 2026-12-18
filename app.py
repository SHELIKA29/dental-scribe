from datetime import datetime
import json
import os
from openai import OpenAI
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
                Multi-Stage Chairside Voice Scribe • Phonetic Entity Resolution • Automated Fixture & Component Sync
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
        st.error(f"🚨 Could not locate file at: '{INVENTORY_PATH}'")
        st.stop()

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

# Tracks specific items already deducted in the active surgery
if "deducted_items" not in st.session_state:
    st.session_state.deducted_items = set()

if "latest_result" not in st.session_state:
    st.session_state.latest_result = None

if "audio_key" not in st.session_state:
    st.session_state.audio_key = 0

# 4. Torque-It™ Multi-Item Inventory Lookup & Deduction Engine
def process_single_item(item_name, action_type):
    """Checks or deducts a single inventory item (implant, cover screw, or healing abutment)"""
    try:
        df = st.session_state.inventory_df
        item_col = df.columns[0]
        stock_col = df.columns[1]

        cleaned_items = df[item_col].map(lambda x: str(x).strip().lower())
        search_target = str(item_name).strip().lower()

        match_indices = df.index[cleaned_items == search_target].tolist()

        if match_indices:
            idx = match_indices[0]
            current_stock = int(df.at[idx, stock_col])

            # ACTION 1: DEDUCT STOCK
            if action_type == "DEDUCT":
                if search_target in st.session_state.deducted_items:
                    return (
                        "success",
                        f"✅ TORQUE-IT™ SYNCED: **{item_name.title()}** already deducted for this case — **{current_stock} units remaining**",
                    )

                if current_stock > 0:
                    new_stock = current_stock - 1
                    st.session_state.inventory_df.at[idx, stock_col] = new_stock
                    st.session_state.deducted_items.add(search_target)

                    if new_stock == 0:
                        return (
                            "warning",
                            f"📉 TORQUE-IT™ DEDUCTED 1x **{item_name.title()}** — **0 remaining! REORDER IMMEDIATELY.**",
                        )
                    return (
                        "success",
                        f"📉 TORQUE-IT™ DEDUCTED 1x **{item_name.title()}** — **{new_stock} units remaining** (was {current_stock})",
                    )
                else:
                    return (
                        "error",
                        f"🚨 CANNOT DEDUCT: **{item_name.title()}** is already at **0 stock**! Verify physical package.",
                    )

            # ACTION 2: CHECK STOCK ONLY
            else:
                if current_stock > 0:
                    return (
                        "success",
                        f"✅ STOCK CHECK: **{item_name.title()} — {current_stock} units available**",
                    )
                else:
                    return (
                        "error",
                        f"🚨 ALERT: **{item_name.title()} — Stock is completely DEPLETED (0)**",
                    )
        else:
            return (
                "warning",
                f"❌ NOT MATCHED: '{search_target}' not found in catalog. Available items: {list(cleaned_items.unique())}",
            )

    except Exception as e:
        return "error", f"Database Error: {str(e)}"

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
        height=95,
        placeholder="Step 1: 'Site 11 immediate implant, standard local, flapless, drilled 4.1 to 10 mm. Check inventory for strawman four point one ten.'\nStep 2: 'Placed Straumann 4.1 by 10 at 35 Ncm, placed healing abutment, sutured 4-0 Vicryl.'",
    )

    run_btn = st.button("➕ Add to Current Case & Execute", type="primary")

    if st.session_state.active_transcript:
        st.markdown("#### 📝 Active Surgery Running Transcript:")
        st.info(st.session_state.active_transcript)

    st.markdown("---")
    st.markdown("### 📊 Live Clinic Inventory (Fixtures, Cover Screws & Healing Abutments)")
    edited_df = st.data_editor(
        st.session_state.inventory_df,
        use_container_width=True,
        num_rows="dynamic",
        key="inventory_editor",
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

        # STEP B: Clinical Phonetic Translation, Multi-Item Intent & 11-Field Operative Note Prompt
        system_prompt = (
            "You are an intelligent clinical dental informatics translation agent operating inside a surgery office.\n"
            "You are receiving a CONTINUOUS, multi-part surgical dictation that is being updated step-by-step.\n\n"
            "CRITICAL MAPPING DICTIONARY & TRANSLATION RULES:\n"
            "1. Recognize phonetic brand variations and map them to their correct lowercase database spelling:\n"
            "   - 'denshium', 'densium', 'dentiom' -> 'dentium'\n"
            "   - 'aden', 'aidin', 'eddin' -> 'adin'\n"
            "   - 'biohorizon', 'bio horizons', 'biomorizon' -> 'biohorizon'\n"
            "   - 'strauman', 'strawman', 'strowman', 'straumann' -> 'straumann'\n\n"
            "2. Standardize item names to match the clinic inventory catalog:\n"
            "   - Implant fixtures: '[brand] [width]/[length]' (e.g., 'dentium 4.5/10', 'dentium 4/10', 'adin 3.6/10', 'straumann 3.3/10', 'straumann 4.1/10', 'straumann 4.8/10')\n"
            "   - Cover screws: ALWAYS format strictly as '[brand] cover screw' (e.g., 'dentium cover screw', 'straumann cover screw')\n"
            "   - Healing abutments / healing caps: ALWAYS format strictly as '[brand] healing abutment' WITHOUT any diameter or height numbers (e.g., 'dentium healing abutment', 'straumann healing abutment')\n"
            "   - If a cover screw or healing abutment is mentioned without repeating the brand, infer the brand from the implant used in the same surgery.\n\n"
            "MULTI-ITEM INVENTORY INTENT RULES (Evaluate the ENTIRE combined transcript):\n"
            "Line 1 MUST be a valid JSON list of all inventory items mentioned so far, formatted as:\n"
            '[{"action": "DEDUCT" or "CHECK", "item": "standardized item name"}]\n'
            "- Use 'DEDUCT' if the item (implant, cover screw, or healing abutment) was PLACED, inserted, torqued, or seated.\n"
            "- Use 'CHECK' if the dentist only asked to check stock or pull the item without confirming placement.\n"
            "- Output '[]' if no inventory items are mentioned.\n\n"
            "STRICT OUTPUT FORMAT INSTRUCTIONS:\n"
            "Line 1: Single-line JSON array of inventory actions.\n"
            "Line 2: Single-line valid JSON object combining ALL clinical details dictated so far across all snippets, using these exact 11 keys:\n"
            '{"Site_FDI": "", "Anesthesia": "", "Extraction": "", "Flap": "", "Osteotomy": "", "Implant": "", "Prosthetic_Component": "", "Torque_Ncm": "", "Graft": "", "Closure": "", "Follow_up": ""}\n\n'
            "CLINICAL RULES FOR JSON VALUES (CRITICAL):\n"
            "- Never invent missing clinical numbers. If a detail is missing, output '[Not Dictated - Verify]' followed by a brief clinical prompt in parentheses when relevant.\n"
            "- Anesthesia: If 'standard local' is mentioned without details, output: 'Local infiltration, lidocaine with epinephrine 1:100,000 (default applied). Volume: [Not Dictated - Verify]'.\n"
            "- Osteotomy: State flap approach, final drill size (add '(confirm it is the diameter)' if ambiguous), and depth. Append 'Preceding drill sequence: [Not Dictated - Verify]' if not stated.\n"
            "- Implant: Format as '[Brand] [Width] x [Length] mm'. If only checking stock, append '(Inventory check requested; placement not yet dictated)'. If osteotomy depth exceeds implant length, add a verification note.\n"
            "- Prosthetic_Component: State whether Cover Screw or Healing Abutment was placed (include any dimensions if dictated). If an implant was placed but neither cover screw nor healing abutment was dictated, output '[Not Dictated - Verify] (confirm cover screw vs. healing abutment)'."
        )

        # STEP C: Generate Response via GPT-4o
        with st.spinner(
            "Merging dictation snippets, updating operative note & syncing Torque-It™ inventory..."
        ):
            gpt_response = client.chat.completions.create(
                model="gpt-4o",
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
            lines_list = [
                line.strip()
                for line in ai_output.split("\n")
                if line.strip() != ""
            ]

            # STEP D: Autonomous Multi-Item Inventory Check or Deduction (Line 1)
            inventory_alerts = []
            has_implant_deduction = False
            has_component_deduction = False

            try:
                raw_inv_json = (
                    lines_list[0]
                    .replace("```json", "")
                    .replace("```", "")
                    .strip()
                )
                inv_actions = json.loads(raw_inv_json)

                if not inv_actions:
                    inventory_alerts.append(
                        ("info", "No inventory actions were triggered in this dictation yet.")
                    )
                else:
                    for entry in inv_actions:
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

                # Clinical Safety Alert: Implant deducted, but no cover screw or healing abutment deducted!
                if has_implant_deduction and not has_component_deduction:
                    inventory_alerts.append(
                        (
                            "warning",
                            "⚠️ **Clinical Omission Alert:** Implant placement logged, but **no Cover Screw or Healing Abutment** was deducted — dictate closure component to sync stock.",
                        )
                    )

            except Exception as e:
                inventory_alerts.append(
                    ("error", f"Inventory parsing error: {str(e)}")
                )

            # STEP E: Parse 11-Field JSON & Update/Create Row in Spreadsheet (Line 2)
            try:
                raw_json = (
                    lines_list[1]
                    .replace("```json", "")
                    .replace("```", "")
                    .strip()
                )
                structured_data = json.loads(raw_json)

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

csv_export = st.session_state.surgical_log_df.to_csv(index=False).encode("utf-8")
st.download_button(
    label="⬇️ Download Surgical Spreadsheet (CSV)",
    data=csv_export,
    file_name=f"implaNotes_surgical_log_{datetime.now().strftime('%Y%m%d')}.csv",
    mime="text/csv",
)
