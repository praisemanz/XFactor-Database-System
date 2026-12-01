"""Generate the ERD and DDL from the ORM metadata, so they always match the database.

Usage:  python -m xfactor.erd
Writes docs/erd.drawio (editable), docs/erd.svg, docs/erd.md (Mermaid) and docs/schema.sql.
"""
from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape

from sqlalchemy.dialects import mysql
from sqlalchemy.schema import CreateIndex, CreateTable

from xfactor.erd_layout import BOX_W, HEAD_H, LAYOUT, LINE_H, PARENT_DY, Diagram, Edge, build
from xfactor.models import Base

DOCS = Path(__file__).resolve().parents[1] / "docs"
COLORS = {
    **dict.fromkeys(("series", "person", "series_judge", "series_presenter", "episode"), "#dae8fc"),
    **dict.fromkeys(("category", "mentorship", "mentorship_assistant"), "#d5e8d4"),
    **dict.fromkeys(("act", "series_act", "hometown", "music_release"), "#fff2cc"),
    **dict.fromkeys(("live_show", "performance", "song", "artist"), "#f8cecc"),
}


def drawio_xml(diagram: Diagram) -> str:
    cells = []
    for name in LAYOUT:
        box = diagram.boxes[name]
        cells.append(
            f'<mxCell id="{name}" value="{name}" style="swimlane;fontStyle=1;childLayout=stackLayout;horizontal=1;'
            f'startSize={HEAD_H};horizontalStack=0;resizeParent=1;collapsible=0;fillColor={COLORS[name]};fontSize=13;" '
            f'vertex="1" parent="1"><mxGeometry x="{box.x}" y="{box.y}" width="{BOX_W}" height="{box.height}" '
            'as="geometry"/></mxCell>')
        for i, row in enumerate(box.rows):
            font = {"pk": "fontStyle=1;", "fk": "fontStyle=2;", "note": "fontColor=#666666;fontSize=10;"}.get(row.kind, "")
            cells.append(
                f'<mxCell id="{name}.{row.column or f"note{i}"}" value="{escape(row.text)}" style="text;strokeColor=none;'
                f'fillColor=none;align=left;verticalAlign=middle;spacingLeft=6;fontSize=11;{font}" vertex="1" '
                f'parent="{name}"><mxGeometry y="{HEAD_H + i * LINE_H}" width="{BOX_W}" height="{LINE_H}" '
                'as="geometry"/></mxCell>')
    for e in diagram.edges:
        points = "".join(f'<mxPoint x="{x}" y="{y}"/>' for x, y in e.points[1:-1])
        cells.append(
            f'<mxCell id="fk_{e.child}_{e.column}" style="edgeStyle=orthogonalEdgeStyle;rounded=1;html=1;'
            f'startArrow=ERzeroToMany;endArrow={"ERzeroToOne" if e.optional else "ERmandOne"};startFill=0;endFill=0;'
            f'exitX={int(e.child_right)};exitY=0.5;entryX={int(e.parent_right)};entryY={0.5 + (-1 if e.parent_right else 1) * PARENT_DY / LINE_H:.3f};strokeColor=#444444;" '
            f'edge="1" parent="1" source="{e.child}.{e.column}" target="{e.parent}.{e.parent_column}">'
            f'<mxGeometry relative="1" as="geometry"><Array as="points">{points}</Array></mxGeometry></mxCell>')
    return ('<mxfile host="xfactor-erd-generator"><diagram name="X Factor UK ERD"><mxGraphModel grid="1" gridSize="10" '
            f'page="0"><root><mxCell id="0"/><mxCell id="1" parent="0"/>{"".join(cells)}</root></mxGraphModel>'
            '</diagram></mxfile>')


def _ends(e: Edge) -> str:
    """Crow's-foot marks: zero-or-many at the child, one (or zero-or-one) at the parent."""
    (x, y), d = e.points[0], 1 if e.child_right else -1
    foot = f'<path d="M{x + 12 * d} {y}L{x} {y - 6}M{x + 12 * d} {y}L{x} {y + 6}"/><circle cx="{x + 16 * d}" cy="{y}" r="4"/>'
    (x, y), d = e.points[-1], 1 if e.parent_right else -1
    one = f'<path d="M{x + 7 * d} {y - 6}v12"/>'
    second = f'<circle cx="{x + 15 * d}" cy="{y}" r="4"/>' if e.optional else f'<path d="M{x + 12 * d} {y - 6}v12"/>'
    return foot + one + second


