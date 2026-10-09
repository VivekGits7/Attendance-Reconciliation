import csv
import hashlib
import io
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import PurePath
from zipfile import BadZipFile

from fastapi import UploadFile
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.utils.exceptions import InvalidFileException
from openpyxl.worksheet.datavalidation import DataValidation

from app.error import BadRequestException, PayloadTooLargeException

XLSX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
CSV_CONTENT_TYPE = "text/csv"
PDF_CONTENT_TYPE = "application/pdf"
SPREADSHEET_EXTENSIONS = {".xlsx": XLSX_CONTENT_TYPE, ".csv": CSV_CONTENT_TYPE}
FILE_NAME_MAX_LENGTH = 255
EXCEL_EPOCH = datetime(1899, 12, 30)
EXAMPLE_ROW_PREFIX = "e.g."
TEMPLATE_GUIDE_SHEET = "How to fill"
TEMPLATE_INPUT_ROWS = 5000
HEADER_FONT = Font(bold=True, color="262A3D")
HEADER_FILL = PatternFill("solid", fgColor="EEECF8")
SAMPLE_FILL = PatternFill("solid", fgColor="F7F8FB")
SAMPLE_FONT = Font(italic=True, color="667085")


@dataclass(frozen=True)
class FileIssue:
    row: int | None
    column: str | None
    message: str


@dataclass(frozen=True)
class TemplateColumn:
    name: str
    guide: str
    width: int = 18
    choices: tuple[str, ...] = ()


@dataclass(frozen=True)
class SheetTemplate:
    sheet_title: str
    file_name: str
    columns: tuple[TemplateColumn, ...]
    samples: tuple[tuple[str, ...], ...]


@dataclass(frozen=True)
class UploadedSheet:
    file_name: str
    content_type: str
    data: bytes


@dataclass(frozen=True)
class SheetRow:
    number: int
    cells: tuple[object, ...]

    def value(self, columns: dict[str, int], name: str) -> object:
        position = columns.get(name)
        if position is None or position >= len(self.cells):
            return None
        return self.cells[position]


class IssueCollector:
    def __init__(self, limit: int) -> None:
        self.limit = limit
        self.items: list[FileIssue] = []
        self.count = 0

    def add(self, row: int | None, column: str | None, message: str) -> None:
        self.count += 1
        if len(self.items) < self.limit:
            self.items.append(FileIssue(row=row, column=column, message=message))


def file_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def clean_file_name(raw_name: str | None) -> str:
    name = PurePath((raw_name or "").replace("\\", "/")).name.strip()
    if len(name) > FILE_NAME_MAX_LENGTH:
        suffix = PurePath(name).suffix
        name = name[: FILE_NAME_MAX_LENGTH - len(suffix)] + suffix
    return name


def spreadsheet_content_type(file_name: str) -> str:
    content_type = SPREADSHEET_EXTENSIONS.get(PurePath(file_name).suffix.lower())
    if content_type is None:
        raise BadRequestException("Upload an xlsx or csv file")
    return content_type


async def read_upload(upload: UploadFile, max_bytes: int) -> UploadedSheet:
    file_name = clean_file_name(upload.filename)
    content_type = spreadsheet_content_type(file_name)
    data = await upload.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise PayloadTooLargeException("The file is larger than the import limit")
    if not data:
        raise BadRequestException("The file is empty")
    return UploadedSheet(file_name=file_name, content_type=content_type, data=data)


def cell_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def clean_name(value: object) -> str:
    return " ".join(cell_text(value).split())


def normalize_code(value: object) -> str:
    return cell_text(value).upper()


def read_rows(data: bytes, content_type: str) -> list[tuple[object, ...]]:
    if content_type == XLSX_CONTENT_TYPE:
        try:
            workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        except (BadZipFile, InvalidFileException, KeyError, OSError, ValueError) as error:
            raise BadRequestException("The file is not a readable xlsx workbook") from error
        try:
            return [tuple(row) for row in workbook.worksheets[0].iter_rows(values_only=True)]
        finally:
            workbook.close()
    if content_type == CSV_CONTENT_TYPE:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise BadRequestException("CSV files must be saved as UTF-8") from error
        return [tuple(row) for row in csv.reader(io.StringIO(text))]
    raise BadRequestException("Upload an xlsx or csv file")


def locate_header(
    rows: list[tuple[object, ...]],
    required: list[str],
    optional: list[str] | None = None,
) -> tuple[int, dict[str, int]]:
    names = [*required, *(optional or [])]
    for index, row in enumerate(rows):
        labels: dict[str, int] = {}
        for position, value in enumerate(row):
            label = cell_text(value).lower()
            if label and label not in labels:
                labels[label] = position
        if all(name.lower() in labels for name in required):
            return index, {name: labels[name.lower()] for name in names if name.lower() in labels}
    raise BadRequestException(f"Expected columns: {', '.join(required)}")


