import logging
import re
from io import BytesIO
from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from xhtml2pdf import pisa

logger = logging.getLogger("Exporter")

def markdown_to_html(md_text: str) -> str:
    # A simple, custom markdown parser to convert the SRS markdown to styled HTML for PDF generation
    lines = md_text.split("\n")
    html_lines = []
    in_list = False
    in_table = False
    table_headers = []
    
    # CSS template with our custom palette and typography (Inter & Fraunces)
    # We use page-break-before rules for major sections
    html_header = """
    <html>
    <head>
    <style>
        @page {
            size: letter;
            margin: 1in;
        }
        body {
            font-family: 'Inter', Arial, sans-serif;
            font-size: 10pt;
            line-height: 1.6;
            color: #1F2421;
            background-color: #FFFFFF;
        }
        h1, h2, h3, h4 {
            font-family: 'Fraunces', Georgia, serif;
            color: #2D6A4F;
            margin-top: 18pt;
            margin-bottom: 8pt;
            font-weight: bold;
        }
        h1 {
            font-size: 20pt;
            border-bottom: 1px solid #E3E0DA;
            padding-bottom: 6pt;
            page-break-before: always;
        }
        h1.title-header {
            page-break-before: avoid;
            font-size: 26pt;
            text-align: center;
            margin-top: 100pt;
            margin-bottom: 20pt;
            border-bottom: none;
        }
        .subtitle {
            font-size: 14pt;
            color: #5C6660;
            text-align: center;
            margin-bottom: 200pt;
        }
        h2 { font-size: 15pt; }
        h3 { font-size: 12pt; }
        p { margin-bottom: 10pt; }
        ul, ol { margin-bottom: 10pt; padding-left: 20pt; }
        li { margin-bottom: 4pt; }
        table {
            width: 100%;
            border-collapse: collapse;
            margin-bottom: 15pt;
            margin-top: 10pt;
        }
        th, td {
            border: 1px solid #E3E0DA;
            padding: 8pt;
            text-align: left;
            font-size: 9.5pt;
        }
        th {
            background-color: #D8E8DE;
            color: #1F2421;
            font-weight: bold;
        }
        tr:nth-child(even) {
            background-color: #F7F5F2;
        }
        .page-break {
            page-break-before: always;
        }
    </style>
    </head>
    <body>
    """
    
    html_lines.append(html_header)
    
    # Title Page Trigger
    first_heading = True
    
    for line in lines:
        stripped = line.strip()
        
        # Table closing logic
        if in_table and not stripped.startswith("|"):
            html_lines.append("</tbody></table>")
            in_table = False
            
        # List closing logic
        if in_list and not (stripped.startswith("- ") or stripped.startswith("* ") or re.match(r"^\d+\.", stripped)):
            html_lines.append("</ul>")
            in_list = False
            
        # Parse Headings
        if stripped.startswith("# "):
            heading_text = stripped[2:]
            if first_heading:
                html_lines.append(f"<h1 class='title-header'>{heading_text}</h1>")
                html_lines.append("<div class='subtitle'>Software Requirements Specification</div>")
                html_lines.append("<div class='page-break'></div>")
                first_heading = False
            else:
                html_lines.append(f"<h1>{heading_text}</h1>")
        elif stripped.startswith("## "):
            html_lines.append(f"<h2>{stripped[3:]}</h2>")
        elif stripped.startswith("### "):
            html_lines.append(f"<h3>{stripped[4:]}</h3>")
            
        # Parse Lists
        elif stripped.startswith("- ") or stripped.startswith("* "):
            if not in_list:
                html_lines.append("<ul>")
                in_list = True
            html_lines.append(f"<li>{stripped[2:]}</li>")
        elif re.match(r"^\d+\.", stripped):
            if not in_list:
                html_lines.append("<ol>")
                in_list = True
            match = re.match(r"^\d+\.\s*(.*)", stripped)
            html_lines.append(f"<li>{match.group(1)}</li>")
            
        # Parse Tables
        elif stripped.startswith("|"):
            cells = [c.strip() for c in stripped.split("|")[1:-1]]
            if not in_table:
                html_lines.append("<table><thead><tr>")
                for cell in cells:
                    html_lines.append(f"<th>{cell}</th>")
                html_lines.append("</tr></thead><tbody>")
                in_table = True
                table_headers = cells
            else:
                # Skip the separator line e.g. |---|---|
                if all(c.replace("-", "").strip() == "" for c in cells):
                    continue
                html_lines.append("<tr>")
                for cell in cells:
                    html_lines.append(f"<td>{cell}</td>")
                html_lines.append("</tr>")
                
        # Blank Lines
        elif not stripped:
            continue
            
        # Paragraphs
        else:
            # Handle inline styling (strong / code)
            processed_line = re.sub(r"\*\*(.*?)\*\*", r"<strong>\1</strong>", stripped)
            processed_line = re.sub(r"`(.*?)`", r"<code>\1</code>", processed_line)
            html_lines.append(f"<p>{processed_line}</p>")
            
    # Close any open tags at the end
    if in_table:
        html_lines.append("</tbody></table>")
    if in_list:
        html_lines.append("</ul>")
        
    html_lines.append("</body></html>")
    return "\n".join(html_lines)

