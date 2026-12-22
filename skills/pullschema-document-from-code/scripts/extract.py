#!/usr/bin/env python3
"""
Compact sheet of a model exported from Pull Schema (.pullschema.json).

The exported file is the whole model tree (diagram positions, indexes,
translations, layout versions...) and easily reaches a few MB. Documenting only
needs a fraction of it: table, columns, type, key, FK and the documentation that
already exists. This sheet is that fraction, in Markdown, to read without spending context.

Usage:
  python3 extract.py MODEL.pullschema.json --list
      model coverage: each table with how many columns have a description

  python3 extract.py MODEL.pullschema.json --tables users,orders [--output sheet.md]
      sheet of the requested tables and views (accepts owner.table; '*' = all),
      with the description of each one's Subject Areas

  python3 extract.py MODEL.pullschema.json --routines p_close,trg_order [--body 4000]
      sheet of the requested procedures, functions and triggers (accepts owner.name;
      '*' = all): type, parameters, return, the trigger's table with event and
      timing, current description and the body, cut at --body characters

  python3 extract.py MODEL.pullschema.json --subject-areas
      the model's Subject Areas (except Main and hidden ones): color, description and
      tables — to propose areas grouped by the code's modules (subject_areas block).
      Also flags overview areas (leave them alone) and prefix areas, lists the tables
      that sit in 3 or more areas (context candidates), counts tables by name prefix
      and shows pairs of areas that overlap a lot

Tables and routines marked as hidden in the dictionary (dd_visible = 0) are left OUT
of the sheet: in Pull Schema, hiding a table is how the DBA says it goes to no AI
at all. The sheet only says how many there were and their names.

The Portuguese option names from before (--lista, --tabelas, --rotinas, --corpo,
--saida, --areas) keep working.

Standard library only. Python 3.8+.
"""
import argparse
import json
import sys
import textwrap


def carregar(caminho):
    with open(caminho, encoding="utf-8") as f:
        d = json.load(f)
    fmt = d.get("format", "")
    if fmt not in ("pullschema/model", "er-setorial/model"):
        sys.exit(f"This file does not look like a Pull Schema export (format = {fmt!r}).")
    return d


def chave(e):
    return f"{e['owner']}.{e['physical_name']}" if e.get("owner") else e["physical_name"]


def vazio(txt):
    return txt is None or str(txt).strip() == ""


def fks_por_tabela(d):
    """tabela filha -> {coluna: 'pai.coluna_pai'}; e tabela pai -> [filhas]."""
    attr_nome = {}
    for e in d.get("entities", []):
        for a in e.get("attributes", []):
            attr_nome[a["id"]] = a["physical_name"]
    saem, entram = {}, {}
    for r in d.get("relationships", []):
        filha, pai = r.get("child_table"), r.get("parent_table")
        if not filha or not pai:
            continue
        for c in r.get("columns", []) or []:
            cf = attr_nome.get(c.get("child_attribute_id"))
            cp = attr_nome.get(c.get("parent_attribute_id"))
            if cf:
                saem.setdefault(filha, {})[cf] = f"{pai}.{cp}" if cp else pai
        entram.setdefault(pai, set()).add(filha)
    return saem, entram


def unicas(e):
    out = []
    for ix in e.get("indexes", []) or []:
        if ix.get("is_unique"):
            cols = [c.get("name") or c.get("expr") or "?" for c in ix.get("columns", [])]
            out.append(f"{ix.get('name')}({', '.join(cols)})")
    return out


def eventos(r):
    ev = r.get("trigger_events")
    if isinstance(ev, str):
        ev = [x for x in ev.split(",") if x.strip()]
    return [str(x).strip().upper() for x in (ev or [])]


def chave_rotina(r):
    return f"{r['owner']}.{r['name']}" if r.get("owner") else r["name"]


def nome_da_tabela(d):
    """id da entidade → nome, para dizer em que tabela o trigger vive."""
    return {str(e.get("id")): chave(e) for e in d.get("entities", [])}


def corta(txt, n=400):
    txt = " ".join(str(txt).split())
    return txt if len(txt) <= n else txt[: n - 1] + "…"


# description_origin: de onde veio o texto. Só o de máquina ganha marca, e FORA do texto (ele é copiado
# para o texto_atual); sem o campo, desconhecida, que conta como do DBA. Texto de IA se corrige com
# "corrigir" sem a pessoa marcar.
MARCA_ORIGEM = {"ia": "written by Pull Schema's AI", "agente": "written by an AI agent"}


