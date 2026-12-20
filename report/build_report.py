"""
Build the official BMSIT&M DBMS Mini Project Report (.docx) directly from
the official template:
  C:\\Users\\chetana\\Downloads\\Final DBMS_Mini_Project_Report_Format (1).docx

Preserves official A4 margins (1.25" left, 1" top/right/bottom), section breaks,
Roman/Arabic page numbering, headers/footers, CCA rubrics, and Dept Vision/Mission/POs.
Removes the Instructions page, all yellow Guidance boxes, and all yellow highlights.
Embeds all generated architecture/DFD/ER/Relational Schema diagrams and project SQL.
"""

import os
import re
import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(BASE_DIR)
DIAGRAMS_DIR = os.path.join(PROJECT_DIR, "diagrams")
TEMPLATE_PATH = r"C:\Users\chetana\Downloads\Final DBMS_Mini_Project_Report_Format (1).docx"
OUTPUT_DOCX = os.path.join(BASE_DIR, "Smart_Parking_Management_System_Report.docx")

PROJECT_TITLE = "Smart Parking Management System"
PROJECT_TITLE_CAPS = "SMART PARKING MANAGEMENT SYSTEM"


def read_project_file(filename):
    with open(os.path.join(PROJECT_DIR, filename), "r", encoding="utf-8") as f:
        return f.read()


def set_run_tnr(run, size_pt=12, bold=False, italic=False, color=None):
    run.font.name = "Times New Roman"
    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    rFonts.set(qn("w:ascii"), "Times New Roman")
    rFonts.set(qn("w:hAnsi"), "Times New Roman")
    rFonts.set(qn("w:cs"), "Times New Roman")
    run.font.size = Pt(size_pt)
    run.font.bold = bold
    run.font.italic = italic
    run.font.highlight_color = None
    if color is not None:
        run.font.color.rgb = color


def clear_paragraph_shading_and_highlights(p):
    pPr = p._p.find(qn("w:pPr"))
    if pPr is not None:
        shd = pPr.find(qn("w:shd"))
        if shd is not None:
            pPr.remove(shd)
    for r in p.runs:
        r.font.highlight_color = None


def replace_placeholders_in_paragraph(p):
    clear_paragraph_shading_and_highlights(p)
    for r in p.runs:
        if "[PROJECT TITLE IN CAPITAL LETTERS]" in r.text:
            r.text = r.text.replace("[PROJECT TITLE IN CAPITAL LETTERS]", PROJECT_TITLE_CAPS)
        if "[Project Title]" in r.text:
            r.text = r.text.replace("[Project Title]", PROJECT_TITLE)
        if "“Project Title”" in r.text:
            r.text = r.text.replace("“Project Title”", f"“{PROJECT_TITLE}”")


_ACTIVE_DOC = None


def insert_para_before(ref_elem, text="", style=None, size_pt=12, bold=False, italic=False,
                       align=WD_ALIGN_PARAGRAPH.JUSTIFY, line_spacing=1.5,
                       space_before=0, space_after=6, bold_prefix=None):
    p = _ACTIVE_DOC.add_paragraph(style=style)
    ref_elem.addprevious(p._p)
    p.alignment = align
    p.paragraph_format.line_spacing = line_spacing
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(space_after)

    if bold_prefix:
        r1 = p.add_run(bold_prefix)
        set_run_tnr(r1, size_pt=size_pt, bold=True, italic=italic)
    if text:
        r2 = p.add_run(text)
        set_run_tnr(r2, size_pt=size_pt, bold=bold, italic=italic)
    return p


def insert_bullet_before(ref_elem, text, bold_prefix=None):
    return insert_para_before(
        ref_elem,
        text=text,
        style="List Paragraph",
        size_pt=12,
        align=WD_ALIGN_PARAGRAPH.JUSTIFY,
        line_spacing=1.5,
        space_after=4,
        bold_prefix=bold_prefix,
    )


def insert_heading_before(ref_elem, text, level=2):
    if level == 1:
        return insert_para_before(
            ref_elem, text=text, style="Heading 1", size_pt=16, bold=True,
            align=WD_ALIGN_PARAGRAPH.CENTER, line_spacing=1.15, space_before=6, space_after=8
        )
    elif level == 2:
        return insert_para_before(
            ref_elem, text=text, style="Heading 2", size_pt=14, bold=True,
            align=WD_ALIGN_PARAGRAPH.LEFT, line_spacing=1.15, space_before=10, space_after=4
        )
    else:
        return insert_para_before(
            ref_elem, text=text, style="Heading 3", size_pt=12, bold=True,
            align=WD_ALIGN_PARAGRAPH.LEFT, line_spacing=1.15, space_before=6, space_after=3
        )


def insert_code_box_before(doc, ref_elem, code_text):
    """Insert a clean 1x1 bordered & shaded code block using Times New Roman 10pt."""
    tbl = doc.add_table(rows=1, cols=1)
    tbl.autofit = False
    cell = tbl.cell(0, 0)
    cell.width = Inches(6.0)

    tcPr = cell._tc.get_or_add_tcPr()
    tcBorders = parse_xml(
        f'<w:tcBorders {nsdecls("w")}>'
        '<w:top w:val="single" w:sz="4" w:space="0" w:color="94A3B8"/>'
        '<w:left w:val="single" w:sz="12" w:space="0" w:color="1E3A8A"/>'
        '<w:bottom w:val="single" w:sz="4" w:space="0" w:color="94A3B8"/>'
        '<w:right w:val="single" w:sz="4" w:space="0" w:color="94A3B8"/>'
        '</w:tcBorders>'
    )
    tcPr.append(tcBorders)
    tcPr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="F8FAFC"/>'))
    tcPr.append(parse_xml(
        f'<w:tcMar {nsdecls("w")}>'
        '<w:top w:w="90" w:type="dxa"/><w:bottom w:w="90" w:type="dxa"/>'
        '<w:left w:w="140" w:type="dxa"/><w:right w:w="120" w:type="dxa"/>'
        '</w:tcMar>'
    ))

    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.line_spacing = 1.1
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    r = p.add_run(code_text.strip())
    set_run_tnr(r, size_pt=9.5, bold=False, color=RGBColor(15, 23, 42))

    ref_elem.addprevious(tbl._tbl)
    insert_para_before(ref_elem, text="", size_pt=2, line_spacing=1.0, space_after=2)


def insert_styled_table_before(doc, ref_elem, caption, headers, rows, col_widths=None):
    """Insert Table caption above table, followed by a clean academic bordered table."""
    if caption:
        insert_para_before(
            ref_elem, text=caption, size_pt=12, bold=True,
            align=WD_ALIGN_PARAGRAPH.LEFT, line_spacing=1.15, space_before=8, space_after=4
        )
    tbl = doc.add_table(rows=len(rows) + 1, cols=len(headers))
    tbl.autofit = False

    tblPr = tbl._tbl.tblPr
    tblBorders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        '<w:top w:val="single" w:sz="6" w:space="0" w:color="334155"/>'
        '<w:left w:val="single" w:sz="6" w:space="0" w:color="334155"/>'
        '<w:bottom w:val="single" w:sz="6" w:space="0" w:color="334155"/>'
        '<w:right w:val="single" w:sz="6" w:space="0" w:color="334155"/>'
        '<w:insideH w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
        '<w:insideV w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
        '</w:tblBorders>'
    )
    tblPr.append(tblBorders)

    # Header row
    hdr_cells = tbl.rows[0].cells
    # Repeat header row across pages
    trPr = tbl.rows[0]._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:tblHeader"))

    for c_idx, h_text in enumerate(headers):
        cell = hdr_cells[c_idx]
        if col_widths:
            cell.width = Inches(col_widths[c_idx])
        cell._tc.get_or_add_tcPr().append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="E2E8F0"/>'))
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.line_spacing = 1.15
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(2)
        r = p.add_run(h_text)
        set_run_tnr(r, size_pt=11, bold=True)

    for r_idx, row_vals in enumerate(rows):
        row = tbl.rows[r_idx + 1]
        # Prevent row split across pages
        row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        for c_idx, val in enumerate(row_vals):
            cell = row.cells[c_idx]
            if col_widths:
                cell.width = Inches(col_widths[c_idx])
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.line_spacing = 1.15
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(2)
            r = p.add_run(str(val))
            set_run_tnr(r, size_pt=10.5, bold=False)

    ref_elem.addprevious(tbl._tbl)
    insert_para_before(ref_elem, text="", size_pt=2, line_spacing=1.0, space_after=2)


def insert_figure_before(ref_elem, img_filename, caption, width_in=5.85):
    img_path = os.path.join(DIAGRAMS_DIR, img_filename)
    p = insert_para_before(
        ref_elem, text="", size_pt=12, align=WD_ALIGN_PARAGRAPH.CENTER,
        line_spacing=1.0, space_before=6, space_after=4
    )
    run = p.add_run()
    run.add_picture(img_path, width=Inches(width_in))
    insert_para_before(
        ref_elem, text=caption, size_pt=11.5, bold=True,
        align=WD_ALIGN_PARAGRAPH.CENTER, line_spacing=1.15, space_before=2, space_after=8
    )


def remove_range(body, start_idx, end_idx_exclusive):
    elems = [body[i] for i in range(start_idx, end_idx_exclusive)]
    for el in elems:
        body.remove(el)


