"""Power BI starter report (PBIP: TMDL semantic model + PBIR report) over the SYNTHETIC RBQM CSV files.

Open ``case_studies/example/pbip/sentrial.pbip`` in Power BI Desktop (PBIP / PBIR preview features on), set the ``DataFolder``
parameter (Transform data > Edit parameters) to the absolute path of the ``data`` folder, then refresh. The
generated value is the neutral placeholder ``DATA_FOLDER`` so that no machine-specific path is written.
Formats: definition.pbir 4.0, report 3.3.0, page 2.1.0, visualContainer
2.14.0, compatibility level 1606. Names and lineage tags are uuid5-based, so regenerating gives a stable diff.
"""

from __future__ import annotations

import copy
import json
import re
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator

from schema import RELATIONSHIPS, TABLES

NAME = "sentrial"
TAGLINE = "Sentrial: see the signal before the site visit."
NAMESPACE = uuid.UUID("0b6f1f53-3c55-4a2f-9a51-2f3f8e1c7d01")
HERE = Path(__file__).resolve().parent
THEME = "CY24SU10"
PARAMETER = "DataFolder"
DATA_FOLDER = "C:\\path\\to\\sentrial\\data"
MEASURES = "_Measures"
LATEST_LABEL = "Oct 2026"
PAGE_W, PAGE_H = 1280, 720

FABRIC = "https://developer.microsoft.com/json-schemas/fabric"
SCHEMAS = {
    "pbir": f"{FABRIC}/item/report/definitionProperties/2.0.0/schema.json",
    "report": f"{FABRIC}/item/report/definition/report/3.3.0/schema.json",
    "version": f"{FABRIC}/item/report/definition/versionMetadata/1.0.0/schema.json",
    "pages": f"{FABRIC}/item/report/definition/pagesMetadata/1.1.0/schema.json",
    "page": f"{FABRIC}/item/report/definition/page/2.1.0/schema.json",
    "visual": f"{FABRIC}/item/report/definition/visualContainer/2.14.0/schema.json",
    "platform": f"{FABRIC}/gitIntegration/platformProperties/2.0.0/schema.json",
    "pbism": f"{FABRIC}/item/semanticModel/definitionProperties/1.0.0/schema.json",
    "pbip": f"{FABRIC}/pbip/pbipProperties/1.0.0/schema.json",
}
TMDL_TYPES = {"string": "string", "int64": "int64", "double": "double", "date": "dateTime"}
M_TYPES = {"string": "type text", "int64": "Int64.Type", "double": "type number", "date": "type date"}
SORT_BY = {("dim_month", "month_label"): "month"}
CALCULATED = {  # (table, column): DAX
    ("dim_metric", "metric_label"): 'dim_metric[metric_id] & " " & dim_metric[short_name]',
}

RED, AMBER, GREEN, GREY = "#D64550", "#F2B134", "#7FBF7F", "#E6E6E6"


@dataclass
class Measure:
    name: str
    expression: str
    fmt: str = ""
    folder: str = ""
    description: str = ""


MEASURE_LIST = [
    Measure("Subjects Screened", "COUNTROWS(subjects)", "#,0", "Enrollment"),
    Measure("Subjects Randomized", 'CALCULATE(COUNTROWS(subjects), subjects[randomized] = "Y")', "#,0", "Enrollment"),
    Measure("Screen Failure %",
            'DIVIDE(CALCULATE(COUNTROWS(subjects), subjects[screening_outcome] = "Screen failure"), '
            'CALCULATE(COUNTROWS(subjects), subjects[screening_outcome] <> "Pending"))', "0.0%", "Enrollment"),
    Measure("Protocol Deviations", "COUNTROWS(protocol_deviations)", "#,0", "Conduct"),
    Measure("Important PDs", 'CALCULATE(COUNTROWS(protocol_deviations), protocol_deviations[important] = "Y")',
            "#,0", "Conduct"),
    Measure("Open Queries", 'CALCULATE(COUNTROWS(queries), queries[query_status] = "Open")', "#,0", "Data"),
    Measure("QTLs at Action (latest)",
            'CALCULATE(DISTINCTCOUNT(qtl_monthly[metric_id]), qtl_monthly[is_latest] = "Y", '
            'qtl_monthly[status] = "Action")', "0", "QTL",
            "Study QTLs whose monthly or cumulative point is at Action in the latest month."),
    Measure("Red Site KRIs (latest)",
            'CALCULATE(COUNTROWS(kri_site_monthly), kri_site_monthly[is_latest] = "Y", kri_site_monthly[rag] = "Red")',
            "0", "KRI"),
    Measure("Red KRI Flags", 'CALCULATE(COUNTROWS(kri_site_monthly), kri_site_monthly[rag] = "Red")', "0", "KRI"),
    Measure("Amber KRI Flags", 'CALCULATE(COUNTROWS(kri_site_monthly), kri_site_monthly[rag] = "Amber")', "0", "KRI"),
    Measure("Sites at Red", 'CALCULATE(COUNTROWS(site_risk_summary), site_risk_summary[overall_rag] = "Red")', "0",
            "KRI"),
    Measure("KRI Value", "MIN(kri_site_monthly[site_value])", "0.0", "KRI",
            "Site value of the KRI (% or per 100, see dim_metric[unit])."),
    Measure("KRI RAG Colour",
            f'SWITCH(MAX(kri_site_monthly[rag_score]), 2, "{RED}", 1, "{AMBER}", 0, "{GREEN}", "{GREY}")', "",
            "KRI", "Background colour of the heatmap: Red / Amber / Green, grey when insufficient data."),
    Measure("Signals Detected", 'CALCULATE(DISTINCTCOUNT(signal_detection[signal_id]), signal_detection[detected] = "Y")',
            "0", "Signals"),
]


