#!/usr/bin/env python3
"""
Mescla um complemento de documentação no modelo exportado do Pull Schema.

    python3 aplicar.py MODELO.pullschema.json COMPLEMENTO.json \
        [--saida MODELO.completado.pullschema.json] [--relatorio relatorio-revisao.md] \
        [--nome "nome do modelo ao importar"] [--aceitar-correcoes] [--incluir-baixa] [--forcar-nomes]

Por que a mescla é um script, e não o Claude editando o JSON à mão: o arquivo
tem MB, e as regras que protegem o trabalho do DBA precisam valer sempre do
mesmo jeito — não "na maioria das vezes". O Claude decide O QUE dizer (no
complemento); este script decide, de forma determinística, ONDE e SE entra.

As regras:
  · texto que já existe é do DBA (ou foi aceito por ele) e não se apaga:
    "preencher" só escreve em campo vazio (com texto, vira proposta);
    "complementar" acrescenta um parágrafo; "corrigir" troca o texto SÓ com --aceitar-correcoes e SÓ se o
    texto atual ainda for o que o complemento diz que era (senão alguém mexeu
    depois, e a correção vira só uma proposta no relatório);
  · confiança "baixa" não entra no modelo (a menos de --incluir-baixa): vira
    pergunta para o DBA no relatório;
  · nome lógico só entra onde ainda é igual ao físico (nunca foi curado);
  · classificação LGPD só entra onde está "nenhum";
  · tabela oculta no dicionário (dd_visible = 0) não é tocada;
  · tabela, coluna ou rotina que não existe no modelo é recusada e listada —
    é o sinal de que alguém (talvez o próprio Claude) leu errado; o nome casa
    sem olhar espaço nas pontas (o DDL do WBC trouxe colunas com espaço no fim)
    e, no SQL Server, sem olhar maiúsculas — mas o nome gravado é o do modelo;
  · rotinas (versão 2): procedure, function e trigger, casadas por tipo, nome e
    owner; parâmetros, retorno, o que lê e o que grava viram linhas rotuladas
    no fim da descrição, como os "Valores aceitos:" das colunas;
  · rodar duas vezes não duplica nada.

Só biblioteca padrão. Python 3.8+.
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
VERSAO_MAX = 2                     # 1 = tabelas e colunas; 2 = + rotinas
TIPOS_ROTINA = {"procedure", "function", "trigger"}
# campo do complemento → (rótulo da linha na descrição, nome do campo no relatório)
LINHAS_ROTINA = (("parametros", "Parâmetros:", "parâmetros"), ("retorno", "Retorna:", "retorno"),
                 ("le", "Lê:", "lê"), ("grava", "Grava:", "grava"))
# dialetos em que o nome não diferencia maiúsculas (a collation padrão do SQL Server)
SEM_CAIXA = {"sqlserver"}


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

    def md(self, d, comp, args, saida):
        m = d["model"]
        L = []
        L.append(f"# Revisão — documentação completada pelo código\n")
        L.append(f"- Modelo: **{m.get('name')}** ({m.get('target_dbms')}, idioma-base {m.get('base_lang') or 'pt'})")
        if comp.get("fonte"):
            L.append(f"- Código lido: {comp['fonte']}")
        L.append(f"- Arquivo para importar: `{os.path.basename(saida)}`")
        L.append(f"- Opções: correções {'aceitas' if args.aceitar_correcoes else 'só propostas'}, "
                 f"baixa confiança {'incluída' if args.incluir_baixa else 'fora do modelo'}\n")
        L.append(f"**{len(self.aplicados)}** alteração(ões) aplicada(s) · **{len(self.propostas)}** proposta(s) "
                 f"para decidir · **{len(self.perguntas)}** pergunta(s) ao DBA · **{len(self.recusas)}** recusa(s)\n")
        if self.recusas:
            L.append("## Recusado (não existe no modelo, oculto ou inválido)\n")
            for alvo, motivo in self.recusas:
                L.append(f"- `{alvo}` — {motivo}")
            L.append("")
        if self.propostas:
            L.append("## Para o DBA decidir (não aplicado)\n")
            for alvo, motivo, texto in self.propostas:
                L.append(f"- `{alvo}` — {motivo}\n  > {texto}")
            L.append("")
        if self.perguntas:
            L.append("## Perguntas (confiança baixa — o código sugere, mas não prova)\n")
            for alvo, texto in self.perguntas:
                L.append(f"- `{alvo}` — {texto}")
            L.append("")
        achados = comp.get("achados") or []
        if achados:
            L.append("## Achados do código (não mexem no modelo)\n")
            por_tipo = {}
            for a in achados:
                por_tipo.setdefault(a.get("tipo", "outro"), []).append(a)
            nomes = {"fk_implicita": "FKs implícitas (o código junta, o banco não declara)",
                     "divergencia": "Divergências entre a documentação e o código",
                     "candidato_check": "Candidatos a regra de validação / CHECK",
                     "coluna_sem_uso": "Colunas que o código não usa",
                     "segredo": "Segredos e credenciais",
                     "outro": "Outros"}
            for tipo, itens in por_tipo.items():
                L.append(f"### {nomes.get(tipo, tipo)}\n")
                for a in itens:
                    alvo = a.get("tabela", "?") + (f".{a['coluna']}" if a.get("coluna") else "")
                    ev = "; ".join(a.get("evidencias") or [])
                    L.append(f"- `{alvo}` — {a.get('texto', '')}" + (f"  \n  _evidência: {ev}_" if ev else ""))
                L.append("")
        if self.traducoes:
            L.append("## Traduções que ficaram para trás\n")
            L.append("O modelo tem descrições traduzidas destes objetos, e o texto-base mudou. "
                     "A tradução antiga continua lá: revise ou retraduza no app.\n")
            for t in sorted(self.traducoes):
                L.append(f"- `{t}`")
            L.append("")
        if self.avisos:
            L.append("## Avisos\n")
            L += [f"- {a}" for a in self.avisos]
            L.append("")
        L.append("## Aplicado\n")
        L.append("| objeto | campo | o que entrou |")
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
        rel.recusas.append((alvo, f"ação desconhecida {acao!r} (válidas: {', '.join(sorted(ACOES))})"))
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
            rel.aplicados.append((alvo, "descrição", texto))
            return texto
        confere = norm(prop.get("texto_atual")) == norm(atual)
        # texto escrito por IA (nossa ou de um agente) se corrige sem marcar; o do DBA, nunca
        de_maquina = origem in ORIGENS_MAQUINA and confere
        if not args.aceitar_correcoes and not de_maquina:
            rel.propostas.append((alvo, "correção da descrição atual (use --aceitar-correcoes para aplicar)", texto))
            return atual
        if not confere:
            rel.propostas.append((alvo, "correção NÃO aplicada: a descrição mudou desde a leitura "
                                        "(texto_atual não confere)", texto))
            return atual
        rel.aplicados.append((alvo, "descrição (corrigida; o texto era de IA)" if de_maquina and not args.aceitar_correcoes
                              else "descrição (corrigida)", texto))
        return texto
    # preencher / complementar
    if vazio(atual):
        rel.aplicados.append((alvo, "descrição", texto))
        return texto
    if norm(texto) in norm(atual):
        return atual                                  # já entrou numa rodada anterior
    if acao == "preencher":
        rel.propostas.append((alvo, "preencher só escreve em campo vazio, e este já tem texto "
                                    "(use complementar para acrescentar)", texto))
        return atual
    novo = atual.rstrip() + "\n\n" + texto
    rel.aplicados.append((alvo, "descrição (complemento)", texto))
    return novo


def linha_de_valores(valores):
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
    return f"{ROTULO_VALORES} " + "; ".join(partes) + "." if partes else ""


def linha_da_rotina(campo, v):
    """A linha rotulada de um campo da rotina, ou "" se não há o que dizer."""
    rotulo = dict((c, r) for c, r, _ in LINHAS_ROTINA)[campo]
    if campo == "parametros":
        partes = []
        for p in v if isinstance(v, list) else []:
            if not isinstance(p, dict):
                continue
            nome = str(p.get("nome", "")).strip()
            sig = " ".join(str(p.get("descricao", "")).split()).replace(";", ",").rstrip(".")
            if nome:
                partes.append(f"{nome} = {sig}" if sig else nome)
        return f"{rotulo} " + "; ".join(partes) + "." if partes else ""
    if campo == "retorno":
        t = " ".join(str(v or "").split()).rstrip(".")
        return f"{rotulo} {t}." if t else ""
    nomes = [str(x).strip() for x in (v if isinstance(v, list) else []) if str(x).strip()]
    return f"{rotulo} " + ", ".join(nomes) + "." if nomes else ""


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


def acrescentar_linha(novo, linha, rotulo, campo_rel, alvo, conf, rel, args):
    """Põe a linha rotulada no fim da descrição — uma vez só, como os valores aceitos."""
    if conf == "baixa" and not args.incluir_baixa:
        rel.perguntas.append((alvo, linha))
        return novo
    if rotulo.casefold() in norm(novo):
        if norm(linha) not in norm(novo):
            rel.propostas.append((alvo, f"a descrição já tem uma linha «{rotulo}»; a do código é diferente", linha))
        return novo
    rel.aplicados.append((alvo, campo_rel, linha))
    return (novo.rstrip() + "\n\n" + linha) if not vazio(novo) else linha


def aplicar_rotina(r, rt, alvo, rel, args):
    conf = rt.get("confianca", "media")
    if conf not in CONFIANCAS:
        rel.avisos.append(f"`{alvo}`: confiança {conf!r} desconhecida, tratada como média")
        conf = "media"
    antes = r.get("description")
    novo = mesclar_descricao(antes, rt.get("descricao"), alvo, conf, rel, args, r.get("description_origin"))
    for campo, rotulo, campo_rel in LINHAS_ROTINA:
        linha = linha_da_rotina(campo, rt.get(campo))
        if linha:
            novo = acrescentar_linha(novo, linha, rotulo, campo_rel, alvo, conf, rel, args)
    if novo != antes:
        if len(novo) > TETO_DESCRICAO:
            rel.avisos.append(f"`{alvo}`: descrição com {len(novo)} caracteres — longa para um dicionário")
        r["description_origin"] = origem_depois(antes, novo, r.get("description_origin"))
        r["description"] = novo


def aplicar_coluna(e, a, c, rel, args, trad):
    alvo = f"{e['physical_name']}.{a['physical_name']}"
    conf = c.get("confianca", "media")
    if conf not in CONFIANCAS:
        rel.avisos.append(f"`{alvo}`: confiança {conf!r} desconhecida, tratada como média")
        conf = "media"
    antes = a.get("description")
    novo = mesclar_descricao(antes, c.get("descricao"), alvo, conf, rel, args, a.get("description_origin"))
    if c.get("valores"):
        linha = linha_de_valores(c["valores"])
        if linha:
            if conf == "baixa" and not args.incluir_baixa:
                rel.perguntas.append((alvo, linha))
            elif ROTULO_VALORES.casefold() in norm(novo):
                if norm(linha) not in norm(novo):
                    rel.propostas.append((alvo, "a descrição já tem uma lista de valores; a do código é diferente", linha))
            else:
                novo = (novo.rstrip() + "\n\n" + linha) if not vazio(novo) else linha
                rel.aplicados.append((alvo, "valores aceitos", linha))
    if novo != antes:
        if len(novo) > TETO_DESCRICAO:
            rel.avisos.append(f"`{alvo}`: descrição com {len(novo)} caracteres — longa para um dicionário")
        a["description_origin"] = origem_depois(antes, novo, a.get("description_origin"))
        a["description"] = novo
        if ("attribute", e["physical_name"], a["physical_name"]) in trad:
            rel.traducoes.add(alvo)

    nl = (c.get("nome_logico") or "").strip()
    if nl and nl != a.get("logical_name"):
        if conf == "baixa" and not args.incluir_baixa:
            rel.perguntas.append((alvo, f"nome lógico: {nl}"))
        elif a.get("logical_name") in (None, "", a["physical_name"]) or args.forcar_nomes:
            rel.aplicados.append((alvo, "nome lógico", f"{a.get('logical_name')} → {nl}"))
            a["logical_name"] = nl[:190]
        else:
            rel.propostas.append((alvo, f"nome lógico já curado ({a.get('logical_name')!r}); o código sugere outro", nl))

    dp = c.get("dados_pessoais") or {}
    classe = (dp.get("classe") or "").strip()
    if classe:
        if classe not in CLASSES_LGPD:
            rel.recusas.append((alvo, f"classe LGPD {classe!r} não existe (válidas: {', '.join(sorted(CLASSES_LGPD))})"))
        elif conf == "baixa" and not args.incluir_baixa:
            rel.perguntas.append((alvo, f"dados pessoais: {classe} — {dp.get('finalidade', '')}"))
        elif (a.get("personal_data_class") or "nenhum") == "nenhum":
            if classe != "nenhum":
                a["personal_data_class"] = classe
                rel.aplicados.append((alvo, "classe LGPD", classe))
            fin = (dp.get("finalidade") or "").strip()
            if fin and vazio(a.get("personal_data_purpose")):
                a["personal_data_purpose"] = fin[:500]
                rel.aplicados.append((alvo, "finalidade LGPD", fin))
        elif a.get("personal_data_class") != classe:
            rel.propostas.append((alvo, f"classe LGPD já definida ({a['personal_data_class']}); o código sugere outra", classe))


def mesmo_modelo(do_complemento, do_arquivo):
    """O nome do modelo no complemento confere com o do arquivo? Sem caixa e sem espaço nas pontas, e um pode começar
    pelo outro: o --nome deste script acrescenta ao nome ("WBC" → "WBC (teste A-b)"), e o par seguinte, que é certo,
    avisava "modelo trocado". Mesma regra do ImportarDocumentacao::mesmoModelo()."""
    a = str(do_complemento or "").strip().casefold()
    b = str(do_arquivo or "").strip().casefold()
    return a == b or (a != "" and b != "" and (a.startswith(b) or b.startswith(a)))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("modelo")
    ap.add_argument("complemento")
    ap.add_argument("--saida")
    ap.add_argument("--relatorio")
    ap.add_argument("--nome", help="troca o nome do modelo no arquivo (útil ao importar como modelo novo)")
    ap.add_argument("--aceitar-correcoes", action="store_true")
    ap.add_argument("--incluir-baixa", action="store_true")
    ap.add_argument("--forcar-nomes", action="store_true")
    args = ap.parse_args()

    with open(args.modelo, encoding="utf-8") as f:
        d = json.load(f)
    if d.get("format") not in ("pullschema/model", "er-setorial/model"):
        sys.exit("O primeiro arquivo não é um export do Pull Schema.")
    with open(args.complemento, encoding="utf-8") as f:
        comp = json.load(f)
    if comp.get("formato") != "pullschema/complemento-doc":
        sys.exit("O segundo arquivo não é um complemento (formato = pullschema/complemento-doc).")
    if int(comp.get("versao") or 1) > VERSAO_MAX:
        sys.exit(f"O complemento está na versão {comp.get('versao')} do formato e este script lê até a {VERSAO_MAX}.")

    base = re.sub(r"(\.pullschema)?\.json$", "", args.modelo)
    saida = args.saida or base + ".completado.pullschema.json"
    relpath = args.relatorio or os.path.join(os.path.dirname(saida) or ".", "relatorio-revisao.md")
    rel = Relatorio()

    if comp.get("modelo") and not mesmo_modelo(comp["modelo"], d["model"].get("name")):
        rel.avisos.append(f"o complemento diz ser do modelo {comp['modelo']!r}, e o arquivo é "
                          f"{d['model'].get('name')!r} — confira se é o par certo")

    trad = set()
    for t in d.get("translations") or []:
        if t.get("field") != "description":
            continue
        ref = t.get("ref") or {}
        if t.get("object") == "entity":
            trad.add(("entity", ref.get("table")))
        elif t.get("object") == "attribute":
            trad.add(("attribute", ref.get("table"), ref.get("column")))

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
            rel.recusas.append((nome or "?", "tabela não existe no modelo"))
            continue
        if not e.get("dd_visible", 1):
            rel.recusas.append((nome, "tabela oculta no dicionário — não é documentada por IA"))
            continue
        conf = t.get("confianca", "media")
        antes = e.get("description")
        e["description"] = mesclar_descricao(antes, t.get("descricao"), nome, conf, rel, args, e.get("description_origin"))
        if e["description"] != antes:
            e["description_origin"] = origem_depois(antes, e["description"], e.get("description_origin"))
        if e["description"] != antes and ("entity", e["physical_name"]) in trad:
            rel.traducoes.add(nome)
        nl = (t.get("nome_logico") or "").strip()
        if nl and nl != e.get("logical_name"):
            if conf == "baixa" and not args.incluir_baixa:
                rel.perguntas.append((nome, f"nome lógico: {nl}"))
            elif e.get("logical_name") in (None, "", e["physical_name"]) or args.forcar_nomes:
                rel.aplicados.append((nome, "nome lógico", f"{e.get('logical_name')} → {nl}"))
                e["logical_name"] = nl[:190]
            else:
                rel.propostas.append((nome, f"nome lógico já curado ({e.get('logical_name')!r})", nl))
        cols = {a["physical_name"]: a for a in e.get("attributes", [])}
        cols_chave = {}
        for a in e.get("attributes", []):
            cols_chave.setdefault(ch(a["physical_name"]), a)
        for c in t.get("colunas") or []:
            a = cols.get((c.get("coluna") or "").strip())
            if a is None:
                a = cols_chave.get(ch(c.get("coluna") or ""))
            if a is None:
                rel.recusas.append((f"{nome}.{c.get('coluna')}", "coluna não existe na tabela"))
                continue
            aplicar_coluna(e, a, c, rel, args, trad)

    # rotinas (versão 2): por tipo + owner + nome; sem owner, a primeira daquele tipo e nome
    rot_com, rot_sem = {}, {}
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
            rel.recusas.append((citado, f"tipo de rotina inválido (válidos: {', '.join(sorted(TIPOS_ROTINA))})"))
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
            rel.recusas.append((citado, "rotina não existe no modelo"))
            continue
        alvo = f"{tipo} {r['owner'] + '.' if r.get('owner') else ''}{r['name']}"
        if not r.get("dd_visible", 1):
            rel.recusas.append((alvo, "rotina oculta no dicionário — não é documentada por IA"))
            continue
        aplicar_rotina(r, rt, alvo, rel, args)

    if args.nome:
        d["model"]["name"] = args.nome[:120]

    with open(saida, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    with open(relpath, "w", encoding="utf-8") as f:
        f.write(rel.md(d, comp, args, saida))
    print(f"{len(rel.aplicados)} aplicada(s), {len(rel.propostas)} proposta(s), {len(rel.perguntas)} pergunta(s), "
          f"{len(rel.recusas)} recusa(s)")
    print(f"modelo:    {saida}")
    print(f"relatório: {relpath}")
    if rel.recusas:
        sys.exit(2)


if __name__ == "__main__":
    main()
