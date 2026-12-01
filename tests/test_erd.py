"""The ERD must show exactly what the ORM creates."""
import xml.etree.ElementTree as ET

from xfactor.erd import DOCS, ddl, drawio_xml, svg
from xfactor.erd_layout import BOX_W, LAYOUT, build
from xfactor.models import Base


def test_every_table_column_and_foreign_key_is_drawn():
    diagram = build()
    assert set(LAYOUT) == set(Base.metadata.tables) and len(LAYOUT) >= 12
    for name, table in Base.metadata.tables.items():
        assert [r.column for r in diagram.boxes[name].rows if r.column] == [c.name for c in table.columns]
    drawn = {(e.child, e.column, e.parent) for e in diagram.edges}
    assert drawn == {(t.name, c.name, fk.column.table.name) for t in Base.metadata.tables.values()
                     for c in t.columns for fk in c.foreign_keys}


def test_no_line_crosses_a_table():
    diagram = build()
    for edge in diagram.edges:
        for (x1, y1), (x2, y2) in zip(edge.points, edge.points[1:]):
            for box in diagram.boxes.values():
                apart = (max(x1, x2) <= box.x or min(x1, x2) >= box.x + BOX_W
                         or max(y1, y2) <= box.y or min(y1, y2) >= box.y + box.height)
                assert apart, f"{edge.child}.{edge.column} crosses {box.name}"


def test_files_are_well_formed_and_current():
    diagram = build()
    ET.fromstring(drawio_xml(diagram))
    ET.fromstring(svg(diagram))
    assert (DOCS / "erd.drawio").read_text() == drawio_xml(diagram), "run python -m xfactor.erd"
    assert (DOCS / "schema.sql").read_text() == ddl()
    assert ddl().count("CREATE TABLE") == 16 and "CREATE INDEX ix_song_title" in ddl()


def test_lines_with_different_parents_never_overlap():
    flat = [(e.parent, y1, min(x1, x2), max(x1, x2)) for e in build().edges
            for (x1, y1), (x2, y2) in zip(e.points, e.points[1:]) if y1 == y2]
    for i, (p, y, a, b) in enumerate(flat):
        for q, y2, c, d in flat[i + 1:]:
            assert p == q or y != y2 or b <= c or d <= a, f"{p} and {q} lines overlap at y={y}"
