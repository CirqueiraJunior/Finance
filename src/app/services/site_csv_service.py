from __future__ import annotations

import csv
from dataclasses import dataclass
import logging
from decimal import Decimal
from pathlib import Path

from app.core.exceptions import CSVExportValidationError
from app.models.csv_export import CSVExport
from app.models.target_entry import TargetIndicator
from app.repositories.association_repository import AssociationRepository
from app.repositories.csv_export_repository import CSVExportRepository
from app.repositories.entity_repository import EntityRepository
from app.repositories.target_repository import TargetRepository


logger = logging.getLogger(__name__)


MONTHS = ("JAN", "FEV", "MAR", "ABR", "MAI", "JUN", "JUL", "AGO", "SET", "OUT", "NOV", "DEZ")
TARGET_HEADER = ("COD.", "ANO", *MONTHS)
ASSOCIATION_HEADER = ("COD", "ANO", *(f"{month} ATI" for month in MONTHS))
CSV_EXCLUDED_ENTITY_CODES = frozenset({7600})

CSV_EXPORT_DEFINITIONS = (
    ("associacao", "Associados", "membros_associacao.csv"),
    ("consultas_metas", "Consultas — Metas", "membros_consultas_metas.csv"),
    (
        "consultas_realizadas",
        "Consultas — Realizadas",
        "membros_consultas_realizadas.csv",
    ),
    ("registros_metas", "Registros — Metas", "membros_registros_metas.csv"),
    (
        "registros_realizados",
        "Registros — Realizados",
        "membros_registros_realizados.csv",
    ),
)
CSV_EXPORT_IDS = tuple(item[0] for item in CSV_EXPORT_DEFINITIONS)
CSV_EXPORT_OPTIONS = tuple((item[0], item[1]) for item in CSV_EXPORT_DEFINITIONS)


def csv_filenames(year: int) -> tuple[str, ...]:
    prefix = f"wp{int(year) % 100:02d}_"
    return tuple(prefix + item[2] for item in CSV_EXPORT_DEFINITIONS)


# Compatibilidade para consumidores que ainda importam os nomes oficiais de 2025.
CSV_FILENAMES = csv_filenames(2025)


@dataclass(frozen=True, slots=True)
class CSVValidationResult:
    year: int
    valid: bool
    errors: tuple[str, ...]
    entity_count: int
    target_rows: int
    association_rows: int


@dataclass(frozen=True, slots=True)
class CSVExportResult:
    year: int
    directory: Path
    files: tuple[Path, ...]
    report_file: Path
    validation: CSVValidationResult
    export_id: int | None = None


