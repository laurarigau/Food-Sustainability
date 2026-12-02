import streamlit as st
import pandas as pd
from streamlit_gps_location import gps_location_button
from datetime import date
import io

# PDF generation
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.units import cm
from reportlab.lib.enums import TA_CENTER, TA_LEFT

# ── Page config ──────────────────────────────────────────────────────────────
st.set_page_config(page_title="Field Report", page_icon="🔬", layout="centered")

st.title("🔬 Field Scientific Report")
st.caption("Document your discovery in a structured and professional way.")

# ── 1. USER INFORMATION ───────────────────────────────────────────────────────
st.header("1. Researcher Information")
researcher_name = st.text_input("Researcher name *")
discovery_title = st.text_input("Title of the discovery *")
description = st.text_area("Observations / Notes *", height=120)

# ── 2. GPS LOCATION ───────────────────────────────────────────────────────────
st.header("2. GPS Location")
location_data = gps_location_button(buttonText="📍 Get my location")

lat, lon = None, None
if location_data is not None:
    # Handle both direct format and nested 'coords' dict (browser differences)
    if "coords" in location_data:
        lat = location_data["coords"].get("latitude")
        lon = location_data["coords"].get("longitude")
    else:
        lat = location_data.get("latitude")
        lon = location_data.get("longitude")

    if lat is not None and lon is not None:
        st.success(f"📌 Coordinates: Lat {lat:.5f}, Lon {lon:.5f}")
        map_df = pd.DataFrame({"lat": [lat], "lon": [lon]})
        st.map(map_df)
    else:
        st.warning("Could not read coordinates. Please try again.")
else:
    st.info("Press the button above to capture your GPS location.")

# Manual fallback if GPS doesn't work automatically
with st.expander("📝 Enter coordinates manually (if GPS doesn't work)"):
    col1, col2 = st.columns(2)
    with col1:
        manual_lat = st.number_input("Latitude", value=0.0, format="%.5f")
    with col2:
        manual_lon = st.number_input("Longitude", value=0.0, format="%.5f")
    if st.button("Use manual coordinates"):
        if manual_lat != 0.0 or manual_lon != 0.0:
            lat = manual_lat
            lon = manual_lon
            st.success(f"📌 Manual coordinates set: Lat {lat:.5f}, Lon {lon:.5f}")
            map_df = pd.DataFrame({"lat": [lat], "lon": [lon]})
            st.map(map_df)
        else:
            st.warning("Please enter valid coordinates (not 0.0, 0.0).")

# ── 3. VISUAL EVIDENCE ────────────────────────────────────────────────────────
st.header("3. Visual Evidence")
photo = st.camera_input("📷 Take a photo as evidence")

# ── 4. PDF GENERATION ────────────────────────────────────────────────────────
st.header("4. Generate Report")

def generate_pdf(name, title, desc, lat, lon, photo_bytes):
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=2*cm, leftMargin=2*cm,
        topMargin=2*cm, bottomMargin=2*cm
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Title"],
        fontSize=20,
        textColor=colors.white,
        backColor=colors.HexColor("#2E7D32"),
        spaceAfter=6,
        spaceBefore=6,
        alignment=TA_CENTER,
        leftIndent=-2*cm,
        rightIndent=-2*cm,
        leading=28,
    )
    label_style = ParagraphStyle(
        "Label",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=10,
        textColor=colors.HexColor("#1B5E20"),
    )
    body_style = ParagraphStyle(
        "Body",
        parent=styles["Normal"],
        fontSize=10,
        leading=14,
    )

    story = []

    # Header bar
    story.append(Paragraph("FIELD REPORT", title_style))
    story.append(Spacer(1, 0.5*cm))

    # Meta info table
    report_date = date.today().strftime("%d/%m/%Y")
    coord_text = f"Lat {lat:.5f}, Lon {lon:.5f}" if lat is not None else "Not captured"
    meta_data = [
        [Paragraph(f"<b>Researcher:</b> {name}", body_style),
         Paragraph(f"<b>Date:</b> {report_date}", body_style)],
        [Paragraph(f"<b>Coordinates:</b> {coord_text}", body_style), ""],
    ]
    meta_table = Table(meta_data, colWidths=[10*cm, 6*cm])
    meta_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LINEBELOW", (0, -1), (-1, -1), 0.5, colors.HexColor("#BDBDBD")),
    ]))
    story.append(meta_table)
    story.append(Spacer(1, 0.4*cm))

    # Discovery details
    story.append(Paragraph(f"Finding: {title}", label_style))
    story.append(Spacer(1, 0.2*cm))
    story.append(Paragraph("Observations:", label_style))
    story.append(Paragraph(desc.replace("\n", "<br/>"), body_style))
    story.append(Spacer(1, 0.5*cm))

    # Photo
    if photo_bytes:
        story.append(Paragraph("Visual Evidence:", label_style))
        story.append(Spacer(1, 0.2*cm))
        img_buffer = io.BytesIO(photo_bytes)
        img = Image(img_buffer, width=10*cm, height=10*cm, kind="proportional")
        story.append(img)

    doc.build(story)
    buffer.seek(0)
    return buffer

if st.button("📄 Generate PDF Report", use_container_width=True, type="primary"):
    # Validation
    missing = []
    if not researcher_name.strip():
        missing.append("Researcher name")
    if not discovery_title.strip():
        missing.append("Title of the discovery")
    if not description.strip():
        missing.append("Observations / Notes")
    if lat is None or lon is None:
        missing.append("GPS location")

    if missing:
        st.error(f"⚠️ Please complete the following fields before generating the report: {', '.join(missing)}.")
    else:
        try:
            photo_bytes = photo.getvalue() if photo else None
            pdf_buffer = generate_pdf(
                researcher_name.strip(),
                discovery_title.strip(),
                description.strip(),
                lat, lon,
                photo_bytes
            )
            st.success("✅ Report generated successfully!")
            st.download_button(
                label="⬇️ Download PDF Report",
                data=pdf_buffer,
                file_name=f"field_report_{date.today().strftime('%Y%m%d')}.pdf",
                mime="application/pdf",
                use_container_width=True,
            )
        except Exception as e:
            st.error(f"Error generating the PDF: {e}")