def lineage(*parts: str) -> str:
    return str(uuid.uuid5(NAMESPACE, "/".join(parts)))


def hexname(*parts: str) -> str:
    return uuid.uuid5(NAMESPACE, "/".join(("pbir",) + parts)).hex[:20]


def quote(name: str) -> str:
    return name if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) else "'" + name.replace("'", "''") + "'"


def m_string(text: str) -> str:
    return '"' + text.replace('"', '""') + '"'


# -- semantic model --------------------------------------------------------------------------------

def model_columns() -> dict[str, set[str]]:
    cols = {t: {c for c, _, _ in spec["columns"]} for t, spec in TABLES.items()}
    for (t, c) in CALCULATED:
        cols[t].add(c)
    cols[MEASURES] = set()
    return cols


def _partition(table: str) -> list[str]:
    spec = TABLES[table]["columns"]
    typed = ", ".join(f"{{{m_string(c)}, {M_TYPES[k]}}}" for c, k, _ in spec)
    non_text = ", ".join(m_string(c) for c, k, _ in spec if k != "string")
    lines = [
        "let",
        f'    Source = Csv.Document(File.Contents({PARAMETER} & "\\{table}.csv"), [Delimiter=",", Encoding=65001, '
        "QuoteStyle=QuoteStyle.Csv]),",
        '    #"Promoted Headers" = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),',
    ]
    step = '#"Promoted Headers"'
    if non_text:
        lines.append(f'    #"Blanks To Null" = Table.ReplaceValue({step}, "", null, Replacer.ReplaceValue, {{{non_text}}}),')
        step = '#"Blanks To Null"'
    lines += [f'    #"Changed Type" = Table.TransformColumnTypes({step}, {{{typed}}}, "en-US")', "in",
              '    #"Changed Type"']
    return lines


def _block(lines: list[str], indent: int) -> list[str]:
    return ["\t" * indent + line if line.strip() else "" for line in lines]


def table_tmdl(table: str) -> str:
    lines = [f"table {quote(table)}", f"\tlineageTag: {lineage('table', table)}", ""]
    for c, kind, desc in TABLES[table]["columns"]:
        lines += [f"\t/// {desc}", f"\tcolumn {quote(c)}", f"\t\tdataType: {TMDL_TYPES[kind]}"]
        if kind == "date":
            lines.append("\t\tformatString: yyyy-mm-dd")
        elif kind == "int64":
            lines.append("\t\tformatString: 0")
        lines += [f"\t\tlineageTag: {lineage('column', table, c)}", "\t\tsummarizeBy: none", f"\t\tsourceColumn: {c}"]
        if (table, c) in SORT_BY:
            lines.append(f"\t\tsortByColumn: {SORT_BY[(table, c)]}")
        lines += ["", "\t\tannotation SummarizationSetBy = User", ""]
        if kind == "date":
            lines += ["\t\tannotation UnderlyingDateTimeDataType = Date", ""]
    for (t, c), dax in CALCULATED.items():
        if t == table:
            lines += [f"\tcolumn {quote(c)} = {dax}", f"\t\tlineageTag: {lineage('column', table, c)}",
                      "\t\tsummarizeBy: none", "", "\t\tannotation SummarizationSetBy = Automatic", ""]
    lines += [f"\tpartition {quote(table)} = m", "\t\tmode: import", "\t\tsource ="]
    lines += _block(_partition(table), 4)
    lines += ["", "\tannotation PBI_ResultType = Table", ""]
    return "\n".join(lines)


def measures_tmdl() -> str:
    lines = [f"table {MEASURES}", f"\tlineageTag: {lineage('table', MEASURES)}", ""]
    for m in MEASURE_LIST:
        if m.description:
            lines.append(f"\t/// {m.description}")
        lines.append(f"\tmeasure {quote(m.name)} = {m.expression}")
        if m.fmt:
            lines.append(f"\t\tformatString: {m.fmt}")
        if m.folder:
            lines.append(f"\t\tdisplayFolder: {m.folder}")
        lines += [f"\t\tlineageTag: {lineage('measure', m.name)}", ""]
    lines += [f"\tcolumn Column1", "\t\tdataType: string", "\t\tisHidden", f"\t\tlineageTag: {lineage('column', MEASURES, 'Column1')}",
              "\t\tsummarizeBy: none", "\t\tsourceColumn: Column1", "", "\t\tannotation SummarizationSetBy = Automatic", ""]
    lines += [f"\tpartition {MEASURES} = m", "\t\tmode: import", "\t\tsource ="]
    lines += _block(["let", '    Source = #table(type table [Column1 = text], {})', "in", "    Source"], 4)
    lines += ["", "\tannotation PBI_ResultType = Table", ""]
    return "\n".join(lines)


def relationships_tmdl() -> str:
    lines = []
    for many, many_col, one, one_col in RELATIONSHIPS:
        lines += [f"relationship {lineage('relationship', many, many_col, one, one_col)}",
                  f"\tfromColumn: {quote(many)}.{quote(many_col)}", f"\ttoColumn: {quote(one)}.{quote(one_col)}", ""]
    return "\n".join(lines)