def build_report():
    global _ACTIVE_DOC
    doc = docx.Document(TEMPLATE_PATH)
    _ACTIVE_DOC = doc
    body = doc.element.body

    # 1. Replace [Project Title] / [PROJECT TITLE IN CAPITAL LETTERS] in all headers & footers
    for sec in doc.sections:
        for hdr in (sec.header, sec.first_page_header, sec.even_page_header):
            if hdr:
                for p in hdr.paragraphs:
                    replace_placeholders_in_paragraph(p)
        for ftr in (sec.footer, sec.first_page_footer, sec.even_page_footer):
            if ftr:
                for p in ftr.paragraphs:
                    replace_placeholders_in_paragraph(p)

    # 2. Replace placeholders & remove highlights across all template paragraphs and tables
    for p in doc.paragraphs:
        replace_placeholders_in_paragraph(p)
    for tbl in doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    replace_placeholders_in_paragraph(p)

    # Helper to locate specific landmark body elements dynamically
    def find_body_idx(predicate):
        for i, el in enumerate(body):
            if predicate(el):
                return i
        raise ValueError("Landmark not found in template")

    def p_text(el):
        if not el.tag.endswith("}p"):
            return ""
        return "".join(t.text or "" for t in el.iter() if t.tag.endswith("}t")).strip()

    def is_sect_p(el):
        return el.tag.endswith("}p") and bool(el.xpath(".//w:sectPr"))

    # 3. Remove Instructions page (B000 up to first [SECT] B015 inclusive)
    first_sect_idx = find_body_idx(is_sect_p)
    remove_range(body, 0, first_sect_idx + 1)

    # 4. Update Abstract (between "ABSTRACT" heading and "TABLE OF CONTENTS" heading)
    abs_idx = find_body_idx(lambda el: p_text(el) == "ABSTRACT")
    toc_idx = find_body_idx(lambda el: p_text(el) == "TABLE OF CONTENTS")
    toc_elem = body[toc_idx]
    # Remove guidance & placeholder paragraphs between abs_idx+1 and toc_idx (keep trailing page break if any)
    # Check if there is a page-break paragraph right before TABLE OF CONTENTS
    remove_range(body, abs_idx + 1, toc_idx)

    # Re-locate toc_elem and insert genuine 3-paragraph Abstract (~270 words) + Keywords + page break
    toc_elem = body[find_body_idx(lambda el: p_text(el) == "TABLE OF CONTENTS")]
    insert_para_before(
        toc_elem,
        "Conventional parking facilities in commercial complexes, campuses, and transit hubs often rely on manual tokens, paper registers, or disconnected spreadsheets to track vehicle entry, slot availability, and exit billing. These manual workflows lead to inaccurate fee calculations, delayed gate clearance, difficulty locating vacant bays during rush hours, and the risk of double-assigning slots or losing historical payment records."
    )
    insert_para_before(
        toc_elem,
        "The Smart Parking Management System is a database-driven web and command-line application designed to automate slot allocation, session tracking, fee computation, and operational reporting. The system is organised into an Operator and Administration module for vehicle CRUD management, live slot monitoring, payment settlement, and analytics, alongside a Gate Operations module for vehicle registration, automated entry allocation, and exit billing. It is built using HTML5, CSS3, and JavaScript for the front end, Python with mysql-connector-python for the application layer, and MySQL 8 as the relational database."
    )
    insert_para_before(
        toc_elem,
        "The backend database is designed from an Entity Relationship model and normalised up to Third Normal Form (3NF) across seven InnoDB tables. Integrity is enforced through primary keys, foreign keys with ON DELETE RESTRICT, UNIQUE and CHECK constraints, and stored generated columns that prevent simultaneous active sessions for the same vehicle or slot. Stored procedures, triggers, views, and row-level locking (FOR UPDATE SKIP LOCKED) ensure concurrency-safe allocation, accurate grace-period and daily-cap billing, and consistent slot status updates."
    )
    insert_para_before(
        toc_elem,
        "DBMS, MySQL 8, ER Model, Third Normal Form (3NF), Triggers, Stored Procedures, Concurrency Control, Web Application.",
        bold_prefix="Keywords: "
    )
    # Page break before TABLE OF CONTENTS
    pb_p = insert_para_before(toc_elem, text="", space_after=0)
    pb_p.add_run().add_break(docx.enum.text.WD_BREAK.PAGE)

    # 5. Populate Table of Contents, List of Figures, List of Tables cleanly
    # Update Table 5 (TOC), Table 6 (LOF), Table 7 (LOT)
    # Note: table indices shift? No, we didn't remove any tables yet (only paragraphs in Instructions/Abstract).
    toc_tbl = doc.tables[5]
    lof_tbl = doc.tables[6]
    lot_tbl = doc.tables[7]

    toc_entries = [
        ("", "Certificate", "i"),
        ("", "CCA Evaluation Rubrics and Marks Allotment", "ii – iii"),
        ("", "Declaration", "iv"),
        ("", "Acknowledgement", "v"),
        ("", "Abstract", "vi"),
        ("", "List of Figures / List of Tables", "viii"),
        ("1", "Introduction", ""),
        ("", "1.1 Overview", ""),
        ("", "1.2 Motivation", ""),
        ("", "1.3 Problem Statement", ""),
        ("", "1.4 Objectives", ""),
        ("", "1.5 Scope and Limitations", ""),
        ("", "1.6 Relevance to SDG 9", ""),
        ("2", "Requirement Specification", ""),
        ("", "2.1 Functional Requirements", ""),
        ("", "2.2 Non-Functional Requirements", ""),
        ("", "2.3 Hardware and Software Requirements", ""),
        ("3", "System Analysis and Design", ""),
        ("", "3.1 Existing System and Proposed System", ""),
        ("", "3.2 System Architecture", ""),
        ("", "3.3 Module Description", ""),
        ("", "3.4 Data Flow Diagram", ""),
        ("4", "Database Design", ""),
        ("", "4.1 Entity Relationship Diagram", ""),
        ("", "4.2 Entities and Attributes", ""),
        ("", "4.3 Relational Schema", ""),
        ("", "4.4 Normalisation", ""),
        ("", "4.5 Constraints", ""),
        ("5", "Implementation", ""),
        ("", "5.1 Database Tool (Back End)", ""),
        ("", "5.2 Front End and Connectivity", ""),
        ("", "5.3 Table Creation", ""),
        ("", "5.4 SQL Queries and Query Optimisation", ""),
        ("", "5.5 Front-end Integration: CRUD and Error Handling", ""),
        ("", "5.6 Triggers, Stored Procedures and Transactions", ""),
        ("6", "Testing", ""),
        ("", "6.1 Unit Testing", ""),
        ("", "6.2 Integration and System Testing", ""),
        ("", "6.3 Edge-Case Testing of Queries", ""),
        ("7", "Results and Snapshots", ""),
        ("8", "Conclusion and Future Enhancements", ""),
        ("", "References", ""),
        ("", "Appendix: Department Vision, Mission, PEOs, POs and PSOs", ""),
    ]

    def refill_index_table(tbl, items):
        # Keep header row 0, adjust remaining rows
        while len(tbl.rows) > 1:
            tbl._tbl.remove(tbl.rows[-1]._tr)
        for c1, c2, c3 in items:
            row = tbl.add_row()
            vals = (c1, c2, c3)
            for idx, val in enumerate(vals):
                p = row.cells[idx].paragraphs[0]
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER if idx in (0, 2) else WD_ALIGN_PARAGRAPH.LEFT
                r = p.add_run(val)
                set_run_tnr(r, size_pt=11, bold=(idx == 1 and c1 != ""))

    refill_index_table(toc_tbl, toc_entries)
    refill_index_table(lof_tbl, [
        ("3.1", "Three-Tier System Architecture", ""),
        ("3.2", "Operator / Admin Management Module", ""),
        ("3.3", "Gate Operations & Vehicle Owner Workflow Module", ""),
        ("3.4", "Level-0 Data Flow Diagram (Context Diagram)", ""),
        ("4.1", "Entity Relationship Diagram (Standard Chen Notation)", ""),
        ("4.2", "Relational Schema Diagram", ""),
        ("7.1", "Live Control Center Dashboard and Slot Map", ""),
        ("7.2", "Vehicle Registration (Create Operation)", ""),
        ("7.3", "Registered Vehicles Search and Filter (Read Operation)", ""),
        ("7.4", "Edit Vehicle and Owner Details (Update Operation)", ""),
        ("7.5", "Vehicle Deletion and Foreign-Key Error Handling (Delete Operation)", ""),
        ("7.6", "Gate Exit Receipt and Peak Hours Analytics", ""),
    ])
    refill_index_table(lot_tbl, [
        ("2.1", "Hardware Requirements", ""),
        ("2.2", "Software Requirements", ""),
        ("4.1", "Entities, Attributes, and Relationships Summary", ""),
        ("4.2", "Description of owner Table", ""),
        ("4.3", "Description of rate Table", ""),
        ("4.4", "Description of vehicle Table", ""),
        ("4.5", "Description of parking_lot Table", ""),
        ("4.6", "Description of parking_slot Table", ""),
        ("4.7", "Description of parking_record Table", ""),
        ("4.8", "Description of payment Table", ""),
        ("5.1", "Frontend CRUD Operations and Error Handling", ""),
        ("6.1", "Unit Test Cases", ""),
        ("6.2", "Integration and System Test Cases", ""),
        ("6.3", "Edge-Case and Concurrency Test Cases", ""),
    ])

    # Helper: replace everything inside a chapter (between chapter heading line and its trailing [SECT] paragraph)
    def clear_chapter_body(chapter_title_text, has_subtitle=True):
        start_i = find_body_idx(lambda el: p_text(el) == chapter_title_text)
        keep_offset = 2 if has_subtitle else 1
        sect_i = None
        for i in range(start_i + keep_offset, len(body)):
            if is_sect_p(body[i]):
                sect_i = i
                break
        if sect_i is None:
            raise ValueError(f"Section break not found after {chapter_title_text}")
        remove_range(body, start_i + keep_offset, sect_i)
        return body[find_body_idx(lambda el: is_sect_p(el) and body.index(el) > start_i)]

    # =========================================================================
    # CHAPTER 1: INTRODUCTION
    # =========================================================================
    sec_ch1 = clear_chapter_body("CHAPTER 1")
    insert_heading_before(sec_ch1, "1.1 Overview", level=2)
    insert_para_before(
        sec_ch1,
        "A database is an organised collection of related data, and a Database Management System (DBMS) is the software that allows users to define, create, query, update, and administer that data. A DBMS acts as an interface between the stored data and application programs, ensuring consistency, controlled redundancy, concurrent access control, integrity enforcement, and reliable recovery. Relational database systems such as MySQL organise data into tables linked through keys and use Structured Query Language (SQL) to define schemas, enforce constraints, and perform queries."
    )
    insert_para_before(
        sec_ch1,
        "The Smart Parking Management System is a database-backed web and command-line application built to manage multi-lot parking facilities with time-based session tracking, automated slot assignment, dynamic fee calculation, and payment reconciliation. The system manages three parking lots (Central Plaza Garage, Tech Park Basement, and Airport Express Lot) containing 60 typed bays across Bike, Car, SUV, and Truck categories."
    )
    insert_para_before(
        sec_ch1,
        "Vehicle owners and their vehicles are registered once and linked in a normalised relational schema. When a registered vehicle enters, a stored procedure locks and assigns the first available slot matching the vehicle's type, while database triggers automatically synchronise slot occupancy status. Upon exit, the system computes parking duration, applies a 15-minute grace period and a 24-hour daily cap, records the payment, and releases the bay. Operators can also search, filter, edit, and safely delete vehicle records as well as inspect real-time occupancy and peak-hour analytics through the web dashboard."
    )

    insert_heading_before(sec_ch1, "1.2 Motivation", level=2)
    insert_para_before(sec_ch1, "Managing urban parking facilities manually or through disconnected spreadsheets causes several recurring operational problems that motivated this project:")
    insert_bullet_before(sec_ch1, "Manual paper tokens and logbooks make it slow to verify which slots are currently vacant across different vehicle categories and lots.")
    insert_bullet_before(sec_ch1, "Hand-calculated parking fees are error-prone when applying grace periods, hourly rounding, and multi-day 24-hour caps.")
    insert_bullet_before(sec_ch1, "Without database-level uniqueness and locking, two gate operators can accidentally assign the same parking bay to two vehicles simultaneously or record duplicate active entries for one vehicle.")
    insert_bullet_before(sec_ch1, "Flat spreadsheets duplicate owner contact details and vehicle metadata across every parking visit, leading to update anomalies.")
    insert_bullet_before(sec_ch1, "Facility managers lack real-time visibility into peak arrival hours, overstay vehicles (> 24 hours), pending dues, and payment-method revenue splits.")

    insert_heading_before(sec_ch1, "1.3 Problem Statement", level=2)
    insert_para_before(
        sec_ch1,
        "At present, small and medium parking facilities often record vehicle entries and exits manually or in flat files that lack relational integrity, automated fee rules, and concurrency protection. This leads to slot allocation conflicts, billing discrepancies, redundant owner data, and slow reporting."
    )
    insert_para_before(
        sec_ch1,
        "The problem addressed by this project is to design and implement a normalised MySQL 8 relational database and a connected Python web/CLI application that automates vehicle registration and CRUD management, guarantees conflict-free slot allocation under concurrent requests, enforces business rules via triggers and stored procedures, and generates accurate operational and revenue reports."
    )

    insert_heading_before(sec_ch1, "1.4 Objectives", level=2)
    insert_para_before(sec_ch1, "The main objectives of the Smart Parking Management System are as follows:")
    insert_bullet_before(sec_ch1, "To model the parking domain using an Entity Relationship (ER) diagram in standard Chen notation and map it to a relational schema normalised up to Third Normal Form (3NF).")
    insert_bullet_before(sec_ch1, "To implement the schema in MySQL 8 using primary keys, foreign keys, UNIQUE constraints, CHECK constraints, and stored generated columns.")
    insert_bullet_before(sec_ch1, "To automate fee calculation, registration, entry allocation, and exit settlement using stored functions, stored procedures, triggers, and ACID transactions.")
    insert_bullet_before(sec_ch1, "To prevent race conditions during concurrent slot allocation using row-level locking (SELECT ... FOR UPDATE SKIP LOCKED).")
    insert_bullet_before(sec_ch1, "To develop SQL queries using joins, nested subqueries, aggregate functions with GROUP BY/HAVING, CTEs, window functions, and index-backed EXPLAIN plans.")
    insert_bullet_before(sec_ch1, "To build a responsive HTML/CSS/JavaScript web dashboard connected via Python and mysql-connector-python supporting complete vehicle CRUD, gate operations, and live analytics.")

    insert_heading_before(sec_ch1, "1.5 Scope and Limitations", level=2)
    insert_para_before(
        sec_ch1,
        "The system covers owner and vehicle registration, full vehicle CRUD management (Create, Read with search/filter, Update, and foreign-key-safe Delete), automated slot allocation across multiple parking lots and vehicle types, time-based fee computation with a 15-minute grace period and 24-hour daily cap, payment settlement tracking (UPI, Card, Cash), and analytical reporting through both a web dashboard and a Python CLI.",
        bold_prefix="Scope: "
    )
    insert_para_before(
        sec_ch1,
        "The current version is designed as a single-facility local control center for operators and does not integrate physical ANPR cameras, automated barrier hardware, live online payment gateway callbacks, or multi-role user login authentication. Payment methods and gate events are recorded by the operator or via the CLI/API.",
        bold_prefix="Limitations: "
    )

    insert_heading_before(sec_ch1, "1.6 Relevance to Sustainable Development Goal (SDG 9)", level=2)
    insert_para_before(
        sec_ch1,
        "This project aligns with Sustainable Development Goal 9 (Industry, Innovation and Infrastructure), which promotes building resilient infrastructure and fostering technological innovation. By replacing manual paper-based parking registers with a reliable, ACID-compliant digital database and real-time occupancy dashboard, the system reduces vehicle idling time spent searching for vacant bays, improves space utilisation across urban parking lots, and provides transparent revenue and traffic analytics for smarter city infrastructure."
    )

    # =========================================================================
    # CHAPTER 2: REQUIREMENT SPECIFICATION
    # =========================================================================
    sec_ch2 = clear_chapter_body("CHAPTER 2")
    insert_para_before(
        sec_ch2,
        "This chapter specifies the functional requirements, non-functional quality attributes, and hardware and software environment required to develop and execute the Smart Parking Management System."
    )

    insert_heading_before(sec_ch2, "2.1 Functional Requirements", level=2)
    insert_bullet_before(sec_ch2, "The system shall allow operators to register a new vehicle along with owner details (name, phone, optional email and address). If an owner with the same phone number already exists, the existing owner record is reused; duplicate vehicle registration numbers are rejected.", bold_prefix="Vehicle Registration (Create): ")
    insert_bullet_before(sec_ch2, "The system shall display all registered vehicles joined with owner details and parking history counts, and allow searching by registration number, owner name, phone, make, or model, as well as filtering by vehicle type.", bold_prefix="Vehicle Viewing, Search, and Filter (Read): ")
    insert_bullet_before(sec_ch2, "The system shall allow editing vehicle metadata and owner contact details within a transaction, blocking vehicle-type changes if the vehicle is currently parked in an assigned slot.", bold_prefix="Vehicle and Owner Update (Update): ")
    insert_bullet_before(sec_ch2, "The system shall allow deleting a vehicle only when it has no associated parking records; vehicles with historical or active sessions shall be protected by the database foreign-key constraint (ON DELETE RESTRICT).", bold_prefix="Vehicle Deletion with Referential Integrity (Delete): ")
    insert_bullet_before(sec_ch2, "Upon entry, the system shall lock and allocate the first vacant slot matching the vehicle type, block double-parking, block Reserved or Maintenance slots, and automatically mark the slot Occupied via triggers.", bold_prefix="Automated Slot Allocation and Entry: ")
    insert_bullet_before(sec_ch2, "Upon exit, the system shall calculate duration and parking fee using the rate table, 15-minute grace period, and 24-hour daily cap, record a Payment entry, and free the slot back to Vacant.", bold_prefix="Exit Processing, Billing, and Payment Settlement: ")
    insert_bullet_before(sec_ch2, "The system shall provide live views and analytical reports covering vacant slots, active occupancy, peak parking hours, daily revenue, payment-method share, overstays (> 24 hours), pending payments, and top frequent parkers.", bold_prefix="Operational Dashboards and Reports: ")

    insert_heading_before(sec_ch2, "2.2 Non-Functional Requirements", level=2)
    insert_bullet_before(sec_ch2, "Indexed time-series and slot-lookup queries shall execute within milliseconds for standard facility datasets, returning dashboard updates in under one second locally.", bold_prefix="Performance: ")
    insert_bullet_before(sec_ch2, "All multi-step operations (registration, parking entry, exit billing, and vehicle updates) shall execute inside InnoDB transactions so that failures roll back cleanly without leaving partial state.", bold_prefix="Reliability and Atomicity: ")
    insert_bullet_before(sec_ch2, "Concurrent entry requests shall be handled safely using MySQL 8 row-level locking (FOR UPDATE SKIP LOCKED) and generated unique columns so no two vehicles can occupy the same bay.", bold_prefix="Concurrency Control: ")
    insert_bullet_before(sec_ch2, "All SQL statements in the Python layer shall use parameterized queries (%s placeholders) to prevent SQL injection, and database constraint errors shall be surfaced as clear user-friendly messages.", bold_prefix="Security and Error Handling: ")
    insert_bullet_before(sec_ch2, "The web interface shall use clear visual status badges for slot states, confirmation prompts before deletion, and clean layout separation between gate operations, CRUD management, and analytics.", bold_prefix="Usability: ")

    insert_heading_before(sec_ch2, "2.3 Hardware and Software Requirements", level=2)
    insert_para_before(sec_ch2, "Table 2.1 and Table 2.2 summarise the minimum hardware and software requirements verified for running the project.")
    insert_styled_table_before(
        doc, sec_ch2,
        caption="Table 2.1: Hardware Requirements",
        headers=["Component", "Minimum Requirement"],
        rows=[
            ["Processor", "Intel Core i3 (or equivalent 64-bit x86_64 processor)"],
            ["RAM", "4 GB (8 GB recommended for running MySQL and browser smoothly)"],
            ["Hard Disk", "20 GB free disk space (for MySQL 8, Python, and project files)"],
            ["Display & Peripherals", "1366 x 768 resolution monitor, keyboard, and mouse"],
        ],
        col_widths=[2.0, 4.0],
    )
    insert_styled_table_before(
        doc, sec_ch2,
        caption="Table 2.2: Software Requirements",
        headers=["Component", "Specification"],
        rows=[
            ["Operating System", "Windows 10 / 11 (64-bit) or Ubuntu Linux 22.04+"],
            ["Database Management System", "MySQL Community Server 8.0 / 8.4 (InnoDB storage engine)"],
            ["Back End / Application Layer", "Python 3.10+ (standard http.server ThreadingHTTPServer, CLI)"],
            ["Database Driver", "mysql-connector-python"],
            ["Front End", "HTML5, CSS3, Vanilla JavaScript (Fetch API)"],
            ["Development & Diagram Tools", "Visual Studio Code, MySQL CLI / Workbench, draw.io"],
            ["Web Browser", "Google Chrome or Microsoft Edge"],
        ],
        col_widths=[2.2, 3.8],
    )

    # =========================================================================
    # CHAPTER 3: SYSTEM ANALYSIS AND DESIGN
    # =========================================================================
    sec_ch3 = clear_chapter_body("CHAPTER 3")
    insert_heading_before(sec_ch3, "3.1 Existing System and Proposed System", level=2)
    insert_para_before(
        sec_ch3,
        "In a conventional manual or spreadsheet-based parking setup, gate attendants issue paper slips on entry and manually inspect lot rows or tally counters to estimate availability. Owner contact details and vehicle types are either omitted or re-entered repeatedly for every visit. Fee computation at exit requires checking paper rate charts and calculating elapsed hours manually, which introduces billing errors and slow queues. Moreover, concurrent entry gates cannot reliably lock a slot, and generating management summaries such as peak hours or unpaid dues requires manual aggregation.",
        bold_prefix="Existing System: "
    )
    insert_para_before(
        sec_ch3,
        "The proposed Smart Parking Management System replaces manual logs with a centralised MySQL 8 relational database normalised to 3NF. Owners and vehicles are maintained in dedicated tables with full CRUD support from the web interface. Entry and exit workflows invoke stored procedures that lock available bays with FOR UPDATE SKIP LOCKED, enforce slot-type compatibility and Maintenance/Reserved guards via triggers, compute exact grace-period and capped fees via a stored function, and expose real-time analytics through SQL views and the browser dashboard.",
        bold_prefix="Proposed System: "
    )

    insert_heading_before(sec_ch3, "3.2 System Architecture", level=2)
    insert_para_before(
        sec_ch3,
        "The application follows a clean three-tier architecture separating the presentation layer, the application logic layer, and the MySQL 8 data layer. As shown in Fig. 3.1, the browser dashboard (dashboard.html) communicates with the Python HTTP server (web_app.py) over JSON REST-style endpoints, while the Python layer connects to MySQL over TCP port 3306 using mysql-connector-python. An optional Python CLI (cli.py) also connects directly to the MySQL stored procedures and views for terminal-based demonstrations."
    )
    insert_figure_before(sec_ch3, "fig_3_1_system_architecture.png", "Fig. 3.1: Three-Tier System Architecture", width_in=5.85)

    insert_heading_before(sec_ch3, "3.3 Module Description", level=2)
    insert_para_before(
        sec_ch3,
        "The system is organised into two primary functional modules: the Operator / Admin Management Module for supervisory control, vehicle CRUD, payment reconciliation, and analytics, and the Gate Operations & Vehicle Owner Module for day-to-day entry and exit workflows."
    )

    insert_heading_before(sec_ch3, "3.3.1 Operator / Admin Module", level=3)
    insert_para_before(
        sec_ch3,
        "The Operator / Admin module is accessed directly on the live control center dashboard. It provides four core capabilities illustrated in Fig. 3.2: (1) complete Vehicle CRUD management with live search and type filtering, (2) a visual lot-and-slot grid across all 60 bays with click-to-exit selection on occupied slots, (3) pending invoice tracking with one-click payment settlement, and (4) analytical reports powered by SQL views, recursive CTEs, and window functions."
    )
    insert_figure_before(sec_ch3, "fig_3_2_admin_module.png", "Fig. 3.2: Operator / Admin Management Module", width_in=5.75)

    insert_heading_before(sec_ch3, "3.3.2 Gate Operations / User Module", level=3)
    insert_para_before(
        sec_ch3,
        "The Gate Operations module handles vehicle onboarding, parking entry allocation, and exit billing through both the web Gate Operations panel and the Python CLI. As depicted in Fig. 3.3, each operation maps directly to a dedicated MySQL stored procedure (register_vehicle, park_vehicle, and exit_vehicle) so that business rules, fee calculations, and slot status synchronisation remain consistent regardless of whether a user interacts via the browser or the terminal."
    )
    insert_figure_before(sec_ch3, "fig_3_3_user_gate_module.png", "Fig. 3.3: Gate Operations & Vehicle Owner Workflow Module", width_in=5.75)

    insert_heading_before(sec_ch3, "3.4 Data Flow Diagram", level=2)
    insert_para_before(
        sec_ch3,
        "Fig. 3.4 shows the Level-0 Data Flow Diagram (context diagram) of the Smart Parking Management System. It models the interaction between the two external entities—Vehicle Owner / Driver and Parking Operator / Admin—the central system process (0.0 Smart Parking Management System), and the MySQL data store (D1: smart_parking_db). Registration requests, entry/exit events, CRUD updates, and payment settlements flow into the system, which persists changes in MySQL and returns slot tickets, fee receipts, and analytical views."
    )
    insert_figure_before(sec_ch3, "fig_3_4_dfd_level_0.png", "Fig. 3.4: Level-0 Data Flow Diagram (Context Diagram)", width_in=5.85)

    # =========================================================================
    # CHAPTER 4: DATABASE DESIGN
    # =========================================================================
    sec_ch4 = clear_chapter_body("CHAPTER 4")
    insert_para_before(
        sec_ch4,
        "Database design translates the parking facility requirements into a structured conceptual model, a logical relational schema, and a normalised set of tables with formal integrity constraints."
    )

    insert_heading_before(sec_ch4, "4.1 Entity Relationship Diagram", level=2)
    insert_para_before(
        sec_ch4,
        "Fig. 4.1 presents the Entity Relationship (ER) diagram of the Smart Parking Management System using standard Chen notation. Strong entities are represented as rectangles, attributes as ellipses (with primary keys underlined and exit-time derived/snapshot attributes shown as dashed ellipses), and relationships as diamonds annotated with 1:1 and 1:N cardinalities."
    )
    insert_figure_before(sec_ch4, "fig_4_1_er_diagram_chen.png", "Fig. 4.1: Entity Relationship Diagram (Standard Chen Notation)", width_in=5.95)

    insert_heading_before(sec_ch4, "4.2 Entities and Attributes", level=2)
    insert_para_before(sec_ch4, "Table 4.1 summarises all seven entities, their primary keys (underlined/marked PK), attributes, and participation relationships.")
    insert_styled_table_before(
        doc, sec_ch4,
        caption="Table 4.1: Entities, Attributes, and Relationships Summary",
        headers=["Entity", "Attributes (Primary Key Marked PK)", "Relationships"],
        rows=[
            ["OWNER", "owner_id (PK), name, phone, email, address, created_at", "owns VEHICLE (1:N)"],
            ["RATE", "rate_id (PK), vehicle_type, first_hour_rate, extra_hour_rate, daily_cap", "prices VEHICLE (1:N)"],
            ["VEHICLE", "vehicle_id (PK), owner_id (FK), reg_number, vehicle_type, make, model, color, created_at", "owned by OWNER; logs PARKING_RECORD (1:N)"],
            ["PARKING_LOT", "lot_id (PK), lot_name, location, total_capacity", "contains PARKING_SLOT (1:N)"],
            ["PARKING_SLOT", "slot_id (PK), lot_id (FK), slot_number, slot_type, status", "belongs to PARKING_LOT; hosts PARKING_RECORD (1:N)"],
            ["PARKING_RECORD", "record_id (PK), vehicle_id (FK), slot_id (FK), entry_time, exit_time, duration_minutes, fee, active_vehicle_id, active_slot_id", "links VEHICLE and PARKING_SLOT; settles PAYMENT (1:1)"],
            ["PAYMENT", "payment_id (PK), record_id (FK, UQ), amount, payment_method, payment_time, payment_status", "settles PARKING_RECORD (1:1)"],
        ],
        col_widths=[1.3, 2.9, 1.8],
    )

    insert_heading_before(sec_ch4, "4.3 Relational Schema", level=2)
    insert_para_before(
        sec_ch4,
        "Using standard ER-to-relational mapping rules, each of the seven entities maps to an InnoDB relation, with 1:N and 1:1 relationships represented by foreign keys on the child/dependent side. Fig. 4.2 shows the complete relational schema diagram with primary keys, foreign keys, unique keys, check indicators, and referential arrows."
    )
    insert_figure_before(sec_ch4, "fig_4_2_relational_schema.png", "Fig. 4.2: Relational Schema Diagram", width_in=5.95)

    insert_heading_before(sec_ch4, "4.4 Normalisation", level=2)
    insert_para_before(
        sec_ch4,
        "Normalisation eliminates redundant storage and insertion, update, and deletion anomalies. Below is the worked step-by-step decomposition of the Smart Parking Management System from an unnormalised flat log to Third Normal Form (3NF)."
    )
    insert_para_before(
        sec_ch4,
        "Suppose all parking data were initially kept in a single spreadsheet relation: Parking_Unnormalized(record_id, owner_name, owner_phone, owner_email, owner_address, vehicles_list { (reg_number, vehicle_type, make, model, color) }, lot_name, lot_location, total_capacity, slot_number, slot_type, slot_status, first_hour_rate, extra_hour_rate, daily_cap, entry_time, exit_time, duration_minutes, fee, payment_id, amount, payment_method, payment_time, payment_status). Here, vehicles_list is a repeating group, and a new lot or rate cannot be inserted without a parking session (insertion anomaly), updating an owner's phone requires editing many historical rows (update anomaly), and deleting a session erases owner/vehicle records (deletion anomaly).",
        bold_prefix="Unnormalised Form (UNF): "
    )
    insert_para_before(
        sec_ch4,
        "Flattening repeating groups so every attribute is atomic and every row has a primary key yields Parking_1NF(record_id PK, owner_id, owner_name, owner_phone, owner_email, owner_address, vehicle_id, reg_number, vehicle_type, make, model, color, lot_id, lot_name, lot_location, total_capacity, slot_id, slot_number, slot_type, slot_status, first_hour_rate, extra_hour_rate, daily_cap, entry_time, exit_time, duration_minutes, fee, payment_id, amount, payment_method, payment_time, payment_status). Although atomic, owner, vehicle, lot, slot, and rate fields still repeat on every row.",
        bold_prefix="First Normal Form (1NF): "
    )
    insert_para_before(
        sec_ch4,
        "Considering the natural session determinant (vehicle_id, slot_id, entry_time), vehicle/owner attributes depend only on vehicle_id and slot/lot attributes depend only on slot_id (partial dependencies). Removing partial dependencies yields three entity-level relations: Vehicle_Owner_2NF, Slot_Lot_2NF, and Session_Payment_2NF.",
        bold_prefix="Second Normal Form (2NF): "
    )
    insert_para_before(
        sec_ch4,
        "Inside the 2NF relations, transitive dependencies still remain: (a) vehicle_id -> owner_id -> {owner_name, owner_phone, owner_email, owner_address} extracts the owner table; (b) vehicle_id -> vehicle_type -> {first_hour_rate, extra_hour_rate, daily_cap} extracts the rate table; (c) slot_id -> lot_id -> {lot_name, lot_location, total_capacity} extracts parking_lot from parking_slot; and (d) record_id -> payment_id -> {amount, payment_method, payment_time, payment_status} extracts payment with a UNIQUE foreign key record_id.",
        bold_prefix="Third Normal Form (3NF): "
    )
    insert_para_before(
        sec_ch4,
        "After decomposition, all seven tables satisfy 3NF. Specifically, owner has candidate keys owner_id and phone (with nullable email as a unique alternate key); rate has candidate keys rate_id and vehicle_type; vehicle has candidate keys vehicle_id and reg_number; parking_lot has lot_id and lot_name; parking_slot has slot_id and composite (lot_id, slot_number); and payment has payment_id and record_id. In parking_record, duration_minutes and fee are intentionally snapshotted at exit time so historical bills remain auditable even if rate card prices change later, while active_vehicle_id and active_slot_id are STORED generated columns used strictly for active-session uniqueness.",
        bold_prefix="Verification of Functional Dependencies: "
    )

    insert_heading_before(sec_ch4, "4.5 Constraints", level=2)
    insert_para_before(
        sec_ch4,
        "The schema enforces domain constraints (ENUM types, DECIMAL precision, non-negative CHECK rules, and exit_time > entry_time), entity integrity (AUTO_INCREMENT primary keys), unique constraints (phone, email, reg_number, vehicle_type, lot_name, composite (lot_id, slot_number), payment.record_id, and active_vehicle_id / active_slot_id), and referential integrity (ON DELETE RESTRICT on all five foreign keys so parent records with history cannot be deleted accidentally). Tables 4.2 through 4.8 document every column of all seven tables."
    )

    table_specs = [
        ("Table 4.2: Description of owner Table", [
            ["owner_id", "INT", "PRIMARY KEY, AUTO_INCREMENT", "Unique owner identifier"],
            ["name", "VARCHAR(100)", "NOT NULL", "Full name of vehicle owner"],
            ["phone", "VARCHAR(20)", "NOT NULL, UNIQUE (uq_owner_phone)", "Primary contact number"],
            ["email", "VARCHAR(120)", "NULL, UNIQUE (uq_owner_email)", "Optional unique email address"],
            ["address", "VARCHAR(255)", "NULL", "Residential or office address"],
            ["created_at", "DATETIME", "NOT NULL, DEFAULT CURRENT_TIMESTAMP", "Record creation timestamp"],
        ]),
        ("Table 4.3: Description of rate Table", [
            ["rate_id", "INT", "PRIMARY KEY, AUTO_INCREMENT", "Unique rate card identifier"],
            ["vehicle_type", "ENUM('Bike','Car','SUV','Truck')", "NOT NULL, UNIQUE (uq_rate_vehicle_type)", "Vehicle category"],
            ["first_hour_rate", "DECIMAL(8,2)", "NOT NULL, CHECK (>= 0)", "Charge for first hour after grace period"],
            ["extra_hour_rate", "DECIMAL(8,2)", "NOT NULL, CHECK (>= 0)", "Charge per additional started hour"],
            ["daily_cap", "DECIMAL(8,2)", "NOT NULL, CHECK (>= first_hour_rate)", "Maximum charge per 24-hour block"],
        ]),
        ("Table 4.4: Description of vehicle Table", [
            ["vehicle_id", "INT", "PRIMARY KEY, AUTO_INCREMENT", "Unique vehicle identifier"],
            ["owner_id", "INT", "NOT NULL, FK -> owner(owner_id) ON UPDATE CASCADE ON DELETE RESTRICT", "Owner reference"],
            ["reg_number", "VARCHAR(20)", "NOT NULL, UNIQUE (uq_vehicle_reg_number)", "Vehicle licence plate number"],
            ["vehicle_type", "ENUM('Bike','Car','SUV','Truck')", "NOT NULL", "Vehicle category for slot & rate matching"],
            ["make", "VARCHAR(50)", "NULL", "Manufacturer (e.g., Hyundai, Tata)"],
            ["model", "VARCHAR(50)", "NULL", "Model name (e.g., i20, Nexon)"],
            ["color", "VARCHAR(30)", "NULL", "Vehicle colour"],
            ["created_at", "DATETIME", "NOT NULL, DEFAULT CURRENT_TIMESTAMP", "Registration timestamp"],
        ]),
        ("Table 4.5: Description of parking_lot Table", [
            ["lot_id", "INT", "PRIMARY KEY, AUTO_INCREMENT", "Unique parking lot identifier"],
            ["lot_name", "VARCHAR(100)", "NOT NULL, UNIQUE (uq_parking_lot_name)", "Facility name"],
            ["location", "VARCHAR(150)", "NOT NULL", "Physical location / address"],
            ["total_capacity", "INT", "NOT NULL, CHECK (total_capacity > 0)", "Total number of bays in the lot"],
        ]),
        ("Table 4.6: Description of parking_slot Table", [
            ["slot_id", "INT", "PRIMARY KEY, AUTO_INCREMENT", "Unique slot identifier"],
            ["lot_id", "INT", "NOT NULL, FK -> parking_lot(lot_id) ON UPDATE CASCADE ON DELETE RESTRICT", "Parent parking lot"],
            ["slot_number", "VARCHAR(20)", "NOT NULL, UNIQUE(lot_id, slot_number)", "Bay label within the lot (e.g., CP-C01)"],
            ["slot_type", "ENUM('Bike','Car','SUV','Truck')", "NOT NULL", "Allowed vehicle category"],
            ["status", "ENUM('Vacant','Occupied','Reserved','Maintenance')", "NOT NULL, DEFAULT 'Vacant'", "Current operational state of slot"],
        ]),
        ("Table 4.7: Description of parking_record Table", [
            ["record_id", "INT", "PRIMARY KEY, AUTO_INCREMENT", "Unique parking session identifier"],
            ["vehicle_id", "INT", "NOT NULL, FK -> vehicle(vehicle_id) ON DELETE RESTRICT", "Parked vehicle reference"],
            ["slot_id", "INT", "NOT NULL, FK -> parking_slot(slot_id) ON DELETE RESTRICT", "Assigned slot reference"],
            ["entry_time", "DATETIME", "NOT NULL", "Timestamp of vehicle entry"],
            ["exit_time", "DATETIME", "NULL, CHECK (exit_time > entry_time)", "Timestamp of exit (NULL while parked)"],
            ["duration_minutes", "INT", "NULL, CHECK (>= 0)", "Elapsed stay in minutes at exit"],
            ["fee", "DECIMAL(10,2)", "NULL, CHECK (>= 0)", "Final computed fee at exit"],
            ["active_vehicle_id", "INT GENERATED", "STORED, UNIQUE (uq_active_vehicle_session)", "Non-NULL while open; blocks double-parking"],
            ["active_slot_id", "INT GENERATED", "STORED, UNIQUE (uq_active_slot_session)", "Non-NULL while open; blocks double-slot use"],
        ]),
        ("Table 4.8: Description of payment Table", [
            ["payment_id", "INT", "PRIMARY KEY, AUTO_INCREMENT", "Unique payment identifier"],
            ["record_id", "INT", "NOT NULL, UNIQUE, FK -> parking_record(record_id) ON DELETE RESTRICT", "1:1 link to parking session"],
            ["amount", "DECIMAL(10,2)", "NOT NULL, CHECK (amount >= 0)", "Billed amount in INR"],
            ["payment_method", "ENUM('Cash','Card','UPI')", "NOT NULL", "Mode of payment"],
            ["payment_time", "DATETIME", "NULL", "Timestamp when paid (NULL if Pending)"],
            ["payment_status", "ENUM('Paid','Pending')", "NOT NULL, DEFAULT 'Paid'", "Settlement state"],
        ]),
    ]
    for cap, rows in table_specs:
        insert_styled_table_before(
            doc, sec_ch4, caption=cap,
            headers=["Column Name", "Data Type", "Constraint", "Description"],
            rows=rows, col_widths=[1.25, 1.35, 1.85, 1.55]
        )

    # =========================================================================
    # CHAPTER 5: IMPLEMENTATION
    # =========================================================================
    sec_ch5 = clear_chapter_body("CHAPTER 5")
    insert_heading_before(sec_ch5, "5.1 Database Tool (Back End)", level=2)
    insert_para_before(
        sec_ch5,
        "MySQL 8.0 (InnoDB engine) serves as the backend relational database management system. InnoDB provides full ACID transaction support, foreign-key referential integrity, row-level locking (FOR UPDATE SKIP LOCKED), stored generated columns, CHECK constraints, recursive Common Table Expressions (CTEs), and window functions. The database scripts are modularised in execution order: schema.sql, procedures_triggers.sql, views.sql, sample_data.sql, queries.sql, and test_scenarios.sql."
    )

    insert_heading_before(sec_ch5, "5.2 Front End and Connectivity", level=2)
    insert_para_before(
        sec_ch5,
        "The user interface (dashboard.html) is built using HTML5, CSS3, and Vanilla JavaScript without heavy external frameworks, communicating asynchronously with the backend via the browser Fetch API. A lightweight Python application server (web_app.py) built on Python's standard ThreadingHTTPServer serves the HTML dashboard and exposes JSON endpoints (/api/dashboard, /api/vehicles, /api/register, /api/vehicles/update, /api/vehicles/delete, /api/park, /api/exit, and /api/settle-payment)."
    )
    insert_para_before(
        sec_ch5,
        "Database connectivity is handled by the official mysql-connector-python driver. Each HTTP request opens a clean connection using DB_CONFIG, executes parameterized SQL queries or stored procedures via cursor.callproc(), commits or rolls back transactions explicitly, and translates MySQL integrity error codes (such as 1062 for duplicate keys and 1451 for foreign-key delete restrictions) into clear JSON error messages."
    )

    insert_heading_before(sec_ch5, "5.3 Table Creation", level=2)
    insert_para_before(sec_ch5, "The following DDL statements from schema.sql create the smart_parking_db database, all seven 3NF tables, and performance indexes:")
    schema_sql = read_project_file("schema.sql")
    # Split schema.sql cleanly into two readable code boxes so Word doesn't choke on one giant 180-line cell
    schema_lines = schema_sql.splitlines()
    insert_code_box_before(doc, sec_ch5, "\n".join(schema_lines[:107]))
    insert_code_box_before(doc, sec_ch5, "\n".join(schema_lines[107:]))

    insert_heading_before(sec_ch5, "5.4 SQL Queries and Query Optimisation", level=2)
    insert_para_before(
        sec_ch5,
        "This section presents the key SQL queries implemented in queries.sql covering DML operations, multi-table joins, nested subqueries, aggregate functions with GROUP BY and HAVING, recursive CTEs with window functions, and index optimisation using EXPLAIN."
    )

    insert_heading_before(sec_ch5, "5.4.1 Data Manipulation (Insert, Update, Delete)", level=3)
    insert_para_before(sec_ch5, "Direct DML queries register an owner and vehicle, update vehicle colour and owner address, and delete an unreferenced vehicle record:")
    insert_code_box_before(doc, sec_ch5, """-- INSERT: Add a new owner and register a new vehicle
INSERT INTO owner (name, phone, email, address)
VALUES ('Kiran Kumar', '9845099988', 'kiran.demo@example.com', 'Yelahanka, Bengaluru');

INSERT INTO vehicle (owner_id, reg_number, vehicle_type, make, model, color)
VALUES (LAST_INSERT_ID(), 'KA04DEMO99', 'Car', 'Tata', 'Tiago', 'Silver');

-- UPDATE: Modify vehicle colour and owner address
UPDATE vehicle SET color = 'Midnight Blue' WHERE reg_number = 'KA04DEMO99';
UPDATE owner o JOIN vehicle v ON v.owner_id = o.owner_id
   SET o.address = 'Sahakara Nagar, Bengaluru' WHERE v.reg_number = 'KA04DEMO99';

-- DELETE: Remove the unreferenced demo vehicle and owner
DELETE FROM vehicle WHERE reg_number = 'KA04DEMO99';
DELETE FROM owner   WHERE phone = '9845099988';""")

    insert_heading_before(sec_ch5, "5.4.2 Join Queries", level=3)
    insert_para_before(sec_ch5, "Multi-table joins link vehicles, owners, parking records, slots, lots, and payments for occupancy and pending-dues reporting:")
    insert_code_box_before(doc, sec_ch5, """-- Query 1B: Vacant slots per parking lot (LEFT JOIN)
SELECT pl.lot_id, pl.lot_name, pl.location,
       COUNT(ps.slot_id) AS total_slots,
       SUM(CASE WHEN ps.status = 'Vacant' THEN 1 ELSE 0 END) AS vacant_slots
FROM parking_lot pl
LEFT JOIN parking_slot ps ON ps.lot_id = pl.lot_id
GROUP BY pl.lot_id, pl.lot_name, pl.location
ORDER BY pl.lot_id;

-- Query 9: Pending payments across 4 joined tables
SELECT p.payment_id, pr.record_id, v.reg_number, v.vehicle_type,
       o.name AS owner_name, o.phone AS owner_phone,
       p.amount AS amount_due, p.payment_method, p.payment_status
FROM payment p
JOIN parking_record pr ON pr.record_id = p.record_id
JOIN vehicle v         ON v.vehicle_id = pr.vehicle_id
JOIN owner o           ON o.owner_id   = v.owner_id
WHERE p.payment_status = 'Pending'
ORDER BY pr.exit_time DESC;""")

    insert_heading_before(sec_ch5, "5.4.3 Subqueries (Nested Queries)", level=3)
    insert_para_before(sec_ch5, "Nested subqueries identify vehicles exceeding average total revenue, owners with multiple vehicles (IN subquery), and vacant slots without open sessions (NOT EXISTS):")
    insert_code_box_before(doc, sec_ch5, """-- Query 12A: Vehicles whose total billed fee exceeds the average total fee per vehicle
SELECT v.reg_number, v.vehicle_type, o.name AS owner_name,
       COUNT(pr.record_id) AS completed_trips, ROUND(SUM(pr.fee), 2) AS total_fee_paid
FROM vehicle v
JOIN owner o ON o.owner_id = v.owner_id
JOIN parking_record pr ON pr.vehicle_id = v.vehicle_id
WHERE pr.exit_time IS NOT NULL
GROUP BY v.vehicle_id, v.reg_number, v.vehicle_type, o.name
HAVING SUM(pr.fee) > (
    SELECT AVG(vehicle_total)
    FROM (SELECT SUM(fee) AS vehicle_total FROM parking_record
          WHERE exit_time IS NOT NULL GROUP BY vehicle_id) AS per_vehicle_totals
)
ORDER BY total_fee_paid DESC;

-- Query 12B: Owners who own more than one registered vehicle (IN subquery)
SELECT o.owner_id, o.name, o.phone, o.email
FROM owner o
WHERE o.owner_id IN (
    SELECT v.owner_id FROM vehicle v GROUP BY v.owner_id HAVING COUNT(*) > 1
)
ORDER BY o.owner_id;""")

    insert_heading_before(sec_ch5, "5.4.4 Aggregate and Reporting Queries (GROUP BY, HAVING, CTE)", level=3)
    insert_para_before(sec_ch5, "Aggregate queries compute revenue, average duration by vehicle type, frequent parkers filtered by HAVING, and peak hourly concurrency using a recursive CTE and RANK():")
    insert_code_box_before(doc, sec_ch5, """-- Query 13A: Frequent parkers with >= 15 visits and >= 1500 billed (GROUP BY + HAVING)
SELECT o.owner_id, o.name AS owner_name, COUNT(pr.record_id) AS total_visits,
       ROUND(AVG(pr.duration_minutes), 1) AS avg_minutes,
       ROUND(SUM(pr.fee), 2) AS total_billed
FROM owner o
JOIN vehicle v ON v.owner_id = o.owner_id
JOIN parking_record pr ON pr.vehicle_id = v.vehicle_id
WHERE pr.exit_time IS NOT NULL
GROUP BY o.owner_id, o.name
HAVING COUNT(pr.record_id) >= 15 AND SUM(pr.fee) >= 1500.00
ORDER BY total_billed DESC;

-- Query 6: Average parking duration and fee by vehicle type
SELECT v.vehicle_type, COUNT(pr.record_id) AS completed_sessions,
       ROUND(AVG(pr.duration_minutes), 1) AS avg_duration_minutes,
       ROUND(AVG(pr.fee), 2) AS avg_fee
FROM parking_record pr
JOIN vehicle v ON v.vehicle_id = pr.vehicle_id
WHERE pr.exit_time IS NOT NULL
GROUP BY v.vehicle_type
ORDER BY avg_duration_minutes DESC;""")

    insert_heading_before(sec_ch5, "5.4.5 Query Optimisation", level=3)
    insert_para_before(
        sec_ch5,
        "To avoid full table scans on time-series parking logs and slot-allocation lookups, six secondary indexes are defined in schema.sql: single-column indexes on entry_time, exit_time, vehicle_id, and slot_id, plus composite indexes idx_parking_slot_lookup(slot_type, status, lot_id) and idx_payment_status_time(payment_status, payment_time). Queries also project only required columns and rely on pre-computed views. EXPLAIN plans in queries.sql verify index usage:"
    )
    insert_code_box_before(doc, sec_ch5, """-- 14A: Time-range scan backed by idx_parking_record_entry_time
EXPLAIN SELECT record_id, vehicle_id, slot_id, entry_time, fee
FROM parking_record WHERE entry_time >= DATE_SUB(NOW(), INTERVAL 7 DAY);

-- 14B: Slot allocation lookup backed by composite index idx_parking_slot_lookup
EXPLAIN SELECT slot_id, lot_id, slot_number
FROM parking_slot WHERE slot_type = 'Car' AND status = 'Vacant'
ORDER BY lot_id, slot_id LIMIT 1;""")

    insert_heading_before(sec_ch5, "5.5 Front-end Integration: CRUD Operations and Error Handling", level=2)
    insert_para_before(
        sec_ch5,
        "The web dashboard provides complete Create, Read, Update, and Delete functionality for Vehicle Management alongside Gate Park/Exit and Payment Settlement. Table 5.1 maps each CRUD operation to its UI control, backend SQL/procedure, and error-handling behaviour."
    )
    insert_styled_table_before(
        doc, sec_ch5,
        caption="Table 5.1: CRUD Operations and Error Handling",
        headers=["Operation", "Screen / UI Control", "Backend SQL / Procedure", "Validation & Error Handling"],
        rows=[
            ["Create", "Gate & Registration -> Register Tab", "CALL register_vehicle(...)", "Checks mandatory owner, phone, and reg number; rejects duplicate reg_number/phone/email (1062) cleanly."],
            ["Read", "Registered Vehicles (CRUD) Table + Search & Type Filter", "SELECT ... JOIN owner LEFT JOIN parking_record WHERE ... LIKE ...", "Supports live keyword search & type filter; displays 'No matching vehicles found.' when empty."],
            ["Update", "Edit button -> Edit Vehicle & Owner Modal", "Transactional UPDATE owner + UPDATE vehicle", "Blocks changing vehicle_type while parked; catches duplicate reg_number/phone/email (1062) and rolls back."],
            ["Delete", "Delete button -> Confirmation Modal", "DELETE FROM vehicle WHERE vehicle_id = %s", "Requires confirmation; ON DELETE RESTRICT (1451) blocks deleting vehicles with parking history and displays clear FK error."],
        ],
        col_widths=[0.85, 1.45, 1.65, 2.05],
    )

    insert_heading_before(sec_ch5, "5.6 Triggers, Stored Procedures and Transactions", level=2)
    insert_para_before(
        sec_ch5,
        "Core business rules are enforced directly inside MySQL 8 via four triggers, three stored procedures, one stored function, and explicit ACID transactions."
    )

    insert_heading_before(sec_ch5, "5.6.1 Triggers", level=3)
    insert_para_before(
        sec_ch5,
        "Four triggers on parking_record keep slot availability synchronised and prevent invalid assignments even if records are modified directly via SQL: trg_parking_record_before_insert blocks Maintenance, Reserved, or Occupied slots and rejects vehicle_type != slot_type mismatches; trg_parking_record_after_insert marks the assigned slot Occupied; trg_parking_record_after_update frees the slot back to Vacant when exit_time is recorded; and trg_parking_record_after_delete restores Vacant status if an open record is deleted."
    )
    insert_code_box_before(doc, sec_ch5, """CREATE TRIGGER trg_parking_record_before_insert
BEFORE INSERT ON parking_record FOR EACH ROW
BEGIN
    DECLARE v_slot_status ENUM('Vacant','Occupied','Reserved','Maintenance');
    DECLARE v_slot_type   ENUM('Bike','Car','SUV','Truck');
    DECLARE v_veh_type    ENUM('Bike','Car','SUV','Truck');
    SELECT status, slot_type INTO v_slot_status, v_slot_type FROM parking_slot WHERE slot_id = NEW.slot_id;
    SELECT vehicle_type INTO v_veh_type FROM vehicle WHERE vehicle_id = NEW.vehicle_id;
    IF v_slot_status IN ('Maintenance', 'Reserved') OR (NEW.exit_time IS NULL AND v_slot_status = 'Occupied') THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Selected slot is unavailable for parking.';
    END IF;
    IF v_veh_type <> v_slot_type THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Vehicle type does not match parking slot type.';
    END IF;
END;""")

    insert_heading_before(sec_ch5, "5.6.2 Stored Procedures and Function", level=3)
    insert_para_before(
        sec_ch5,
        "The stored function calculate_fee() implements the 15-minute (900-second) grace period, hourly ceiling rounding, and 24-hour daily cap using rates fetched from the rate table. The procedures register_vehicle(), park_vehicle(), and exit_vehicle() encapsulate validation, transaction boundaries, and result-set output."
    )

    insert_heading_before(sec_ch5, "5.6.3 Transaction and Concurrency Handling", level=3)
    insert_para_before(
        sec_ch5,
        "Every multi-table write operation uses explicit START TRANSACTION, COMMIT, and DECLARE EXIT HANDLER FOR SQLEXCEPTION ROLLBACK blocks. In park_vehicle(), row-level concurrency control is achieved using SELECT ... FOR UPDATE SKIP LOCKED on parking_slot so parallel gate requests never pick the same bay or wait in deadlocks:"
    )
    insert_code_box_before(doc, sec_ch5, """START TRANSACTION;
SELECT ps.slot_id, ps.lot_id, ps.slot_number, pl.lot_name
  INTO v_slot_id, v_lot_id, v_slot_number, v_lot_name
  FROM parking_slot ps
  JOIN parking_lot pl ON pl.lot_id = ps.lot_id
 WHERE ps.slot_type = v_vehicle_type AND ps.status = 'Vacant'
 ORDER BY ps.lot_id, ps.slot_id
 LIMIT 1
 FOR UPDATE SKIP LOCKED;
INSERT INTO parking_record (vehicle_id, slot_id, entry_time) VALUES (v_vehicle_id, v_slot_id, NOW());
COMMIT;""")

    # =========================================================================
    # CHAPTER 6: TESTING
    # =========================================================================
    sec_ch6 = clear_chapter_body("CHAPTER 6")
    insert_para_before(
        sec_ch6,
        "Testing verifies both database-level integrity (test_scenarios.sql) and Python/HTTP application behaviour (test_app.py) across unit, integration, and edge-case scenarios. Status entries below reflect actual execution status in the current workspace environment."
    )

    insert_heading_before(sec_ch6, "6.1 Unit Testing", level=2)
    insert_para_before(sec_ch6, "Table 6.1 lists the unit test cases for individual forms, stored routines, and validation rules.")
    insert_styled_table_before(
        doc, sec_ch6,
        caption="Table 6.1: Unit Test Cases",
        headers=["Test ID", "Module", "Test Case / Input", "Expected Result", "Status"],
        rows=[
            ["UT-01", "Registration", "Submit valid owner and vehicle details in Register tab", "Owner and vehicle created via register_vehicle(); toast and receipt shown", "Pending Live DB Run"],
            ["UT-02", "Registration", "Submit existing reg_number (duplicate registration)", "Rejected with 'Duplicate registration' error message", "Pending Live DB Run"],
            ["UT-03", "Fee Function", "Call calculate_fee('Car', entry, entry + 12 min)", "Returns 0.00 under 15-minute grace period", "Pending Live DB Run"],
            ["UT-04", "Fee Function", "Call calculate_fee('Car', ...) for 16h and 30h", "Returns 200.00 (daily cap) for 16h and 320.00 for 30h", "Pending Live DB Run"],
            ["UT-05", "Update Form", "Edit vehicle colour and owner address via Edit modal", "Database updated inside transaction; UI table refreshed", "Pending Live DB Run"],
            ["UT-06", "Validation", "Submit Register or Edit form with blank mandatory fields or invalid phone", "Client-side validation message shown; request blocked", "Verified (Code Review)"],
        ],
        col_widths=[0.7, 1.0, 1.7, 1.65, 0.95],
    )

    insert_heading_before(sec_ch6, "6.2 Integration and System Testing", level=2)
    insert_para_before(sec_ch6, "Table 6.2 documents end-to-end integration test cases across the HTML dashboard, Python HTTP server, and MySQL 8 database.")
    insert_styled_table_before(
        doc, sec_ch6,
        caption="Table 6.2: Integration and System Test Cases",
        headers=["Test ID", "Feature", "Test Case / Input", "Expected Result", "Status"],
        rows=[
            ["ST-01", "Park & Exit Flow", "Register -> Park (2.5h Car) -> Exit via UPI", "Slot becomes Occupied then Vacant; fee=80.00; Payment Paid", "Pending Live DB Run"],
            ["ST-02", "Search & Filter", "Search keyword 'KA01' and filter Vehicle Type 'Car'", "Matching vehicles displayed via /api/vehicles", "Pending Live DB Run"],
            ["ST-03", "FK Delete Guard", "Delete a vehicle with existing parking_record history", "Rejected by ON DELETE RESTRICT; clear FK error shown", "Pending Live DB Run"],
            ["ST-04", "Safe Delete", "Delete a newly registered vehicle with 0 parking history", "Deleted cleanly; table and datalists refreshed", "Pending Live DB Run"],
            ["ST-05", "Triggers", "Insert open parking_record directly on Vacant slot", "AFTER INSERT trigger sets slot status = 'Occupied'", "Pending Live DB Run"],
            ["ST-06", "Views & Reports", "Load dashboard analytics tabs and views", "v_vacant_slots, v_current_occupancy, v_daily_revenue render", "Pending Live DB Run"],
        ],
        col_widths=[0.7, 1.1, 1.65, 1.6, 0.95],
    )

    insert_heading_before(sec_ch6, "6.3 Edge-Case Testing of Queries", level=2)
    insert_para_before(sec_ch6, "Table 6.3 covers boundary, constraint-violation, rollback, and concurrency scenarios.")
    insert_styled_table_before(
        doc, sec_ch6,
        caption="Table 6.3: Edge-Case and Concurrency Test Cases",
        headers=["Test ID", "Edge Case", "Input / Condition", "Expected Result", "Status"],
        rows=[
            ["EC-01", "No Vacant Slot", "Park Truck when all Truck slots are Occupied/Reserved", "Raises 'No vacant parking slot available'", "Pending Live DB Run"],
            ["EC-02", "Double-Parking", "Park vehicle KA01AB1001 which already has an active session", "Blocked by procedure & uq_active_vehicle_session", "Pending Live DB Run"],
            ["EC-03", "Maintenance Slot", "Direct INSERT into a slot with status = 'Maintenance'", "Trigger blocks with 'under Maintenance' error", "Pending Live DB Run"],
            ["EC-04", "CHECK Constraint", "INSERT parking_record with exit_time <= entry_time", "Rejected by chk_record_exit_after_entry", "Pending Live DB Run"],
            ["EC-05", "Transaction Rollback", "Insert owner inside START TRANSACTION then ROLLBACK", "Owner count remains 0; no partial state saved", "Pending Live DB Run"],
            ["EC-06", "Concurrency Race", "2 parallel threads call park_vehicle on 1 remaining Truck slot", "Exactly 1 parks; 1 fails cleanly via FOR UPDATE SKIP LOCKED", "Pending Live DB Run"],
        ],
        col_widths=[0.7, 1.15, 1.65, 1.55, 0.95],
    )

    # =========================================================================
    # CHAPTER 7: RESULTS AND SNAPSHOTS
    # =========================================================================
    sec_ch7 = clear_chapter_body("CHAPTER 7")
    insert_para_before(
        sec_ch7,
        "This chapter documents the user interface screens and database query outputs of the Smart Parking Management System. Live browser and MySQL Workbench screenshots are marked pending below until the application is executed against your local MySQL 8 instance with valid credentials."
    )

    snapshot_items = [
        ("Fig. 7.1: Live Control Center Dashboard and Slot Map",
         "Fig. 7.1 displays the main dashboard showing the four KPI cards (Vacant Slots, Active Sessions, Collected Revenue, Pending Dues), the colour-coded 60-slot grid across all three lots, and the Gate Operations panel."),
        ("Fig. 7.2: Vehicle Registration (Create Operation)",
         "Fig. 7.2 shows the Register tab form validating owner and vehicle inputs and returning the generated Owner ID and Vehicle ID confirmation receipt."),
        ("Fig. 7.3: Registered Vehicles Search and Filter (Read Operation)",
         "Fig. 7.3 shows the Registered Vehicles CRUD table filtered by registration keyword and vehicle type, displaying owner details and session counts."),
        ("Fig. 7.4: Edit Vehicle and Owner Details (Update Operation)",
         "Fig. 7.4 shows the Edit Vehicle & Owner modal updating vehicle metadata and owner contact fields transactionally."),
        ("Fig. 7.5: Vehicle Deletion and Foreign-Key Error Handling (Delete Operation)",
         "Fig. 7.5 shows the delete confirmation prompt and the database foreign-key error toast displayed when attempting to delete a vehicle with historical parking records."),
        ("Fig. 7.6: Gate Exit Receipt and Peak Hours Analytics",
         "Fig. 7.6 shows an exit billing receipt computed via calculate_fee() along with the 24-hour peak parking concurrency bar chart."),
    ]
    for cap, desc in snapshot_items:
        insert_styled_table_before(
            doc, sec_ch7, caption="",
            headers=[f"[Pending Live Capture — {cap}]"],
            rows=[["Run `python web_app.py --user root --password <your_password>` and capture full-width browser screenshot here."]],
            col_widths=[6.0],
        )
        insert_para_before(
            sec_ch7, text=cap, size_pt=11.5, bold=True,
            align=WD_ALIGN_PARAGRAPH.CENTER, line_spacing=1.15, space_before=2, space_after=4
        )
        insert_para_before(sec_ch7, desc)

    # =========================================================================
    # CHAPTER 8: CONCLUSION AND FUTURE ENHANCEMENTS
    # =========================================================================
    sec_ch8 = clear_chapter_body("CHAPTER 8")
    insert_heading_before(sec_ch8, "8.1 Conclusion", level=2)
    insert_para_before(
        sec_ch8,
        "The Smart Parking Management System has been designed and implemented using MySQL 8, Python (ThreadingHTTPServer and mysql-connector-python), and HTML5/CSS3/JavaScript. The relational schema is normalised to Third Normal Form (3NF) across seven tables and enforces data integrity using primary keys, ON DELETE RESTRICT foreign keys, CHECK and UNIQUE constraints, and stored generated columns that guarantee single active sessions per vehicle and slot."
    )
    insert_para_before(
        sec_ch8,
        "Operational logic is encapsulated cleanly in the database through stored procedures (register_vehicle, park_vehicle, exit_vehicle), the calculate_fee() function, four slot-synchronisation triggers, three reporting views, and FOR UPDATE SKIP LOCKED concurrency control. Complete vehicle CRUD management, SQL analytics queries with EXPLAIN index verification, and comprehensive test suites satisfy all academic objectives."
    )

    insert_heading_before(sec_ch8, "8.2 Future Enhancements", level=2)
    insert_bullet_before(sec_ch8, "Integrate Automatic Number Plate Recognition (ANPR) camera input at entry and exit gates to auto-populate registration numbers.")
    insert_bullet_before(sec_ch8, "Add role-based user authentication and an online customer portal for advance slot reservation.")
    insert_bullet_before(sec_ch8, "Integrate live UPI/card payment gateway webhooks and automated SMS or email exit receipts.")
    insert_bullet_before(sec_ch8, "Deploy the application and database on a cloud server to support multi-branch parking administration.")

    # =========================================================================
    # REFERENCES (update between "REFERENCES" heading and next [SECT])
    # =========================================================================
    sec_ref = clear_chapter_body("REFERENCES", has_subtitle=False)
    refs = [
        "[1] R. Elmasri and S. B. Navathe, Fundamentals of Database Systems, 7th ed. Pearson, 2017.",
        "[2] R. Ramakrishnan and J. Gehrke, Database Management Systems, 3rd ed. McGraw-Hill, 2014.",
        "[3] A. Silberschatz, H. F. Korth, and S. Sudarshan, Database System Concepts, 7th ed. McGraw-Hill, 2019.",
        "[4] Oracle Corporation, “MySQL 8.0 Reference Manual.” [Online]. Available: https://dev.mysql.com/doc/",
        "[5] Oracle Corporation, “MySQL Connector/Python Developer Guide.” [Online]. Available: https://dev.mysql.com/doc/connector-python/en/",
        "[6] Python Software Foundation, “http.server — HTTP servers (Python 3 Documentation).” [Online]. Available: https://docs.python.org/3/library/http.server.html",
        "[7] United Nations, “Goal 9: Build resilient infrastructure, promote inclusive and sustainable industrialization and foster innovation.” [Online]. Available: https://sdgs.un.org/goals/goal9",
    ]
    for r_txt in refs:
        insert_para_before(
            sec_ref, text=r_txt, size_pt=12,
            align=WD_ALIGN_PARAGRAPH.JUSTIFY, line_spacing=1.5, space_after=4
        )

    # Save output DOCX
    doc.save(OUTPUT_DOCX)
    print(f"Saved report to {OUTPUT_DOCX}")


if __name__ == "__main__":
    build_report()
