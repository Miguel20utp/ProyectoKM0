from decimal import Decimal

import pytest
from openpyxl import Workbook, load_workbook
from sqlalchemy import event, func, select

from taller_bicicletas.imports.excel_import_service import ExcelImportError, ExcelImportService, TEMPLATES
from taller_bicicletas.models.entities import Bicicleta, Cliente, MarcaBicicleta, Repuesto, Tecnico, TipoBicicleta


def make_book(path, headers, rows=(), sheet="Datos"):
    book = Workbook()
    page = book.active
    page.title = sheet
    if headers is not None:
        page.append(headers)
    for row in rows:
        page.append(row)
    book.save(path)
    return path


@pytest.mark.parametrize("module", list(TEMPLATES))
def test_generates_templates_with_only_user_columns_and_instructions(tmp_path, module):
    path = tmp_path / f"{module}.xlsx"
    ExcelImportService.create_template(module, path)
    book = load_workbook(path, read_only=True)
    assert book.sheetnames == [TEMPLATES[module][0], "Instrucciones"]
    assert tuple(book[TEMPLATES[module][0]].values)[0] == TEMPLATES[module][1]
    book.close()


def test_lists_sheets_reads_valid_file_and_reports_preview_and_rows(tmp_path, session_factory):
    path = make_book(tmp_path / "clientes.xlsx", TEMPLATES["clientes"][1], [("10", "Ana", "300", "ana@example.com")])
    assert ExcelImportService.list_sheets(path) == ["Datos"]
    with session_factory() as session:
        result = ExcelImportService(session).analyze(path, "clientes", "Datos")
    assert result.valid_count == 1
    assert result.preview == [("10", "Ana", "300", "ana@example.com")]
    assert result.valid_rows[0][0] == 2


def test_additional_column_data_invalidates_row_and_reports_excel_row(tmp_path, session_factory):
    path = make_book(tmp_path / "extra.xlsx", TEMPLATES["clientes"][1], [
        ("10", "Ana", "300", "ana@example.com", "sobrante"),
    ])
    with session_factory() as session:
        result = ExcelImportService(session).analyze(path, "clientes", "Datos")
    assert result.valid_count == 0
    assert [(issue.row, issue.kind) for issue in result.invalid] == [(2, "invalido")]
    assert "columna" in result.invalid[0].reason.lower()


def test_valid_row_before_additional_column_row_remains_valid(tmp_path, session_factory):
    path = make_book(tmp_path / "extra_after_valid.xlsx", TEMPLATES["clientes"][1], [
        ("10", "Ana", "300", "ana@example.com"),
        ("11", "Luis", "301", "luis@example.com", "sobrante"),
    ])
    with session_factory() as session:
        result = ExcelImportService(session).analyze(path, "clientes", "Datos")
    assert result.valid_count == 1
    assert result.valid_rows[0][0] == 2
    assert [(issue.row, issue.kind) for issue in result.invalid] == [(3, "invalido")]


def test_empty_sheet_missing_sheet_and_wrong_headers_are_clear_errors(tmp_path, session_factory):
    empty = make_book(tmp_path / "empty.xlsx", None)
    bad_headers = make_book(tmp_path / "headers.xlsx", ("Documento", "Nombre", "Celular", "Correo"))
    with session_factory() as session:
        service = ExcelImportService(session)
        with pytest.raises(ExcelImportError, match="vacía"):
            service.analyze(empty, "clientes", "Datos")
        with pytest.raises(ExcelImportError, match="no existe"):
            service.analyze(bad_headers, "clientes", "Otra")
        with pytest.raises(ExcelImportError, match="encabezados"):
            service.analyze(bad_headers, "clientes", "Datos")


