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
      ficha das tabelas e views pedidas (aceita owner.tabela; '*' = todas),
      com a descrição das Subject Areas de cada uma

  python3 extrair.py MODELO.pullschema.json --rotinas p_fecha,trg_pedido [--corpo 4000]
      ficha das procedures, functions e triggers pedidas (aceita owner.nome;
      '*' = todas): tipo, parâmetros, retorno, tabela do trigger com evento e
      momento, descrição atual e o corpo, cortado em --corpo caracteres

Tabelas e rotinas marcadas como ocultas no dicionário (dd_visible = 0) ficam FORA da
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
MARCA_ORIGEM = {"ia": "escrita pela IA do Pull Schema", "agente": "escrita por um agente de IA"}


def de_maquina(o):
    return not vazio(o.get("description")) and o.get("description_origin") in MARCA_ORIGEM


def rotulo_desc(o):
    if de_maquina(o):
        return f"Descrição atual ({MARCA_ORIGEM[o['description_origin']]} — corrigível):"
    return "Descrição atual:"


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

    rots = d.get("routines") or []
    if not rots:
        return
    vis = [r for r in rots if r.get("dd_visible", 1)]
    print(f"\n## Rotinas — {len(vis)} visíveis")
    ocultas_r = [r for r in rots if not r.get("dd_visible", 1)]
    if ocultas_r:
        print(f"\n{len(ocultas_r)} oculta(s) no dicionário, fora da ficha: " + ", ".join(chave_rotina(r) for r in ocultas_r))
    print("\n| tipo | total | com descrição | sem descrição |")
    print("|---|---|---|---|")
    for k in ("procedure", "function", "trigger"):
        rs = [r for r in vis if r.get("kind") == k]
        if rs:
            n = sum(1 for r in rs if not vazio(r.get("description")))
            print(f"| {k} | {len(rs)} | {n} | {len(rs) - n} |")
    sem = sorted(chave_rotina(r) for r in vis if vazio(r.get("description")))
    if sem:
        print("\nSem descrição: " + ", ".join(sem[:200]) + (f" … e mais {len(sem) - 200}" if len(sem) > 200 else ""))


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
            print(f"> Não existem no modelo: {', '.join(faltam)}\n")
        if ocultas:
            print(f"> Ocultas no dicionário (não entram): {', '.join(ocultas)}\n")

    saem, entram = fks_por_tabela(d)
    sas = {s.get("id"): s for s in d.get("subject_areas") or [] if s.get("dd_visible", 1)}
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
        for ref in e.get("subject_areas") or []:
            sa = sas.get(ref.get("id")) if isinstance(ref, dict) else None
            # só a que tem descrição: "Completo" e "Main" agrupam tudo e não dizem nada do módulo
            if sa and not vazio(sa.get("description")):
                print(f"\nSubject Area «{sa.get('name')}»: {corta(sa['description'], 500)}")
        print(f"\n{rotulo_desc(e)} {corta(e['description'], 800) if not vazio(e.get('description')) else '(vazia)'}")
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
            if de_maquina(a):
                ch.append("desc. de IA")
            tipo = a.get("resolved_type") or a.get("physical_type_override") or ""
            dflt = a.get("default_value_own") or a.get("default_value") or ""
            if a.get("check_rule"):
                tipo += f" CHECK {a['check_rule']}"
            cel = lambda s: str(s).replace("|", "\\|")
            print(f"| {a['physical_name']} | {cel(tipo)} | {'sim' if a.get('is_nullable') else 'não'} | "
                  f"{cel(dflt)} | {' '.join(ch)} | {cel(logico)} | {lgpd} | {cel(desc)} |")
        if not vazio(e.get("view_sql")):
            # a view se documenta coluna a coluna pela expressão do SELECT: o SQL vem inteiro até --corpo
            v = str(e["view_sql"]).replace("\r\n", "\n").strip()
            if len(v) > corpo:
                v = v[:corpo] + f"\n-- … SQL cortado: {len(v)} caracteres no total (use --corpo para ver mais)"
            print(f"\nSQL da view:\n\n```sql\n{v}\n```")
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
            print(f"> Não existem no modelo: {', '.join(faltam)}\n")
        if ocultas:
            print(f"> Ocultas no dicionário (não entram): {', '.join(chave_rotina(r) for r in ocultas)}\n")
    tabela = nome_da_tabela(d)
    m = d["model"]
    print(f"# Rotinas — {m.get('name')} ({m.get('target_dbms')}, idioma-base {m.get('base_lang') or 'pt'})\n")
    for r in alvo:
        print(f"## {r.get('kind')} {chave_rotina(r)}")
        meta = []
        if r.get("kind") == "trigger":
            t = tabela.get(str(r.get("trigger_entity_id")), "?")
            meta.append(f"tabela: {t}")
            meta.append(f"momento: {r.get('trigger_timing') or '?'}")
            meta.append("eventos: " + (", ".join(eventos(r)) or "?"))
            if r.get("is_disabled"):
                meta.append("DESLIGADO")
        if not vazio(r.get("params")):
            meta.append(f"parâmetros: {' '.join(str(r['params']).split())}")
        if not vazio(r.get("returns_type")):
            meta.append(f"retorna: {r['returns_type']}")
        if meta:
            print(" · ".join(meta))
        print(f"\n{rotulo_desc(r)} {corta(r['description'], 800) if not vazio(r.get('description')) else '(vazia)'}")
        b = str(r.get("body") or "").replace("\r\n", "\n").strip()
        if b:
            if len(b) > corpo:
                b = b[:corpo] + f"\n-- … corpo cortado: {len(b)} caracteres no total (use --corpo para ver mais)"
            print(f"\n```sql\n{b}\n```")
        print()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("arquivo")
    ap.add_argument("--lista", action="store_true")
    ap.add_argument("--tabelas", help="nomes separados por vírgula; '*' = todas as visíveis")
    ap.add_argument("--rotinas", help="procedures, functions e triggers, separados por vírgula; '*' = todas as visíveis")
    ap.add_argument("--corpo", type=int, default=4000,
                    help="corte do corpo de cada rotina e do SQL de cada view, em caracteres (padrão 4000)")
    ap.add_argument("--saida", help="grava em arquivo em vez de imprimir")
    a = ap.parse_args()
    d = carregar(a.arquivo)
    if a.saida:
        sys.stdout = open(a.saida, "w", encoding="utf-8")
    if a.tabelas:
        ficha(d, [t.strip() for t in a.tabelas.split(",") if t.strip()], max(200, a.corpo))
    if a.rotinas:
        ficha_rotinas(d, [t.strip() for t in a.rotinas.split(",") if t.strip()], max(200, a.corpo))
    if a.lista or not (a.tabelas or a.rotinas):
        lista(d)


if __name__ == "__main__":
    main()
