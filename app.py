from datetime import datetime
import json
import os
from openai import OpenAI
import pandas as pd
import streamlit as st

# 1. Page Configuration
st.set_page_config(
    page_title="Autonomous Clinical Dental & Inventory Agent", layout="wide"
)
st.title("🦷 Autonomous Clinical Dental & Inventory Translation Agent")
st.markdown(
    "*Voice-to-Operative Note with phonetic entity resolution, live implant inventory deduction & automated surgical log*"
)

# 2. Initialize OpenAI Client securely
client = OpenAI(api_key=st.secrets["API_KEY"])
INVENTORY_PATH = os.path.join(
    os.path.dirname(__file__), "dental_inventory.csv"
)

# 3. Load Initial Inventory CSV & Initialize Surgical Log in Session State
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
            "Torque_Ncm",
            "Graft",
            "Closure",
            "Follow_up",
            "Raw_Transcript",
        ]
    )

# Store latest run results in session state so they stay visible after st.rerun()
if "latest_result" not in st.session_state:
    st.session_state.latest_result = None


# 4. Deterministic Inventory Lookup & Deduction against Session State Table
def process_live_inventory(implant_name, action_type):
    """Checks or deducts stock levels directly in st.session_state.inventory_df"""
    try:
        df = st.session_state.inventory_df
        item_col = df.columns[0]
        stock_col = df.columns[1]

        cleaned_items = df[item_col].map(lambda x: str(x).strip().lower())
        search_target = str(implant_name).strip().lower()

        match_indices = df.index[cleaned_items == search_target].tolist()

        if match_indices:
            idx = match_indices[0]
            current_stock = int(df.at[idx, stock_col])
            size_specs = (
                search_target.replace("dentium", "")
                .replace("biohorizon", "")
                .replace("adin", "")
                .strip()
            )

            # ACTION 1: DEDUCT STOCK (Implant Placed)
            if action_type == "DEDUCT":
                if current_stock > 0:
                    new_stock = current_stock - 1
                    st.session_state.inventory_df.at[idx, stock_col] = new_stock
                    
                    if new_stock == 0:
                        return (
                            "warning",
                            f"📉 DEDUCTED 1x **{implant_name.title()} ({size_specs})** — **0 remaining! REORDER IMMEDIATELY.**",
                        )
                    return (
                        "success",
                        f"📉 DEDUCTED 1x **{implant_name.title()} ({size_specs})** — **{new_stock} fixtures remaining** (was {current_stock})",
                    )
                else:
                    return (
                        "error",
                        f"🚨 CANNOT DEDUCT: **{implant_name.title()} ({size_specs})** is already at **0 stock**! Verify physical package.",
                    )

            # ACTION 2: CHECK STOCK ONLY
            else:
                if current_stock > 0:
                    return (
                        "success",
                        f"✅ STOCK CHECK: **{implant_name.title()} ({size_specs}) — {current_stock} implant fixtures available**",
                    )
                else:
                    return (
                        "error",
                        f"🚨 ALERT: **{implant_name.title()} ({size_specs}) — Stock is completely DEPLETED (0)**",
                    )
        else:
            return (
                "warning",
                f"❌ NOT MATCHED: '{search_target}' not found. Available catalog: {list(cleaned_items.unique())}",
            )

    except Exception as e:
        return "error", f"Database Error: {str(e)}"


# 5. Two-Column Product Dashboard Layout
col1, col2 = st.columns([1, 1])

