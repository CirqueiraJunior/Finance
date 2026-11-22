from app.widgets.wheel_guard import WheelBlockedComboBox
from datetime import date
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QScrollArea,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.gui.formatters import format_currency
from app.services.report_service import AnnualReport
from app.services.site_csv_service import CSV_EXPORT_OPTIONS
from app.widgets.year_combo import populate_year_combo


class RelatoriosPage(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("contentPage")
        # O conteudo pode ultrapassar a altura da janela: rolagem evita
        # que o Qt comprima o painel CSV e encubra seus controles.
        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.setSpacing(0)
        scroll_area = QScrollArea(self)
        scroll_area.setObjectName("reportsScrollArea")
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        scroll_area.setWidgetResizable(True)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer_layout.addWidget(scroll_area)

        content = QWidget()
        content.setObjectName("reportsScrollContent")
        scroll_area.setWidget(content)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(32, 2, 32, 12)
        layout.setSpacing(6)

        title = QLabel("Relatórios e Exportações")
        title.setObjectName("pageTitle")
        description = QLabel(
            "Relatório financeiro anual e geração dos cinco CSVs oficiais do site CESPC/GO."
        )
        description.setObjectName("pageDescription")

        filters = QHBoxLayout()
        self.year_filter = WheelBlockedComboBox()
        self.year_filter.setEnabled(False)
        self.refresh_button = QPushButton("Atualizar relatório")
        self.refresh_button.setEnabled(False)
        self.refresh_button.setProperty("buttonRole", "info")
        self.refresh_button.setObjectName("primaryButton")
        filters.addWidget(QLabel("Ano"))
        filters.addWidget(self.year_filter)
        filters.addWidget(self.refresh_button)
        filters.addStretch()

        self.report_table = QTableWidget(0, 10)
        self.report_table.setHorizontalHeaderLabels(
            [
                "Mês", "Receita", "Despesa", "Resultado", "Aplicações",
                "Resgates", "Mov. Caixa", "Saldo Aplicado", "BOE", "Resultado Orçado",
            ]
        )
        self.report_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.report_table.setMinimumHeight(90)
        self.report_table.horizontalHeader().setStretchLastSection(True)

        self.csv_export_panel = QFrame()
        self.csv_export_panel.setObjectName("csvExportPanel")
        self.csv_export_panel.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum
        )
        self.csv_export_panel.setStyleSheet(
            "QFrame#csvExportPanel { background: #ffffff; border: 1px solid #d6dee8; "
            "border-radius: 8px; } "
            "QFrame#csvExportPanel QLabel { border: none; background: transparent; } "
            "QLabel#csvExportDescription { color: #52677d; } "
            "QLabel#csvSelectionCount { color: #0f3d68; font-weight: 600; } "
            "QLabel#csvDestination { color: #52677d; } "
            "QCheckBox#csvExportOption { background: #f8fafc; "
            "border: 1px solid #dbe3ef; border-radius: 6px; "
            "padding: 6px 10px; spacing: 8px; } "
            "QCheckBox#csvExportOption:checked { background: #eef5ff; "
            "border-color: #a8c6f2; color: #0f3d68; }"
        )
        export_panel_layout = QVBoxLayout(self.csv_export_panel)
        export_panel_layout.setContentsMargins(16, 12, 16, 12)
        export_panel_layout.setSpacing(8)

        export_header = QHBoxLayout()
        export_heading = QVBoxLayout()
        export_heading.setSpacing(2)
        export_title = QLabel("Exportação CSV CESPC/GO")
        export_title.setObjectName("sectionTitle")
        export_description = QLabel(
            "Selecione os arquivos oficiais e a pasta de destino para a exportação."
        )
        export_description.setObjectName("csvExportDescription")
        export_heading.addWidget(export_title)
        export_heading.addWidget(export_description)
        export_header.addLayout(export_heading, 1)
        self.csv_selection_count = QLabel("5 de 5 selecionados")
        self.csv_selection_count.setObjectName("csvSelectionCount")
        self.csv_selection_count.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        export_header.addWidget(self.csv_selection_count)
        export_panel_layout.addLayout(export_header)

        self.csv_selection_grid = QGridLayout()
        self.csv_selection_grid.setHorizontalSpacing(10)
        self.csv_selection_grid.setVerticalSpacing(10)
        self.csv_file_checks = {}
        for index, (export_id, label) in enumerate(CSV_EXPORT_OPTIONS):
            checkbox = QCheckBox(label)
            checkbox.setObjectName("csvExportOption")
            checkbox.setMinimumHeight(44)
            checkbox.setChecked(True)
            checkbox.toggled.connect(self._update_export_button)
            self.csv_file_checks[export_id] = checkbox
            self.csv_selection_grid.addWidget(checkbox, index // 3, index % 3)
        for column in range(3):
            self.csv_selection_grid.setColumnStretch(column, 1)
        for row in range((len(CSV_EXPORT_OPTIONS) + 2) // 3):
            self.csv_selection_grid.setRowMinimumHeight(row, 44)
        export_panel_layout.addLayout(self.csv_selection_grid)

        selection_actions = QHBoxLayout()
        selection_actions.setContentsMargins(0, 6, 0, 0)
        self.select_all_csv_button = QPushButton("Selecionar todos")
        self.select_all_csv_button.setProperty("buttonRole", "secondary")
        self.clear_csv_button = QPushButton("Limpar")
        self.clear_csv_button.setProperty("buttonRole", "secondary")
        self.select_all_csv_button.clicked.connect(self._select_all_csv_files)
        self.clear_csv_button.clicked.connect(self._clear_csv_files)
        selection_actions.addWidget(self.select_all_csv_button)
        selection_actions.addWidget(self.clear_csv_button)
        selection_actions.addStretch()
        export_panel_layout.addLayout(selection_actions)

        export_actions = QHBoxLayout()
        export_actions.setSpacing(8)
        destination_title = QLabel("Pasta de destino:")
        self.destination_label = QLabel("Pasta não selecionada")
        self.destination_label.setObjectName("csvDestination")
        self.choose_folder_button = QPushButton("Selecionar pasta")
        self.choose_folder_button.setProperty("buttonRole", "secondary")
        self.validate_button = QPushButton("Validar CSVs")
        self.validate_button.setProperty("buttonRole", "info")
        self.export_button = QPushButton("Gerar 5 CSVs")
        self.export_button.setProperty("buttonRole", "primary")
        self.export_button.setObjectName("primaryButton")
        self.export_button.setEnabled(False)
        export_actions.addWidget(destination_title)
        export_actions.addWidget(self.destination_label, 1)
        export_actions.addWidget(self.choose_folder_button)
        export_actions.addWidget(self.validate_button)
        export_actions.addWidget(self.export_button)
        export_panel_layout.addLayout(export_actions)


        self.export_output = QPlainTextEdit()
        self.export_output.setReadOnly(True)
        self.export_output.setMaximumHeight(150)
        self.export_output.setPlaceholderText(
            "A validação verifica os dados anuais para todas as Entidades ativas."
        )
        self.history_title = QLabel("Histórico de exportações CSV")
        self.history_title.setObjectName("sectionTitle")

        self.history_table = QTableWidget(0, 5)
        self.history_table.setHorizontalHeaderLabels(
            ["Data/Hora", "Usuário", "Ano", "Situação", "Arquivos"]
        )
        self.history_table.setEditTriggers(
            QTableWidget.EditTrigger.NoEditTriggers
        )
        self.history_table.setSelectionBehavior(
            QTableWidget.SelectionBehavior.SelectRows
        )
        self.history_table.setMinimumHeight(130)
        self.history_table.setMaximumHeight(190)
        self.history_table.horizontalHeader().setStretchLastSection(True)

        self.history_empty_label = QLabel(
            "Nenhuma exportação registrada."
        )

        self.status = QLabel("Relatórios prontos.")
        self.status.setObjectName("operationStatus")

        layout.addWidget(title)
        layout.addWidget(description)
        layout.addLayout(filters)
        layout.addWidget(self.report_table, 1)
        layout.addWidget(self.csv_export_panel)
        layout.addWidget(self.export_output)
        layout.addWidget(self.history_title)
        layout.addWidget(self.history_table)
        layout.addWidget(self.history_empty_label)
        layout.addWidget(self.status)

        self._destination: Path | None = None

    def selected_year(self) -> int:
        return self.year_filter.currentData()

    def set_available_years(self, years: list[int]) -> None:
        selected = populate_year_combo(self.year_filter, years)
        self.refresh_button.setEnabled(selected is not None)
        self.validate_button.setEnabled(selected is not None)
        self._update_export_button()
        if selected is None:
            self.set_status("Nenhum ano disponível para relatórios.", error=True)

    def choose_destination(self) -> None:
        selected = QFileDialog.getExistingDirectory(self, "Pasta de exportação")
        if selected:
            self._destination = Path(selected)
            self.destination_label.setText(selected)

    def destination(self) -> Path | None:
        return self._destination

    def selected_csv_files(self) -> tuple[str, ...]:
        return tuple(
            export_id
            for export_id, checkbox in self.csv_file_checks.items()
            if checkbox.isChecked()
        )

    def _select_all_csv_files(self) -> None:
        for checkbox in self.csv_file_checks.values():
            checkbox.setChecked(True)

    def _clear_csv_files(self) -> None:
        for checkbox in self.csv_file_checks.values():
            checkbox.setChecked(False)

    def _update_export_button(self) -> None:
        count = len(self.selected_csv_files())
        self.csv_selection_count.setText(
            f"{count} de {len(self.csv_file_checks)} selecionados"
        )
        self.export_button.setText(
            f"Gerar {count} CSV" + ("" if count == 1 else "s")
        )
        self.export_button.setEnabled(
            self.year_filter.currentData() is not None and count > 0
        )

    def show_report(self, report: AnnualReport) -> None:
        self.report_table.setRowCount(len(report.rows))
        for row_index, row in enumerate(report.rows):
            values = [
                f"{row.month:02d}",
                self.currency(row.total_revenue),
                self.currency(row.total_expense),
                self.currency(row.operational_result),
                self.currency(row.applications),
                self.currency(row.redemptions),
                self.currency(row.cash_movement),
                self.currency(row.applied_balance),
                self.currency(row.boe_value),
                self.currency(row.budgeted_result),
            ]
            for column, value in enumerate(values):
                self.report_table.setItem(row_index, column, QTableWidgetItem(value))
        self.report_table.resizeColumnsToContents()

    def show_export_history(self, records: list[dict]) -> None:
        """Apresenta os registros recebidos do serviço de histórico."""
        self.history_table.setRowCount(len(records))
        self.history_empty_label.setVisible(not records)

        for row_index, record in enumerate(records):
            values = (
                str(record.get("created_at", "")),
                str(record.get("user_name") or "Não identificado"),
                str(record.get("year", "")),
                str(record.get("status", "")),
                str(record.get("files_count", 0)),
            )

            for column, value in enumerate(values):
                self.history_table.setItem(
                    row_index,
                    column,
                    QTableWidgetItem(value),
                )

        self.history_table.resizeColumnsToContents()

    def show_export_message(self, message: str) -> None:
        self.export_output.setPlainText(message)

    def set_status(self, message: str, *, error: bool = False) -> None:
        self.status.setText(message)
        self.status.setProperty("error", error)
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)

    @staticmethod
    def currency(value) -> str:
        return format_currency(value)
