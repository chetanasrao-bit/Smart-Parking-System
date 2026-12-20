"""
Generate clean academic diagrams (editable .svg + .drawio sources and crisp .png exports)
for the Smart Parking Management System BMSIT&M DBMS Mini Project Report.

Diagrams generated:
  1. fig_3_1_system_architecture
  2. fig_3_2_admin_module
  3. fig_3_3_user_gate_module
  4. fig_3_4_dfd_level_0
  5. fig_4_1_er_diagram_chen
  6. fig_4_2_relational_schema
"""

import html
import math
import os
import subprocess
import xml.etree.ElementTree as ET
from PIL import Image

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.join(BASE_DIR, "sources")
PNG_DIR = BASE_DIR
CHROME_PATH = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

os.makedirs(SRC_DIR, exist_ok=True)


def esc(text):
    return html.escape(str(text), quote=True)


# ---------------------------------------------------------------------------
# Lightweight SVG Builder + Companion Draw.io XML Exporter
# ---------------------------------------------------------------------------
class DiagramCanvas:
    def __init__(self, width, height, title=""):
        self.width = width
        self.height = height
        self.title = title
        self.svg_items = []
        self.mx_cells = []
        self._id_counter = 2

    def next_id(self):
        self._id_counter += 1
        return str(self._id_counter)

    def add_rect(self, x, y, w, h, label="", fill="#ffffff", stroke="#1e293b",
                 stroke_width=2, rx=0, font_size=14, bold=False, text_color="#0f172a",
                 sublabel="", double=False):
        weight = "700" if bold else "500"
        rx_attr = f' rx="{rx}" ry="{rx}"' if rx else ""
        self.svg_items.append(
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}"{rx_attr} '
            f'fill="{fill}" stroke="{stroke}" stroke-width="{stroke_width}" />'
        )
        if double:
            self.svg_items.append(
                f'<rect x="{x+5}" y="{y+5}" width="{w-10}" height="{h-10}"{rx_attr} '
                f'fill="none" stroke="{stroke}" stroke-width="1.5" />'
            )
        if label:
            lines = label.split("\n")
            cy = y + h / 2 - ((len(lines) - 1) * (font_size + 3)) / 2
            if sublabel:
                cy -= 8
            for idx, line in enumerate(lines):
                ly = cy + idx * (font_size + 3)
                self.svg_items.append(
                    f'<text x="{x + w/2}" y="{ly}" text-anchor="middle" dominant-baseline="central" '
                    f'font-family="Segoe UI, Arial, sans-serif" font-size="{font_size}" '
                    f'font-weight="{weight}" fill="{text_color}">{esc(line)}</text>'
                )
            if sublabel:
                self.svg_items.append(
                    f'<text x="{x + w/2}" y="{y + h/2 + 12}" text-anchor="middle" dominant-baseline="central" '
                    f'font-family="Segoe UI, Arial, sans-serif" font-size="{max(11, font_size-2)}" '
                    f'fill="#475569">{esc(sublabel)}</text>'
                )

        # Draw.io cell
        cid = self.next_id()
        style = f"rounded={'1' if rx else '0'};whiteSpace=wrap;html=1;fillColor={fill};strokeColor={stroke};fontColor={text_color};fontSize={font_size};"
        if bold:
            style += "fontStyle=1;"
        val = label + (f"\n{sublabel}" if sublabel else "")
        self.mx_cells.append((cid, val, style, x, y, w, h, None, None))
        return cid

    def add_ellipse(self, cx, cy, rx, ry, label, fill="#f8fafc", stroke="#334155",
                    stroke_width=1.6, font_size=12, underline=False, dashed=False,
                    double=False):
        dash_attr = ' stroke-dasharray="5,3"' if dashed else ""
        self.svg_items.append(
            f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="{stroke_width}"{dash_attr} />'
        )
        if double:
            self.svg_items.append(
                f'<ellipse cx="{cx}" cy="{cy}" rx="{rx-4}" ry="{ry-4}" '
                f'fill="none" stroke="{stroke}" stroke-width="1.2" />'
            )
        weight = "700" if underline else "500"
        deco = ' text-decoration="underline"' if underline else ""
        self.svg_items.append(
            f'<text x="{cx}" y="{cy}" text-anchor="middle" dominant-baseline="central" '
            f'font-family="Segoe UI, Arial, sans-serif" font-size="{font_size}" '
            f'font-weight="{weight}"{deco} fill="#0f172a">{esc(label)}</text>'
        )
        cid = self.next_id()
        val = f"<u><b>{esc(label)}</b></u>" if underline else esc(label)
        style = f"ellipse;whiteSpace=wrap;html=1;fillColor={fill};strokeColor={stroke};fontSize={font_size};"
        if dashed:
            style += "dashed=1;"
        self.mx_cells.append((cid, val, style, cx - rx, cy - ry, rx * 2, ry * 2, None, None))
        return cid

    def add_diamond(self, cx, cy, w, h, label, fill="#eff6ff", stroke="#1d4ed8", font_size=13):
        pts = f"{cx},{cy - h/2} {cx + w/2},{cy} {cx},{cy + h/2} {cx - w/2},{cy}"
        self.svg_items.append(
            f'<polygon points="{pts}" fill="{fill}" stroke="{stroke}" stroke-width="2" />'
        )
        self.svg_items.append(
            f'<text x="{cx}" y="{cy}" text-anchor="middle" dominant-baseline="central" '
            f'font-family="Segoe UI, Arial, sans-serif" font-size="{font_size}" '
            f'font-weight="700" fill="#1e3a8a">{esc(label)}</text>'
        )
        cid = self.next_id()
        style = f"rhombus;whiteSpace=wrap;html=1;fillColor={fill};strokeColor={stroke};fontColor=#1e3a8a;fontStyle=1;fontSize={font_size};"
        self.mx_cells.append((cid, label, style, cx - w / 2, cy - h / 2, w, h, None, None))
        return cid

    def add_circle(self, cx, cy, r, label, fill="#eff6ff", stroke="#1d4ed8", font_size=14):
        self.svg_items.append(
            f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width="2.5" />'
        )
        lines = label.split("\n")
        start_y = cy - ((len(lines) - 1) * (font_size + 4)) / 2
        for i, line in enumerate(lines):
            self.svg_items.append(
                f'<text x="{cx}" y="{start_y + i * (font_size + 4)}" text-anchor="middle" '
                f'dominant-baseline="central" font-family="Segoe UI, Arial, sans-serif" '
                f'font-size="{font_size}" font-weight="700" fill="#0f172a">{esc(line)}</text>'
            )
        cid = self.next_id()
        style = f"ellipse;whiteSpace=wrap;html=1;aspect=fixed;fillColor={fill};strokeColor={stroke};fontStyle=1;fontSize={font_size};"
        self.mx_cells.append((cid, label, style, cx - r, cy - r, r * 2, r * 2, None, None))
        return cid

    def add_line(self, x1, y1, x2, y2, stroke="#334155", stroke_width=1.6,
                 arrow_end=False, arrow_both=False, dashed=False, label="",
                 label_offset=(0, -8), double=False, src_id=None, tgt_id=None):
        attrs = f'stroke="{stroke}" stroke-width="{stroke_width}"'
        if dashed:
            attrs += ' stroke-dasharray="6,4"'
        if arrow_end:
            attrs += ' marker-end="url(#arrow)"'
        if arrow_both:
            attrs += ' marker-start="url(#arrow-start)" marker-end="url(#arrow)"'
        if double:
            dx, dy = x2 - x1, y2 - y1
            L = math.hypot(dx, dy) or 1
            nx, ny = -dy / L * 2.5, dx / L * 2.5
            self.svg_items.append(f'<line x1="{x1+nx}" y1="{y1+ny}" x2="{x2+nx}" y2="{y2+ny}" stroke="{stroke}" stroke-width="1.3" />')
            self.svg_items.append(f'<line x1="{x1-nx}" y1="{y1-ny}" x2="{x2-nx}" y2="{y2-ny}" stroke="{stroke}" stroke-width="1.3" />')
        else:
            self.svg_items.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" {attrs} />')

        if label:
            mx = (x1 + x2) / 2 + label_offset[0]
            my = (y1 + y2) / 2 + label_offset[1]
            # Background pill for readability
            bw = max(24, len(label) * 7 + 10)
            self.svg_items.append(
                f'<rect x="{mx - bw/2}" y="{my - 9}" width="{bw}" height="18" rx="4" fill="#ffffff" fill-opacity="0.9" />'
            )
            self.svg_items.append(
                f'<text x="{mx}" y="{my}" text-anchor="middle" dominant-baseline="central" '
                f'font-family="Segoe UI, Arial, sans-serif" font-size="11.5" font-weight="600" '
                f'fill="#1e293b">{esc(label)}</text>'
            )

        if src_id and tgt_id:
            cid = self.next_id()
            style = f"endArrow={'classic' if (arrow_end or arrow_both) else 'none'};startArrow={'classic' if arrow_both else 'none'};html=1;strokeColor={stroke};"
            if dashed:
                style += "dashed=1;"
            self.mx_cells.append((cid, label, style, 0, 0, 0, 0, src_id, tgt_id))

    def add_polyline(self, points, stroke="#334155", stroke_width=1.8, arrow_end=True, dashed=False, label="", label_pos=None):
        pts_str = " ".join(f"{x},{y}" for x, y in points)
        attrs = f'fill="none" stroke="{stroke}" stroke-width="{stroke_width}"'
        if dashed:
            attrs += ' stroke-dasharray="6,4"'
        if arrow_end:
            attrs += ' marker-end="url(#arrow)"'
        self.svg_items.append(f'<polyline points="{pts_str}" {attrs} />')
        if label and label_pos:
            lx, ly = label_pos
            bw = max(30, len(label) * 7 + 10)
            self.svg_items.append(
                f'<rect x="{lx - bw/2}" y="{ly - 9}" width="{bw}" height="18" rx="4" fill="#ffffff" fill-opacity="0.92" />'
            )
            self.svg_items.append(
                f'<text x="{lx}" y="{ly}" text-anchor="middle" dominant-baseline="central" '
                f'font-family="Segoe UI, Arial, sans-serif" font-size="11" font-weight="600" '
                f'fill="#1e293b">{esc(label)}</text>'
            )

    def add_text(self, x, y, text, font_size=13, bold=False, color="#0f172a", anchor="middle"):
        weight = "700" if bold else "500"
        self.svg_items.append(
            f'<text x="{x}" y="{y}" text-anchor="{anchor}" dominant-baseline="central" '
            f'font-family="Segoe UI, Arial, sans-serif" font-size="{font_size}" '
            f'font-weight="{weight}" fill="{color}">{esc(text)}</text>'
        )

    def add_raw(self, svg_snippet):
        self.svg_items.append(svg_snippet)

    def to_svg(self):
        return f'''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="{self.width}" height="{self.height}" viewBox="0 0 {self.width} {self.height}">
  <defs>
    <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#334155" />
    </marker>
    <marker id="arrow-start" viewBox="0 0 10 10" refX="1" refY="5" markerWidth="7" markerHeight="7" orient="auto">
      <path d="M 10 1 L 0 5 L 10 9 z" fill="#334155" />
    </marker>
  </defs>
  <rect x="0" y="0" width="{self.width}" height="{self.height}" fill="#ffffff" />
  {''.join(self.svg_items)}
</svg>'''

    def to_drawio(self):
        mxfile = ET.Element("mxfile", host="app.diagrams.net")
        diagram = ET.SubElement(mxfile, "diagram", name=self.title or "Diagram")
        model = ET.SubElement(diagram, "mxGraphModel", dx="1000", dy="1000", grid="1", gridSize="10",
                              guides="1", tooltips="1", connect="1", arrows="1", fold="1", page="1",
                              pageScale="1", pageWidth=str(self.width), pageHeight=str(self.height))
        root = ET.SubElement(model, "root")
        ET.SubElement(root, "mxCell", id="0")
        ET.SubElement(root, "mxCell", id="1", parent="0")
        for cid, val, style, x, y, w, h, src, tgt in self.mx_cells:
            if src and tgt:
                cell = ET.SubElement(root, "mxCell", id=cid, value=val, style=style, edge="1", parent="1", source=src, target=tgt)
                ET.SubElement(cell, "mxGeometry", relative="1", **{"as": "geometry"})
            else:
                cell = ET.SubElement(root, "mxCell", id=cid, value=val, style=style, vertex="1", parent="1")
                ET.SubElement(cell, "mxGeometry", x=str(int(x)), y=str(int(y)), width=str(int(w)), height=str(int(h)), **{"as": "geometry"})
        return ET.tostring(mxfile, encoding="unicode")

    def export(self, basename):
        svg_path = os.path.join(SRC_DIR, f"{basename}.svg")
        drawio_path = os.path.join(SRC_DIR, f"{basename}.drawio")
        png_path = os.path.join(PNG_DIR, f"{basename}.png")

        with open(svg_path, "w", encoding="utf-8") as f:
            f.write(self.to_svg())
        with open(drawio_path, "w", encoding="utf-8") as f:
            f.write(self.to_drawio())

        # Render SVG via headless Chrome at 2x scale for crisp publication PNG
        html_tmp = os.path.join(SRC_DIR, f"_{basename}_tmp.html")
        with open(html_tmp, "w", encoding="utf-8") as f:
            f.write(f"""<!DOCTYPE html>
<html><body style="margin:0;padding:0;background:#fff;">
<img src="{basename}.svg" style="display:block;width:{self.width}px;height:{self.height}px;" />
</body></html>""")

        file_url = "file:///" + html_tmp.replace("\\", "/")
        cmd = [
            CHROME_PATH,
            "--headless=new",
            "--disable-gpu",
            "--hide-scrollbars",
            "--force-device-scale-factor=2",
            f"--window-size={self.width},{self.height}",
            f"--screenshot={png_path}",
            file_url,
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        os.remove(html_tmp)

        # Ensure exact clean white background and trim nothing unwanted
        img = Image.open(png_path)
        print(f"Generated {basename}.png ({img.size[0]}x{img.size[1]}) + SVG + draw.io")


# ---------------------------------------------------------------------------
# 1. Fig 3.1: Three-Tier System Architecture
# ---------------------------------------------------------------------------
def build_system_architecture():
    d = DiagramCanvas(1120, 640, "Fig 3.1 System Architecture")
    d.add_text(560, 28, "Three-Tier System Architecture — Smart Parking Management System", font_size=18, bold=True)

    # Tier 1: Presentation
    d.add_rect(45, 70, 290, 515, fill="#f8fafc", stroke="#0284c7", stroke_width=2, rx=10)
    d.add_text(190, 98, "TIER 1: PRESENTATION LAYER", font_size=14, bold=True, color="#0369a1")
    t1_a = d.add_rect(70, 130, 240, 105, "Web Dashboard\n(dashboard.html)", fill="#e0f2fe", stroke="#0284c7", rx=8, bold=True, sublabel="HTML5, CSS3, Vanilla JS")
    t1_b = d.add_rect(70, 265, 240, 105, "Vehicle CRUD & Gate UI\nLive Slot Grid & Reports", fill="#ffffff", stroke="#38bdf8", rx=8, sublabel="Fetch JSON API Client")
    t1_c = d.add_rect(70, 405, 240, 105, "Admin / Demo CLI\n(cli.py)", fill="#e0f2fe", stroke="#0284c7", rx=8, bold=True, sublabel="Interactive & Subcommands")

    # Tier 2: Application
    d.add_rect(415, 70, 290, 515, fill="#f8fafc", stroke="#2563eb", stroke_width=2, rx=10)
    d.add_text(560, 98, "TIER 2: APPLICATION LAYER", font_size=14, bold=True, color="#1d4ed8")
    t2_a = d.add_rect(440, 130, 240, 105, "Python HTTP Server\n(web_app.py)", fill="#dbeafe", stroke="#2563eb", rx=8, bold=True, sublabel="ThreadingHTTPServer (Port 8080)")
    t2_b = d.add_rect(440, 265, 240, 105, "JSON API & Validation\n/api/register, /api/park,\n/api/exit, /api/vehicles/*", fill="#ffffff", stroke="#60a5fa", rx=8)
    t2_c = d.add_rect(440, 405, 240, 105, "MySQL DB Connector\n(mysql-connector-python)", fill="#dbeafe", stroke="#2563eb", rx=8, bold=True, sublabel="Parameterized SQL & Transactions")

    # Tier 3: Data
    d.add_rect(785, 70, 290, 515, fill="#f8fafc", stroke="#059669", stroke_width=2, rx=10)
    d.add_text(930, 98, "TIER 3: DATA LAYER (MySQL 8)", font_size=14, bold=True, color="#047857")
    t3_a = d.add_rect(810, 130, 240, 105, "3NF Relational Tables\n(smart_parking_db)", fill="#d1fae5", stroke="#059669", rx=8, bold=True, sublabel="7 InnoDB Tables + Indexes")
    t3_b = d.add_rect(810, 265, 240, 105, "Stored Logic & Locks\nProcedures, Function, Triggers\nFOR UPDATE SKIP LOCKED", fill="#ffffff", stroke="#34d399", rx=8)
    t3_c = d.add_rect(810, 405, 240, 105, "Reporting Views\nv_vacant_slots,\nv_current_occupancy,\nv_daily_revenue", fill="#d1fae5", stroke="#059669", rx=8)

    d.add_line(310, 182, 440, 182, arrow_both=True, label="HTTP / JSON", label_offset=(0, -14), src_id=t1_a, tgt_id=t2_a)
    d.add_line(310, 317, 440, 317, arrow_both=True, label="CRUD Requests", label_offset=(0, -14), src_id=t1_b, tgt_id=t2_b)
    d.add_line(680, 317, 810, 317, arrow_both=True, label="SQL / CALL", label_offset=(0, -14), src_id=t2_b, tgt_id=t3_b)
    d.add_line(680, 457, 810, 457, arrow_both=True, label="TCP 3306", label_offset=(0, -14), src_id=t2_c, tgt_id=t3_c)
    # Clean orthogonal route for CLI direct SQL connection along bottom
    d.add_polyline([(190, 510), (190, 555), (930, 555), (930, 510)], stroke="#334155", dashed=True, arrow_end=True,
                   label="CLI Direct Connection (mysql-connector-python, TCP 3306)", label_pos=(560, 555))

    d.export("fig_3_1_system_architecture")


# ---------------------------------------------------------------------------
# 2. Fig 3.2: Admin / Operator Module Diagram
# ---------------------------------------------------------------------------
def build_admin_module():
    d = DiagramCanvas(1000, 560, "Fig 3.2 Admin / Operator Module")
    d.add_text(500, 28, "Operator / Admin Management Module", font_size=18, bold=True)

    root = d.add_rect(360, 70, 280, 70, "Parking Operator / Admin\n(Dashboard Control Center)", fill="#dbeafe", stroke="#1d4ed8", rx=10, bold=True)

    m1 = d.add_rect(40, 220, 210, 75, "Vehicle CRUD\nManagement", fill="#f0fdf4", stroke="#15803d", rx=8, bold=True)
    m2 = d.add_rect(280, 220, 210, 75, "Live Lot & Slot\nMonitoring", fill="#f0f9ff", stroke="#0369a1", rx=8, bold=True)
    m3 = d.add_rect(520, 220, 210, 75, "Payment & Dues\nSettlement", fill="#fefce8", stroke="#a16207", rx=8, bold=True)
    m4 = d.add_rect(760, 220, 200, 75, "SQL Analytics &\nReporting Views", fill="#faf5ff", stroke="#7e22ce", rx=8, bold=True)

    for target in (m1, m2, m3, m4):
        tx = {"2": 145, "3": 385, "4": 625, "5": 860}.get(target, 500)
    d.add_polyline([(500, 140), (500, 180), (145, 180), (145, 220)])
    d.add_polyline([(500, 140), (500, 180), (385, 180), (385, 220)])
    d.add_polyline([(500, 140), (500, 180), (625, 180), (625, 220)])
    d.add_polyline([(500, 140), (500, 180), (860, 180), (860, 220)])

    # Sub-functions
    s1 = d.add_rect(40, 345, 210, 160, "Register Vehicle (Create)\nSearch & Filter (Read)\nEdit Vehicle/Owner (Update)\nDelete if No History (FK Safe)", fill="#ffffff", stroke="#86efac", rx=8, font_size=12.5)
    s2 = d.add_rect(280, 345, 210, 160, "View 3 Parking Lots (60 Slots)\nTrack Vacant / Occupied /\nReserved / Maintenance\nClick Occupied Slot to Exit", fill="#ffffff", stroke="#7dd3fc", rx=8, font_size=12.5)
    s3 = d.add_rect(520, 345, 210, 160, "View Pending Invoices\nSettle Pending Payment\nTrack Revenue by Method\n(UPI, Card, Cash)", fill="#ffffff", stroke="#fde047", rx=8, font_size=12.5)
    s4 = d.add_rect(760, 345, 200, 160, "Peak Parking Hours (CTE)\nDaily Revenue (v_daily_revenue)\nOverstays (> 24 hrs)\nTop 5 Frequent Parkers", fill="#ffffff", stroke="#d8b4fe", rx=8, font_size=12.5)

    d.add_line(145, 295, 145, 345, arrow_end=True, src_id=m1, tgt_id=s1)
    d.add_line(385, 295, 385, 345, arrow_end=True, src_id=m2, tgt_id=s2)
    d.add_line(625, 295, 625, 345, arrow_end=True, src_id=m3, tgt_id=s3)
    d.add_line(860, 295, 860, 345, arrow_end=True, src_id=m4, tgt_id=s4)

    d.export("fig_3_2_admin_module")


# ---------------------------------------------------------------------------
# 3. Fig 3.3: User / Gate Operations Module Diagram
# ---------------------------------------------------------------------------
def build_user_module():
    d = DiagramCanvas(1000, 540, "Fig 3.3 User / Gate Operations Module")
    d.add_text(500, 28, "Gate Operations & Vehicle Owner Workflow Module", font_size=18, bold=True)

    root = d.add_rect(350, 68, 300, 70, "Gate Entry / Exit & Owner Module\n(Web Gate Tabs & CLI)", fill="#e0f2fe", stroke="#0284c7", rx=10, bold=True)

    g1 = d.add_rect(60, 205, 260, 75, "1. Owner & Vehicle\nRegistration", fill="#f0fdf4", stroke="#16a34a", rx=8, bold=True)
    g2 = d.add_rect(370, 205, 260, 75, "2. Vehicle Entry &\nAuto Slot Allocation", fill="#fefce8", stroke="#ca8a04", rx=8, bold=True)
    g3 = d.add_rect(680, 205, 260, 75, "3. Vehicle Exit, Fee\nCalculation & Receipt", fill="#eff6ff", stroke="#2563eb", rx=8, bold=True)

    d.add_polyline([(500, 138), (500, 172), (190, 172), (190, 205)])
    d.add_line(500, 138, 500, 205, arrow_end=True)
    d.add_polyline([(500, 138), (500, 172), (810, 172), (810, 205)])

    d1 = d.add_rect(60, 325, 260, 165, "CALL register_vehicle(...)\n- Reuses owner by phone\n- Rejects duplicate reg_number\n- Stores vehicle type & specs", fill="#ffffff", stroke="#86efac", rx=8, font_size=12.5)
    d2 = d.add_rect(370, 325, 260, 165, "CALL park_vehicle(reg_number)\n- Checks no active session\n- Locks 1 Vacant matching slot\n  (FOR UPDATE SKIP LOCKED)\n- Trigger marks slot Occupied", fill="#ffffff", stroke="#fde047", rx=8, font_size=12.5)
    d3 = d.add_rect(680, 325, 260, 165, "CALL exit_vehicle(reg, method)\n- Computes duration & fee via\n  calculate_fee() (15m grace,\n  24h daily cap)\n- Records Payment, frees slot", fill="#ffffff", stroke="#93c5fd", rx=8, font_size=12.5)

    d.add_line(190, 280, 190, 325, arrow_end=True, src_id=g1, tgt_id=d1)
    d.add_line(500, 280, 500, 325, arrow_end=True, src_id=g2, tgt_id=d2)
    d.add_line(810, 280, 810, 325, arrow_end=True, src_id=g3, tgt_id=d3)

    d.export("fig_3_3_user_gate_module")


# ---------------------------------------------------------------------------
# 4. Fig 3.4: Level-0 Data Flow Diagram (Context Diagram)
# ---------------------------------------------------------------------------
def build_dfd_level0():
    d = DiagramCanvas(1080, 540, "Fig 3.4 Level-0 Data Flow Diagram")
    d.add_text(540, 28, "Level-0 Data Flow Diagram (Context Diagram)", font_size=18, bold=True)

    e1 = d.add_rect(50, 195, 220, 120, "Vehicle Owner /\nDriver", fill="#f8fafc", stroke="#1e293b", rx=0, bold=True, sublabel="External Entity")
    proc = d.add_circle(540, 255, 115, "0.0\nSmart Parking\nManagement\nSystem", fill="#dbeafe", stroke="#1d4ed8", font_size=15)
    e2 = d.add_rect(810, 195, 220, 120, "Parking Operator /\nAdmin", fill="#f8fafc", stroke="#1e293b", rx=0, bold=True, sublabel="External Entity")
    ds = d.add_rect(400, 435, 280, 60, "D1: MySQL Database (smart_parking_db)", fill="#ecfdf5", stroke="#047857", rx=4, bold=True, font_size=13)

    # Owner <-> Process
    d.add_line(270, 225, 428, 225, arrow_end=True, label="Registration & Entry/Exit Info", label_offset=(0, -14), src_id=e1, tgt_id=proc)
    d.add_line(428, 285, 270, 285, arrow_end=True, label="Slot Ticket & Fee Receipt", label_offset=(0, 16), src_id=proc, tgt_id=e1)

    # Operator <-> Process
    d.add_line(810, 225, 652, 225, arrow_end=True, label="CRUD Edits & Payment Settlement", label_offset=(0, -14), src_id=e2, tgt_id=proc)
    d.add_line(652, 285, 810, 285, arrow_end=True, label="Live Slot Map & Analytics Reports", label_offset=(0, 16), src_id=proc, tgt_id=e2)

    # Process <-> Data Store
    d.add_line(510, 368, 510, 435, arrow_end=True, label="Write / Update", label_offset=(-55, 0), src_id=proc, tgt_id=ds)
    d.add_line(570, 435, 570, 368, arrow_end=True, label="Query / Views", label_offset=(55, 0), src_id=ds, tgt_id=proc)

    d.export("fig_3_4_dfd_level_0")


# ---------------------------------------------------------------------------
# 5. Fig 4.1: Entity Relationship Diagram (Standard Chen Notation)
# ---------------------------------------------------------------------------
def build_er_diagram_chen():
    d = DiagramCanvas(1560, 1080, "Fig 4.1 Entity Relationship Diagram (Chen Notation)")
    d.add_text(780, 28, "Entity Relationship Diagram (Standard Chen Notation)", font_size=20, bold=True)

    # Entities (Rectangles)
    ent_owner = d.add_rect(220, 210, 170, 58, "OWNER", fill="#dbeafe", stroke="#1d4ed8", bold=True, font_size=15)
    ent_rate = d.add_rect(1160, 210, 170, 58, "RATE", fill="#dbeafe", stroke="#1d4ed8", bold=True, font_size=15)
    ent_vehicle = d.add_rect(695, 210, 170, 58, "VEHICLE", fill="#dbeafe", stroke="#1d4ed8", bold=True, font_size=15)
    ent_record = d.add_rect(695, 520, 185, 58, "PARKING_RECORD", fill="#dbeafe", stroke="#1d4ed8", bold=True, font_size=14.5)
    ent_slot = d.add_rect(220, 520, 170, 58, "PARKING_SLOT", fill="#dbeafe", stroke="#1d4ed8", bold=True, font_size=14.5)
    ent_lot = d.add_rect(220, 820, 170, 58, "PARKING_LOT", fill="#dbeafe", stroke="#1d4ed8", bold=True, font_size=14.5)
    ent_payment = d.add_rect(1160, 520, 170, 58, "PAYMENT", fill="#dbeafe", stroke="#1d4ed8", bold=True, font_size=15)

    # Helper to attach attributes cleanly around an entity
    def attach_attrs(ex, ey, ew, eh, attrs):
        ecx, ecy = ex + ew / 2, ey + eh / 2
        for label, ax, ay, is_pk, is_dashed in attrs:
            rx = max(56, len(label) * 4.3 + 16)
            ry = 20
            # Edge intersection approx from center of entity to center of ellipse
            dx, dy = ax - ecx, ay - ecy
            sx = ecx + max(-ew / 2, min(ew / 2, dx * 0.35))
            sy = ecy + max(-eh / 2, min(eh / 2, dy * 0.35))
            d.add_line(sx, sy, ax, ay, stroke="#64748b", stroke_width=1.3)
            d.add_ellipse(ax, ay, rx, ry, label, underline=is_pk, dashed=is_dashed,
                          fill="#fef9c3" if is_pk else "#f8fafc",
                          stroke="#ca8a04" if is_pk else "#475569")

    # OWNER attributes
    attach_attrs(220, 210, 170, 58, [
        ("owner_id", 110, 110, True, False),
        ("name", 240, 100, False, False),
        ("phone", 380, 115, False, False),
        ("email", 85, 200, False, False),
        ("address", 85, 275, False, False),
        ("created_at", 205, 330, False, False),
    ])

    # VEHICLE attributes
    attach_attrs(695, 210, 170, 58, [
        ("vehicle_id", 605, 100, True, False),
        ("reg_number", 740, 92, False, False),
        ("vehicle_type", 885, 100, False, False),
        ("make", 585, 165, False, False),
        ("model", 940, 165, False, False),
        ("color", 595, 320, False, False),
        ("created_at", 930, 320, False, False),
    ])

    # RATE attributes
    attach_attrs(1160, 210, 170, 58, [
        ("rate_id", 1150, 105, True, False),
        ("vehicle_type", 1320, 105, False, False),
        ("first_hour_rate", 1440, 185, False, False),
        ("extra_hour_rate", 1440, 255, False, False),
        ("daily_cap", 1380, 325, False, False),
    ])

    # PARKING_SLOT attributes
    attach_attrs(220, 520, 170, 58, [
        ("slot_id", 90, 440, True, False),
        ("slot_number", 240, 435, False, False),
        ("slot_type", 85, 525, False, False),
        ("status", 95, 610, False, False),
    ])

    # PARKING_LOT attributes
    attach_attrs(220, 820, 170, 58, [
        ("lot_id", 95, 765, True, False),
        ("lot_name", 95, 850, False, False),
        ("location", 140, 945, False, False),
        ("total_capacity", 340, 945, False, False),
    ])

    # PARKING_RECORD attributes
    attach_attrs(695, 520, 185, 58, [
        ("record_id", 605, 650, True, False),
        ("entry_time", 740, 665, False, False),
        ("exit_time", 885, 655, False, False),
        ("duration_minutes", 645, 745, False, True),
        ("fee", 830, 745, False, True),
    ])

    # PAYMENT attributes
    attach_attrs(1160, 520, 170, 58, [
        ("payment_id", 1170, 645, True, False),
        ("amount", 1340, 645, False, False),
        ("payment_method", 1440, 560, False, False),
        ("payment_time", 1435, 480, False, False),
        ("payment_status", 1255, 435, False, False),
    ])

    # Relationships (Diamonds)
    rel_owns = d.add_diamond(535, 239, 110, 58, "owns")
    d.add_line(390, 239, 480, 239, label="1", label_offset=(0, -13), src_id=ent_owner, tgt_id=rel_owns)
    d.add_line(590, 239, 695, 239, label="N", label_offset=(0, -13), src_id=rel_owns, tgt_id=ent_vehicle)

    rel_prices = d.add_diamond(1015, 239, 110, 58, "prices")
    d.add_line(1160, 239, 1070, 239, label="1", label_offset=(0, -13), src_id=ent_rate, tgt_id=rel_prices)
    d.add_line(960, 239, 865, 239, label="N", label_offset=(0, -13), src_id=rel_prices, tgt_id=ent_vehicle)

    rel_logs = d.add_diamond(785, 390, 110, 58, "logs")
    d.add_line(785, 268, 785, 361, label="1", label_offset=(-14, 0), src_id=ent_vehicle, tgt_id=rel_logs)
    d.add_line(785, 419, 785, 520, label="N", label_offset=(-14, 0), src_id=rel_logs, tgt_id=ent_record)

    rel_hosts = d.add_diamond(535, 549, 110, 58, "hosts")
    d.add_line(390, 549, 480, 549, label="1", label_offset=(0, -13), src_id=ent_slot, tgt_id=rel_hosts)
    d.add_line(590, 549, 695, 549, label="N", label_offset=(0, -13), src_id=rel_hosts, tgt_id=ent_record)

    rel_contains = d.add_diamond(305, 695, 120, 58, "contains")
    d.add_line(305, 820, 305, 724, label="1", label_offset=(-14, 0), src_id=ent_lot, tgt_id=rel_contains)
    d.add_line(305, 666, 305, 578, label="N", label_offset=(-14, 0), src_id=rel_contains, tgt_id=ent_slot)

    rel_settles = d.add_diamond(1020, 549, 110, 58, "settles")
    d.add_line(880, 549, 965, 549, label="1", label_offset=(0, -13), src_id=ent_record, tgt_id=rel_settles)
    d.add_line(1075, 549, 1160, 549, label="1", label_offset=(0, -13), src_id=rel_settles, tgt_id=ent_payment)

    # Legend box
    d.add_rect(540, 860, 880, 145, fill="#f8fafc", stroke="#94a3b8", rx=8)
    d.add_text(565, 885, "Chen Notation Legend:", font_size=13, bold=True, anchor="west")
    d.add_text(565, 912, "• Rectangles: Strong Entities (7 tables)    • Diamonds: Relationships with 1:1 and 1:N Cardinalities", font_size=12.5, anchor="west")
    d.add_text(565, 938, "• Solid Ellipses: Stored Attributes (Underlined = Primary Key)    • Dashed Ellipses: Derived/Snapshot Attributes at Exit", font_size=12.5, anchor="west")
    d.add_text(565, 964, "• Note: Schema also stores active_vehicle_id and active_slot_id (STORED generated columns) on PARKING_RECORD", font_size=12.5, anchor="west")
    d.add_text(565, 986, "  to enforce single active session per vehicle and per slot at the database level.", font_size=12.5, anchor="west")

    d.export("fig_4_1_er_diagram_chen")


# ---------------------------------------------------------------------------
# 6. Fig 4.2: Relational Schema Diagram (All 7 Tables, PKs, FKs, Arrows)
# ---------------------------------------------------------------------------
def build_relational_schema():
    d = DiagramCanvas(1500, 840, "Fig 4.2 Relational Schema Diagram")
    d.add_text(750, 28, "Relational Schema Diagram — smart_parking_db (7 Normalized 3NF Tables)", font_size=19, bold=True)

    tables = {}

    def draw_table(name, x, y, w, cols):
        row_h = 25
        hdr_h = 34
        total_h = hdr_h + len(cols) * row_h + 6
        d.add_rect(x, y, w, total_h, fill="#ffffff", stroke="#1e293b", stroke_width=2, rx=6)
        d.add_rect(x, y, w, hdr_h, label=name, fill="#1e3a8a", stroke="#1e293b", stroke_width=2,
                   font_size=14, bold=True, text_color="#ffffff")
        col_centers = {}
        for idx, (cname, ctype, badge) in enumerate(cols):
            ry = y + hdr_h + idx * row_h
            if idx % 2 == 1:
                d.add_raw(f'<rect x="{x+2}" y="{ry}" width="{w-4}" height="{row_h}" fill="#f8fafc" />')
            is_pk = "PK" in badge
            badge_color = "#b45309" if is_pk else ("#1d4ed8" if "FK" in badge else "#475569")
            if badge:
                d.add_raw(
                    f'<text x="{x+10}" y="{ry + row_h/2}" dominant-baseline="central" '
                    f'font-family="Consolas, monospace" font-size="11.5" font-weight="700" '
                    f'fill="{badge_color}">[{esc(badge)}]</text>'
                )
            deco = ' text-decoration="underline"' if is_pk else ""
            weight = "700" if is_pk else "500"
            d.add_raw(
                f'<text x="{x+64}" y="{ry + row_h/2}" dominant-baseline="central" '
                f'font-family="Consolas, monospace" font-size="12" font-weight="{weight}"{deco} '
                f'fill="#0f172a">{esc(cname)}</text>'
            )
            d.add_raw(
                f'<text x="{x+w-10}" y="{ry + row_h/2}" text-anchor="end" dominant-baseline="central" '
                f'font-family="Segoe UI, Arial, sans-serif" font-size="11" fill="#64748b">{esc(ctype)}</text>'
            )
            col_centers[cname] = (x, x + w, ry + row_h / 2)
        tables[name] = col_centers

    draw_table("owner", 95, 80, 315, [
        ("owner_id", "INT AI", "PK"),
        ("name", "VARCHAR(100)", "NN"),
        ("phone", "VARCHAR(20)", "UQ"),
        ("email", "VARCHAR(120)", "UQ"),
        ("address", "VARCHAR(255)", ""),
        ("created_at", "DATETIME", "NN"),
    ])

    draw_table("vehicle", 545, 80, 360, [
        ("vehicle_id", "INT AI", "PK"),
        ("owner_id", "INT", "FK"),
        ("reg_number", "VARCHAR(20)", "UQ"),
        ("vehicle_type", "ENUM(4)", "NN"),
        ("make", "VARCHAR(50)", ""),
        ("model", "VARCHAR(50)", ""),
        ("color", "VARCHAR(30)", ""),
        ("created_at", "DATETIME", "NN"),
    ])

    draw_table("rate", 1090, 80, 340, [
        ("rate_id", "INT AI", "PK"),
        ("vehicle_type", "ENUM(4)", "UQ"),
        ("first_hour_rate", "DECIMAL(8,2)", "NN"),
        ("extra_hour_rate", "DECIMAL(8,2)", "NN"),
        ("daily_cap", "DECIMAL(8,2)", "CHK"),
    ])

    draw_table("parking_lot", 95, 440, 315, [
        ("lot_id", "INT AI", "PK"),
        ("lot_name", "VARCHAR(100)", "UQ"),
        ("location", "VARCHAR(150)", "NN"),
        ("total_capacity", "INT", "CHK"),
    ])

    draw_table("parking_slot", 95, 610, 315, [
        ("slot_id", "INT AI", "PK"),
        ("lot_id", "INT", "FK"),
        ("slot_number", "VARCHAR(20)", "UQ*"),
        ("slot_type", "ENUM(4)", "NN"),
        ("status", "ENUM(4)", "NN"),
    ])

    draw_table("parking_record", 545, 420, 375, [
        ("record_id", "INT AI", "PK"),
        ("vehicle_id", "INT", "FK"),
        ("slot_id", "INT", "FK"),
        ("entry_time", "DATETIME", "NN"),
        ("exit_time", "DATETIME", "CHK"),
        ("duration_minutes", "INT", "CHK"),
        ("fee", "DECIMAL(10,2)", "CHK"),
        ("active_vehicle_id", "INT (GEN)", "UQ"),
        ("active_slot_id", "INT (GEN)", "UQ"),
    ])

    draw_table("payment", 1090, 470, 340, [
        ("payment_id", "INT AI", "PK"),
        ("record_id", "INT", "FK,UQ"),
        ("amount", "DECIMAL(10,2)", "CHK"),
        ("payment_method", "ENUM(3)", "NN"),
        ("payment_time", "DATETIME", ""),
        ("payment_status", "ENUM(2)", "NN"),
    ])

    # FK Arrows: FK -> PK (distinct channels so lines never collide)
    # 1. vehicle.owner_id -> owner.owner_id
    vx0, _, vy = tables["vehicle"]["owner_id"]
    _, ox1, oy = tables["owner"]["owner_id"]
    d.add_polyline([(vx0, vy), (465, vy), (465, oy), (ox1, oy)], stroke="#1d4ed8", label="fk_vehicle_owner", label_pos=(465, (vy + oy) / 2))

    # 2. vehicle.vehicle_type -.-> rate.vehicle_type (logical lookup)
    _, vx1, vty = tables["vehicle"]["vehicle_type"]
    rx0, _, rty = tables["rate"]["vehicle_type"]
    d.add_polyline([(vx1, vty), (995, vty), (995, rty), (rx0, rty)], stroke="#64748b", dashed=True, label="rate lookup", label_pos=(995, vty - 20))

    # 3. parking_slot.lot_id -> parking_lot.lot_id (plenty of left margin at x=50)
    sx0, _, sly = tables["parking_slot"]["lot_id"]
    lx0, _, ly = tables["parking_lot"]["lot_id"]
    d.add_polyline([(sx0, sly), (52, sly), (52, ly), (lx0, ly)], stroke="#1d4ed8", label="fk_slot_lot", label_pos=(52, (sly + ly) / 2))

    # 4. parking_record.vehicle_id -> vehicle.vehicle_id (channel x=495)
    prx0, _, prvy = tables["parking_record"]["vehicle_id"]
    vx0, _, vpy = tables["vehicle"]["vehicle_id"]
    d.add_polyline([(prx0, prvy), (495, prvy), (495, vpy), (vx0, vpy)], stroke="#1d4ed8", label="fk_record_vehicle", label_pos=(495, 345))

    # 5. parking_record.slot_id -> parking_slot.slot_id (channel x=465)
    prx0, _, prsy = tables["parking_record"]["slot_id"]
    _, sx1, spy = tables["parking_slot"]["slot_id"]
    d.add_polyline([(prx0, prsy), (465, prsy), (465, spy), (sx1, spy)], stroke="#1d4ed8", label="fk_record_slot", label_pos=(465, 585))

    # 6. payment.record_id -> parking_record.record_id (clean channel x=1005)
    px0, _, pry = tables["payment"]["record_id"]
    _, prx1, prpy = tables["parking_record"]["record_id"]
    d.add_polyline([(px0, pry), (1005, pry), (1005, prpy), (prx1, prpy)], stroke="#1d4ed8", label="fk_payment_record (1:1)", label_pos=(1005, (pry + prpy) / 2 + 24))

    # Footer note
    d.add_text(750, 795, "Solid Blue Arrows = Enforced Foreign Keys (ON DELETE RESTRICT)   |   Dashed Grey Arrow = Logical Rate Lookup (vehicle_type)   |   UQ* = Composite UNIQUE(lot_id, slot_number)", font_size=12, color="#475569")

    d.export("fig_4_2_relational_schema")


if __name__ == "__main__":
    build_system_architecture()
    build_admin_module()
    build_user_module()
    build_dfd_level0()
    build_er_diagram_chen()
    build_relational_schema()