class SiteCSVService:
    """Generates the five CESPC/GO site CSV contracts from persisted data."""

    def __init__(
        self,
        entity_repository: EntityRepository,
        target_repository: TargetRepository,
        association_repository: AssociationRepository,
        export_repository: CSVExportRepository,
    ) -> None:
        sessions = {
            id(entity_repository.session),
            id(target_repository.session),
            id(association_repository.session),
            id(export_repository.session),
        }
        if len(sessions) != 1:
            raise ValueError("Exportação CSV deve compartilhar a mesma sessão.")
        self.entity_repository = entity_repository
        self.target_repository = target_repository
        self.association_repository = association_repository
        self.export_repository = export_repository

    def validate_period(self, year: int) -> CSVValidationResult:
        year = self._year(year)
        entities = [
            entity
            for entity in self.entity_repository.list_all()
            if entity.ativa and entity.codigo_entidade not in {7500, *CSV_EXCLUDED_ENTITY_CODES}
        ]
        errors: list[str] = []
        codes = [entity.codigo_entidade for entity in entities]
        if not entities:
            errors.append("Nenhuma Entidade ativa disponível para exportação.")
        if len(codes) != len(set(codes)):
            errors.append("Existem códigos de Entidade duplicados.")

        targets = self.target_repository.list_by_year(year)
        target_map = {
            (item.entity_id, item.periodo_mes, item.indicador): item
            for item in targets
            if item.entity.codigo_entidade not in CSV_EXCLUDED_ENTITY_CODES and item.entity.ativa
        }
        associations = self.association_repository.list_by_year(year)
        association_map = {
            (item.entity_id, item.periodo_mes): item
            for item in associations
            if item.entity.codigo_entidade not in CSV_EXCLUDED_ENTITY_CODES and item.entity.ativa
        }

        for entity in entities:
            for month in range(1, 13):
                for indicator in (
                    TargetIndicator.QUERIES.value,
                    TargetIndicator.REGISTRATIONS.value,
                ):
                    if (entity.id, month, indicator) not in target_map:
                        errors.append(
                            f"Meta/Realizado ausente: {entity.codigo_entidade} "
                            f"{year}-{month:02d} {indicator}."
                        )

        return CSVValidationResult(
            year=year,
            valid=not errors,
            errors=tuple(errors),
            entity_count=len(entities) + 1,
            target_rows=sum(
                1
                for item in targets
                if item.entity.ativa
                and item.entity.codigo_entidade not in {7500, *CSV_EXCLUDED_ENTITY_CODES}
            ),
            association_rows=sum(
                1
                for item in associations
                if item.entity.ativa
                and item.entity.codigo_entidade not in {7500, *CSV_EXCLUDED_ENTITY_CODES}
            ),
        )

    def export_all(
        self,
        year: int,
        destination: str | Path,
        selected_files: tuple[str, ...] | list[str] | None = None,
    ) -> CSVExportResult:
        year = self._year(year)
        selected_ids = self._selected_export_ids(selected_files)
        filenames = dict(zip(CSV_EXPORT_IDS, csv_filenames(year)))
        destination = Path(destination).expanduser().resolve()
        validation = self.validate_period(year)
        if not validation.valid:
            self._record(
                year,
                destination,
                "FAILED",
                (),
                self._validation_report(validation),
            )
            raise CSVExportValidationError(validation.errors)

        destination.mkdir(parents=True, exist_ok=True)
        all_entities = self.entity_repository.list_all()
        entities = [
            entity
            for entity in all_entities
            if entity.ativa and entity.codigo_entidade not in {7500, *CSV_EXCLUDED_ENTITY_CODES}
        ]
        targets = self.target_repository.list_by_year(year)
        target_map = {
            (item.entity_id, item.periodo_mes, item.indicador): item
            for item in targets
            if item.entity.codigo_entidade not in CSV_EXCLUDED_ENTITY_CODES and item.entity.ativa
        }
        associations = self.association_repository.list_by_year(year)
        association_map = {
            (item.entity_id, item.periodo_mes): item
            for item in associations
            if item.entity.codigo_entidade not in CSV_EXCLUDED_ENTITY_CODES and item.entity.ativa
        }

        created: list[Path] = []
        if "associacao" in selected_ids:
            association_file = destination / filenames["associacao"]
            self._write_association(
                association_file, year, entities, association_map
            )
            created.append(association_file)

        definitions = (
            ("consultas_metas", TargetIndicator.QUERIES.value, "valor_meta"),
            (
                "consultas_realizadas",
                TargetIndicator.QUERIES.value,
                "valor_realizado",
            ),
            ("registros_metas", TargetIndicator.REGISTRATIONS.value, "valor_meta"),
            (
                "registros_realizados",
                TargetIndicator.REGISTRATIONS.value,
                "valor_realizado",
            ),
        )
        for export_id, indicator, attribute in definitions:
            if export_id not in selected_ids:
                continue
            path = destination / filenames[export_id]
            self._write_target(
                path, year, entities, target_map, indicator, attribute
            )
            created.append(path)

        report_file = destination / f"relatorio_exportacao_{year}.txt"
        report = self._success_report(year, created, validation)
        report_file.write_text(report, encoding="utf-8")
        export_id = self._record(year, destination, "SUCCESS", created, report)
        logger.info("Exportação CSV concluída para %s em %s", year, destination)
        return CSVExportResult(
            year=year,
            directory=destination,
            files=tuple(created),
            report_file=report_file,
            validation=validation,
            export_id=export_id,
        )

    def list_history(self, limit: int = 20) -> list[CSVExport]:
        return self.export_repository.list_recent(limit)

    def _record(
        self,
        year: int,
        destination: Path,
        status: str,
        files: tuple[Path, ...] | list[Path],
        report: str,
    ) -> int:
        record = CSVExport(
            ano=year,
            status=status,
            diretorio=str(destination),
            arquivos="\n".join(path.name for path in files) or None,
            relatorio=report,
        )
        self.export_repository.add(record)
        self.export_repository.session.commit()
        return record.id

    @staticmethod
    def _write_target(path, year, entities, data, indicator, attribute) -> None:
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle, delimiter=";", lineterminator="\n")
            writer.writerow(TARGET_HEADER)
            for entity in (None, *entities):
                entity_code = 7500 if entity is None else entity.codigo_entidade
                row = [entity_code, year]
                for month in range(1, 13):
                    if entity is None:
                        value = sum(
                            (getattr(data[(detail.id, month, indicator)], attribute)
                             for detail in entities),
                            Decimal("0"),
                        )
                    else:
                        value = getattr(data[(entity.id, month, indicator)], attribute)
                    row.append(SiteCSVService._decimal(value))
                writer.writerow(row)

    @staticmethod
    def _write_association(path, year, entities, data) -> None:
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle, delimiter=";", lineterminator="\n")
            writer.writerow(ASSOCIATION_HEADER)
            for entity in (None, *entities):
                row = [7500 if entity is None else entity.codigo_entidade, year]
                for month in range(1, 13):
                    if entity is None:
                        capture = sum(
                            (getattr(data.get((detail.id, month)), "valor_execucao", Decimal("0"))
                             for detail in entities),
                            Decimal("0"),
                        )
                    else:
                        item = data.get((entity.id, month))
                        capture = getattr(item, "valor_execucao", Decimal("0"))
                    row.append(SiteCSVService._decimal(capture))
                writer.writerow(row)

    @staticmethod
    def _selected_export_ids(selected_files) -> tuple[str, ...]:
        if selected_files is None:
            return CSV_EXPORT_IDS
        if isinstance(selected_files, (str, bytes)) or not isinstance(
            selected_files, (tuple, list)
        ):
            raise CSVExportValidationError(("Seleção de CSVs inválida.",))
        if not selected_files:
            raise CSVExportValidationError(("Selecione ao menos um CSV.",))
        if any(item not in CSV_EXPORT_IDS for item in selected_files):
            raise CSVExportValidationError(
                ("A seleção contém identificadores de CSV desconhecidos.",)
            )
        requested = set(selected_files)
        return tuple(item for item in CSV_EXPORT_IDS if item in requested)

    @staticmethod
    def _decimal(value: Decimal) -> str:
        return f"{value.quantize(Decimal('0.0001')):.4f}".replace(".", ",")

    @staticmethod
    def _validation_report(result: CSVValidationResult) -> str:
        lines = [
            "Finance - Validação de Exportação CSV",
            f"Ano: {result.year}",
            f"Status: {'APROVADO' if result.valid else 'BLOQUEADO'}",
            f"Entidades: {result.entity_count}",
            f"Registros Meta/Realizado: {result.target_rows}",
            f"Registros Associação: {result.association_rows}",
        ]
        if result.errors:
            lines.extend(["", "Inconsistências:", *result.errors])
        return "\n".join(lines)

    @staticmethod
    def _success_report(year: int, files: list[Path], validation: CSVValidationResult) -> str:
        return "\n".join(
            [
                "Finance - Relatório de Exportação CSV",
                "Status: SUCESSO",
                f"Ano: {year}",
                f"Entidades: {validation.entity_count}",
                "",
                "Arquivos:",
                *(path.name for path in files),
            ]
        )

    @staticmethod
    def _year(value: int) -> int:
        try:
            year = int(value)
        except (TypeError, ValueError) as error:
            raise CSVExportValidationError(("Ano inválido.",)) from error
        if not 2000 <= year <= 9999:
            raise CSVExportValidationError(("Ano inválido.",))
        return year
