#!/usr/bin/env python3
"""
Ficha compacta de um modelo exportado do Pull Schema (.pullschema.json).

O arquivo exportado é a árvore inteira do modelo (posições no diagrama, índices,
traduções, versões de layout...) e passa fácil de alguns MB. Para documentar,
só interessa uma fração: tabela, colunas, tipo, chave, FK e a documentação que
já existe. Esta ficha é essa fração, em Markdown, para ler sem gastar contexto.

Uso:
  python3 extrair.py MODELO.pullschema.json --lista
      cobertura do modelo: cada tabela com quantas colunas têm descrição

  python3 extrair.py MODELO.pullschema.json --tabelas users,er_models [--saida ficha.md]
      ficha das tabelas pedidas (aceita owner.tabela; '*' = todas)

Tabelas marcadas como ocultas no dicionário (dd_visible = 0) ficam FORA da
ficha: no Pull Schema, ocultar uma tabela é a forma de o DBA dizer que ela não
vai para IA nenhuma. A ficha só diz quantas eram e os nomes.

Só biblioteca padrão. Python 3.8+.
"""
import argparse
import json
import sys


def carregar(caminho):
    with open(caminho, encoding="utf-8") as f:
        d = json.load(f)
    fmt = d.get("format", "")
    if fmt not in ("pullschema/model", "er-setorial/model"):
        sys.exit(f"Este arquivo não parece um export do Pull Schema (format = {fmt!r}).")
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


def corta(txt, n=400):
    txt = " ".join(str(txt).split())
    return txt if len(txt) <= n else txt[: n - 1] + "…"


def lista(d):
    ents = d.get("entities", [])
    visiveis = [e for e in ents if e.get("dd_visible", 1)]
    ocultas = [e for e in ents if not e.get("dd_visible", 1)]
    print(f"# {d['model'].get('name')} — {len(visiveis)} tabela(s) visíveis"
          f" · dialeto {d['model'].get('target_dbms')} · idioma-base {d['model'].get('base_lang') or 'pt'}")
    if ocultas:
        print(f"\n{len(ocultas)} oculta(s) no dicionário, fora da ficha: "
              + ", ".join(chave(e) for e in ocultas))
    print("\n| tabela | tipo | colunas | descr. tabela | colunas descritas |")
    print("|---|---|---|---|---|")
    for e in sorted(visiveis, key=chave):
        cols = e.get("attributes", [])
        n_desc = sum(1 for a in cols if not vazio(a.get("description")))
        print(f"| {chave(e)} | {e.get('entity_type', 'table')} | {len(cols)} | "
              f"{'sim' if not vazio(e.get('description')) else '—'} | {n_desc}/{len(cols)} |")


def ficha(d, pedidas):
    ents = d.get("entities", [])
    por_nome = {}
    for e in ents:
        por_nome.setdefault(chave(e), e)
        por_nome.setdefault(e["physical_name"], e)
    if pedidas == ["*"]:
        alvo = [e for e in ents if e.get("dd_visible", 1)]
    else:
        alvo, faltam, ocultas = [], [], []
        for p in pedidas:
            e = por_nome.get(p)
            if e is None:
                faltam.append(p)
            elif not e.get("dd_visible", 1):
                ocultas.append(p)
            else:
                alvo.append(e)
        if faltam:
            print(f"> Não existem no modelo: {', '.join(faltam)}\n")
        if ocultas:
            print(f"> Ocultas no dicionário (não entram): {', '.join(ocultas)}\n")

    saem, entram = fks_por_tabela(d)
    m = d["model"]
    print(f"# Ficha — {m.get('name')} ({m.get('target_dbms')}, idioma-base {m.get('base_lang') or 'pt'})\n")
    if not vazio(m.get("description")):
        print(f"Descrição do modelo: {corta(m['description'], 600)}\n")
    if not vazio(m.get("doc_briefing")):
        print(f"Briefing do DBA (contexto do sistema): {corta(m['doc_briefing'], 1500)}\n")
    for e in alvo:
        nome = chave(e)
        print(f"## {nome}")
        meta = [e.get("entity_type", "table")]
        if e.get("logical_name") and e["logical_name"] != e["physical_name"]:
            meta.append(f"lógico: {e['logical_name']}")
        if entram.get(e["physical_name"]):
            meta.append("referenciada por: " + ", ".join(sorted(entram[e["physical_name"]])))
        u = unicas(e)
        if u:
            meta.append("únicas: " + "; ".join(u))
        print(" · ".join(meta))
        print(f"\nDescrição atual: {corta(e['description'], 800) if not vazio(e.get('description')) else '(vazia)'}")
        if not vazio(e.get("physical_comment")):
            print(f"Comentário físico: {corta(e['physical_comment'])}")
        print("\n| coluna | tipo | nulo | default | chave | lógico | LGPD | descrição atual |")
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
            tipo = a.get("resolved_type") or a.get("physical_type_override") or ""
            dflt = a.get("default_value_own") or a.get("default_value") or ""
            if a.get("check_rule"):
                tipo += f" CHECK {a['check_rule']}"
            cel = lambda s: str(s).replace("|", "\\|")
            print(f"| {a['physical_name']} | {cel(tipo)} | {'sim' if a.get('is_nullable') else 'não'} | "
                  f"{cel(dflt)} | {' '.join(ch)} | {cel(logico)} | {lgpd} | {cel(desc)} |")
        if not vazio(e.get("view_sql")):
            print(f"\nSQL da view: {corta(e['view_sql'], 1200)}")
        print()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("arquivo")
    ap.add_argument("--lista", action="store_true")
    ap.add_argument("--tabelas", help="nomes separados por vírgula; '*' = todas as visíveis")
    ap.add_argument("--saida", help="grava em arquivo em vez de imprimir")
    a = ap.parse_args()
    d = carregar(a.arquivo)
    if a.saida:
        sys.stdout = open(a.saida, "w", encoding="utf-8")
    if a.lista or not a.tabelas:
        lista(d)
    else:
        ficha(d, [t.strip() for t in a.tabelas.split(",") if t.strip()])


if __name__ == "__main__":
    main()
