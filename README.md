🦷 implaNotes — Autonomous Surgical Scribe & Torque-It™ Inventory Agent

Clinical Architect: Dr. Shelika Merchant, BDS (25+ Years in Implantology & Digital Workflows | Healthcare AI Product Builder & Evaluator)

Overview

implaNotes is a hands-free, multi-stage clinical documentation and closed-loop implant inventory agent built for surgical dentistry. Designed from 25+ years of real-world operatory experience, it bridges the gap between raw chairside voice dictation, medico-legal documentation safety, and real-time supply chain management.

The Clinical Problem

1. Fragmented Intra-Operative Dictation: Surgeons rarely dictate complete notes in one sitting; they pause mid-osteotomy to verify fixture availability before completing placement and closure.
2. LLM Hallucination Risk: Standard LLMs frequently invent missing clinical parameters (such as insertion torque or grafting materials) or misinterpret specialized dental terminology.
3. Inventory Leakage: Manual post-op stock logging leads to unrecorded fixture usage, stockouts of critical implant dimensions, and billing discrepancies.

Key Product & Engineering Features

• Multi-Stage Continuous Session Memory: Appends sequential chairside voice snippets into a single active surgical record without creating duplicate patient entries.
• Phonetic Entity Resolution: Normalizes speech-to-text transcription errors across implant brands (e.g., "denshium" → Dentium, "aden" → Adin, "biohorizon" → BioHorizons) and dimensional syntax (4.5/10).
• Anti-Hallucination Clinical Guardrails: Enforces strict schema extraction with explicit [Not Dictated - Verify] flags, clinic default disclosures, and osteotomy-vs-implant length discrepancy checks.
• Torque-It™ Closed-Loop Inventory Sync: Distinguishes between inventory checks and confirmed implant placements, deducting stock from the live clinic database only upon placement and preventing duplicate deductions across multi-part dictations.
• Audit-Ready Surgical Spreadsheet: Automatically structures every surgery into a 10-field operative log (Site FDI, Anesthesia, Extraction, Flap, Osteotomy, Implant, Torque Ncm, Graft, Closure, Follow-up) with one-click CSV export.

Tech Stack

• Frontend & State Management: Streamlit (st.session_state, st.data_editor, st.audio_input)
• Speech-to-Text: OpenAI whisper-1
• Clinical Reasoning & Structured Extraction: OpenAI gpt-4o (Temperature 0.1 with strict deterministic schema rules)
• Data Processing: Python, Pandas, JSON

Contact & Collaboration

• LinkedIn: Dr. Shelika Merchant
• Location: Singapore (LOC Eligible / APAC / Remote)