def model_tmdl() -> str:
    tables = list(TABLES) + [MEASURES]
    order = json.dumps([PARAMETER] + tables, separators=(",", ":"))
    lines = ["model Model", "\tculture: en-US", "\tdefaultPowerBIDataSourceVersion: powerBI_V3",
             "\tsourceQueryCulture: en-US", "\tdataAccessOptions", "\t\tlegacyRedirects", "\t\treturnErrorValuesAsNull",
             "", f"annotation PBI_QueryOrder = {order}", "", "annotation __PBI_TimeIntelligenceEnabled = 0", "",
             'annotation PBI_ProTooling = ["DevMode"]', ""]
    lines += [f"ref table {quote(t)}" for t in tables]
    return "\n".join(lines) + "\n"


def expressions_tmdl(folder: str = DATA_FOLDER) -> str:
    return "\n".join([
        f"expression {PARAMETER} = {m_string(folder)} meta [IsParameterQuery=true, Type=\"Text\", "
        "IsParameterQueryRequired=true]",
        f"\tlineageTag: {lineage('expression', PARAMETER)}", "", "\tannotation PBI_NavigationStepName = Navigation", "",
        "\tannotation PBI_ResultType = Text", ""])


# -- report JSON helpers ---------------------------------------------------------------------------

def col(entity: str, prop: str) -> dict:
    return {"Column": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}}


def msr(prop: str) -> dict:
    return {"Measure": {"Expression": {"SourceRef": {"Entity": MEASURES}}, "Property": prop}}


_AGG = {0: "Sum", 1: "Avg", 2: "Count", 3: "Min", 4: "Max"}


def agg(entity: str, prop: str, function: int = 0) -> dict:
    return {"Aggregation": {"Expression": col(entity, prop), "Function": function}}


def entity_property(f: dict) -> tuple[str, str]:
    for kind in ("Column", "Measure"):
        if kind in f:
            return f[kind]["Expression"]["SourceRef"]["Entity"], f[kind]["Property"]
    return entity_property(f["Aggregation"]["Expression"])


def query_ref(f: dict) -> str:
    entity, prop = entity_property(f)
    if "Aggregation" in f:
        return f"{_AGG[f['Aggregation']['Function']]}({entity}.{prop})"
    return f"{entity}.{prop}"


def proj(f: dict, display: str = "", active: bool | None = None) -> dict:
    out: dict[str, Any] = {"field": f, "queryRef": query_ref(f), "nativeQueryRef": display or entity_property(f)[1]}
    if active is not None:
        out["active"] = active
    if display:
        out["displayName"] = display
    return out


def lit(value: str) -> dict:
    return {"expr": {"Literal": {"Value": value}}}


def txt(value: str) -> dict:
    return lit("'" + value.replace("'", "''") + "'")


def boolean(value: bool) -> dict:
    return lit("true" if value else "false")


def num(value: float) -> dict:
    return lit(f"{value:g}D")


def title(value: str, size: int = 12) -> dict:
    return {"title": [{"properties": {"show": boolean(True), "text": txt(value), "fontSize": num(size),
                                      "titleWrap": boolean(True)}}]}


def _in(f: dict, alias: str, values: list[str]) -> dict:
    ref = copy.deepcopy(f)
    kind = "Column" if "Column" in ref else "Measure"
    ref[kind]["Expression"] = {"SourceRef": {"Source": alias}}
    return {"In": {"Expressions": [ref], "Values": [[{"Literal": {"Value": "'" + v.replace("'", "''") + "'"}}]
                                                    for v in values]}}


def filter_in(name: str, f: dict, values: list[str]) -> dict:
    entity, _ = entity_property(f)
    alias = entity.lstrip("_")[:1].lower()
    return {"name": name, "field": f, "type": "Categorical", "howCreated": "User",
            "filter": {"Version": 2, "From": [{"Name": alias, "Entity": entity, "Type": 0}],
                       "Where": [{"Condition": _in(f, alias, values)}]}}


def selection(f: dict, values: list[str]) -> dict:
    entity, _ = entity_property(f)
    alias = entity.lstrip("_")[:1].lower()
    return {"properties": {"filter": {"filter": {"Version": 2, "From": [{"Name": alias, "Entity": entity, "Type": 0}],
                                                 "Where": [{"Condition": _in(f, alias, values)}]}}}}


@dataclass
class Visual:
    key: str
    visual_type: str
    pos: tuple[float, float, float, float]
    roles: dict[str, list[dict]] = field(default_factory=dict)
    objects: dict[str, list] = field(default_factory=dict)
    container: dict[str, list] = field(default_factory=dict)
    filters: list[dict] = field(default_factory=list)
    sort: list[dict] = field(default_factory=list)

    def build(self, page: str, z: int) -> dict:
        x, y, w, h = self.pos
        visual: dict[str, Any] = {"visualType": self.visual_type}
        if self.roles:
            visual["query"] = {"queryState": {r: {"projections": p} for r, p in self.roles.items()}}
            if self.sort:
                visual["query"]["sortDefinition"] = {"sort": self.sort, "isDefaultSort": True}
        if self.objects:
            visual["objects"] = self.objects
        if self.container:
            visual["visualContainerObjects"] = self.container
        visual["drillFilterOtherVisuals"] = True
        out: dict[str, Any] = {"$schema": SCHEMAS["visual"], "name": hexname(page, self.key),
                               "position": {"x": x, "y": y, "z": z, "height": h, "width": w, "tabOrder": z},
                               "visual": visual}
        if self.filters:
            out["filterConfig"] = {"filters": [f | {"name": hexname(page, self.key, f["name"])} for f in self.filters]}
        return out


