#!/usr/bin/env python3
"""
Merges a documentation supplement into a model exported from Pull Schema.

    python3 apply.py MODEL.pullschema.json SUPPLEMENT.json \
        [--output MODEL.completed.pullschema.json] [--report review-report.md] \
        [--name "model name on import"] [--accept-corrections] [--include-low] [--force-names]

Why the merge is a script and not Claude editing the JSON by hand: the file is
megabytes long, and the rules that protect the DBA's work must hold the same
way every time, not "most of the time". Claude decides WHAT to say (in the
supplement); this script decides, deterministically, WHERE and WHETHER it goes in.

The rules:
  · existing text belongs to the DBA (or was accepted by them) and is never erased:
    "fill" only writes into an empty field (with text, it becomes a proposal);
    "append" adds a paragraph; "correct" replaces the text ONLY with --accept-corrections and ONLY if the
    current text is still what the supplement says it was (otherwise someone changed
    it in between, and the correction becomes only a proposal in the report);
  · "low" confidence does not go into the model (unless --include-low): it becomes
    a question for the DBA in the report;
  · a logical name only goes in where it still equals the physical name (never curated);
  · a personal-data class only goes in where it is "nenhum" (none);
  · a table hidden from the dictionary (dd_visible = 0) is not touched, nor are its triggers;
  · a table, column or routine that does not exist in the model is refused and listed —
    it is the sign that someone (maybe Claude itself) misread; names match
    ignoring spaces at the ends (some DDL has columns with a trailing space)
    and, on SQL Server, ignoring case — but the name written is the model's;
  · routines (version 2): procedure, function and trigger, matched by type, name and
    owner; parameters, return value, what they read and write become labelled lines
    at the end of the description, like the columns' "Valores aceitos:" line;
  · running twice duplicates nothing.

The supplement may use the English keys (format pullschema/doc-supplement) or the
Portuguese ones (pullschema/complemento-doc); both mean the same.

Standard library only. Python 3.8+.
"""
import argparse
import json
import os
import re
import sys

CLASSES_LGPD = {"nenhum", "identificador", "quase_identificador", "sensivel", "financeiro", "segredo_negocio"}
ACOES = {"preencher", "complementar", "corrigir", "manter"}
# description_origin do modelo: dba (uma pessoa), ia (a IA do Pull Schema), agente (skill,
# Importar doc, MCP); sem o campo = desconhecida, tratada como do DBA.
ORIGENS_MAQUINA = {"ia", "agente"}
CONFIANCAS = {"alta", "media", "baixa"}
TETO_DESCRICAO = 4000
ROTULO_VALORES = "Valores aceitos:"
VERSAO_MAX = 3                     # 1 = tabelas e colunas; 2 = + rotinas; 3 = + subject areas
TIPOS_ROTINA = {"procedure", "function", "trigger"}
# campo do complemento → (rótulo da linha na descrição, nome do campo no relatório)
LINHAS_ROTINA = (("parametros", "Parâmetros:", "parameters"), ("retorno", "Retorna:", "returns"),
                 ("le", "Lê:", "reads"), ("grava", "Grava:", "writes"))
# dialetos em que o nome não diferencia maiúsculas (a collation padrão do SQL Server)
SEM_CAIXA = {"sqlserver"}
# os rótulos das linhas no IDIOMA-BASE do modelo (model.base_lang): num modelo em inglês, "Valores aceitos:" no meio
# do texto inglês era português no dicionário. Para saber se a linha já existe, vale o rótulo de QUALQUER idioma —
# a rodada antiga em português não ganha uma segunda lista quando a base muda.
ROTULOS = {
    "pt": {"valores": "Valores aceitos:", "parametros": "Parâmetros:", "retorno": "Retorna:", "le": "Lê:", "grava": "Grava:"},
    "en": {"valores": "Accepted values:", "parametros": "Parameters:", "retorno": "Returns:", "le": "Reads:", "grava": "Writes:"},
    "es": {"valores": "Valores aceptados:", "parametros": "Parámetros:", "retorno": "Devuelve:", "le": "Lee:", "grava": "Escribe:"},
}


def chave_rotina_trad(tipo, owner, nome):
    """tipo·owner·nome sem caixa — como a tradução da rotina se refere a ela (a mesma do restore)."""
    return f"{str(tipo or '').strip().lower()}|{str(owner or '').strip().lower()}|{str(nome or '').lower()}"


def chave_trad(objeto, ref, campo, lang):
    """objeto·referência·campo·idioma, sem caixa — None se o objeto não for traduzível pelo agente."""
    if objeto == "entity":
        r = str(ref.get("table") or "")
    elif objeto == "attribute":
        r = f"{ref.get('table') or ''}|{ref.get('column') or ''}"
    elif objeto == "routine":
        r = chave_rotina_trad(ref.get("type"), ref.get("owner"), ref.get("name"))
    else:
        return None
    return f"{objeto}|{r.lower()}|{campo}|{str(lang or '').lower()}"


def idiomas_de_traducao(m):
    """Os idiomas que o modelo publica, menos o base. `langs` vem como JSON (banco) ou lista (arquivo)."""
    lst = m.get("langs") or []
    if isinstance(lst, str):
        try:
            lst = json.loads(lst)
        except ValueError:
            lst = []
    base = m.get("base_lang") or "pt"
    return [c for c in ROTULOS if isinstance(lst, list) and c in lst and c != base]


def traduzir(rel, args, alvo, objeto, ref, bloco, campos):
    """As traduções de um objeto — `traducoes: {es: {descricao, nome_logico}}`, com as regras do ✦ Traduzir:
    só num idioma que o modelo publica e que não é o base; onde não há tradução ou a que há é de máquina; entra
    como "ia". A tradução de uma pessoa nunca é trocada."""
    if not isinstance(bloco, dict) or not bloco:
        return
    for lang, vals in bloco.items():
        lang = str(lang).strip().lower()
        if lang not in getattr(args, "langs_trad", []):
            rel.recusas.append((alvo, f"translation into {lang!r}: the model does not publish that language (or it is the base language)"))
            continue
        if not isinstance(vals, dict):
            continue
        for c in campos:
            txt = str(vals.get(c) or "").strip()
            if not txt:
                continue
            campo = "description" if c == "descricao" else "logical_name"
            txt = txt[:190] if campo == "logical_name" else txt[:TETO_DESCRICAO]
            k = chave_trad(objeto, ref, campo, lang)
            ex = rel.tr_idx.get(k)
            if ex is not None and norm(ex.get("value")) == norm(txt):
                if campo == "description":
                    rel.tr_ok.setdefault(chave_trad(objeto, ref, "description", ""), set()).add(lang)
                continue
            if ex is not None and ex.get("source") != "ia":
                rel.recusas.append((alvo, f"translation into {lang!r} reviewed by a person — not replaced; review it in Languages"))
                continue
            rel.aplicados.append((alvo, "translation", f"[{lang}] " + ("logical name: " if campo == "logical_name" else "") + txt))
            rel.tr_idx[k] = {"value": txt, "source": "ia"}
            if campo == "description":
                rel.tr_ok.setdefault(chave_trad(objeto, ref, "description", ""), set()).add(lang)
            rel.traducoes_novas.append({"object": objeto, "ref": ref, "field": campo, "lang": lang, "value": txt})


