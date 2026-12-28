"""Construcción de órdenes y reportes PDF desde datos ya registrados."""

from datetime import date
from decimal import Decimal
import os
from pathlib import Path
import tempfile

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle, KeepTogether
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from taller_bicicletas.models.entities import Bicicleta, DetalleMantenimiento, Mantenimiento


class PDFExportError(Exception):
    """Error legible al generar un documento PDF."""


class PDFService:
    INK = colors.HexColor("#263238")
    GREEN = colors.HexColor("#55796C")
    PALE = colors.HexColor("#E8EFEC")
    MUTED = colors.HexColor("#63716C")

    def __init__(self, session: Session):
        self.session = session

    @staticmethod
    def _money(value):
        return f"$ {Decimal(str(value or 0)):,.2f}"

    @staticmethod
    def _date(value):
        return value.strftime("%d/%m/%Y") if value else "—"

    @staticmethod
    def _safe(value):
        text = "—" if value in (None, "") else str(value)
        return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br/>")

    def _order(self, number):
        stmt = (select(Mantenimiento).where(Mantenimiento.num_orden == number)
                .options(joinedload(Mantenimiento.bicicleta).joinedload(Bicicleta.cliente),
                         joinedload(Mantenimiento.bicicleta).joinedload(Bicicleta.marca),
                         joinedload(Mantenimiento.bicicleta).joinedload(Bicicleta.tipo),
                         joinedload(Mantenimiento.tecnico),
                         selectinload(Mantenimiento.detalles).joinedload(DetalleMantenimiento.repuesto)))
        order = self.session.scalars(stmt).unique().one_or_none()
        if order is None:
            raise PDFExportError(f"No se encontró la orden #{number}.")
        return order

    @classmethod
    def _styles(cls):
        styles = getSampleStyleSheet()
        styles.add(ParagraphStyle(name="KM0Title", parent=styles["Title"], fontName="Helvetica-Bold", fontSize=18, leading=22, textColor=cls.INK, alignment=TA_LEFT, spaceAfter=2))
        styles.add(ParagraphStyle(name="KM0Subtitle", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=10, leading=13, textColor=cls.GREEN, spaceBefore=8, spaceAfter=5))
        styles.add(ParagraphStyle(name="KM0Body", parent=styles["BodyText"], fontName="Helvetica", fontSize=8.5, leading=12, textColor=cls.INK, wordWrap="CJK"))
        styles.add(ParagraphStyle(name="KM0Small", parent=styles["BodyText"], fontName="Helvetica", fontSize=7.2, leading=9, textColor=cls.MUTED, wordWrap="CJK"))
        styles.add(ParagraphStyle(name="KM0Cell", parent=styles["BodyText"], fontName="Helvetica", fontSize=7.5, leading=9, textColor=cls.INK, wordWrap="CJK"))
        styles.add(ParagraphStyle(name="KM0Head", parent=styles["BodyText"], fontName="Helvetica-Bold", fontSize=7.5, leading=9, textColor=colors.white, wordWrap="CJK"))
        styles.add(ParagraphStyle(name="KM0Label", parent=styles["BodyText"], fontName="Helvetica-Bold", fontSize=7.5, leading=9, textColor=cls.INK, wordWrap="CJK"))
        return styles

    @classmethod
    def _footer(cls, number):
        def draw(canvas, doc):
            canvas.saveState()
            width, _ = doc.pagesize
            canvas.setStrokeColor(colors.HexColor("#D8E0DC")); canvas.line(doc.leftMargin, 14 * mm, width - doc.rightMargin, 14 * mm)
            canvas.setFont("Helvetica", 7); canvas.setFillColor(cls.MUTED)
            prefix = f"Orden #{number}" if isinstance(number, int) else str(number)
            canvas.drawString(doc.leftMargin, 9.5 * mm, f"{prefix} · Documento generado por el sistema KM0")
            canvas.drawRightString(width - doc.rightMargin, 9.5 * mm, f"Página {doc.page}")
            canvas.restoreState()
        return draw

    @classmethod
    def _write(cls, path, story, number, *, pagesize=A4):
        destination = Path(path)
        if destination.suffix.lower() != ".pdf":
            destination = destination.with_suffix(".pdf")
        fd = None
        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise PDFExportError("No se pudo guardar el PDF. Revisa la ubicación y sus permisos.") from exc
        try:
            fd = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o666)
            with os.fdopen(fd, "wb") as stream:
                fd = None
                doc = SimpleDocTemplate(stream, pagesize=pagesize, rightMargin=16*mm, leftMargin=16*mm, topMargin=16*mm, bottomMargin=21*mm, title=f"KM0 - {number}", author="KM0")
                footer = cls._footer(number)
                doc.build(story, onFirstPage=footer, onLaterPages=footer)
            return destination
        except FileExistsError as exc:
            raise PDFExportError("El archivo ya existe. Elige otro nombre para evitar sobrescribirlo.") from exc
        except (OSError, PermissionError) as exc:
            if fd is not None:
                os.close(fd)
            try:
                destination.unlink(missing_ok=True)
            except OSError:
                pass
            raise PDFExportError("No se pudo guardar el PDF. Revisa la ubicación y sus permisos.") from exc
        except Exception as exc:
            if fd is not None:
                os.close(fd)
            try:
                destination.unlink(missing_ok=True)
            except OSError:
                pass
            raise PDFExportError("No se pudo construir el PDF con los datos registrados.") from exc

    @classmethod
    def _section(cls, title, rows, styles, widths=None):
        data = [[Paragraph(cls._safe(label), styles["KM0Label"]), Paragraph(cls._safe(value), styles["KM0Cell"])] for label, value in rows]
        table = Table(data, colWidths=widths or (42*mm, None), hAlign="LEFT")
        table.setStyle(TableStyle([("BACKGROUND", (0,0), (0,-1), cls.PALE), ("VALIGN", (0,0), (-1,-1), "TOP"), ("BOX", (0,0), (-1,-1), .35, colors.HexColor("#D8E0DC")), ("INNERGRID", (0,0), (-1,-1), .25, colors.HexColor("#D8E0DC")), ("LEFTPADDING", (0,0), (-1,-1), 7), ("RIGHTPADDING", (0,0), (-1,-1), 7), ("TOPPADDING", (0,0), (-1,-1), 5), ("BOTTOMPADDING", (0,0), (-1,-1), 5)]))
        return [Paragraph(cls._safe(title), styles["KM0Subtitle"]), table, Spacer(1, 4*mm)]

    @classmethod
    def _header(cls, title, order, styles):
        p = Paragraph
        left = [p("KM0", styles["KM0Title"]), p(cls._safe(title), styles["KM0Subtitle"])]
        right = [p(f"<b>Orden N.º</b> {order.num_orden}", styles["KM0Body"]), p(f"<b>Generado:</b> {date.today().strftime('%d/%m/%Y')}", styles["KM0Body"]), p(f"<b>Estado:</b> {'Realizado' if order.se_realizo else 'Pendiente'}", styles["KM0Body"])]
        table = Table([[left, right]], colWidths=[92*mm, 82*mm])
        table.setStyle(TableStyle([("VALIGN", (0,0), (-1,-1), "TOP"), ("ALIGN", (1,0), (1,0), "RIGHT"), ("LINEBELOW", (0,0), (-1,-1), 1.2, cls.GREEN), ("BOTTOMPADDING", (0,0), (-1,-1), 7)]))
        return [table, Spacer(1, 4*mm)]

    def order_pdf(self, number, path, *, summary=False):
        order = self._order(number); styles = self._styles()
        title = "COMPROBANTE INFORMATIVO DE MANTENIMIENTO" if summary else "ORDEN DE SERVICIO"
        story = self._header(title, order, styles)
        bike, client, tech = order.bicicleta, order.bicicleta.cliente, order.tecnico
        story += self._section("Cliente", (("Nombre", client.nom_cliente), ("Cédula", client.ced_cliente), ("Celular", client.cel_cliente), ("Correo electrónico", client.email_cliente)), styles)
        story += self._section("Bicicleta", (("Identificador", f"#{bike.id_bici}"), ("Marca", bike.marca.nom_marca), ("Tipo", bike.tipo.nom_tipo), ("Color", bike.col_bici)), styles)
        details = sorted(order.detalles, key=lambda x: x.id_detalle)
        summary_work = order.observaciones or order.tipo_mante
        if summary:
            story += self._section("Mantenimiento", (("Técnico", tech.nom_tecnico), ("Tipo", order.tipo_mante), ("Trabajo registrado", summary_work), ("Fecha de entrada", self._date(order.fecha_entrada)), ("Fecha de salida", self._date(order.fecha_salida)), ("Estado", "Realizado" if order.se_realizo else "Pendiente")), styles)
        else:
            story += self._section("Mantenimiento", (("Técnico responsable", tech.nom_tecnico), ("Tipo", order.tipo_mante), ("Fecha de entrada", self._date(order.fecha_entrada)), ("Fecha de salida", self._date(order.fecha_salida)), ("Estado de realización", "Realizado" if order.se_realizo else "Pendiente"), ("Observaciones", order.observaciones)), styles)
        story.append(Paragraph("Repuestos utilizados", styles["KM0Subtitle"]))
        table_data = [[Paragraph(x, styles["KM0Head"]) for x in ("Repuesto", "Cantidad", "Precio cobrado", "Subtotal")]]
        parts_total = Decimal("0.00")
        for detail in details:
            subtotal = Decimal(detail.cantidad) * Decimal(str(detail.precio_cobrado))
            parts_total += subtotal
            table_data.append([Paragraph(self._safe(detail.repuesto.nom_repuesto), styles["KM0Cell"]), str(detail.cantidad), self._money(detail.precio_cobrado), self._money(subtotal)])
        if not details:
            table_data.append([Paragraph("Sin repuestos registrados", styles["KM0Cell"]), "—", "—", self._money(Decimal("0.00"))])
        parts_table = Table(table_data, colWidths=(None, 22*mm, 38*mm, 38*mm), repeatRows=1, hAlign="LEFT")
        parts_table.setStyle(TableStyle([("BACKGROUND", (0,0), (-1,0), self.GREEN), ("ROWBACKGROUNDS", (0,1), (-1,-1), (colors.white, colors.HexColor("#F7F9F8"))), ("GRID", (0,0), (-1,-1), .35, colors.HexColor("#D8E0DC")), ("ALIGN", (1,1), (-1,-1), "RIGHT"), ("VALIGN", (0,0), (-1,-1), "TOP"), ("LEFTPADDING", (0,0), (-1,-1), 6), ("RIGHTPADDING", (0,0), (-1,-1), 6), ("TOPPADDING", (0,0), (-1,-1), 5), ("BOTTOMPADDING", (0,0), (-1,-1), 5)]))
        story += [parts_table, Spacer(1, 3*mm)]
        official_total = Decimal(str(order.valor_total or 0))
        breakdown = Decimal(str(order.valor_mano_obra or 0)) + parts_total
        totals = [["Valor de mano de obra", self._money(order.valor_mano_obra)], ["Total de repuestos registrados", self._money(parts_total)]]
        if breakdown != official_total:
            totals.append(["Ajuste para conciliar con total histórico registrado", self._money(official_total - breakdown)])
        totals.append(["VALOR TOTAL REGISTRADO", self._money(official_total)])
        total_table = Table(totals, colWidths=(None, 45*mm), hAlign="RIGHT")
        total_table.setStyle(TableStyle([("ALIGN", (1,0), (1,-1), "RIGHT"), ("FONTNAME", (0,0), (-1,-2), "Helvetica"), ("FONTSIZE", (0,0), (-1,-1), 8.5), ("TEXTCOLOR", (0,0), (-1,-2), self.INK), ("BACKGROUND", (0,-1), (-1,-1), self.PALE), ("FONTNAME", (0,-1), (-1,-1), "Helvetica-Bold"), ("BOX", (0,-1), (-1,-1), .6, self.GREEN), ("TOPPADDING", (0,0), (-1,-1), 5), ("BOTTOMPADDING", (0,0), (-1,-1), 5), ("LEFTPADDING", (0,0), (-1,-1), 7), ("RIGHTPADDING", (0,0), (-1,-1), 7)]))
        story += [total_table, Spacer(1, 12*mm)]
        if summary:
            story.append(Paragraph("Resumen informativo del trabajo registrado. No constituye factura ni comprobante de pago.", styles["KM0Small"]))
        else:
            signatures = Table([["________________________________", "________________________________"], ["Firma del cliente", "Firma del técnico"]], colWidths=(82*mm, 82*mm), hAlign="CENTER")
            signatures.setStyle(TableStyle([("ALIGN", (0,0), (-1,-1), "CENTER"), ("FONTNAME", (0,0), (-1,0), "Helvetica"), ("FONTSIZE", (0,0), (-1,-1), 8), ("TEXTCOLOR", (0,1), (-1,1), self.MUTED), ("TOPPADDING", (0,0), (-1,-1), 4)]))
            story.append(KeepTogether(signatures))
        return self._write(path, story, order.num_orden)

    @classmethod
    def report_pdf(cls, path, title, headers, rows, *, filters=None, money_columns=(), date_columns=()):
        styles = cls._styles(); wide = len(headers) >= 7 or sum(len(str(h)) for h in headers) > 85
        pagesize = landscape(A4) if wide else A4
        story = [Paragraph("KM0", styles["KM0Title"]), Paragraph(cls._safe(title), styles["KM0Subtitle"]), Paragraph(f"Generado: {date.today().strftime('%d/%m/%Y')}", styles["KM0Body"]), Spacer(1, 3*mm)]
        filter_items = [(str(key).replace("_", " ").capitalize(), value) for key, value in (filters or {}).items() if value not in (None, "", "todos", "Todos")]
        story += [Paragraph("Filtros: " + (" · ".join(f"{cls._safe(k)}: {cls._safe(v.isoformat() if hasattr(v, 'isoformat') else v)}" for k, v in filter_items) if filter_items else "Sin filtros"), styles["KM0Small"]), Spacer(1, 4*mm)]
        col_count = max(1, len(headers)); usable = pagesize[0] - 32*mm
        widths = [usable / col_count] * col_count
        if col_count == 2: widths = [usable * .30, usable * .70]
        data = [[Paragraph(cls._safe(header), styles["KM0Head"]) for header in headers]]
        for row in rows:
            rendered = []
            for index, value in enumerate(row):
                if value is None:
                    text = "—"
                elif index in money_columns:
                    text = cls._money(value)
                elif index in date_columns and hasattr(value, "strftime"):
                    text = value.strftime("%d/%m/%Y")
                else:
                    text = str(value)
                rendered.append(Paragraph(cls._safe(text), styles["KM0Cell"]))
            data.append(rendered)
        if not rows:
            data.append([Paragraph("Sin resultados para los filtros seleccionados.", styles["KM0Cell"])] + [""] * (col_count - 1))
        table = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
        table.setStyle(TableStyle([("BACKGROUND", (0,0), (-1,0), cls.GREEN), ("ROWBACKGROUNDS", (0,1), (-1,-1), (colors.white, colors.HexColor("#F7F9F8"))), ("GRID", (0,0), (-1,-1), .35, colors.HexColor("#D8E0DC")), ("VALIGN", (0,0), (-1,-1), "TOP"), ("LEFTPADDING", (0,0), (-1,-1), 5), ("RIGHTPADDING", (0,0), (-1,-1), 5), ("TOPPADDING", (0,0), (-1,-1), 5), ("BOTTOMPADDING", (0,0), (-1,-1), 5)]))
        story.append(table)
        return cls._write(path, story, title, pagesize=pagesize)

    @staticmethod
    def temporary_path(prefix="km0_"):
        fd, name = tempfile.mkstemp(prefix=prefix, suffix=".pdf")
        os.close(fd); os.unlink(name)
        return Path(name)