def textbox(key: str, pos: tuple, paragraphs: list[str], first_size: str = "16pt") -> Visual:
    paras = []
    for i, value in enumerate(paragraphs):
        style = {"fontWeight": "bold", "fontSize": first_size} if i == 0 else {"fontSize": "10pt"}
        paras.append({"textRuns": [{"value": value, "textStyle": style}]})
    return Visual(key, "textbox", pos, objects={"general": [{"properties": {"paragraphs": paras}}]})


def card(key: str, pos: tuple, f: dict, caption: str) -> Visual:
    value = {"fontSize": lit("20D"), "horizontalAlignment": txt("center"), "labelDisplayUnits": lit("1D")}
    return Visual(key, "cardVisual", pos, {"Data": [proj(f)]},
                  {"label": [{"properties": {"show": boolean(False)}, "selector": {"id": "default"}}],
                   "value": [{"properties": value, "selector": {"id": "default"}}]}, title(caption, 10))


def slicer(key: str, pos: tuple, f: dict, caption: str, single: bool = False, selected: list[str] | None = None,
           filters: list[dict] | None = None) -> Visual:
    objects: dict[str, list] = {"data": [{"properties": {"mode": txt("Dropdown")}}],
                                "header": [{"properties": {"show": boolean(False)}}]}
    if single:
        objects["selection"] = [{"properties": {"strictSingleSelect": boolean(True)}}]
    if selected:
        objects["general"] = [selection(f, selected)]
    return Visual(key, "slicer", pos, {"Values": [proj(f, active=True)]}, objects, title(caption), filters or [])


def chart(key: str, vtype: str, pos: tuple, caption: str, roles: dict[str, list[dict]], sort_by: dict | None = None,
          descending: bool = True, filters: list[dict] | None = None, labels: bool = False) -> Visual:
    sort = [{"field": sort_by, "direction": "Descending" if descending else "Ascending"}] if sort_by else []
    objects = {"labels": [{"properties": {"show": boolean(labels)}}]}
    return Visual(key, vtype, pos, roles, objects, title(caption), filters or [], sort)


def table(key: str, pos: tuple, caption: str, fields: list[dict], filters: list[dict] | None = None,
          sort_by: dict | None = None, descending: bool = False, names: dict[int, str] | None = None) -> Visual:
    names = names or {}
    sort = [{"field": sort_by, "direction": "Descending" if descending else "Ascending"}] if sort_by else []
    return Visual(key, "tableEx", pos, {"Values": [proj(f, names.get(i, "")) for i, f in enumerate(fields)]},
                  {"total": [{"properties": {"totals": boolean(False)}}],
                   "values": [{"properties": {"wordWrap": boolean(True)}}],
                   "columnHeaders": [{"properties": {"wordWrap": boolean(True)}}]},
                  title(caption), filters or [], sort)


@dataclass
class Page:
    key: str
    display: str
    visuals: list[Visual]
    no_filter: list[tuple[str, str]] = field(default_factory=list)

    @property
    def name(self) -> str:
        return hexname("page", self.key)

    def build(self) -> tuple[dict, list[dict]]:
        visuals = [v.build(self.name, i * 1000) for i, v in enumerate(self.visuals, start=1)]
        page: dict[str, Any] = {"$schema": SCHEMAS["page"], "name": self.name, "displayName": self.display,
                                "displayOption": "FitToPage", "height": PAGE_H, "width": PAGE_W}
        if self.no_filter:
            names = {v.key: hexname(self.name, v.key) for v in self.visuals}
            page["visualInteractions"] = [{"source": names[s], "target": names[t], "type": "NoFilter"}
                                          for s, t in self.no_filter]
        return page, visuals


# -- pages -----------------------------------------------------------------------------------------

MONTH = col("dim_month", "month_label")
SITE = col("dim_site", "site_label")
COUNTRY = col("dim_country", "country")
METRIC = col("dim_metric", "metric_name")
METRIC_LABEL = col("dim_metric", "metric_label")
STUDY_QTL = [filter_in("level", col("dim_metric", "level"), ["Study QTL"])]
SITE_KRI = [filter_in("level", col("dim_metric", "level"), ["Site KRI"])]
LATEST_QTL = [filter_in("latest", col("qtl_monthly", "is_latest"), ["Y"])]
LATEST_KRI = [filter_in("latest", col("kri_site_monthly", "is_latest"), ["Y"])]
BANNER = "SYNTHETIC DATA - fictitious study RENAL-PD-301, data cut 31 Oct 2026"


def _header(page_title: str) -> Visual:
    return textbox("title", (16, 8, 1248, 56), [page_title, BANNER])