def de_maquina(o):
    return not vazio(o.get("description")) and o.get("description_origin") in MARCA_ORIGEM


def rotulo_desc(o):
    if de_maquina(o):
        return f"Current description ({MARCA_ORIGEM[o['description_origin']]} — correctable):"
    return "Current description:"


def lista(d):
    ents = d.get("entities", [])
    visiveis = [e for e in ents if e.get("dd_visible", 1)]
    ocultas = [e for e in ents if not e.get("dd_visible", 1)]
    print(f"# {d['model'].get('name')} — {len(visiveis)} visible table(s)"
          f" · dialect {d['model'].get('target_dbms')} · base language {d['model'].get('base_lang') or 'pt'}")
    if ocultas:
        print(f"\n{len(ocultas)} hidden in the dictionary, left out of the sheet: "
              + ", ".join(chave(e) for e in ocultas))
    print("\n| table | type | columns | table desc. | described columns |")
    print("|---|---|---|---|---|")
    for e in sorted(visiveis, key=chave):
        cols = e.get("attributes", [])
        n_desc = sum(1 for a in cols if not vazio(a.get("description")))
        print(f"| {chave(e)} | {e.get('entity_type', 'table')} | {len(cols)} | "
              f"{'yes' if not vazio(e.get('description')) else '—'} | {n_desc}/{len(cols)} |")

    areas, membros = membros_por_area(d)
    if areas:
        print(f"\n{len(areas)} Subject Area(s) besides Main: "
              + ", ".join(f"{s.get('name')} ({len(membros.get(s.get('name'), []))})" for s in areas)
              + " — details with --subject-areas")

    rots = d.get("routines") or []
    if not rots:
        return
    vis = [r for r in rots if r.get("dd_visible", 1)]
    print(f"\n## Routines — {len(vis)} visible")
    ocultas_r = [r for r in rots if not r.get("dd_visible", 1)]
    if ocultas_r:
        print(f"\n{len(ocultas_r)} hidden in the dictionary, left out of the sheet: " + ", ".join(chave_rotina(r) for r in ocultas_r))
    print("\n| type | total | with description | without description |")
    print("|---|---|---|---|")
    for k in ("procedure", "function", "trigger"):
        rs = [r for r in vis if r.get("kind") == k]
        if rs:
            n = sum(1 for r in rs if not vazio(r.get("description")))
            print(f"| {k} | {len(rs)} | {n} | {len(rs) - n} |")
    sem = sorted(chave_rotina(r) for r in vis if vazio(r.get("description")))
    if sem:
        print("\nWithout description: " + ", ".join(sem[:200]) + (f" … and {len(sem) - 200} more" if len(sem) > 200 else ""))


def membros_por_area(d):
    """name of each visible, non-Main area → its visible tables (owner.table), from the layouts or, failing
    that, from each table's own subject_areas list."""
    vis_id = {e.get("id"): e for e in d.get("entities", []) if e.get("dd_visible", 1)}
    vis_nome = {}
    for e in vis_id.values():
        vis_nome.setdefault(e.get("physical_name"), e)
    areas = [s for s in d.get("subject_areas") or [] if s.get("dd_visible", 1) and not s.get("is_main")]
    out = {s.get("name"): [] for s in areas}
    for lay in d.get("layouts") or []:
        nome = lay.get("subject_area")
        if nome not in out:
            continue
        for m in lay.get("members") or []:
            if m.get("alias_seq"):
                continue
            e = vis_id.get(m.get("entity_id")) if m.get("entity_id") is not None else vis_nome.get(m.get("entity"))
            if e is not None and chave(e) not in out[nome]:
                out[nome].append(chave(e))
    if not any(out.values()):
        por_id = {s.get("id"): s.get("name") for s in areas}
        for e in vis_id.values():
            for ref in e.get("subject_areas") or []:
                n = por_id.get(ref.get("id")) if isinstance(ref, dict) else None
                if n in out and chave(e) not in out[n]:
                    out[n].append(chave(e))
    return areas, out


def _quebra(nomes, recuo="  "):
    """A lista em linhas de ~110 caracteres: a área de 1.674 tabelas numa linha só não se lê."""
    return textwrap.fill(", ".join(nomes), width=110, initial_indent=recuo, subsequent_indent=recuo,
                         break_long_words=False, break_on_hyphens=False)


def _sem_dono(n):
    return n.rsplit(".", 1)[-1]