def data_rows(rows: list[tuple[object, ...]], header_index: int) -> list[SheetRow]:
    return [
        SheetRow(number=index + 1, cells=row)
        for index, row in enumerate(rows)
        if index > header_index
        and any(cell_text(value) for value in row)
        and not is_example_row(row)
    ]


def is_example_row(row: tuple[object, ...]) -> bool:
    first = next((cell_text(value) for value in row if cell_text(value)), "")
    return first.lower().startswith(EXAMPLE_ROW_PREFIX)


def whole_seconds(value: datetime) -> datetime:
    rounded = value.replace(microsecond=0, tzinfo=None)
    if value.microsecond >= 500_000:
        rounded += timedelta(seconds=1)
    return rounded


def excel_serial(value: float) -> datetime:
    return whole_seconds(EXCEL_EPOCH + timedelta(days=value))


def parse_date(value: object) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, int | float) and not isinstance(value, bool):
        return excel_serial(float(value)).date()
    text = cell_text(value)
    if not text:
        raise ValueError("Date is required")
    try:
        return datetime.fromisoformat(text).date()
    except ValueError as error:
        raise ValueError("Use a date like 2026-09-03") from error


def parse_timestamp(value: object, on_date: date) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return whole_seconds(value)
    if isinstance(value, time):
        return whole_seconds(datetime.combine(on_date, value))
    if isinstance(value, date):
        return datetime.combine(value, time())
    if isinstance(value, int | float) and not isinstance(value, bool):
        return excel_serial(float(value))
    text = cell_text(value)
    if not text:
        return None
    try:
        return whole_seconds(datetime.fromisoformat(text))
    except ValueError:
        pass
    try:
        return whole_seconds(datetime.combine(on_date, time.fromisoformat(text)))
    except ValueError as error:
        raise ValueError("Use a time like 2026-09-03 09:15:00") from error


def _header_row(sheet, row: int, labels: list[str]) -> None:
    for position, label in enumerate(labels, start=1):
        cell = sheet.cell(row=row, column=position, value=label)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL


def _column_sheet(sheet, template: SheetTemplate) -> None:
    _header_row(sheet, 1, [column.name for column in template.columns])
    sheet.freeze_panes = "A2"
    for position, column in enumerate(template.columns, start=1):
        sheet.column_dimensions[get_column_letter(position)].width = column.width


def build_template(template: SheetTemplate) -> bytes:
    workbook = Workbook()
    entry = workbook.active
    entry.title = template.sheet_title
    _column_sheet(entry, template)
    for position, column in enumerate(template.columns, start=1):
        if not column.choices:
            continue
        letter = get_column_letter(position)
        choices = DataValidation(
            type="list",
            formula1=f'"{",".join(column.choices)}"',
            allow_blank=True,
            showErrorMessage=True,
            errorTitle=column.name,
            error=column.guide,
        )
        choices.add(f"{letter}2:{letter}{TEMPLATE_INPUT_ROWS}")
        entry.add_data_validation(choices)

    for row, sample in enumerate(template.samples, start=2):
        for position, value in enumerate(sample, start=1):
            text = f"{EXAMPLE_ROW_PREFIX} {value}" if position == 1 else value
            cell = entry.cell(row=row, column=position, value=text or None)
            cell.fill = SAMPLE_FILL
            cell.font = SAMPLE_FONT

    guide = workbook.create_sheet(TEMPLATE_GUIDE_SHEET)
    guide.column_dimensions["A"].width = 20
    guide.column_dimensions["B"].width = 80
    title = guide.cell(
        row=1, column=1, value=f"Fill the {template.sheet_title} sheet, one row per record."
    )
    title.font = Font(bold=True, size=12)
    guide.cell(
        row=2,
        column=1,
        value="Keep the header names exactly as they are. Only the first sheet is imported.",
    )
    guide.cell(
        row=3,
        column=1,
        value=(
            f"The grey rows starting with {EXAMPLE_ROW_PREFIX} are examples and are skipped "
            "on import, so you can leave them or delete them."
        ),
    )
    _header_row(guide, 5, ["Column", "What to enter"])
    for row, column in enumerate(template.columns, start=6):
        guide.cell(row=row, column=1, value=column.name).font = Font(bold=True)
        guide.cell(row=row, column=2, value=column.guide).alignment = Alignment(
            wrap_text=True, vertical="top"
        )

    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