def overview() -> Page:
    cards = [("Subjects Screened", "Screened"), ("Subjects Randomized", "Randomized"),
             ("Screen Failure %", "Screen failure %"), ("QTLs at Action (latest)", "Study QTLs at Action"),
             ("Red Site KRIs (latest)", "Red site KRIs (latest)"), ("Sites at Red", "Sites at Red"),
             ("Signals Detected", "Injected signals detected")]
    visuals = [_header(f"{TAGLINE}  |  RBQM leadership overview")]
    width = (1248 - 6 * 8) / 7
    for i, (m, caption) in enumerate(cards):
        visuals.append(card(f"card{i}", (16 + i * (width + 8), 72, width, 96), msr(m), caption))
    visuals.append(table("qtl_latest", (16, 176, 760, 260), "Study QTLs at the data cut (vs frozen historical baseline)",
                         [METRIC, col("qtl_monthly", "series"), agg("qtl_monthly", "x"), agg("qtl_monthly", "n"),
                          agg("qtl_monthly", "rate_pct", 1), agg("qtl_monthly", "baseline_pct", 1),
                          agg("qtl_monthly", "action_limit_pct", 1), col("qtl_monthly", "status")],
                         LATEST_QTL, names={2: "x", 3: "n", 4: "Rate %", 5: "Baseline %", 6: "Action limit %",
                                            7: "Status"}))
    visuals.append(chart("risk", "clusteredBarChart", (784, 176, 480, 260), "Site risk score (3 x Red + Amber KRIs)",
                         {"Category": [proj(SITE)], "Y": [proj(agg("site_risk_summary", "risk_score"), "Risk score")]},
                         agg("site_risk_summary", "risk_score"), True,
                         [{"name": "top", "field": SITE, "type": "TopN", "filter": _top_filter()}], labels=True))
    visuals.append(chart("flags", "clusteredColumnChart", (16, 444, 1248, 268), "Site KRI flags per month",
                         {"Category": [proj(MONTH)], "Y": [proj(msr("Red KRI Flags")), proj(msr("Amber KRI Flags"))]},
                         MONTH, False))
    return Page("overview", "Leadership overview", visuals)


def _top_filter() -> dict:
    sub = {"Version": 2, "From": [{"Name": "d", "Entity": "dim_site", "Type": 0},
                                  {"Name": "s", "Entity": "site_risk_summary", "Type": 0}],
           "Select": [{"Column": {"Expression": {"SourceRef": {"Source": "d"}}, "Property": "site_label"},
                       "Name": "field"}],
           "OrderBy": [{"Direction": 2, "Expression": {"Aggregation": {"Expression": {"Column": {
               "Expression": {"SourceRef": {"Source": "s"}}, "Property": "risk_score"}}, "Function": 0}}}],
           "Top": 12}
    return {"Version": 2, "From": [{"Name": "subquery", "Expression": {"Subquery": {"Query": sub}}, "Type": 2},
                                   {"Name": "d", "Entity": "dim_site", "Type": 0}],
            "Where": [{"Condition": {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "d"}},
                                                                        "Property": "site_label"}}],
                                            "Table": {"SourceRef": {"Source": "subquery"}}}}}]}


def qtl_page() -> Page:
    q = "qtl_monthly"
    visuals = [
        _header("Study QTL control charts"),
        slicer("metric", (16, 72, 420, 64), METRIC, "Study QTL", True,
               ["Visits with an important protocol deviation"], STUDY_QTL),
        slicer("series", (444, 72, 200, 64), col(q, "series"), "Series", True, ["Monthly"]),
        textbox("help", (652, 72, 612, 64), ["How to read", "Rate above the warning line = Warning; above the action "
                                             "line (or two Monthly warnings in a row) = Action. Limits widen when "
                                             "the month has few observations. EWMA is advisory."], "10pt"),
        chart("rate", "lineChart", (16, 144, 760, 300), "Observed rate vs baseline and limits (%)",
              {"Category": [proj(MONTH)], "Y": [proj(agg(q, "rate_pct", 1), "Observed %"),
                                                proj(agg(q, "baseline_pct", 1), "Baseline %"),
                                                proj(agg(q, "warning_limit_pct", 1), "Warning limit %"),
                                                proj(agg(q, "action_limit_pct", 1), "Action limit %")]}, MONTH, False),
        chart("ewma", "lineChart", (784, 144, 480, 300), "EWMA (Monthly series only, advisory)",
              {"Category": [proj(MONTH)], "Y": [proj(agg(q, "ewma_pct", 1), "EWMA %"),
                                                proj(agg(q, "baseline_pct", 1), "Baseline %"),
                                                proj(agg(q, "ewma_limit2_pct", 1), "2-sigma %"),
                                                proj(agg(q, "ewma_limit3_pct", 1), "3-sigma %")]}, MONTH, False),
        table("points", (16, 452, 760, 260), "Points", [MONTH, agg(q, "x"), agg(q, "n"), agg(q, "rate_pct", 1),
                                                         agg(q, "tail_p", 3), col(q, "status"), col(q, "status_rule")],
              sort_by=MONTH, names={1: "x", 2: "n", 3: "Rate %", 4: "Tail p", 5: "Status", 6: "Rule"}),
        table("baseline", (784, 452, 480, 260), "Frozen Phase I baseline (3 completed studies)",
              [METRIC, agg("qtl_baseline", "points"), agg("qtl_baseline", "baseline_pct", 1),
               agg("qtl_baseline", "phi", 1), agg("qtl_baseline", "drift_p", 1)],
              names={1: "Months", 2: "Baseline %", 3: "Over-dispersion (phi)", 4: "Drift p"}),
    ]
    return Page("qtl", "QTL control charts", visuals)


