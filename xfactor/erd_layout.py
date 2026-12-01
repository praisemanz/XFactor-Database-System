"""Where each ERD table and foreign-key line goes. Shared by the draw.io and SVG writers."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from sqlalchemy import CheckConstraint, Column, Enum, String, Table, UniqueConstraint

from xfactor.models import Base

# (column, row) so related tables sit next to each other.
LAYOUT = {
    "series_presenter": (0, 0), "person": (1, 0), "series_judge": (2, 0), "episode": (3, 0),
    "mentorship_assistant": (0, 1), "mentorship": (1, 1), "series": (2, 1), "live_show": (3, 1),
    "category": (0, 2), "series_act": (1, 2), "performance": (2, 2), "song": (3, 2),
    "hometown": (0, 3), "act": (1, 3), "music_release": (2, 3), "artist": (3, 3),
}
BOX_W, HEAD_H, LINE_H, LANE, FOOT = 330, 28, 22, 13, 26
PARENT_DY = 6  # left and right parent ends sit apart, so facing tables never share a line
Point = tuple[float, float]


@dataclass(frozen=True)
class Row:
    text: str
    kind: str  # "pk", "fk", "col" or "note"
    column: str | None = None


@dataclass(frozen=True)
class Box:
    name: str
    x: float
    y: float
    rows: tuple[Row, ...]

    @property
    def height(self) -> float:
        return HEAD_H + LINE_H * len(self.rows) + 6

    def row_y(self, column: str) -> float:
        index = next(i for i, r in enumerate(self.rows) if r.column == column)
        return self.y + HEAD_H + LINE_H * index + LINE_H / 2


@dataclass(frozen=True)
class Edge:
    """A foreign key, as a path from the child (many) end to the parent (one) end."""
    child: str
    column: str
    parent: str
    parent_column: str
    optional: bool
    points: tuple[Point, ...]
    child_right: bool
    parent_right: bool


@dataclass(frozen=True)
class Diagram:
    boxes: dict[str, Box]
    edges: tuple[Edge, ...]
    width: float
    height: float


def _type(column: Column) -> str:
    if isinstance(column.type, Enum):
        return "ENUM(" + ", ".join(column.type.enums) + ")"
    return str(column.type) if isinstance(column.type, String) else str(column.type).replace(" ", "")


def _rows(table: Table) -> tuple[Row, ...]:
    rows = []
    for col in table.columns:
        keys = [k for k, on in (("PK", col.primary_key), ("FK", col.foreign_keys), ("UQ", col.unique)) if on]
        label = f"{'/'.join(keys) + '  ' if keys else ''}{col.name} : {_type(col)}"
        if not col.nullable and not col.primary_key:
            label += " NN"
        rows.append(Row(label, "pk" if col.primary_key else "fk" if col.foreign_keys else "col", col.name))
    for con in sorted(table.constraints, key=lambda c: str(c.name)):
        if isinstance(con, UniqueConstraint) and len(con.columns) > 1:
            rows.append(Row(f"UNIQUE ({', '.join(c.name for c in con.columns)})", "note"))
        elif isinstance(con, CheckConstraint) and str(con.name).startswith("ck_"):
            rows.append(Row(f"CHECK {con.name}", "note"))
    for index in sorted(table.indexes, key=lambda i: str(i.name)):
        rows.append(Row(f"INDEX ({', '.join(c.name for c in index.columns)})", "note"))
    return tuple(rows)


def _gutters(child_col: int, parent_col: int) -> tuple[int, int]:
    """Gutter g lies just left of column g. Pick the closest pair the line can use."""
    options = [(abs(a - b), -min(a, b), a, b) for a in (child_col, child_col + 1) for b in (parent_col, parent_col + 1)]
    inner = [o for o in options if 0 < o[2] < 4 and 0 < o[3] < 4]
    _, _, a, b = min(inner or options)
    return a, b


def build() -> Diagram:
    tables = {t.name: t for t in Base.metadata.sorted_tables}
    links, gutter_use, gap_use = [], defaultdict(int), defaultdict(int)
    for name in LAYOUT:
        (col, row) = LAYOUT[name]
        for column in tables[name].columns:
            for fk in column.foreign_keys:
                parent = fk.column.table.name
                p_col, p_row = LAYOUT[parent]
                a, b = _gutters(col, p_col)
                lane_a = gutter_use[a]
                gutter_use[a] += 1
                lane_b = gap = lane_g = None
                if a != b:
                    lane_b = gutter_use[b]
                    gutter_use[b] += 1
                    gap = row if p_row < row else row + 1
                    lane_g = gap_use[gap]
                    gap_use[gap] += 1
                links.append((name, column, parent, fk.column.name, a, b, lane_a, lane_b, gap, lane_g))

    def gutter_w(g: int) -> float:
        return (2 * FOOT + LANE * gutter_use[g]) if gutter_use[g] else 24

    x_col, x = [], 0.0
    for col in range(4):
        x += gutter_w(col)
        x_col.append(x)
        x += BOX_W
    width = x + gutter_w(4)
    rows = {name: _rows(tables[name]) for name in LAYOUT}
    y_row, y = [], 0.0
    for r in range(4):
        y += 30 + LANE * gap_use[r]
        y_row.append(y)
        y += max(HEAD_H + LINE_H * len(rows[n]) + 6 for n, (_, nr) in LAYOUT.items() if nr == r)
    height = y + 30 + LANE * gap_use[4]
    boxes = {n: Box(n, x_col[c], y_row[r], rows[n]) for n, (c, r) in LAYOUT.items()}

    def lane_x(g: int, lane: int) -> float:
        left = 0.0 if g == 0 else x_col[g - 1] + BOX_W
        return left + FOOT + LANE * (lane + 0.5)

    def gap_y(g: int, lane: int) -> float:
        bottom = y_row[g] if g < 4 else height
        return bottom - 15 - LANE * (lane + 0.5)

    edges = []
    for child, column, parent, parent_column, a, b, lane_a, lane_b, gap, lane_g in links:
        c_right, p_right = a > LAYOUT[child][0], b > LAYOUT[parent][0]
        start = (boxes[child].x + (BOX_W if c_right else 0), boxes[child].row_y(column.name))
        end = (boxes[parent].x + (BOX_W if p_right else 0), boxes[parent].row_y(parent_column) + (-PARENT_DY if p_right else PARENT_DY))
        xa = lane_x(a, lane_a)
        if lane_b is None:
            middle = ((xa, start[1]), (xa, end[1]))
        else:
            xb, yg = lane_x(b, lane_b), gap_y(gap, lane_g)
            middle = ((xa, start[1]), (xa, yg), (xb, yg), (xb, end[1]))
        edges.append(Edge(child, column.name, parent, parent_column, bool(column.nullable),
                          (start, *middle, end), c_right, p_right))
    return Diagram(boxes, tuple(edges), width, height)