def rotulo(campo, lang="pt"):
    return ROTULOS.get(lang, ROTULOS["pt"])[campo]


def tem_rotulo(texto, campo):
    t = norm(texto)
    return any(r[campo].casefold() in t for r in ROTULOS.values())
ACOES_AREA = ("criar", "alterar", "apagar")   # "" = a que couber: alterar se o nome existe, senão criar
TETO_NOME_AREA = 120
AREA_MIN, AREA_MAX = 5, 30         # de 5 a 30 tabelas uma área se lê; fora disso, aviso


# The supplement in English (pullschema/doc-supplement) becomes the Portuguese one this script
# has always read. Mirror of Services\Import\ComplementoEmIngles in Pull Schema: change one,
# change the other (test_importar_doc checks both on the same example).
CHAVES_EN = {
    "format": "formato", "version": "versao", "model": "modelo", "source": "fonte",
    "tables": "tabelas", "table": "tabela", "columns": "colunas", "column": "coluna",
    "description": "descricao", "action": "acao", "text": "texto", "current_text": "texto_atual",
    "values": "valores", "value": "valor", "meaning": "significado", "logical_name": "nome_logico",
    "personal_data": "dados_pessoais", "class": "classe", "purpose": "finalidade",
    "confidence": "confianca", "evidence": "evidencias", "findings": "achados", "type": "tipo",
    "routines": "rotinas", "routine": "rotina", "parameters": "parametros", "name": "nome",
    "returns": "retorno", "reads": "le", "writes": "grava",
    "subject_areas": "areas", "subject_area": "area", "rename_to": "renomear_para", "color": "cor",
    "remove_tables": "tirar_tabelas", "context_tables": "tabelas_contexto",
}
ACOES_AREA_EN = {"create": "criar", "update": "alterar", "delete": "apagar"}
ACOES_EN = {"fill": "preencher", "append": "complementar", "correct": "corrigir", "keep": "manter"}
CONFIANCAS_EN = {"high": "alta", "medium": "media", "low": "baixa"}
CLASSES_EN = {"none": "nenhum", "identifier": "identificador", "quasi_identifier": "quase_identificador",
              "sensitive": "sensivel", "financial": "financeiro", "trade_secret": "segredo_negocio"}
ACHADOS_EN = {"implicit_fk": "fk_implicita", "divergence": "divergencia", "check_candidate": "candidato_check",
              "unused_column": "coluna_sem_uso", "secret": "segredo", "other": "outro"}


def _chaves(v):
    if isinstance(v, list):
        return [_chaves(x) for x in v]
    if not isinstance(v, dict):
        return v
    out = {}
    for k, x in v.items():
        pt = CHAVES_EN.get(k, k) if isinstance(k, str) else k
        if pt != k and pt in v:
            continue                                   # both languages: the Portuguese key wins
        out[pt] = _chaves(x)
    return out


def _valores(o):
    if isinstance(o.get("confianca"), str):
        o["confianca"] = CONFIANCAS_EN.get(o["confianca"], o["confianca"])
    d = o.get("descricao")
    if isinstance(d, dict) and isinstance(d.get("acao"), str):
        d["acao"] = ACOES_EN.get(d["acao"], d["acao"])
    dp = o.get("dados_pessoais")
    if isinstance(dp, dict) and isinstance(dp.get("classe"), str):
        dp["classe"] = CLASSES_EN.get(dp["classe"], dp["classe"])
    return o


def para_portugues(d):
    if not isinstance(d, dict) or d.get("format") != "pullschema/doc-supplement":
        return d
    p = _chaves(d)
    p["formato"] = "pullschema/complemento-doc"
    for lista in ("tabelas", "rotinas"):
        for obj in p.get(lista) or []:
            if isinstance(obj, dict):
                _valores(obj)
                for c in obj.get("colunas") or []:
                    if isinstance(c, dict):
                        _valores(c)
    for a in p.get("areas") or []:
        if isinstance(a, dict):
            _valores(a)
            if isinstance(a.get("acao"), str):
                a["acao"] = ACOES_AREA_EN.get(a["acao"], a["acao"])
    for a in p.get("achados") or []:
        if isinstance(a, dict) and isinstance(a.get("tipo"), str):
            a["tipo"] = ACHADOS_EN.get(a["tipo"], a["tipo"])
    return p


def norm(s):
    return re.sub(r"\s+", " ", str(s or "")).strip().casefold()


def vazio(s):
    return s is None or str(s).strip() == ""


def chave_nome(s, sem_caixa):
    """O nome como o casamento o vê: sem espaço nas pontas e, no SQL Server, sem caixa."""
    s = str(s if s is not None else "").strip()
    return s.casefold() if sem_caixa else s


