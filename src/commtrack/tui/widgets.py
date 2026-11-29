from __future__ import annotations

from textual.coordinate import Coordinate
from textual.message import Message
from textual.widgets import DataTable


class TableRowClicked(Message):
    namespace = "table"

    def __init__(self, data_table: DataTable, row_index: int, row_key: object) -> None:
        super().__init__()
        self.data_table = data_table
        self.row_index = row_index
        self.row_key = row_key


class ClickableDataTable(DataTable):
    """DataTable that emits a row-click event on the first click."""

    async def _on_click(self, event) -> None:
        meta = event.style.meta or {}
        if "row" not in meta or "column" not in meta:
            await super()._on_click(event)
            return
        row_index = meta["row"]
        column_index = meta["column"]
        if row_index < 0 or meta.get("out_of_bounds", False):
            await super()._on_click(event)
            return
        coordinate = Coordinate(row_index, max(column_index, 0))
        highlight_click = coordinate == self.cursor_coordinate
        await super()._on_click(event)
        if not highlight_click:
            try:
                row_key, _ = self.coordinate_to_cell_key(coordinate)
            except Exception:
                return
            self.post_message(TableRowClicked(self, row_index, row_key))