def heatmap_page() -> Page:
    k = "kri_site_monthly"
    value = msr("KRI Value")
    matrix = Visual("heat", "pivotTable", (16, 144, 1248, 400),
                    {"Rows": [proj(SITE, active=True)], "Columns": [proj(METRIC_LABEL)], "Values": [proj(value)]},
                    {"values": [{"properties": {"backColor": {"solid": {"color": {"expr": msr("KRI RAG Colour")}}}},
                                 "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}],
                                              "metadata": query_ref(value)}}],
                     "subTotals": [{"properties": {"rowSubtotals": boolean(False), "columnSubtotals": boolean(False)}}],
                     "total": [{"properties": {"totals": boolean(False)}}],
                     "columnHeaders": [{"properties": {"wordWrap": boolean(True)}}]},
                    title("Site x KRI heatmap (value; colour = RAG vs the other sites)"), SITE_KRI,
                    [{"field": SITE, "direction": "Ascending"}])
    visuals = [
        _header("Site KRI heatmap"),
        slicer("month", (16, 72, 260, 64), MONTH, "Month", True, [LATEST_LABEL]),
        slicer("country", (284, 72, 260, 64), COUNTRY, "Country"),
        textbox("legend", (552, 72, 712, 64), ["Colour key", "Red: tail p < 0.005; Amber: tail p < 0.05 (vs the other "
                                               "sites, leave-one-out); Green: no evidence; grey: too little data. "
                                               "Cumulative to the month (KRI-01 last 6 months, KRI-08 snapshot, "
                                               "KRI-09 last 3 months)."],
                "10pt"),
        matrix,
        table("flags", (16, 552, 1248, 160), "Amber / Red site KRIs in the month",
              [SITE, METRIC, agg(k, "numerator"), agg(k, "denominator"), agg(k, "site_value", 1),
               agg(k, "reference_value", 1), agg(k, "observed_to_expected", 1), agg(k, "tail_p", 3),
               agg(k, "q_value", 3), col(k, "rag")],
              [filter_in("rag", col(k, "rag"), ["Red", "Amber"])] + SITE_KRI, agg(k, "tail_p", 3),
              names={2: "Numerator", 3: "Denominator", 4: "Site", 5: "Other sites", 6: "Obs / exp", 7: "Tail p",
                     8: "BH q", 9: "RAG"}),
    ]
    return Page("heatmap", "Site KRI heatmap", visuals)


def site_page() -> Page:
    k = "kri_site_monthly"
    visuals = [
        _header("Site drill-down"),
        slicer("site", (16, 72, 260, 64), SITE, "Site", True, ["Site 107"]),
        slicer("kri", (284, 72, 360, 64), METRIC_LABEL, "Site KRI", True, ["KRI-01 Screen fail"], SITE_KRI),
        textbox("help", (652, 72, 612, 64), ["Funnel", "Each dot is a site at the data cut: the KRI value against its "
                                             "denominator. Small sites scatter more; the site slicer does not filter "
                                             "the funnel."], "10pt"),
        chart("trend", "lineChart", (16, 144, 620, 290), "Site vs the other sites over time",
              {"Category": [proj(MONTH)], "Y": [proj(agg(k, "site_value", 1), "Site"),
                                                proj(agg(k, "reference_value", 1), "Other sites")]}, MONTH, False),
        Visual("funnel", "scatterChart", (644, 144, 620, 290),
               {"Category": [proj(SITE)], "X": [proj(agg(k, "denominator"), "Denominator")],
                "Y": [proj(agg(k, "site_value", 1), "Site value")]}, {}, title("Funnel at the data cut (all sites)"),
               LATEST_KRI),
        table("kris", (16, 442, 760, 270), "All KRIs of the site at the data cut",
              [METRIC_LABEL, agg(k, "numerator"), agg(k, "denominator"), agg(k, "site_value", 1),
               agg(k, "reference_value", 1), agg(k, "tail_p", 3), agg(k, "q_value", 3), col(k, "rag")],
              LATEST_KRI, METRIC_LABEL,
              names={1: "Numerator", 2: "Denominator", 3: "Site", 4: "Other sites", 5: "Tail p", 6: "BH q", 7: "RAG"}),
        table("pds", (784, 442, 480, 270), "Protocol deviations of the site",
              [col("protocol_deviations", "pd_date"), col("protocol_deviations", "category"),
               col("protocol_deviations", "description"), col("protocol_deviations", "important")],
              sort_by=col("protocol_deviations", "pd_date"), descending=True),
    ]
    return Page("site", "Site drill-down", visuals, no_filter=[("site", "funnel"), ("kri", "kris")])


def enrollment_page() -> Page:
    e, s = "enrollment_tracking", "subjects"
    visuals = [
        _header("Enrollment and screening"),
        slicer("country", (16, 72, 260, 64), COUNTRY, "Country"),
        slicer("site", (284, 72, 260, 64), SITE, "Site"),
        card("screened", (552, 72, 230, 64), msr("Subjects Screened"), "Screened"),
        card("randomized", (790, 72, 230, 64), msr("Subjects Randomized"), "Randomized"),
        card("sf", (1028, 72, 236, 64), msr("Screen Failure %"), "Screen failure %"),
        chart("plan", "lineChart", (16, 144, 760, 290), "Cumulative randomized vs plan",
              {"Category": [proj(MONTH)], "Y": [proj(agg(e, "actual_randomized_cum"), "Actual"),
                                                proj(agg(e, "planned_randomized_cum"), "Plan")]}, MONTH, False),
        chart("reasons", "clusteredBarChart", (784, 144, 480, 290), "Screen failure reasons",
              {"Category": [proj(col(s, "screen_fail_reason"))], "Y": [proj(agg(s, "subject_id", 2), "Subjects")]},
              agg(s, "subject_id", 2), True, [filter_in("sf", col(s, "screening_outcome"), ["Screen failure"])], True),
        chart("screening", "clusteredColumnChart", (16, 442, 760, 270), "Screening outcomes by month of screening",
              {"Category": [proj(MONTH)], "Series": [proj(col(s, "screening_outcome"))],
               "Y": [proj(agg(s, "subject_id", 2), "Subjects")]}, MONTH, False),
        chart("stage", "clusteredBarChart", (784, 442, 480, 270), "Subjects by furthest stage reached",
              {"Category": [proj(col(s, "funnel_stage"))], "Y": [proj(agg(s, "subject_id", 2), "Subjects")]},
              agg(s, "subject_id", 2), True, labels=True),
    ]
    return Page("enrollment", "Enrollment & screening", visuals)