class Relatorio:
    def __init__(self):
        self.aplicados = []      # (alvo, campo, detalhe)
        self.propostas = []      # (alvo, motivo, texto)
        self.perguntas = []      # (alvo, texto) — confiança baixa
        self.recusas = []        # (alvo, motivo)
        self.avisos = []
        self.traducoes = set()
        self.traducoes_novas = []  # as traduções que o agente mandou e entram (source "ia")
        self.tr_idx = {}
        self.tr_idx0 = {}
        self.tr_ok = {}            # prefixo do objeto → idiomas cuja tradução da descrição o complemento renovou
        self.trad_ref = {}
        self.areas = []          # as subject areas propostas (deltas), para a seção delas

    def md(self, d, comp, args, saida):
        m = d["model"]
        L = []
        L.append(f"# Review — documentation completed from the code\n")
        L.append(f"- Model: **{m.get('name')}** ({m.get('target_dbms')}, base language {m.get('base_lang') or 'pt'})")
        if comp.get("fonte"):
            L.append(f"- Code read: {comp['fonte']}")
        L.append(f"- File to import: `{os.path.basename(saida)}`")
        L.append(f"- Options: corrections {'accepted' if args.aceitar_correcoes else 'only proposed'}, "
                 f"low confidence {'included' if args.incluir_baixa else 'kept out of the model'}\n")
        L.append(f"**{len(self.aplicados)}** change(s) applied · **{len(self.propostas)}** proposal(s) "
                 f"to decide · **{len(self.perguntas)}** question(s) for the DBA · **{len(self.recusas)}** refusal(s)\n")
        if self.recusas:
            L.append("## Refused (not in the model, hidden or invalid)\n")
            for alvo, motivo in self.recusas:
                L.append(f"- `{alvo}` — {motivo}")
            L.append("")
        outras = [p for p in self.propostas if not (p[0].startswith("SA «") and p[1].startswith("subject area proposal"))]
        if outras:
            L.append("## For the DBA to decide (not applied)\n")
            for alvo, motivo, texto in outras:
                L.append(f"- `{alvo}` — {motivo}\n  > {texto}")
            L.append("")
        if self.areas:
            L += secao_areas(self.areas)
        if self.perguntas:
            L.append("## Questions (low confidence — the code suggests, but does not prove)\n")
            for alvo, texto in self.perguntas:
                L.append(f"- `{alvo}` — {texto}")
            L.append("")
        achados = comp.get("achados") or []
        if achados:
            L.append("## Findings in the code (they do not change the model)\n")
            por_tipo = {}
            for a in achados:
                por_tipo.setdefault(a.get("tipo", "outro"), []).append(a)
            nomes = {"fk_implicita": "Implicit FKs (the code joins, the database does not declare)",
                     "divergencia": "Divergences between the documentation and the code",
                     "candidato_check": "Candidates for a validation rule / CHECK",
                     "coluna_sem_uso": "Columns the code does not use",
                     "segredo": "Secrets and credentials",
                     "outro": "Other"}
            for tipo, itens in por_tipo.items():
                L.append(f"### {nomes.get(tipo, tipo)}\n")
                for a in itens:
                    alvo = a.get("tabela", "?") + (f".{a['coluna']}" if a.get("coluna") else "")
                    ev = "; ".join(a.get("evidencias") or [])
                    L.append(f"- `{alvo}` — {a.get('texto', '')}" + (f"  \n  _evidence: {ev}_" if ev else ""))
                L.append("")
        if self.traducoes:
            L.append("## Translations left behind\n")
            L.append("The model has translated descriptions of these objects, and the base text changed. "
                     "The old translation is still there: review it or translate again in the app.\n")
            for t in sorted(self.traducoes):
                L.append(f"- `{t}`")
            L.append("")
        if self.avisos:
            L.append("## Warnings\n")
            L += [f"- {a}" for a in self.avisos]
            L.append("")
        L.append("## Applied\n")
        L.append("| object | field | what went in |")
        L.append("|---|---|---|")
        for alvo, campo, det in self.aplicados:
            det = " ".join(str(det).split()).replace("|", "\\|")
            L.append(f"| `{alvo}` | {campo} | {det[:220] + ('…' if len(det) > 220 else '')} |")
        return "\n".join(L) + "\n"


def mesclar_descricao(atual, prop, alvo, conf, rel, args, origem=None):
    """Devolve o novo texto (ou o atual, se nada muda). `origem` é o description_origin do objeto."""
    if not prop:
        return atual
    acao = prop.get("acao", "complementar")
    texto = (prop.get("texto") or "").strip()
    if acao not in ACOES:
        rel.recusas.append((alvo, f"unknown action {acao!r} (valid: {', '.join(sorted(ACOES))})"))
        return atual
    if acao == "manter" or not texto:
        return atual
    if conf == "baixa" and not args.incluir_baixa:
        rel.perguntas.append((alvo, texto))
        return atual
    if acao == "corrigir":
        if norm(texto) == norm(atual):
            return atual                              # a correção já entrou numa rodada anterior
        if vazio(atual):
            rel.aplicados.append((alvo, "description", texto))
            return texto
        confere = norm(prop.get("texto_atual")) == norm(atual)
        # texto escrito por IA (nossa ou de um agente) se corrige sem marcar; o do DBA, nunca
        de_maquina = origem in ORIGENS_MAQUINA and confere
        if not args.aceitar_correcoes and not de_maquina:
            rel.propostas.append((alvo, "correction of the current description (use --accept-corrections to apply it)", texto))
            return atual
        if not confere:
            rel.propostas.append((alvo, "correction NOT applied: the description changed since it was read "
                                        "(current_text does not match)", texto))
            return atual
        rel.aplicados.append((alvo, "description (corrected; the text was AI-written)" if de_maquina and not args.aceitar_correcoes
                              else "description (corrected)", texto))
        return texto
    # preencher / complementar
    if vazio(atual):
        rel.aplicados.append((alvo, "description", texto))
        return texto
    if norm(texto) in norm(atual):
        return atual                                  # já entrou numa rodada anterior
    if acao == "preencher":
        rel.propostas.append((alvo, "fill only writes into an empty field, and this one has text "
                                    "(use append to add to it)", texto))
        return atual
    novo = atual.rstrip() + "\n\n" + texto
    rel.aplicados.append((alvo, "description (appended)", texto))
    return novo


def linha_de_valores(valores, lang="pt"):
    """Um parágrafo só: `Valores aceitos: a = …; b = ….`

    Uma linha por valor seria mais bonita, mas o dicionário em HTML do Pull
    Schema (e o COMMENT do banco, e boa parte dos relatórios) junta as quebras
    de linha — a lista virava "- a — … - b — …". O `;` é o separador, então
    um `;` dentro do significado vira vírgula para a lista não ficar ambígua."""
    partes = []
    for v in valores:
        val = str(v.get("valor", "")).strip()
        sig = " ".join(str(v.get("significado", "")).split()).replace(";", ",").rstrip(".")
        if not val:
            continue
        partes.append(f"{val} = {sig}" if sig else val)
    return f"{rotulo('valores', lang)} " + "; ".join(partes) + "." if partes else ""


def linha_da_rotina(campo, v, lang="pt"):
    """A linha rotulada de um campo da rotina, ou "" se não há o que dizer."""
    rot = rotulo(campo, lang)
    if campo == "parametros":
        partes = []
        for p in v if isinstance(v, list) else []:
            if not isinstance(p, dict):
                continue
            nome = str(p.get("nome", "")).strip()
            sig = " ".join(str(p.get("descricao", "")).split()).replace(";", ",").rstrip(".")
            if nome:
                partes.append(f"{nome} = {sig}" if sig else nome)
        return f"{rot} " + "; ".join(partes) + "." if partes else ""
    if campo == "retorno":
        t = " ".join(str(v or "").split()).rstrip(".")
        return f"{rot} {t}." if t else ""
    nomes = [str(x).strip() for x in (v if isinstance(v, list) else []) if str(x).strip()]
    return f"{rot} " + ", ".join(nomes) + "." if nomes else ""