def test_required_fields_invalid_email_and_duplicate_rows_are_reported(tmp_path, session_factory):
    path = make_book(tmp_path / "clientes.xlsx", TEMPLATES["clientes"][1], [
        ("10", "Ana", "", "ana@example.com"),
        ("11", "", "", "bad"),
        ("12", "Alicia", "", "ANA@example.com"),
    ])
    with session_factory() as session:
        result = ExcelImportService(session).analyze(path, "clientes", "Datos")
    assert result.valid_count == 1
    assert [(issue.row, issue.kind) for issue in result.duplicates] == [(4, "duplicado")]
    assert [(issue.row, issue.kind) for issue in result.invalid] == [(3, "invalido")]
    assert "nombre" in result.invalid[0].reason.lower()


def test_duplicates_in_database_check_primary_key_and_unique_email(tmp_path, session_factory):
    with session_factory() as session:
        session.add(Cliente(ced_cliente="10", nom_cliente="Existente", email_cliente="used@example.com"))
        session.commit()
    path = make_book(tmp_path / "clientes.xlsx", TEMPLATES["clientes"][1], [
        ("10", "Cambio no permitido", "", "new@example.com"),
        ("11", "Otro", "", "used@example.com"),
        ("12", "Nuevo", "", "new@example.com"),
    ])
    with session_factory() as session:
        result = ExcelImportService(session).analyze(path, "clientes", "Datos")
        assert result.valid_count == 1
        assert [item.row for item in result.duplicates] == [2, 3]
    with session_factory() as session:
        ExcelImportService(session).save(result)
    with session_factory() as session:
        assert session.get(Cliente, "10").nom_cliente == "Existente"
        assert session.get(Cliente, "12").nom_cliente == "Nuevo"


@pytest.mark.parametrize(("module", "model", "field", "existing", "incoming"), [
    ("tecnicos", Tecnico, "ced_tecnico", "T-1", "T-1"),
    ("marcas", MarcaBicicleta, "nom_marca", "KM0", "km0"),
    ("tipos", TipoBicicleta, "nom_tipo", "Ruta", "RUTA"),
    ("repuestos", Repuesto, "nom_repuesto", "Cadena", "cadena"),
])
def test_database_duplicates_are_omitted_for_catalogs(tmp_path, session_factory, module, model, field, existing, incoming):
    with session_factory() as session:
        values = {field: existing}
        if model is Repuesto:
            values.update(precio_unitario=Decimal("10.00"), stock=4)
        else:
            values["nom_tecnico" if model is Tecnico else "unused"] = "Test" if model is Tecnico else None
            values.pop("unused", None)
        session.add(model(**values)); session.commit()
    path = make_book(tmp_path / "catalog.xlsx", TEMPLATES[module][1], [(incoming, "Otro") if module == "tecnicos" else (incoming, 12, 2) if module == "repuestos" else (incoming,)])
    with session_factory() as session:
        result = ExcelImportService(session).analyze(path, module, "Datos")
    assert result.valid_count == 0
    assert [issue.row for issue in result.duplicates] == [2]


def test_corrupt_file_is_reported_as_user_facing_error(tmp_path):
    path = tmp_path / "not_excel.xlsx"
    path.write_text("esto no es un libro Excel", encoding="utf-8")
    with pytest.raises(ExcelImportError, match="archivo .xlsx válido"):
        ExcelImportService.list_sheets(path)


@pytest.mark.parametrize("price,stock", [(-1, 3), (1.001, 3), (1, -1), (1, 1.5), (100000000, 2)])
def test_rejects_invalid_part_price_and_stock(tmp_path, session_factory, price, stock):
    path = make_book(tmp_path / "parts.xlsx", TEMPLATES["repuestos"][1], [("Cadena", price, stock)])
    with session_factory() as session:
        result = ExcelImportService(session).analyze(path, "repuestos", "Datos")
    assert result.valid_count == 0
    assert [item.row for item in result.invalid] == [2]