def signals_page() -> Page:
    a, d = "signals_answer_key", "signal_detection"
    visuals = [
        _header("Injected signals and detection (answer key)"),
        table("key", (16, 72, 1248, 200), "What was injected into the synthetic data",
              [col(a, "signal_id"), col(a, "signal_name"), col(a, "scope"), col(a, "site_id"), col(a, "start_month"),
               col(a, "effect_size"), col(a, "expected_metrics"), col(a, "story")], sort_by=col(a, "signal_id")),
        table("detect", (16, 280, 1248, 200), "When the QTL / KRI method caught it",
              [col(d, "signal_id"), col(d, "metric_id"), col(d, "site_id"), col(d, "start_month"),
               col(d, "first_flag_month"), agg(d, "months_to_flag", 3), col(d, "first_action_month"),
               agg(d, "months_to_action", 3), col(d, "latest_status")], sort_by=col(d, "signal_id"),
              names={5: "Months to flag", 7: "Months to action"}),
        chart("flags", "clusteredColumnChart", (16, 488, 1248, 224), "Site KRI flags per month (all sites)",
              {"Category": [proj(MONTH)], "Y": [proj(msr("Red KRI Flags")), proj(msr("Amber KRI Flags"))]},
              MONTH, False),
    ]
    return Page("signals", "Signals & actions", visuals)


def method_page() -> Page:
    m = "dim_metric"
    text = [
        "Methodology: risk-based quality management with QTLs and KRIs",
        "Study QTLs: a Phase I baseline is fitted on 3 completed prior studies and frozen before the study starts; each month the observed count is judged by its exact beta-binomial tail. "
        "Over-dispersion (phi) widens the limits so month-to-month noise is not flagged.",
        "Warning: tail p < 0.05. Action: tail p < 0.005, or two Monthly warnings in a row. EWMA is advisory. "
        "Months with fewer observations than the minimum are Insufficient, not OK.",
        "Site KRIs compare each site with the other sites (leave-one-out): beta-binomial for proportions, Poisson "
        "or negative binomial for rates when the sites are over-dispersed. Amber p < 0.05, Red p < 0.005; BH q-values per "
        "KRI and month show how many flags chance alone explains. Cumulative KRIs are autocorrelated, so the "
        "two-in-a-row rule is not applied to them.",
        "Caveats: small denominators; 13 KRIs x 40 sites means about 1 in 20 Amber flags are expected by chance; "
        "all data are SYNTHETIC.",
    ]
    visuals = [
        textbox("text", (16, 8, 1248, 250), text),
        table("metrics", (16, 266, 1248, 446), "Metric definitions",
              [col(m, "metric_id"), col(m, "level"), col(m, "metric_name"), col(m, "numerator"), col(m, "denominator"),
               col(m, "method"), col(m, "warning_rule"), col(m, "action_rule"), col(m, "method_rationale")],
              sort_by=col(m, "metric_id")),
    ]
    return Page("method", "Methodology", visuals)


def pages() -> list[Page]:
    return [overview(), qtl_page(), heatmap_page(), site_page(), enrollment_page(), signals_page(), method_page()]


# -- writer ----------------------------------------------------------------------------------------

_WRITTEN: set[Path] = set()


def _text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.is_file() or path.read_text(encoding="utf-8") != text:
        path.write_text(text, encoding="utf-8")
    _WRITTEN.add(path.resolve())


