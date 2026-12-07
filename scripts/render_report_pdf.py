from __future__ import annotations
import re
from pathlib import Path
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image, Table, TableStyle, KeepTogether
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

ROOT=Path(__file__).resolve().parent.parent
MD=ROOT/'report/INFORME_TECNICO.md'
PDF=ROOT/'output/pdf/INFORME_TECNICO.pdf'
PAGE=landscape(A4)
WIDTH,HEIGHT=PAGE


def inline(s):
    s=escape(s)
    s=re.sub(r'`([^`]+)`',r'<font name="Code">\1</font>',s)
    s=re.sub(r'\*\*(.+?)\*\*',r'<b>\1</b>',s)
    s=re.sub(r'(?<!\*)\*([^*]+)\*(?!\*)',r'<i>\1</i>',s)
    return s


def page_decoration(canvas,doc):
    canvas.saveState()
    canvas.setStrokeColor(colors.HexColor('#d7dee4'))
    canvas.setLineWidth(.5)
    canvas.line(18*mm,13*mm,WIDTH-18*mm,13*mm)
    canvas.setFont('Body',7.5); canvas.setFillColor(colors.HexColor('#596773'))
    canvas.drawString(18*mm,8.5*mm,'IT2iD | Benchmark MongoDB vs PostgreSQL JSONB | 2026')
    canvas.drawRightString(WIDTH-18*mm,8.5*mm,f'Página {doc.page}')
    if doc.page>1:
        canvas.setFont('Body',7.5)
        canvas.drawRightString(WIDTH-18*mm,HEIGHT-9*mm,'INFORME TÉCNICO | EVIDENCIA PARCIAL')
    canvas.restoreState()