def test_bikes_require_existing_relations_and_detect_database_duplicates(tmp_path, session_factory):
    with session_factory() as session:
        session.add_all([Cliente(ced_cliente="10", nom_cliente="Ana", email_cliente="a@example.com"),
                         MarcaBicicleta(nom_marca="KM0"), TipoBicicleta(nom_tipo="Ruta")])
        session.flush()
        brand = session.scalar(select(MarcaBicicleta)); kind = session.scalar(select(TipoBicicleta))
        session.add(Bicicleta(ced_cliente="10", id_marca=brand.id_marca, id_tipo=kind.id_tipo, col_bici="Roja"))
        session.commit()
    path = make_book(tmp_path / "bikes.xlsx", TEMPLATES["bicicletas"][1], [
        ("10", "KM0", "Ruta", "Roja"),
        ("99", "KM0", "Ruta", "Azul"),
        ("10", "Marca perdida", "Ruta", "Verde"),
        ("10", "KM0", "Ruta", "Negra"),
    ])
    with session_factory() as session:
        result = ExcelImportService(session).analyze(path, "bicicletas", "Datos")
        assert result.valid_count == 1
        assert [item.row for item in result.duplicates] == [2]
        assert [item.row for item in result.invalid] == [3, 4]
    with session_factory() as session:
        ExcelImportService(session).save(result)
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(Bicicleta)) == 2


def test_imports_technician_without_accepting_consecutive_and_persists_valid_rows(tmp_path, session_factory):
    path = make_book(tmp_path / "techs.xlsx", TEMPLATES["tecnicos"][1], [("T-1", "Marta"), ("T-2", "Luis")])
    with session_factory() as session:
        result = ExcelImportService(session).analyze(path, "tecnicos", "Datos")
    with session_factory() as session:
        ExcelImportService(session).save(result)
    with session_factory() as session:
        technicians = list(session.scalars(select(Tecnico).order_by(Tecnico.consecutivo)))
        assert [(item.ced_tecnico, item.consecutivo) for item in technicians] == [("T-1", 1), ("T-2", 2)]


@pytest.mark.parametrize("module,values", [
    ("marcas", [("KM0",), ("Ruta",)]),
    ("tipos", [("Montaña",), ("Urbana",)]),
    ("repuestos", [("Cadena", 45.90, 8), ("Freno", 12, 3)]),
])
def test_imports_catalogs_and_parts_without_changing_inventory_values(tmp_path, session_factory, module, values):
    path = make_book(tmp_path / "catalog.xlsx", TEMPLATES[module][1], values)
    with session_factory() as session:
        analysis = ExcelImportService(session).analyze(path, module, "Datos")
    with session_factory() as session:
        assert ExcelImportService(session).save(analysis) == 2
    with session_factory() as session:
        if module == "repuestos":
            parts = list(session.scalars(select(Repuesto).order_by(Repuesto.nom_repuesto)))
            assert [(item.nom_repuesto, item.precio_unitario, item.stock) for item in parts] == [
                ("Cadena", Decimal("45.90"), 8), ("Freno", Decimal("12.00"), 3)]
        else:
            model = MarcaBicicleta if module == "marcas" else TipoBicicleta
            assert session.scalar(select(func.count()).select_from(model)) == 2


def test_database_failure_rolls_back_all_imported_rows(tmp_path, session_factory):
    path = make_book(tmp_path / "brands.xlsx", TEMPLATES["marcas"][1], [("Una",), ("Dos",)])
    with session_factory() as session:
        session.add(MarcaBicicleta(nom_marca="Existente"))
        session.commit()
        result = ExcelImportService(session).analyze(path, "marcas", "Datos")

    def fail_second(_mapper, _connection, target):
        if target.nom_marca == "Dos":
            raise RuntimeError("fallo simulado")

    event.listen(MarcaBicicleta, "before_insert", fail_second)
    try:
        with session_factory() as session, pytest.raises(RuntimeError, match="simulado"):
            ExcelImportService(session).save(result)
    finally:
        event.remove(MarcaBicicleta, "before_insert", fail_second)
    with session_factory() as session:
        assert set(session.scalars(select(MarcaBicicleta.nom_marca))) == {"Existente"}