def origem_depois(antes, novo, origem):
    """A origem da descrição depois da mescla. Texto do DBA com um parágrafo do agente
    acrescentado continua do DBA — senão a próxima leitura poderia trocá-lo inteiro."""
    if novo == antes:
        return origem
    if vazio(antes):
        return "agente"
    if norm(novo).startswith(norm(antes)):            # complemento ou linha rotulada
        return "agente" if origem in ORIGENS_MAQUINA else origem
    return "agente"                                   # correção: o texto inteiro é outro


def acrescentar_linha(novo, linha, campo, campo_rel, alvo, conf, rel, args):
    """Põe a linha rotulada no fim da descrição — uma vez só, como os valores aceitos."""
    if conf == "baixa" and not args.incluir_baixa:
        rel.perguntas.append((alvo, linha))
        return novo
    if tem_rotulo(novo, campo):
        if norm(linha) not in norm(novo):
            rel.propostas.append((alvo, f"the description already has a «{rotulo(campo, getattr(args, 'lang', 'pt'))}» line; the one from the code is different", linha))
        return novo
    rel.aplicados.append((alvo, campo_rel, linha))
    return (novo.rstrip() + "\n\n" + linha) if not vazio(novo) else linha


def aplicar_rotina(r, rt, alvo, rel, args):
    conf = rt.get("confianca", "media")
    if conf not in CONFIANCAS:
        rel.avisos.append(f"`{alvo}`: unknown confidence {conf!r}, treated as medium")
        conf = "media"
    antes = r.get("description")
    novo = mesclar_descricao(antes, rt.get("descricao"), alvo, conf, rel, args, r.get("description_origin"))
    for campo, _rotulo, campo_rel in LINHAS_ROTINA:
        linha = linha_da_rotina(campo, rt.get(campo), getattr(args, "lang", "pt"))
        if linha:
            novo = acrescentar_linha(novo, linha, campo, campo_rel, alvo, conf, rel, args)
    if novo != antes:
        if len(novo) > TETO_DESCRICAO:
            rel.avisos.append(f"`{alvo}`: description with {len(novo)} characters — long for a dictionary")
        r["description_origin"] = origem_depois(antes, novo, r.get("description_origin"))
        r["description"] = novo


def aplicar_coluna(e, a, c, rel, args, trad):
    alvo = f"{e['physical_name']}.{a['physical_name']}"
    conf = c.get("confianca", "media")
    if conf not in CONFIANCAS:
        rel.avisos.append(f"`{alvo}`: unknown confidence {conf!r}, treated as medium")
        conf = "media"
    antes = a.get("description")
    novo = mesclar_descricao(antes, c.get("descricao"), alvo, conf, rel, args, a.get("description_origin"))
    if c.get("valores"):
        linha = linha_de_valores(c["valores"], getattr(args, "lang", "pt"))
        if linha:
            if conf == "baixa" and not args.incluir_baixa:
                rel.perguntas.append((alvo, linha))
            elif tem_rotulo(novo, "valores"):
                if norm(linha) not in norm(novo):
                    rel.propostas.append((alvo, "the description already has a list of values; the one from the code is different", linha))
            else:
                novo = (novo.rstrip() + "\n\n" + linha) if not vazio(novo) else linha
                rel.aplicados.append((alvo, "accepted values", linha))
    if novo != antes:
        if len(novo) > TETO_DESCRICAO:
            rel.avisos.append(f"`{alvo}`: description with {len(novo)} characters — long for a dictionary")
        a["description_origin"] = origem_depois(antes, novo, a.get("description_origin"))
        a["description"] = novo
        if ("attribute", e["physical_name"], a["physical_name"]) in trad:
            rel.traducoes.add(alvo)
            rel.trad_ref[alvo] = ("attribute", {"table": e["physical_name"], "column": a["physical_name"]})

    nl = (c.get("nome_logico") or "").strip()
    if nl and nl != a.get("logical_name"):
        if conf == "baixa" and not args.incluir_baixa:
            rel.perguntas.append((alvo, f"logical name: {nl}"))
        elif a.get("logical_name") in (None, "", a["physical_name"]) or args.forcar_nomes:
            rel.aplicados.append((alvo, "logical name", f"{a.get('logical_name')} → {nl}"))
            a["logical_name"] = nl[:190]
        else:
            rel.propostas.append((alvo, f"logical name already curated ({a.get('logical_name')!r}); the code suggests another", nl))

    dp = c.get("dados_pessoais") or {}
    classe = (dp.get("classe") or "").strip()
    if classe:
        if classe not in CLASSES_LGPD:
            rel.recusas.append((alvo, f"personal-data class {classe!r} does not exist (valid: {', '.join(sorted(CLASSES_LGPD))})"))
        elif conf == "baixa" and not args.incluir_baixa:
            rel.perguntas.append((alvo, f"personal data: {classe} — {dp.get('finalidade', '')}"))
        elif (a.get("personal_data_class") or "nenhum") == "nenhum":
            if classe != "nenhum":
                a["personal_data_class"] = classe
                rel.aplicados.append((alvo, "personal-data class", classe))
            fin = (dp.get("finalidade") or "").strip()
            if fin and vazio(a.get("personal_data_purpose")):
                a["personal_data_purpose"] = fin[:500]
                rel.aplicados.append((alvo, "personal-data purpose", fin))
        elif a.get("personal_data_class") != classe:
            rel.propostas.append((alvo, f"personal-data class already set ({a['personal_data_class']}); the code suggests another", classe))


def _txt(v):
    return str(v) if v else ""


def junta_espacos(s):
    return re.sub(r"\s+", " ", s).strip()


def resumo_area(d):
    """A área numa linha, sem palavra de idioma nenhum — o texto da proposta, igual ao do Pull Schema.
    ✕ = apagar; + entram; + (…) entram como contexto do desenho; − saem."""
    if d.get("apagar"):
        return f"✕ {d['area']}" + (" · − " + ", ".join(d["saem"]) if d["saem"] else "")
    p = [f"{d['area']} → {d['nome_novo']}" if d["nome_novo"] is not None else d["area"]]
    if d["cor"] is not None:
        p.append(d["cor"])
    if d["entram"]:
        p.append("+ " + ", ".join(d["entram"]))
    if d.get("contexto"):
        p.append("+ (" + ", ".join(d["contexto"]) + ")")
    if d["saem"]:
        p.append("− " + ", ".join(d["saem"]))
    if d["descricao"] is not None:
        p.append(d["descricao"])
    return " · ".join(p)


def _visivel(o):
    return bool(o.get("dd_visible", 1))