def generate_pdf_bytes(md_text: str) -> bytes:
    html_content = markdown_to_html(md_text)
    pdf_buffer = BytesIO()
    pisa_status = pisa.CreatePDF(html_content, dest=pdf_buffer)
    if pisa_status.err:
        logger.error("xhtml2pdf generation failed.")
        raise RuntimeError("Failed to generate PDF file.")
    return pdf_buffer.getvalue()

def generate_docx_bytes(md_text: str) -> bytes:
    doc = Document()
    
    # Adjust margins
    sections = doc.sections
    for section in sections:
        section.top_margin = Inches(1)
        section.bottom_margin = Inches(1)
        section.left_margin = Inches(1)
        section.right_margin = Inches(1)
        
    # Styles config
    styles = doc.styles
    normal_style = styles["Normal"]
    normal_font = normal_style.font
    normal_font.name = "Arial"
    normal_font.size = Pt(10.5)
    normal_font.color.rgb = RGBColor(0x1F, 0x24, 0x21)
    
    # Custom color palette values
    primary_color = RGBColor(0x2D, 0x6A, 0x4F) # Deep Forest Green
    secondary_color = RGBColor(0x5C, 0x66, 0x60) # Muted text
    
    lines = md_text.split("\n")
    first_heading = True
    in_table = False
    table_rows = []
    
    for line in lines:
        stripped = line.strip()
        
        # Process accumulated tables
        if in_table and not stripped.startswith("|"):
            # Construct table in DOCX
            if table_rows:
                num_cols = len(table_rows[0])
                docx_table = doc.add_table(rows=len(table_rows), cols=num_cols)
                docx_table.style = 'Table Grid'
                
                for r_idx, row_cells in enumerate(table_rows):
                    row = docx_table.rows[r_idx]
                    for c_idx, val in enumerate(row_cells):
                        cell = row.cells[c_idx]
                        cell.text = val
                        # Color headers
                        if r_idx == 0:
                            # Apply bold header font
                            run = cell.paragraphs[0].runs[0]
                            run.font.bold = True
                            run.font.color.rgb = primary_color
            table_rows = []
            in_table = False
            
        if stripped.startswith("# "):
            heading_text = stripped[2:]
            if first_heading:
                # Cover Page title
                title_p = doc.add_paragraph()
                title_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                title_run = title_p.add_run("\n\n\n\n\n" + heading_text + "\n")
                title_run.font.name = "Georgia"
                title_run.font.size = Pt(26)
                title_run.font.bold = True
                title_run.font.color.rgb = primary_color
                
                sub_p = doc.add_paragraph()
                sub_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                sub_run = sub_p.add_run("Software Requirements Specification\n\n\n\n")
                sub_run.font.name = "Arial"
                sub_run.font.size = Pt(13)
                sub_run.font.color.rgb = secondary_color
                
                doc.add_page_break()
                first_heading = False
            else:
                p = doc.add_paragraph()
                run = p.add_run(heading_text)
                run.font.name = "Georgia"
                run.font.size = Pt(18)
                run.font.bold = True
                run.font.color.rgb = primary_color
                p.paragraph_format.space_before = Pt(18)
                p.paragraph_format.space_after = Pt(8)
                
        elif stripped.startswith("## "):
            p = doc.add_paragraph()
            run = p.add_run(stripped[3:])
            run.font.name = "Georgia"
            run.font.size = Pt(14)
            run.font.bold = True
            run.font.color.rgb = primary_color
            p.paragraph_format.space_before = Pt(12)
            p.paragraph_format.space_after = Pt(6)
            
        elif stripped.startswith("### "):
            p = doc.add_paragraph()
            run = p.add_run(stripped[4:])
            run.font.name = "Georgia"
            run.font.size = Pt(11.5)
            run.font.bold = True
            run.font.color.rgb = primary_color
            p.paragraph_format.space_before = Pt(10)
            p.paragraph_format.space_after = Pt(4)
            
        elif stripped.startswith("- ") or stripped.startswith("* "):
            p = doc.add_paragraph(style="List Bullet")
            p.add_run(stripped[2:])
            p.paragraph_format.space_after = Pt(3)
            
        elif re.match(r"^\d+\.", stripped):
            match = re.match(r"^\d+\.\s*(.*)", stripped)
            p = doc.add_paragraph(style="List Number")
            p.add_run(match.group(1))
            p.paragraph_format.space_after = Pt(3)
            
        elif stripped.startswith("|"):
            cells = [c.strip() for c in stripped.split("|")[1:-1]]
            # Skip divider line
            if all(c.replace("-", "").strip() == "" for c in cells):
                continue
            table_rows.append(cells)
            in_table = True
            
        elif not stripped:
            continue
            
        else:
            p = doc.add_paragraph()
            p.add_run(stripped)
            p.paragraph_format.space_after = Pt(8)
            
    # Process remaining table if exists
    if in_table and table_rows:
        num_cols = len(table_rows[0])
        docx_table = doc.add_table(rows=len(table_rows), cols=num_cols)
        docx_table.style = 'Table Grid'
        for r_idx, row_cells in enumerate(table_rows):
            row = docx_table.rows[r_idx]
            for c_idx, val in enumerate(row_cells):
                row.cells[c_idx].text = val
                
    # Save to memory stream
    buffer = BytesIO()
    doc.save(buffer)
    return buffer.getvalue()