with col1:
    st.subheader("1. Chairside Dictation Input")
    st.caption(
        "Say *'check inventory for...'* to verify stock, or *'placed...'* to automatically deduct 1 fixture."
    )

    audio_value = st.audio_input("🎙️ Record Chairside Dictation")
    text_override = st.text_area(
        "Or paste/type a raw transcript to test:",
        height=110,
        placeholder="Case 3, site 11 immediate implant. Gave standard local. Atraumatic extraction with luxators, flapless. Last drill 4.5 to 13 mm. Placed denshium four point five ten at 35 Ncm.",
    )

    run_btn = st.button("Execute Agent Actions", type="primary")

    st.markdown("---")
    st.markdown("### 📊 Live Clinic Inventory (Auto-updates on placement)")
    # Sync manual edits back to session_state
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
        raw_text = ""

        # STEP A: Audio Transcription via Whisper or Text Fallback
        if audio_value is not None:
            with st.spinner("Transcribing chairside audio via Whisper-1..."):
                transcript_response = client.audio.transcriptions.create(
                    model="whisper-1",
                    file=("dictation.wav", audio_value.getvalue()),
                )
                raw_text = transcript_response.text
        elif text_override.strip():
            raw_text = text_override.strip()
        else:
            st.warning(
                "Please record audio or enter a test transcript on the left first."
            )
            st.stop()

        # STEP B: Clinical Phonetic Translation, Action Intent & 10-Field Operative Note Prompt
        system_prompt = (
            "You are an intelligent clinical dental informatics translation agent operating inside a surgery office.\n\n"
            "CRITICAL MAPPING DICTIONARY & TRANSLATION RULES:\n"
            "1. Recognize phonetic brand variations and map them to their correct database spelling:\n"
            "   - 'denshium', 'densium', 'dentiom' -> map to 'dentium'\n"
            "   - 'aden', 'aidin', 'eddin' -> map to 'adin'\n"
            "   - 'biohorizon', 'bio horizons', 'biomorizon' -> map to 'biohorizon'\n\n"
            "2. Translate spoken dimensional specifications into standard 'Width/Length' layout syntax for inventory:\n"
            "   - '4 10' or '4 by 10' -> '4/10'\n"
            "   - '3 point 6 10' or '3.6 by 10' -> '3.6/10'\n"
            "   - '4 point 5 12' or '4.5 by 12' -> '4.5/12'\n"
            "   - '4 point 5 10' or '4.5 by 10' -> '4.5/10'\n\n"
            "INVENTORY INTENT RULES:\n"
            "- If the dentist confirms the implant was PLACED, inserted, or used -> output 'INVENTORY_DEDUCT: [brand] [width]/[length]'\n"
            "- If the dentist only asks to CHECK stock or pull/prepare an implant without confirming placement -> output 'INVENTORY_CHECK: [brand] [width]/[length]'\n"
            "- If no implant brand/size is mentioned -> output 'INVENTORY_NONE'\n\n"
            "STRICT OUTPUT FORMAT INSTRUCTIONS:\n"
            "Line 1: Strictly one of the three inventory tags above.\n"
            "Line 2: Output a single-line valid JSON object with these exact 10 keys:\n"
            '{"Site_FDI": "", "Anesthesia": "", "Extraction": "", "Flap": "", "Osteotomy": "", "Implant": "", "Torque_Ncm": "", "Graft": "", "Closure": "", "Follow_up": ""}\n\n'
            "CLINICAL RULES FOR JSON VALUES:\n"
            "- Never invent missing clinical numbers. If not dictated, output '[Not Dictated - Verify]'.\n"
            "- If standard local anesthesia is mentioned without details, use: 'Local infiltration, lidocaine with epinephrine 1:100,000 (default applied). Volume: [Not Dictated - Verify]'.\n"
            "- Flag discrepancies (e.g., if osteotomy depth is 13 mm but implant is 10 mm, add a verification note)."
        )

        # STEP C: Generate Response via GPT-4o
        with st.spinner(
            "Running phonetic normalization, structured extraction & inventory update..."
        ):
            gpt_response = client.chat.completions.create(
                model="gpt-4o",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {
                        "role": "user",
                        "content": f"Here is the raw text transcript: {raw_text}",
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

            # STEP D: Autonomous Inventory Check or Deduction (Line 1)
            first_line = lines_list[0]
            if "INVENTORY_DEDUCT:" in first_line:
                target_implant = (
                    first_line.replace("INVENTORY_DEDUCT:", "").strip().lower()
                )
                inv_status, inv_alert = process_live_inventory(
                    target_implant, "DEDUCT"
                )
            elif "INVENTORY_CHECK:" in first_line:
                target_implant = (
                    first_line.replace("INVENTORY_CHECK:", "").strip().lower()
                )
                inv_status, inv_alert = process_live_inventory(
                    target_implant, "CHECK"
                )
            else:
                inv_status, inv_alert = (
                    "info",
                    "No inventory actions were triggered in this dictation.",
                )

            # STEP E: Parse 10-Field JSON & Append to Spreadsheet (Line 2)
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
                    {"Field": "Torque (Ncm)", "Entry": structured_data.get("Torque_Ncm", "")},
                    {"Field": "Graft", "Entry": structured_data.get("Graft", "")},
                    {"Field": "Closure", "Entry": structured_data.get("Closure", "")},
                    {"Field": "Follow-up", "Entry": structured_data.get("Follow_up", "")},
                ]

                # Append case as a new row in the Master Surgical Spreadsheet
                log_entry = structured_data.copy()
                log_entry["Date_Time"] = datetime.now().strftime(
                    "%Y-%m-%d %H:%M:%S"
                )
                log_entry["Raw_Transcript"] = raw_text

                new_row_df = pd.DataFrame([log_entry])
                st.session_state.surgical_log_df = pd.concat(
                    [st.session_state.surgical_log_df, new_row_df],
                    ignore_index=True,
                )

                # Save everything to session state and rerun so left table updates immediately
                st.session_state.latest_result = {
                    "raw_text": raw_text,
                    "inv_status": inv_status,
                    "inv_alert": inv_alert,
                    "table_df": pd.DataFrame(display_rows),
                }
                st.rerun()

            except Exception as e:
                st.error(f"Could not parse structured table: {str(e)}")
                st.write(ai_output)

    # Render the latest result cleanly (persists across st.rerun)
    if st.session_state.latest_result is not None:
        res = st.session_state.latest_result
        st.info(f"**Raw Transcript Captured:** *{res['raw_text']}*")

        st.markdown("### 📦 Database Action Status")
        if res["inv_status"] == "success":
            st.success(res["inv_alert"])
        elif res["inv_status"] == "error":
            st.error(res["inv_alert"])
        elif res["inv_status"] == "warning":
            st.warning(res["inv_alert"])
        else:
            st.info(res["inv_alert"])

        st.markdown("### 📋 Structured Operative Note")
        st.table(res["table_df"])

# 6. Full-Width Master Surgical Log Spreadsheet at the Bottom
st.markdown("---")
st.subheader("📑 Master Surgical Operative Log (Live Spreadsheet)")
st.caption(
    "Every dictated case automatically appends as a new row below. Ready for DSO clinical audit or Excel export."
)

st.dataframe(st.session_state.surgical_log_df, use_container_width=True)

csv_export = st.session_state.surgical_log_df.to_csv(index=False).encode("utf-8")
st.download_button(
    label="⬇️ Download Surgical Spreadsheet (CSV)",
    data=csv_export,
    file_name=f"surgical_operative_log_{datetime.now().strftime('%Y%m%d')}.csv",
    mime="text/csv",
)