def svg(diagram: Diagram) -> str:
    w, h = diagram.width, diagram.height + 70
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 -44 {w:.0f} {h:.0f}" width="{w:.0f}" height="{h:.0f}" '
           'font-family="Helvetica, Arial, sans-serif"><rect y="-44" width="100%" height="100%" fill="#fff"/>',
           f'<text x="24" y="-14" font-size="22" font-weight="700">The X Factor (UK) database: {len(LAYOUT)} tables</text>',
           '<g fill="none" stroke="#444" stroke-width="1.3">']
    for e in diagram.edges:
        out.append('<path d="M' + "L".join(f"{x} {y}" for x, y in e.points) + '"/>')
    out.append('</g><g fill="#fff" stroke="#444" stroke-width="1.3">')
    out += [_ends(e) for e in diagram.edges]
    out.append("</g>")
    for name, box in diagram.boxes.items():
        out.append(f'<rect x="{box.x}" y="{box.y}" width="{BOX_W}" height="{box.height}" fill="#fff" stroke="#333"/>'
                   f'<rect x="{box.x}" y="{box.y}" width="{BOX_W}" height="{HEAD_H}" fill="{COLORS[name]}" stroke="#333"/>'
                   f'<text x="{box.x + BOX_W / 2}" y="{box.y + 19}" font-size="14" font-weight="700" '
                   f'text-anchor="middle">{name}</text>')
        for i, row in enumerate(box.rows):
            style = {"pk": 'font-weight="700"', "fk": 'font-style="italic"', "note": 'fill="#666"'}.get(row.kind, "")
            out.append(f'<text x="{box.x + 8}" y="{box.y + HEAD_H + LINE_H * i + 16}" font-size="12" {style}>'
                       f'{escape(row.text)}</text>')
    out.append(f'<text x="24" y="{diagram.height + 10}" font-size="12" fill="#444">PK primary key · FK foreign key · '
               'UQ unique · NN not null · line ends: crow’s foot = zero or many, double bar = exactly one, '
               'circle and bar = zero or one</text></svg>')
    return "".join(out)


def mermaid() -> str:
    lines = ["erDiagram"]
    for table in Base.metadata.sorted_tables:
        lines.append(f"    {table.name} {{")
        for col in table.columns:
            keys = ",".join(k for k, ok in (("PK", col.primary_key), ("FK", bool(col.foreign_keys)),
                                             ("UK", bool(col.unique))) if ok)
            type_name = str(col.type).split("(")[0].replace(" ", "_")
            lines.append(f"        {type_name} {col.name}{' ' + keys if keys else ''}")
        lines.append("    }")
    for table in Base.metadata.sorted_tables:
        for col in table.columns:
            for fk in col.foreign_keys:
                optional = "o" if col.nullable else "|"
                lines.append(f'    {fk.column.table.name} |{optional}--o{{ {table.name} : "{col.name}"')
    return "\n".join(lines)


def ddl() -> str:
    """MySQL CREATE TABLE statements, e.g. for Visual Paradigm's Reverse DDL."""
    dialect, out = mysql.dialect(), []
    for table in Base.metadata.sorted_tables:
        out.append(str(CreateTable(table).compile(dialect=dialect)).strip() + ";")
        out += [str(CreateIndex(i).compile(dialect=dialect)).strip() + ";"
                for i in sorted(table.indexes, key=lambda i: str(i.name))]
    return "-- Generated by python -m xfactor.erd\n\n" + "\n\n".join(out).replace("\t", "  ") + "\n"


def main() -> None:
    DOCS.mkdir(exist_ok=True)
    diagram = build()
    files = {
        "erd.drawio": drawio_xml(diagram),
        "erd.svg": svg(diagram),
        "schema.sql": ddl(),
        "erd.md": "# Entity-relationship diagram\n\nGenerated from the SQLAlchemy models by `python -m xfactor.erd`. "
                  "Open `erd.drawio` in [draw.io](https://app.diagrams.net) for the editable version.\n\n"
                  f"![ERD](erd.png)\n\n```mermaid\n{mermaid()}\n```\n",
    }
    for name, content in files.items():
        (DOCS / name).write_text(content, encoding="utf-8")
    print(f"wrote {', '.join(files)} to {DOCS} ({len(diagram.boxes)} tables)")


if __name__ == "__main__":
    main()