def _prefixo(n):
    b = _sem_dono(n)
    return b.split("_", 1)[0].upper() + "_" if "_" in b else ""


def lista_areas(d):
    """As áreas que existem, para propor as do código: cor, descrição, tabelas — e o que ajuda a decidir:
    área de visão geral (não se mexe), área de prefixo (candidata a update ou delete), tabela em muitas áreas
    (candidata a contexto), contagem por prefixo e pares de áreas que quase se repetem."""
    areas, membros = membros_por_area(d)
    ocultas = [s.get("name") for s in d.get("subject_areas") or [] if not s.get("dd_visible", 1) and not s.get("is_main")]
    vis = [e for e in d.get("entities", []) if e.get("dd_visible", 1)]
    total = len(vis) or 1
    visao = max(60, total // 4)          # área com isso ou mais é visão geral do modelo
    print(f"# {d['model'].get('name')} — {len(areas)} Subject Area(s) besides Main · {len(vis)} visible table(s)")
    sem_owner = sum(1 for e in vis if not e.get("owner"))
    if 0 < sem_owner < len(vis):
        print(f"\nNote: {sem_owner} table(s) have no owner in the model and are listed without it (the others as owner.table). "
              f"In the supplement, the bare name works for both.")
    if ocultas:
        print(f"\n{len(ocultas)} hidden in the dictionary, not to be touched: " + ", ".join(ocultas))
    com, quantas = set(), {}
    rotulos = {}
    for s in areas:
        tabs = sorted(membros.get(s.get("name"), []))
        if len(tabs) < visao:                # a visão geral tem tudo: não conta para "tabela em muitas áreas"
            for t in tabs:
                quantas[t] = quantas.get(t, 0) + 1
        com.update(tabs)
        r = []
        if len(tabs) >= visao:
            r.append("OVERVIEW — leave it alone")
        else:
            pref = {}
            for t in tabs:
                pref[_prefixo(t)] = pref.get(_prefixo(t), 0) + 1
            top = max(pref.items(), key=lambda x: x[1]) if pref else ("", 0)
            if top[0] and len(tabs) >= 3 and top[1] >= 0.8 * len(tabs):
                r.append(f"prefix area ({top[0]}*)")
        rotulos[s.get("name")] = r
    print("\n| area | tables | color | kind |\n|---|---|---|---|")
    for s in areas:
        print(f"| {s.get('name')} | {len(membros.get(s.get('name'), []))} | {s.get('color') or '—'} | {'; '.join(rotulos[s.get('name')]) or '—'} |")
    for s in areas:
        tabs = sorted(membros.get(s.get("name"), []))
        print(f"\n## {s.get('name')} · {s.get('color') or 'no color'} · {len(tabs)} table(s)"
              + (f" · {'; '.join(rotulos[s.get('name')])}" if rotulos[s.get("name")] else ""))
        print(f"Description: {corta(s['description'], 500) if not vazio(s.get('description')) else '(empty)'}")
        if tabs and len(tabs) < visao:
            print("Tables:\n" + _quebra(tabs))
        elif tabs:
            print(f"Tables: {len(tabs)} — overview, list omitted")
    comuns = sorted(((n, t) for t, n in quantas.items() if n >= 3), key=lambda x: (-x[0], x[1]))
    if comuns:
        print(f"\n## Tables in 3 or more areas — {len(comuns)} (drawing context: give each ONE owner area and list it "
              f"in the others under context_tables)")
        print(_quebra([f"{t}\u00a0({n})" for n, t in comuns[:80]]) + (f"\n  … and {len(comuns) - 80} more" if len(comuns) > 80 else ""))
    pref = {}
    for e in vis:
        pref[_prefixo(chave(e))] = pref.get(_prefixo(chave(e)), 0) + 1
    pref.pop("", None)
    if pref:
        tops = sorted(pref.items(), key=lambda x: (-x[1], x[0]))[:40]
        print("\n## Tables by name prefix (top 40)\n" + _quebra([f"{p}*\u00a0{n}" for p, n in tops]))
    pares = []
    nomes = [s.get("name") for s in areas if 0 < len(membros.get(s.get("name"), [])) < visao]
    for i, a in enumerate(nomes):
        ma = set(membros[a])
        for b in nomes[i + 1:]:
            mb = set(membros[b])
            j = len(ma & mb) / len(ma | mb)
            if j >= 0.5 or (ma <= mb or mb <= ma):
                pares.append((j, a, b, len(ma & mb)))
    if pares:
        pares.sort(key=lambda x: -x[0])
        print("\n## Areas that overlap a lot (Jaccard ≥ 0.5, or one inside the other) — candidates to merge or delete")
        for j, a, b, n in pares[:60]:
            print(f"- {a} × {b}: {n} table(s) in common ({j:.0%})")
    sem = sorted(chave(e) for e in vis if chave(e) not in com)
    if areas and sem:
        print(f"\n## In no Subject Area — {len(sem)}\n" + _quebra(sem))


def ficha(d, pedidas, corpo=4000):
    ents = d.get("entities", [])
    por_nome = {}
    for e in ents:
        por_nome.setdefault(chave(e), e)
        por_nome.setdefault(e["physical_name"], e)
    # sem caixa e sem o espaço do fim: o nome como se digita na linha de comando (o exato vem antes, acima)
    folga = {}
    for e in ents:
        folga.setdefault(chave(e).rstrip().casefold(), e)
        folga.setdefault(e["physical_name"].rstrip().casefold(), e)
    if pedidas == ["*"]:
        alvo = [e for e in ents if e.get("dd_visible", 1)]
    else:
        alvo, faltam, ocultas = [], [], []
        for p in pedidas:
            e = por_nome.get(p) or folga.get(p.rstrip().casefold())
            if e is None:
                faltam.append(p)
            elif not e.get("dd_visible", 1):
                ocultas.append(p)
            else:
                alvo.append(e)
        if faltam:
            print(f"> Not in the model: {', '.join(faltam)}\n")
        if ocultas:
            print(f"> Hidden in the dictionary (left out): {', '.join(ocultas)}\n")

    saem, entram = fks_por_tabela(d)
    sas = {s.get("id"): s for s in d.get("subject_areas") or [] if s.get("dd_visible", 1)}
    m = d["model"]
    print(f"# Sheet — {m.get('name')} ({m.get('target_dbms')}, base language {m.get('base_lang') or 'pt'})\n")
    if not vazio(m.get("description")):
        print(f"Model description: {corta(m['description'], 600)}\n")
    if not vazio(m.get("doc_briefing")):
        print(f"DBA briefing (system context): {corta(m['doc_briefing'], 1500)}\n")
    for e in alvo:
        nome = chave(e)
        print(f"## {nome}")
        meta = [e.get("entity_type", "table")]
        if e.get("logical_name") and e["logical_name"] != e["physical_name"]:
            meta.append(f"logical: {e['logical_name']}")
        if entram.get(e["physical_name"]):
            meta.append("referenced by: " + ", ".join(sorted(entram[e["physical_name"]])))
        u = unicas(e)
        if u:
            meta.append("unique: " + "; ".join(u))
        print(" · ".join(meta))
        for ref in e.get("subject_areas") or []:
            sa = sas.get(ref.get("id")) if isinstance(ref, dict) else None
            # só a que tem descrição: "Completo" e "Main" agrupam tudo e não dizem nada do módulo
            if sa and not vazio(sa.get("description")):
                print(f"\nSubject Area «{sa.get('name')}»: {corta(sa['description'], 500)}")
        print(f"\n{rotulo_desc(e)} {corta(e['description'], 800) if not vazio(e.get('description')) else '(empty)'}")
        if not vazio(e.get("physical_comment")):
            print(f"Physical comment: {corta(e['physical_comment'])}")
        print("\n| column | type | null | default | key | logical | personal data | current description |")
        print("|---|---|---|---|---|---|---|---|")
        fk = saem.get(e["physical_name"], {})
        for a in e.get("attributes", []):
            ch = []
            if a.get("is_pk"):
                ch.append("PK")
            if a["physical_name"] in fk:
                ch.append("FK→" + fk[a["physical_name"]])
            if a.get("is_autoincrement"):
                ch.append("auto")
            logico = a.get("logical_name") if a.get("logical_name") != a["physical_name"] else ""
            lgpd = a.get("personal_data_class") or ""
            if lgpd == "nenhum":
                lgpd = ""
            desc = corta(a["description"], 300) if not vazio(a.get("description")) else ""
            if de_maquina(a):
                ch.append("AI desc.")
            tipo = a.get("resolved_type") or a.get("physical_type_override") or ""
            dflt = a.get("default_value_own") or a.get("default_value") or ""
            if a.get("check_rule"):
                tipo += f" CHECK {a['check_rule']}"
            cel = lambda s: str(s).replace("|", "\\|")
            print(f"| {a['physical_name']} | {cel(tipo)} | {'yes' if a.get('is_nullable') else 'no'} | "
                  f"{cel(dflt)} | {' '.join(ch)} | {cel(logico)} | {lgpd} | {cel(desc)} |")
        if not vazio(e.get("view_sql")):
            # a view se documenta coluna a coluna pela expressão do SELECT: o SQL vem inteiro até --corpo
            v = str(e["view_sql"]).replace("\r\n", "\n").strip()
            if len(v) > corpo:
                v = v[:corpo] + f"\n-- … SQL cut: {len(v)} characters in total (use --body to see more)"
            print(f"\nView SQL:\n\n```sql\n{v}\n```")
        print()


def ficha_rotinas(d, pedidas, corpo):
    rots = d.get("routines") or []
    if pedidas == ["*"]:
        alvo = [r for r in rots if r.get("dd_visible", 1)]
    else:
        idx = {}
        for r in rots:   # o nome casa sem caixa: a ficha é para ler, não para gravar
            idx.setdefault(chave_rotina(r).casefold(), []).append(r)
            if r.get("owner"):
                idx.setdefault(r["name"].casefold(), []).append(r)
        alvo, faltam, ocultas = [], [], []
        for p in pedidas:
            achadas = idx.get(p.strip().casefold())
            if not achadas:
                faltam.append(p)
                continue
            for r in achadas:
                if r in alvo or r in ocultas:
                    continue
                (alvo if r.get("dd_visible", 1) else ocultas).append(r)
        if faltam:
            print(f"> Not in the model: {', '.join(faltam)}\n")
        if ocultas:
            print(f"> Hidden in the dictionary (left out): {', '.join(chave_rotina(r) for r in ocultas)}\n")
    tabela = nome_da_tabela(d)
    m = d["model"]
    print(f"# Routines — {m.get('name')} ({m.get('target_dbms')}, base language {m.get('base_lang') or 'pt'})\n")
    for r in alvo:
        print(f"## {r.get('kind')} {chave_rotina(r)}")
        meta = []
        if r.get("kind") == "trigger":
            t = tabela.get(str(r.get("trigger_entity_id")), "?")
            meta.append(f"table: {t}")
            meta.append(f"timing: {r.get('trigger_timing') or '?'}")
            meta.append("events: " + (", ".join(eventos(r)) or "?"))
            if r.get("is_disabled"):
                meta.append("DISABLED")
        if not vazio(r.get("params")):
            meta.append(f"parameters: {' '.join(str(r['params']).split())}")
        if not vazio(r.get("returns_type")):
            meta.append(f"returns: {r['returns_type']}")
        if meta:
            print(" · ".join(meta))
        print(f"\n{rotulo_desc(r)} {corta(r['description'], 800) if not vazio(r.get('description')) else '(empty)'}")
        b = str(r.get("body") or "").replace("\r\n", "\n").strip()
        if b:
            if len(b) > corpo:
                b = b[:corpo] + f"\n-- … body cut: {len(b)} characters in total (use --body to see more)"
            print(f"\n```sql\n{b}\n```")
        print()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("arquivo", metavar="file")
    ap.add_argument("--list", "--lista", dest="lista", action="store_true")
    ap.add_argument("--tables", "--tabelas", dest="tabelas", help="names separated by commas; '*' = all visible ones")
    ap.add_argument("--routines", "--rotinas", dest="rotinas",
                    help="procedures, functions and triggers, separated by commas; '*' = all visible ones")
    ap.add_argument("--body", "--corpo", dest="corpo", type=int, default=4000,
                    help="cut for each routine's body and each view's SQL, in characters (default 4000)")
    ap.add_argument("--subject-areas", "--areas", dest="areas", action="store_true",
                    help="the Subject Areas (except Main and hidden ones) with color, description and tables")
    ap.add_argument("--output", "--saida", dest="saida", help="writes to a file instead of printing")
    a = ap.parse_args()
    d = carregar(a.arquivo)
    if a.saida:
        sys.stdout = open(a.saida, "w", encoding="utf-8")
    if a.tabelas:
        ficha(d, [t.strip() for t in a.tabelas.split(",") if t.strip()], max(200, a.corpo))
    if a.rotinas:
        ficha_rotinas(d, [t.strip() for t in a.rotinas.split(",") if t.strip()], max(200, a.corpo))
    if a.areas:
        lista_areas(d)
    if a.lista or not (a.tabelas or a.rotinas or a.areas):
        lista(d)


if __name__ == "__main__":
    main()