def _json(path: Path, data: Any) -> None:
    _text(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def _prune(out: Path) -> None:
    """Delete files of an earlier run that this run did not write (OneDrive may lock folders, so no rmtree)."""
    for path in sorted(out.rglob("*"), key=lambda p: len(p.parts), reverse=True):
        if ".pbi" in path.parts:
            continue
        if path.is_file() and path.resolve() not in _WRITTEN:
            path.unlink()
        elif path.is_dir() and not any(path.iterdir()):
            try:
                path.rmdir()
            except OSError:
                pass


def platform(kind: str) -> dict:
    return {"$schema": SCHEMAS["platform"], "metadata": {"type": kind, "displayName": NAME},
            "config": {"version": "2.0", "logicalId": lineage("item", kind, NAME)}}


def report_json() -> dict:
    return {
        "$schema": SCHEMAS["report"],
        "themeCollection": {"baseTheme": {"name": THEME, "reportVersionAtImport": {"visual": "1.8.95",
                                                                                    "report": "2.0.95",
                                                                                    "page": "1.3.95"},
                                          "type": "SharedResources"}},
        "objects": {"section": [{"properties": {"verticalAlignment": lit("'Top'")}}],
                    "outspacePane": [{"properties": {"expanded": lit("false")}}]},
        "resourcePackages": [{"name": "SharedResources", "type": "SharedResources",
                              "items": [{"name": THEME, "path": f"BaseThemes/{THEME}.json", "type": "BaseTheme"}]}],
        "settings": {"useStylableVisualContainerHeader": True, "exportDataMode": "AllowSummarized",
                     "defaultDrillFilterOtherVisuals": True, "allowChangeFilterTypes": True,
                     "useEnhancedTooltips": True, "useDefaultAggregateDisplayName": True},
    }


def write_pbip(out: Path) -> dict[str, int]:
    if out.exists() and any(out.iterdir()) and not (out / f"{NAME}.pbip").is_file():
        raise RuntimeError(f"{out} exists but is not a generated {NAME} folder; not overwriting")
    _WRITTEN.clear()
    _json(out / f"{NAME}.pbip", {"$schema": SCHEMAS["pbip"], "version": "1.0",
                                 "artifacts": [{"report": {"path": f"{NAME}.Report"}}],
                                 "settings": {"enableAutoRecovery": True}})
    _text(out / ".gitignore", "**/.pbi/localSettings.json\n**/.pbi/cache.abf\n")
    sm = out / f"{NAME}.SemanticModel"
    definition = sm / "definition"
    _json(sm / ".platform", platform("SemanticModel"))
    _json(sm / "definition.pbism", {"$schema": SCHEMAS["pbism"], "version": "4.2", "settings": {}})
    _text(definition / "database.tmdl", "database\n\tcompatibilityLevel: 1606\n\n")
    _text(definition / "model.tmdl", model_tmdl())
    _text(definition / "expressions.tmdl", expressions_tmdl())
    _text(definition / "relationships.tmdl", relationships_tmdl())
    for t in TABLES:
        _text(definition / "tables" / f"{t}.tmdl", table_tmdl(t))
    _text(definition / "tables" / f"{MEASURES}.tmdl", measures_tmdl())

    rp = out / f"{NAME}.Report"
    rdef = rp / "definition"
    _json(rp / ".platform", platform("Report"))
    _json(rp / "definition.pbir", {"$schema": SCHEMAS["pbir"], "version": "4.0",
                                   "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}}})
    _json(rdef / "report.json", report_json())
    _json(rdef / "version.json", {"$schema": SCHEMAS["version"], "version": "2.0.0"})
    built = [p.build() for p in pages()]
    _json(rdef / "pages" / "pages.json", {"$schema": SCHEMAS["pages"], "pageOrder": [p["name"] for p, _ in built],
                                          "activePageName": built[0][0]["name"]})
    n_visuals = 0
    for page, visuals in built:
        _json(rdef / "pages" / page["name"] / "page.json", page)
        for v in visuals:
            _json(rdef / "pages" / page["name"] / "visuals" / v["name"] / "visual.json", v)
            n_visuals += 1
    theme = rp / "StaticResources" / "SharedResources" / "BaseThemes" / f"{THEME}.json"
    _text(theme, (HERE / "case_studies" / "shared" / "theme" / f"{THEME}.json").read_text(encoding="utf-8"))
    _prune(out)
    return {"tables": len(TABLES) + 1, "relationships": len(RELATIONSHIPS), "measures": len(MEASURE_LIST),
            "pages": len(built), "visuals": n_visuals}


# -- check -----------------------------------------------------------------------------------------

def field_refs(node: Any, aliases: dict[str, str] | None = None) -> Iterator[tuple[str, str, str]]:
    aliases = dict(aliases or {})
    if isinstance(node, dict):
        for item in node.get("From", []) if isinstance(node.get("From"), list) else []:
            if "Entity" in item:
                aliases[item["Name"]] = item["Entity"]
        for kind in ("Column", "Measure"):
            ref = node.get(kind)
            if isinstance(ref, dict) and "Property" in ref and isinstance(ref.get("Expression"), dict):
                source = ref["Expression"].get("SourceRef", {})
                entity = source.get("Entity") or aliases.get(source.get("Source", ""), "")
                if entity:
                    yield kind, entity, ref["Property"]
        for value in node.values():
            yield from field_refs(value, aliases)
    elif isinstance(node, list):
        for value in node:
            yield from field_refs(value, aliases)


_DAX_COL = re.compile(r"(?:'([^']+)'|\b([A-Za-z_][A-Za-z0-9_]*))\[([^\]]+)\]")


def check_pbip(out: Path) -> list[str]:
    problems = []
    cols = model_columns()
    measures = {m.name for m in MEASURE_LIST}
    for path in out.rglob("*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            problems.append(f"pbip: {path.relative_to(out)} is not valid JSON ({exc})")
            continue
        if path.name == "visual.json":
            for kind, entity, prop in field_refs(data):
                ok = prop in cols.get(entity, set()) if kind == "Column" else entity == MEASURES and prop in measures
                if not ok:
                    problems.append(f"pbip: {path.parent.name} references unknown {kind} {entity}[{prop}]")
    for m in MEASURE_LIST:
        for quoted, plain, c in _DAX_COL.findall(re.sub(r'"[^"]*"', '""', m.expression)):
            t = quoted or plain
            if c not in cols.get(t, set()):
                problems.append(f"pbip: measure [{m.name}] references unknown {t}[{c}]")
    for (t, c), dax in CALCULATED.items():
        for quoted, plain, ref in _DAX_COL.findall(dax):
            if ref not in cols.get(quoted or plain, set()):
                problems.append(f"pbip: calculated column {t}[{c}] references unknown [{ref}]")
    tables = out / f"{NAME}.SemanticModel" / "definition" / "tables"
    for t in list(TABLES) + [MEASURES]:
        if not (tables / f"{t}.tmdl").is_file():
            problems.append(f"pbip: missing table file {t}.tmdl")
    pages_meta = json.loads((out / f"{NAME}.Report" / "definition" / "pages" / "pages.json").read_text("utf-8"))
    for name in pages_meta["pageOrder"]:
        if not (out / f"{NAME}.Report" / "definition" / "pages" / name / "page.json").is_file():
            problems.append(f"pbip: page {name} listed but missing")
    return problems