def plano_areas(itens, areas, acha, pos, ents):
    """Como as áreas ficam SE TUDO da proposta entrar — espelho de ImportarDocumentacao::planoAreas().
    A base dos avisos da proposta inteira e das tabelas que, com uma área apagada, ficam só na Main."""
    depois = {k: dict(sa["_m"]) for k, sa in areas.items() if not sa.get("is_main")}   # dict = conjunto com a ordem do PHP
    apagadas, citadas, donas, cores, ordem = set(), set(), {}, {}, {}
    for a in itens:
        if not isinstance(a, dict):
            continue
        nome = junta_espacos(_txt(a.get("area")))[:TETO_NOME_AREA]
        acao = _txt(a.get("acao")).strip().lower()
        if not nome or (acao and acao not in ACOES_AREA):
            continue
        k = norm(nome)
        ex = areas.get(k)
        if ex is not None and (ex.get("is_main") or not _visivel(ex)):
            continue
        if ex is None and acao and acao != "criar":
            continue
        citadas.add(k)
        if acao == "apagar":
            apagadas.add(k)
            continue
        depois.setdefault(k, {})
        if ex is not None:
            for x in a.get("tirar_tabelas") or []:
                e = acha(_txt(x).strip())
                if e is not None:
                    depois[k].pop(pos[id(e)], None)
        for campo, dona in (("tabelas", True), ("tabelas_contexto", False)):
            for x in a.get(campo) or []:
                tn = _txt(x).strip()
                e = acha(tn) if tn else None
                if e is None or not _visivel(e):
                    continue
                i = pos[id(e)]
                depois[k][i] = True
                if dona and nome not in donas.get(i, []):
                    donas.setdefault(i, []).append(nome)
        c = _txt(a.get("cor")).strip().lower()
        if re.fullmatch(r"#[0-9a-f]{6}", c):
            cores.setdefault(c, {})[k] = nome
        ordem.setdefault(k, nome)
    for k in apagadas:
        depois.pop(k, None)
    # área de visão geral (um bom pedaço do modelo) não cobre ninguém e não é avisada como sobra
    visao = max(60, sum(1 for e in ents if _visivel(e)) // 4)
    quantas, em_alguma = {}, set()
    for m in depois.values():
        em_alguma.update(m)                     # "fica só na Main" olha todas, a visão geral inclusive
        if len(m) < visao:
            for i in m:
                quantas[i] = quantas.get(i, 0) + 1
    return {"depois": depois, "apagadas": apagadas, "citadas": citadas, "donas": donas, "cores": cores,
            "ordem": ordem, "quantas": quantas, "em_alguma": em_alguma, "visao": visao}


def avisos_areas(ents, areas, plano, rel, nome_ent):
    """O que a proposta inteira deixa torto — avisa, não recusa. Espelho de ImportarDocumentacao::avisosAreas()."""
    for k, nome in plano["ordem"].items():
        n = len(plano["depois"].get(k, ()))
        if n > AREA_MAX:
            rel.avisos.append(f"`SA «{nome}»` ends up with {n} tables — above the readable {AREA_MAX}; consider splitting it by module")
        elif 0 < n < AREA_MIN:
            rel.avisos.append(f"`SA «{nome}»` ends up with {n} table(s) — below the readable {AREA_MIN}; it may fit in a neighbouring area")
    grupos = {}
    for i, ns in plano["donas"].items():
        if len(ns) > 1:
            grupos.setdefault(" · ".join(ns), []).append(nome_ent(ents[i]))
    for ns, ts in grupos.items():
        rel.avisos.append(f"{len(ts)} table(s) in more than one proposed area ({ns}): {', '.join(ts)} — each table has "
                          f"one owner area; in the others, list it under context_tables")
    for c, ns in plano["cores"].items():
        if len(ns) > 1:
            rel.avisos.append(f"the color {c} repeats in: {' · '.join(ns.values())}")
    for k, sa in areas.items():
        if k in plano["citadas"] or sa.get("is_main") or not sa["_m"] or len(sa["_m"]) >= plano["visao"] or not _visivel(sa):
            continue
        if all(plano["quantas"].get(i, 0) >= 2 for i in sa["_m"]):
            rel.avisos.append(f"`SA «{sa['name']}»`: all its {len(sa['_m'])} tables are already in other areas with this "
                              f"proposal — if it was only a prefix area, propose deleting it (action \"delete\")")


def mesclar_areas(d, comp, rel, args, acha):
    """Subject areas (versão 3): espelho de ImportarDocumentacao::mesclarAreas() no Pull Schema.

    Este script NUNCA escreve subject area no arquivo: toda área é proposta, que o DBA marca no Pull Schema
    (⇩ Import doc, com o supplement.json). Aqui ela é conferida contra o modelo e vai para o relatório.
    Devolve as propostas (delta por área) para a seção de subject areas do relatório.
    """
    itens = comp.get("areas") or []
    if not isinstance(itens, list) or not itens:
        return []
    ents = d.get("entities") or []
    idx = {}
    for i, e in enumerate(ents):
        if e.get("id") is not None:
            idx.setdefault(int(e["id"]), i)
    pos = {id(e): i for i, e in enumerate(ents)}
    areas = {}
    for sa in d.get("subject_areas") or []:
        if isinstance(sa, dict) and sa.get("name"):
            areas.setdefault(norm(sa["name"]), dict(sa, _m={}))
    for lay in d.get("layouts") or []:
        k = norm(lay.get("subject_area"))
        if k not in areas or areas[k].get("is_main"):
            continue
        for m in lay.get("members") or []:
            if int(m.get("alias_seq") or 0) != 0:
                continue
            i = idx.get(int(m["entity_id"])) if m.get("entity_id") is not None else None
            if i is None:
                e = acha(str(m.get("entity") if m.get("entity") is not None else ""))
                i = pos[id(e)] if e is not None else None
            if i is not None:
                areas[k]["_m"][i] = True

    def nome_ent(e):
        return f"{e['owner']}.{e['physical_name']}" if e.get("owner") else e["physical_name"]

    plano = plano_areas(itens, areas, acha, pos, ents)
    deltas = []
    for a in itens:
        if not isinstance(a, dict):
            continue
        dl = uma_area(a, areas, plano, rel, args, acha, pos, ents, nome_ent)
        if dl is not None:
            deltas.append(dl)
    avisos_areas(ents, areas, plano, rel, nome_ent)
    # para o relatório: o tamanho com que cada área fica e as áreas de hoje que mais se parecem com ela
    for dl in deltas:
        k = norm(dl["area"])
        dl["tamanho"] = len(plano["depois"].get(k, ())) if not dl.get("apagar") else 0
        alvo_m = set(plano["depois"].get(k, {}))
        par = []
        if dl.get("criar") and alvo_m:
            for k2, sa in areas.items():
                if sa.get("is_main") or not sa["_m"] or k2 == k:
                    continue
                j = len(alvo_m & set(sa["_m"])) / len(alvo_m | set(sa["_m"]))
                if j >= 0.25:
                    par.append((round(j, 2), sa["name"]))
            par.sort(reverse=True)
        dl["parecidas"] = par[:3]
    return deltas


def uma_area(a, areas, plano, rel, args, acha, pos, ents, nome_ent):
    nome = junta_espacos(_txt(a.get("area")))[:TETO_NOME_AREA]
    alvo = f"SA «{nome or '?'}»"
    acao = _txt(a.get("acao")).strip().lower()
    if acao and acao not in ACOES_AREA:
        rel.recusas.append((alvo, f"invalid subject-area action {acao!r} (valid: {', '.join(ACOES_AREA)})"))
        return None
    if not nome:
        rel.recusas.append((alvo, "subject area without a name"))
        return None
    conf = a.get("confianca", "media")
    if conf not in CONFIANCAS:
        rel.avisos.append(f"`{alvo}`: unknown confidence {conf!r}, treated as medium")
    ex = areas.get(norm(nome))
    if ex is not None and ex.get("is_main"):
        rel.recusas.append((alvo, "the main subject area is never changed"))
        return None
    if ex is not None and not _visivel(ex):
        rel.recusas.append((alvo, "subject area hidden from the dictionary — not touched by AI"))
        return None
    if ex is None and acao and acao != "criar":
        rel.recusas.append((alvo, "subject area does not exist in the model (use create)"))
        return None
    criar = ex is None
    membros = ex["_m"] if ex else {}

    if acao == "apagar":
        todas = [nome_ent(ents[i]) for i in membros]
        orfas = [nome_ent(ents[i]) for i in membros if i not in plano["em_alguma"]]
        delta = {"area": ex["name"], "apagar": True, "criar": False, "nome_novo": None, "cor": None, "descricao": None,
                 "entram": [], "saem": todas, "contexto": [], "orfas": orfas}
        return propoe_area(delta, alvo, conf, rel, args)

    entram, contexto, ctx_todas = {}, {}, set()
    for campo, eh_ctx in (("tabelas", False), ("tabelas_contexto", True)):
        for x in a.get(campo) or []:
            tn = _txt(x).strip()
            if not tn:
                continue
            e = acha(tn)
            if e is None:
                rel.recusas.append((f"{alvo} · {tn}", "table does not exist in the model"))
                continue
            if not _visivel(e):
                rel.recusas.append((f"{alvo} · {tn}", "table hidden from the dictionary — not documented by AI"))
                continue
            i = pos[id(e)]
            if eh_ctx:
                ctx_todas.add(i)
            if i in membros or i in entram or i in contexto:
                continue
            (contexto if eh_ctx else entram)[i] = nome_ent(e)
    saem = {}
    if not criar:
        for x in a.get("tirar_tabelas") or []:
            e = acha(_txt(x).strip())
            if e is not None:
                i = pos[id(e)]
                if i in membros and i not in entram and i not in ctx_todas:
                    saem.setdefault(i, nome_ent(e))

    nome_novo = None
    rn = junta_espacos(_txt(a.get("renomear_para")))[:TETO_NOME_AREA]
    if not criar and rn and rn != ex["name"]:
        if norm(rn) in areas and norm(rn) != norm(ex["name"]):
            rel.recusas.append((alvo, f"another subject area already has the name {rn!r}"))
        else:
            nome_novo = rn

    cor = None
    c = _txt(a.get("cor")).strip()
    if c:
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", c):
            rel.recusas.append((alvo, f"invalid color {c!r} (use #RRGGBB)"))
        elif criar or c.lower() != _txt(ex.get("color")).lower():
            cor = c

    desc_atual = None if criar else ex.get("description")
    desc = None
    dd = a.get("descricao") if isinstance(a.get("descricao"), dict) else {}
    txt = _txt(dd.get("texto")).strip()
    ac = dd.get("acao", "preencher")
    if txt and ac != "manter":
        if ac not in ACOES:
            rel.recusas.append((alvo, f"unknown action {ac!r} (valid: {', '.join(sorted(ACOES))})"))
        elif vazio(desc_atual):
            desc = txt
        elif ac == "complementar":
            if norm(txt) not in norm(desc_atual):
                desc = desc_atual.rstrip() + "\n\n" + txt
        elif norm(txt) != norm(desc_atual):
            # numa área o current_text é opcional (a troca é sempre proposta, com o "hoje" ao lado na tela);
            # veio? então tem de conferir
            if ac == "corrigir" and "texto_atual" in dd and norm(dd.get("texto_atual")) != norm(desc_atual):
                rel.recusas.append((alvo, "correction NOT applied: the description changed since it was read "
                                          "(current_text does not match)"))
            else:
                desc = txt
        if desc is not None:
            desc = desc[:TETO_DESCRICAO]

    if not criar and not entram and not contexto and not saem and nome_novo is None and cor is None and desc is None:
        return None                                    # já está assim
    delta = {"area": nome if criar else ex["name"], "apagar": False, "criar": criar, "nome_novo": nome_novo,
             "cor": cor, "descricao": desc, "entram": list(entram.values()), "saem": list(saem.values()),
             "contexto": list(contexto.values()), "orfas": []}
    return propoe_area(delta, alvo, conf, rel, args)


def propoe_area(delta, alvo, conf, rel, args):
    resumo = resumo_area(delta)
    if conf == "baixa" and not args.incluir_baixa:
        rel.perguntas.append((alvo, resumo))
        return None
    rel.propostas.append((alvo, "subject area proposal — tick it in Pull Schema (⇩ Import doc); "
                                "this script never writes subject areas", resumo))
    return delta


def secao_areas(deltas):
    """A seção das subject areas no relatório: o resumo por ação, uma linha por área e, depois, cada área inteira
    (sem cortar lista nenhuma — é a lista que o DBA confere antes de marcar)."""
    n = {"create": 0, "update": 0, "delete": 0}
    for dl in deltas:
        n["delete" if dl.get("apagar") else "create" if dl.get("criar") else "update"] += 1
    L = ["## Subject areas — proposals (tick them in Pull Schema, ⇩ Import doc)\n",
         f"**{n['create']}** to create · **{n['update']}** to update · **{n['delete']}** to delete\n",
         "| area | action | tables after | in | context | out | most similar area today |",
         "|---|---|---|---|---|---|---|"]
    for dl in deltas:
        acao = "delete" if dl.get("apagar") else "create" if dl.get("criar") else "update"
        nome = dl["area"] + (f" → {dl['nome_novo']}" if dl.get("nome_novo") else "")
        par = ", ".join(f"{nm} ({j:.0%})" for j, nm in dl.get("parecidas") or [])
        depois = "—" if dl.get("apagar") else str(dl.get("tamanho", ""))
        L.append(f"| {nome.replace('|', '/')} | {acao} | {depois} | {len(dl['entram'])} | {len(dl.get('contexto') or [])} "
                 f"| {len(dl['saem'])} | {par.replace('|', '/')} |")
    L.append("")
    for dl in deltas:
        nome = dl["area"] + (f" → {dl['nome_novo']}" if dl.get("nome_novo") else "")
        L.append(f"### {nome}\n")
        if dl.get("apagar"):
            L.append(f"- **delete** — the tables stay in the model and in Main")
            if dl["saem"]:
                L.append(f"- tables in it ({len(dl['saem'])}): {', '.join(dl['saem'])}")
            if dl.get("orfas"):
                L.append(f"- left only in Main ({len(dl['orfas'])}): {', '.join(dl['orfas'])}")
            L.append("")
            continue
        L.append(f"- **{'create' if dl.get('criar') else 'update'}** — {dl.get('tamanho', '?')} table(s) after"
                 + (f" · color {dl['cor']}" if dl.get("cor") else ""))
        for rot, chave in (("in", "entram"), ("context (owned by another area)", "contexto"), ("out", "saem")):
            if dl.get(chave):
                L.append(f"- {rot} ({len(dl[chave])}): {', '.join(dl[chave])}")
        if dl.get("descricao"):
            L.append(f"- description: {dl['descricao']}")
        if dl.get("parecidas"):
            L.append("- similar areas today (Jaccard): " + ", ".join(f"{nm} ({j:.0%})" for j, nm in dl["parecidas"])
                     + " — if one of them is the same module, update it instead of creating")
        L.append("")
    return L


def mesmo_modelo(do_complemento, do_arquivo):
    """O nome do modelo no complemento confere com o do arquivo? Sem caixa e sem espaço nas pontas, e um pode começar
    pelo outro: o --nome deste script acrescenta ao nome ("WBC" → "WBC (teste A-b)"), e o par seguinte, que é certo,
    avisava "modelo trocado". Mesma regra do ImportarDocumentacao::mesmoModelo()."""
    a = str(do_complemento or "").strip().casefold()
    b = str(do_arquivo or "").strip().casefold()
    return a == b or (a != "" and b != "" and (a.startswith(b) or b.startswith(a)))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    # the Portuguese option names from before keep working
    ap.add_argument("modelo", metavar="model")
    ap.add_argument("complemento", metavar="supplement")
    ap.add_argument("--output", "--saida", dest="saida")
    ap.add_argument("--report", "--relatorio", dest="relatorio")
    ap.add_argument("--name", "--nome", dest="nome", help="renames the model in the file (useful when importing it as a new model)")
    ap.add_argument("--accept-corrections", "--aceitar-correcoes", dest="aceitar_correcoes", action="store_true")
    ap.add_argument("--include-low", "--incluir-baixa", dest="incluir_baixa", action="store_true")
    ap.add_argument("--force-names", "--forcar-nomes", dest="forcar_nomes", action="store_true")
    args = ap.parse_args()

    with open(args.modelo, encoding="utf-8") as f:
        d = json.load(f)
    args.lang = (d.get("model") or {}).get("base_lang") or "pt"
    if args.lang not in ROTULOS:
        args.lang = "pt"
    if d.get("format") not in ("pullschema/model", "er-setorial/model"):
        sys.exit("The first file is not a Pull Schema export.")
    with open(args.complemento, encoding="utf-8") as f:
        comp = json.load(f)
    comp = para_portugues(comp)
    if comp.get("formato") != "pullschema/complemento-doc":
        sys.exit("The second file is not a supplement (format = pullschema/doc-supplement).")
    if int(comp.get("versao") or 1) > VERSAO_MAX:
        sys.exit(f"The supplement is in version {comp.get('versao')} of the format, and this script reads up to {VERSAO_MAX}.")

    base = re.sub(r"(\.pullschema)?\.json$", "", args.modelo)
    saida = args.saida or base + ".completed.pullschema.json"
    relpath = args.relatorio or os.path.join(os.path.dirname(saida) or ".", "review-report.md")
    rel = Relatorio()

    if comp.get("modelo") and not mesmo_modelo(comp["modelo"], d["model"].get("name")):
        rel.avisos.append(f"the supplement says it belongs to model {comp['modelo']!r}, and the file is "
                          f"{d['model'].get('name')!r} — check that it is the right pair")

    args.langs_trad = idiomas_de_traducao(d.get("model") or {})
    rel.tr_idx = {}
    for t in d.get("translations") or []:
        k = chave_trad(t.get("object"), t.get("ref") or {}, t.get("field"), t.get("lang"))
        if k is not None and "value" in t:
            rel.tr_idx[k] = {"value": t.get("value"), "source": t.get("source") or "humana"}
    rel.tr_idx0 = dict(rel.tr_idx)
    trad = set()
    for t in d.get("translations") or []:
        if t.get("field") != "description":
            continue
        ref = t.get("ref") or {}
        if t.get("object") == "entity":
            trad.add(("entity", ref.get("table")))
        elif t.get("object") == "attribute":
            trad.add(("attribute", ref.get("table"), ref.get("column")))
        elif t.get("object") == "routine":
            trad.add(("routine", chave_rotina_trad(ref.get("type"), ref.get("owner"), ref.get("name"))))

    sem_caixa = str(d["model"].get("target_dbms") or "").lower() in SEM_CAIXA
    ch = lambda s: chave_nome(s, sem_caixa)
    por_nome, por_chave = {}, {}
    for e in d.get("entities", []):
        k = f"{e['owner']}.{e['physical_name']}" if e.get("owner") else e["physical_name"]
        por_nome.setdefault(k, e)
        por_nome.setdefault(e["physical_name"], e)
        if e.get("owner"):
            por_chave.setdefault((ch(e["owner"]), ch(e["physical_name"])), e)
        por_chave.setdefault((None, ch(e["physical_name"])), e)

    for t in comp.get("tabelas") or []:
        nome = (t.get("tabela") or "").strip()
        if t.get("owner"):
            nome = f"{t['owner']}.{nome}"
        e = por_nome.get(nome)
        if e is None:
            e = por_chave.get((ch(t["owner"]) if t.get("owner") else None, ch(t.get("tabela"))))
        if e is None:
            rel.recusas.append((nome or "?", "table does not exist in the model"))
            continue
        if not e.get("dd_visible", 1):
            rel.recusas.append((nome, "table hidden from the dictionary — not documented by AI"))
            continue
        conf = t.get("confianca", "media")
        antes = e.get("description")
        e["description"] = mesclar_descricao(antes, t.get("descricao"), nome, conf, rel, args, e.get("description_origin"))
        if e["description"] != antes:
            e["description_origin"] = origem_depois(antes, e["description"], e.get("description_origin"))
        if e["description"] != antes and ("entity", e["physical_name"]) in trad:
            rel.traducoes.add(nome)
            rel.trad_ref[nome] = ("entity", {"table": e["physical_name"]})
        nl = (t.get("nome_logico") or "").strip()
        if nl and nl != e.get("logical_name"):
            if conf == "baixa" and not args.incluir_baixa:
                rel.perguntas.append((nome, f"logical name: {nl}"))
            elif e.get("logical_name") in (None, "", e["physical_name"]) or args.forcar_nomes:
                rel.aplicados.append((nome, "logical name", f"{e.get('logical_name')} → {nl}"))
                e["logical_name"] = nl[:190]
            else:
                rel.propostas.append((nome, f"logical name already curated ({e.get('logical_name')!r})", nl))
        cols = {a["physical_name"]: a for a in e.get("attributes", [])}
        cols_chave = {}
        for a in e.get("attributes", []):
            cols_chave.setdefault(ch(a["physical_name"]), a)
        for c in t.get("colunas") or []:
            a = cols.get((c.get("coluna") or "").strip())
            if a is None:
                a = cols_chave.get(ch(c.get("coluna") or ""))
            if a is None:
                rel.recusas.append((f"{nome}.{c.get('coluna')}", "column does not exist in the table"))
                continue
            aplicar_coluna(e, a, c, rel, args, trad)
            traduzir(rel, args, f"{e['physical_name']}.{a['physical_name']}", "attribute",
                     {"table": e["physical_name"], "column": a["physical_name"]}, c.get("traducoes"), ("descricao", "nome_logico"))
        traduzir(rel, args, nome, "entity", {"table": e["physical_name"]}, t.get("traducoes"), ("descricao", "nome_logico"))

    # rotinas (versão 2): por tipo + owner + nome; sem owner, a primeira daquele tipo e nome
    rot_com, rot_sem = {}, {}
    ent_oculta = {str(e["id"]) for e in d.get("entities", []) if e.get("id") is not None and not e.get("dd_visible", 1)}
    for r in d.get("routines") or []:
        if r.get("owner"):
            rot_com.setdefault((r.get("kind"), ch(r["owner"]), ch(r.get("name"))), r)
        rot_sem.setdefault((r.get("kind"), ch(r.get("name"))), r)
    for rt in comp.get("rotinas") or []:
        tipo = str(rt.get("tipo") or "").strip().lower()
        nome = str(rt.get("rotina") or "").strip()
        dono = str(rt.get("owner") or "").strip()
        citado = f"{tipo or '?'} {dono + '.' if dono else ''}{nome or '?'}"
        if tipo not in TIPOS_ROTINA:
            rel.recusas.append((citado, f"invalid routine type (valid: {', '.join(sorted(TIPOS_ROTINA))})"))
            continue
        r = None
        if dono:
            r = rot_com.get((tipo, ch(dono), ch(nome)))
            # o modelo sem owner declarado (o comum no SQL Server: dbo implícito) aceita o owner citado
            if r is None and (rot_sem.get((tipo, ch(nome))) or {}).get("owner") in (None, ""):
                r = rot_sem.get((tipo, ch(nome)))
        else:
            r = rot_sem.get((tipo, ch(nome)))
        if r is None:
            rel.recusas.append((citado, "routine does not exist in the model"))
            continue
        alvo = f"{tipo} {r['owner'] + '.' if r.get('owner') else ''}{r['name']}"
        if not r.get("dd_visible", 1):
            rel.recusas.append((alvo, "routine hidden from the dictionary — not documented by AI"))
            continue
        # o trigger de uma tabela oculta é tão oculto quanto ela
        if tipo == "trigger" and r.get("trigger_entity_id") and str(r["trigger_entity_id"]) in ent_oculta:
            rel.recusas.append((alvo, "trigger on a hidden table — not documented by AI"))
            continue
        antes_rot = r.get("description")
        aplicar_rotina(r, rt, alvo, rel, args)
        ref_r = {"type": r.get("kind"), "name": r.get("name")}
        if r.get("owner"):
            ref_r["owner"] = r["owner"]
        traduzir(rel, args, alvo, "routine", ref_r, rt.get("traducoes"), ("descricao",))
        if r.get("description") != antes_rot and \
                ("routine", chave_rotina_trad(r.get("kind"), r.get("owner"), r.get("name"))) in trad:
            rel.traducoes.add(alvo)
            rel.trad_ref[alvo] = ("routine", ref_r)

    # subject areas (versão 3): a tabela citada como "owner.tabela" ou só o nome
    def acha(n):
        e = por_nome.get(n)
        if e is None and "." in n:
            o, t = n.split(".", 1)
            e = por_chave.get((ch(o), ch(t)))
        if e is None:
            e = por_chave.get((None, ch(n)))
        return e
    rel.areas = mesclar_areas(d, comp, rel, args, acha)

    if args.nome:
        d["model"]["name"] = args.nome[:120]

    # fica para trás só a tradução de um idioma que o complemento NÃO renovou (entrou ou já era igual)
    for alvo in list(rel.traducoes):
        obj, ref = rel.trad_ref.get(alvo, (None, {}))
        if obj is None:
            continue
        pref = chave_trad(obj, ref, "description", "")
        if not any(k.startswith(pref) and k[len(pref):] not in rel.tr_ok.get(pref, set()) for k in rel.tr_idx0):
            rel.traducoes.discard(alvo)

    # as traduções que entram ficam no arquivo, marcadas como de máquina (a segunda rodada as vê e não repete nada)
    for t in rel.traducoes_novas:
        nova = {"object": t["object"], "ref": t["ref"], "field": t["field"], "lang": t["lang"], "value": t["value"], "source": "ia"}
        lista = d.setdefault("translations", [])
        k = chave_trad(t["object"], t["ref"], t["field"], t["lang"])
        for x, velha in enumerate(lista):
            if chave_trad(velha.get("object"), velha.get("ref") or {}, velha.get("field"), velha.get("lang")) == k:
                lista[x] = nova
                break
        else:
            lista.append(nova)
    with open(saida, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    with open(relpath, "w", encoding="utf-8") as f:
        f.write(rel.md(d, comp, args, saida))
    print(f"{len(rel.aplicados)} applied, {len(rel.propostas)} proposal(s), {len(rel.perguntas)} question(s), "
          f"{len(rel.recusas)} refusal(s)")
    print(f"model:  {saida}")
    print(f"report: {relpath}")
    if rel.recusas:
        sys.exit(2)


if __name__ == "__main__":
    main()
