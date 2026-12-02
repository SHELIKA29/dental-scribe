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
    "*Voice-to-SOAP documentation with phonetic entity resolution & live CSV implant inventory lookup*"
)

# 2. Initialize OpenAI Client securely from Streamlit Secrets
client = OpenAI(api_key=st.secrets["API_KEY"])
INVENTORY_PATH = "dental_inventory.csv"


# 3. Your Exact Deterministic Pandas Inventory Lookup Function
def check_desktop_inventory(implant_name):
    """Opens the CSV file and checks stock levels using native string mapping"""
    if not os.path.exists(INVENTORY_PATH):
        return (
            "error",
            f"🚨 Error: Could not locate file at: '{INVENTORY_PATH}'",
        )

    try:
        df = pd.read_csv(INVENTORY_PATH)
        if len(df.columns) < 2:
            return (
                "error",
                f"🚨 Error: CSV needs at least 2 columns. Headers found: {list(df.columns)}",
            )

        item_column_name = df.columns[0]
        stock_column_name = df.columns[1]

        df[item_column_name] = df[item_column_name].map(
            lambda x: str(x).strip().lower()
        )
        search_target = str(implant_name).strip().lower()

        match = df[df[item_column_name] == search_target]

        if not match.empty:
            stock_count = int(match.iloc[0][stock_column_name])
            size_specs = (
                search_target.replace("dentium", "")
                .replace("biohorizon", "")
                .replace("adin", "")
                .strip()
            )

            if stock_count > 0:
                return (
                    "success",
                    f"✅ **{implant_name.title()} ({size_specs}) — {stock_count} implant fixtures available**",
                )
            else:
                return (
                    "error",
                    f"🚨 ALERT: **{implant_name.title()} ({size_specs}) — Stock is completely DEPLETED (0)**",
                )
        else:
            return (
                "warning",
                f"❌ NOT MATCHED: '{search_target}' not found. Available catalog: {list(df[item_column_name].unique())}",
            )

    except Exception as e:
        return "error", f"Database Error: {str(e)}"


# 4. Two-Column Product Dashboard Layout
col1, col2 = st.columns([1, 1])

with col1:
    st.subheader("1. Chairside Dictation Input")
    st.caption(
        "Speak naturally or type a test transcript (e.g., *'...check inventory for denshium four ten...'*)"
    )

    # Native Streamlit Microphone Recorder + Text Fallback for easy Loom testing
    audio_value = st.audio_input("🎙️ Record Chairside Dictation")
    text_override = st.text_area(
        "Or paste/type a raw transcript to test:",
        height=120,
        placeholder="Patient presents for #30 implant placement. Check inventory for denshium four point five ten...",
    )

    run_btn = st.button("Execute Agent Actions", type="primary")

    # Show live inventory table in an expander so viewers can verify the database
    with st.expander("📊 View Live Clinic Inventory Database (CSV)"):
        if os.path.exists(INVENTORY_PATH):
            st.dataframe(pd.read_csv(INVENTORY_PATH), use_container_width=True)

with col2:
    st.subheader("2. Agent Execution & Database Output")

    if run_btn:
        raw_text = ""

        # STEP A: Audio Transcription via Whisper (if audio recorded) or Text Input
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

        st.info(f"**Raw Transcript Captured:** *{raw_text}*")

        # STEP B: Your Clinical Phonetic Translation & SOAP System Prompt
        system_prompt = (
            "You are an intelligent clinical dental informatics translation agent operating inside a surgery office.\n\n"
            "Your critical task is to listen to raw, dictated audio transcripts from a dentist and extract "
            "any material inventory requests, mapping them to the EXACT naming format used in the clinic database.\n\n"
            "CRITICAL MAPPING DICTIONARY & TRANSLATION RULES:\n"
            "1. Recognize phonetic brand variations and map them to their correct database spelling:\n"
            "   - 'denshium', 'densium', 'dentiom' -> map to 'dentium'\n"
            "   - 'aden', 'aidin', 'eddin' -> map to 'adin'\n"
            "   - 'biohorizon', 'bio horizons', 'biomorizon' -> map to 'biohorizon'\n\n"
            "2. Translate spoken dimensional specifications into standard 'Width/Length' layout syntax:\n"
            "   - If the dentist says '4 10', '4 by 10', or '4 slash 10' -> map strictly to '4/10'\n"
            "   - If the dentist says '3 point 6 10' or '3.6 by 10' -> map strictly to '3.6/10'\n"
            "   - If the dentist says '4 point 5 12' or '4.5 by 12' -> map strictly to '4.5/12'\n"
            "   - If the dentist says '4 point 5 10' or '4.5 by 10' -> map strictly to '4.5/10'\n\n"
            "OUTPUT FORMAT INSTRUCTIONS:\n"
            "If the dentist asks to check stock or inventory, your very first line of output MUST read exactly: "
            "'INVENTORY_REQUEST: [brand] [width]/[length]'\n"
            "Example: 'INVENTORY_REQUEST: dentium 4/10'\n\n"
            "Below that line, output a beautifully formatted, structured clinical SOAP chart note based on the overall dictation context."
        )

        # STEP C: Generate Response via GPT-4o
        with st.spinner(
            "Running phonetic normalization & querying inventory database..."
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

            # STEP D: Autonomous Decision/Action Loop
            if "INVENTORY_REQUEST:" in ai_output:
                lines_list = ai_output.split("\n")
                first_line = str(lines_list[0])
                target_implant = (
                    first_line.replace("INVENTORY_REQUEST:", "").strip().lower()
                )

                # Clean up the SOAP note display so the raw tag isn't duplicated
                clean_soap_note = "\n".join(lines_list[1:]).strip()

                status, inventory_alert = check_desktop_inventory(
                    target_implant
                )

                st.markdown("### 📦 Database Action Status")
                if status == "success":
                    st.success(inventory_alert)
                elif status == "error":
                    st.error(inventory_alert)
                else:
                    st.warning(inventory_alert)

                st.markdown("### 📋 Generated Clinical SOAP Note")
                st.markdown(clean_soap_note)
            else:
                st.info(
                    "No inventory checks were requested in this dictation narrative."
                )
                st.markdown("### 📋 Generated Clinical SOAP Note")
                st.markdown(ai_output)