def test_save_rejects_active_transaction_without_touching_it(tmp_path, session_factory):
    path = make_book(tmp_path / "brands-active.xlsx", TEMPLATES["marcas"][1], [("Nueva",)])
    with session_factory() as session:
        result = ExcelImportService(session).analyze(path, "marcas", "Datos")

    with session_factory() as session:
        session.begin()
        session.add(MarcaBicicleta(nom_marca="Pendiente ajeno"))
        with pytest.raises(ExcelImportError, match="transacción activa"):
            ExcelImportService(session).save(result)
        assert session.in_transaction()
        assert session.scalar(select(func.count()).select_from(MarcaBicicleta)) == 1
        session.rollback()

    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(MarcaBicicleta)) == 0


def test_navigation_keeps_existing_shortcuts_and_adds_import_button(tmp_path):
    from PySide6.QtWidgets import QApplication, QPushButton
    from taller_bicicletas.database.session import make_session_factory
    from taller_bicicletas.services.database_service import initialize_storage
    from taller_bicicletas.views.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    engine = initialize_storage(tmp_path / "ui.sqlite3")
    window = MainWindow(make_session_factory(engine))
    buttons = window.stack.widget(0).findChildren(QPushButton)
    assert {button.text() for button in buttons if button.text() not in {"Importar datos desde Excel", "Exportar datos a Excel"}} == {
        "Registrar cliente", "Registrar bicicleta", "Registrar repuesto",
        "Consultar clientes", "Consultar bicicletas", "Consultar inventario",
    }
    assert any(button.text() == "Importar datos desde Excel" for button in buttons)
    assert any(button.text() == "Exportar datos a Excel" for button in buttons)
    assert window.buttons[8].isEnabled()
    assert not window.buttons[9].isEnabled() and not window.buttons[10].isEnabled()
    window.close(); engine.dispose(); app.processEvents()


def test_import_page_clears_preview_when_sheet_or_file_changes(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication
    from taller_bicicletas.database.session import make_session_factory
    from taller_bicicletas.services.database_service import initialize_storage
    from taller_bicicletas.views.import_pages import ImportPage

    app = QApplication.instance() or QApplication([])
    engine = initialize_storage(tmp_path / "ui-import.sqlite3")
    page = ImportPage(make_session_factory(engine))
    page.preview.setColumnCount(1); page.preview.setRowCount(1)
    page.preview.setItem(0, 0, __import__("PySide6.QtWidgets", fromlist=["QTableWidgetItem"]).QTableWidgetItem("anterior"))
    page.analysis = object()
    page.sheet.addItems(["Datos", "Otra"])
    page.sheet.setCurrentIndex(1)
    assert page.analysis is None and page.preview.rowCount() == 0

    source = make_book(tmp_path / "seleccion.xlsx", TEMPLATES["clientes"][1], [("10", "Ana", "", "ana@example.com")])
    monkeypatch.setattr("PySide6.QtWidgets.QFileDialog.getOpenFileName", lambda *args: (str(source), ""))
    monkeypatch.setattr(page, "validate_file", lambda: None)
    page.preview.setColumnCount(1); page.preview.setRowCount(1)
    page.select_file()
    assert page.preview.rowCount() == 0
    assert page.analysis is None and not page.import_button.isEnabled()
    page.close(); engine.dispose(); app.processEvents()


def test_import_button_stays_disabled_after_failed_validation(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication, QMessageBox
    from taller_bicicletas.database.session import make_session_factory
    from taller_bicicletas.services.database_service import initialize_storage
    from taller_bicicletas.views.import_pages import ImportPage

    app = QApplication.instance() or QApplication([])
    engine = initialize_storage(tmp_path / "ui-failed-import.sqlite3")
    page = ImportPage(make_session_factory(engine))
    path = make_book(tmp_path / "bad-headers.xlsx", ("Otro",), [("valor",)])
    page.path = str(path)
    page.sheet.addItem("Datos")
    page.analysis = object()
    page.import_button.setEnabled(True)
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: None)
    page.validate_file()
    assert page.analysis is None
    assert not page.import_button.isEnabled()
    assert page.preview.rowCount() == 0
    page.close(); engine.dispose(); app.processEvents()