def render():
    if not MD.exists(): raise FileNotFoundError(MD)
    PDF.parent.mkdir(parents=True,exist_ok=True)
    fonts=Path(r'C:\Windows\Fonts')
    if (fonts/'arial.ttf').exists():
        pdfmetrics.registerFont(TTFont('Body',str(fonts/'arial.ttf')))
        pdfmetrics.registerFont(TTFont('Bold',str(fonts/'arialbd.ttf')))
        pdfmetrics.registerFont(TTFont('Italic',str(fonts/'ariali.ttf')))
        pdfmetrics.registerFont(TTFont('Code',str(fonts/'consola.ttf')))
        pdfmetrics.registerFontFamily('Body',normal='Body',bold='Bold',italic='Italic',boldItalic='Bold')
        pdfmetrics.registerFontFamily('Code',normal='Code',bold='Code',italic='Code',boldItalic='Code')
    else:
        for n,f in [('Body','Helvetica'),('Bold','Helvetica-Bold'),('Italic','Helvetica-Oblique'),('Code','Courier')]: pdfmetrics.registerFontFamily(n,normal=f,bold='Helvetica-Bold',italic='Helvetica-Oblique',boldItalic='Helvetica-BoldOblique')
        pdfmetrics.registerFontFamily('Body',normal='Helvetica',bold='Helvetica-Bold',italic='Helvetica-Oblique',boldItalic='Helvetica-BoldOblique')
        pdfmetrics.registerFontFamily('Code',normal='Courier',bold='Courier-Bold',italic='Courier-Oblique',boldItalic='Courier-BoldOblique')
    styles=getSampleStyleSheet()
    body=ParagraphStyle('Body',parent=styles['BodyText'],fontName='Body',fontSize=8.6,leading=12,textColor=colors.HexColor('#25313a'),spaceAfter=5,alignment=TA_LEFT)
    h1=ParagraphStyle('H1',parent=body,fontName='Bold',fontSize=21,leading=26,textColor=colors.HexColor('#11324d'),spaceBefore=5,spaceAfter=13,keepWithNext=True)
    h2=ParagraphStyle('H2',parent=body,fontName='Bold',fontSize=14,leading=18,textColor=colors.HexColor('#12616c'),spaceBefore=12,spaceAfter=7,keepWithNext=True)
    h3=ParagraphStyle('H3',parent=body,fontName='Bold',fontSize=10.5,leading=13,textColor=colors.HexColor('#2a5367'),spaceBefore=8,spaceAfter=5,keepWithNext=True)
    small=ParagraphStyle('Small',parent=body,fontSize=6.6,leading=8.3,spaceAfter=0)
    bullet=ParagraphStyle('Bullet',parent=body,leftIndent=13,firstLineIndent=-8,spaceAfter=3)
    story=[]
    lines=MD.read_text(encoding='utf-8').splitlines()
    i=0; first_title=True
    while i<len(lines):
        line=lines[i].strip()
        if not line: i+=1; continue
        if line.startswith('!['):
            m=re.match(r'!\[[^]]*\]\(([^)]+)\)',line)
            if m:
                path=(ROOT/'report'/m.group(1)).resolve()
                if path.exists():
                    img=Image(str(path)); maxw=WIDTH-40*mm; maxh=HEIGHT-65*mm
                    scale=min(maxw/img.imageWidth,maxh/img.imageHeight,1)
                    img.drawWidth=img.imageWidth*scale; img.drawHeight=img.imageHeight*scale
                    story += [Spacer(1,3),img,Spacer(1,5)]
                else: story.append(Paragraph(f'[Figura no encontrada: {escape(m.group(1))}]',small))
            i+=1; continue
        if line.startswith('|'):
            data=[]
            while i<len(lines) and lines[i].strip().startswith('|'):
                raw=lines[i].strip(); cells=[c.strip() for c in raw.strip('|').split('|')]
                if not all(re.fullmatch(r':?-{3,}:?',c.replace(' ','')) for c in cells): data.append(cells)
                i+=1
            if data:
                cols=max(map(len,data)); data=[row+['']*(cols-len(row)) for row in data]
                tbl_data=[[Paragraph(inline(c),small) for c in row] for row in data]
                avail=WIDTH-36*mm
                weights=[]
                for j in range(cols):
                    n=max((len(row[j]) for row in data),default=4)
                    weights.append(min(25,max(5,n**0.62)))
                widths=[avail*w/sum(weights) for w in weights]
                tbl=Table(tbl_data,colWidths=widths,repeatRows=1,hAlign='LEFT',splitByRow=1)
                tbl.setStyle(TableStyle([
                    ('BACKGROUND',(0,0),(-1,0),colors.HexColor('#174a61')),
                    ('TEXTCOLOR',(0,0),(-1,0),colors.white),
                    ('FONTNAME',(0,0),(-1,0),'Bold'),('VALIGN',(0,0),(-1,-1),'TOP'),
                    ('GRID',(0,0),(-1,-1),.35,colors.HexColor('#c6d0d7')),
                    ('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#f0f5f7')]),
                    ('LEFTPADDING',(0,0),(-1,-1),3),('RIGHTPADDING',(0,0),(-1,-1),3),
                    ('TOPPADDING',(0,0),(-1,-1),3),('BOTTOMPADDING',(0,0),(-1,-1),3),
                ]))
                story += [Spacer(1,3),tbl,Spacer(1,7)]
            continue
        if line.startswith('#'):
            level=len(line)-len(line.lstrip('#')); title=line[level:].strip()
            if level==1:
                story.append(Paragraph(inline(title),h1)); first_title=False
            elif level==2: story.append(Paragraph(inline(title),h2))
            else: story.append(Paragraph(inline(title),h3))
            i+=1; continue
        if line.startswith('- '):
            story.append(Paragraph('&#8226; '+inline(line[2:]),bullet)); i+=1; continue
        m=re.match(r'^(\d+)\.\s+(.*)$',line)
        if m:
            story.append(Paragraph(f"{m.group(1)}. {inline(m.group(2))}",bullet)); i+=1; continue
        para=[line]; i+=1
        while i<len(lines) and lines[i].strip() and not lines[i].lstrip().startswith(('#','|','![','- ')) and not re.match(r'^\d+\.\s',lines[i].strip()):
            para.append(lines[i].strip()); i+=1
        story.append(Paragraph(inline(' '.join(para)),body))
    doc=SimpleDocTemplate(str(PDF),pagesize=PAGE,rightMargin=18*mm,leftMargin=18*mm,topMargin=17*mm,bottomMargin=19*mm,
                          title='Informe técnico: MongoDB frente a PostgreSQL JSONB bajo contención',author='IT2iD | Bases de Datos en la Nube',subject='Benchmark de rendimiento y recursos')
    doc.build(story,onFirstPage=page_decoration,onLaterPages=page_decoration)
    print(f'PDF generado: {PDF}')

if __name__=='__main__': render()
