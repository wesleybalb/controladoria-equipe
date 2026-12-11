"""Regras de privacidade e segurança da página (ver README, seção Privacidade).

A segurança dos dados está no banco (RLS). Aqui se garante que o repositório público não
carrega segredos nem dados, que a página só lê, e que nada aparece antes da entrada.
"""

import re
import subprocess
from pathlib import Path

RAIZ = Path(__file__).parents[1]
HTML = (RAIZ / "index.html").read_text(encoding="utf-8")
APP = (RAIZ / "app.js").read_text(encoding="utf-8")
CONFIG = (RAIZ / "config.js").read_text(encoding="utf-8")
CSS = (RAIZ / "estilo.css").read_text(encoding="utf-8")
CODIGO = HTML + APP + CONFIG + CSS
PERMITIDOS = {
    ".gitignore", ".github/workflows/testes.yml", "README.md", "app.js", "config.js",
    "estilo.css", "index.html", "tests/test_pagina.py",
}  # fmt: skip


def _versionados() -> set[str]:
    saida = subprocess.run(
        ["git", "ls-files"], cwd=RAIZ, capture_output=True, text=True, check=True
    ).stdout
    return {linha for linha in saida.splitlines() if linha}


def test_repositorio_so_tem_codigo() -> None:
    """Nada de dados, planilhas, imagens ou .env no repositório público."""
    versionados = _versionados()
    assert versionados <= PERMITIDOS, versionados - PERMITIDOS


def test_sem_segredos() -> None:
    assert re.search(r'chavePublicavel: "sb_publishable_[\w-]+"', CONFIG)
    for proibido in ("sb_secret", "service_role", "eyJ", "CHAVE_MODELOS", "SUPABASE_CHAVE",
                     "password", "senha"):  # fmt: skip
        assert proibido.lower() not in CODIGO.lower(), proibido


def test_sem_dados_nem_identificacao_da_instituicao() -> None:
    """Nenhum e-mail, nome de domínio institucional ou endereço do Fluig no código."""
    todos = CODIGO + (RAIZ / "README.md").read_text(encoding="utf-8")
    assert not re.search(r"[\w.+-]+@[A-Za-z][\w-]*\.[A-Za-z]{2,}", CODIGO)  # e-mails
    for proibido in ("foa", "unifoa", "://fluig", "edu.br", "org.br", "matricula:"):
        assert proibido not in todos.lower(), proibido


def test_nada_aparece_sem_entrada() -> None:
    """A página publicada só tem a tela de entrada; os dados ficam escondidos e só são
    pedidos ao banco depois que a entrada é confirmada."""
    assert 'id="tela-dados" hidden' in HTML
    assert 'id="tela-negado" class="cartao centro" hidden' in HTML
    inicio = APP.index("async function iniciar()")
    corpo = APP[inicio : APP.index("\n}\n", inicio)]
    assert corpo.index("if (!session)") < corpo.index('db.rpc("controladoria_entrar")')
    assert 'if (error || liberado !== true) { mostrar("tela-negado"); return; }' in corpo
    assert corpo.index('mostrar("tela-negado")') < corpo.index("await carregar();")
    assert "carregar()" not in APP[: APP.index("async function iniciar()")]


def test_so_le() -> None:
    for escrita in (".insert(", ".update(", ".upsert(", ".delete("):
        assert escrita not in APP, escrita
    assert sorted(re.findall(r'db\.rpc\("(\w+)"', APP)) == [
        "controladoria_entrar", "controladoria_link_fluig",
    ]  # fmt: skip
    for fechada in ("controladoria_config", "controladoria_acessos", "controladoria_entradas"):
        assert fechada not in APP


def test_entrada_pela_microsoft_ou_codigo() -> None:
    assert 'provider: "azure"' in APP
    assert 'scopes: "openid email profile"' in APP
    assert "signInWithOtp" in APP
    assert "verifyOtp" in APP
    assert re.search(r'login: "(azure|email)"', CONFIG)
    assert 'flowType: "pkce"' in APP


def test_sessao_expira_em_8_horas_e_tem_sair() -> None:
    assert "const SESSAO_MAXIMA_MS = 8 * 60 * 60 * 1000;" in APP
    assert 'id="sair"' in HTML
    assert "db.auth.signOut()" in APP
    assert "localStorage.removeItem(CHAVE_ENTRADA);" in APP


def test_biblioteca_fixada_com_integridade() -> None:
    scripts = re.findall(r'<script src="([^"]+)"', HTML)
    externos = [s for s in scripts if s.startswith("http")]
    assert len(externos) == 1
    assert re.search(r"@\d+\.\d+\.\d+/", externos[0])
    assert re.search(r'integrity="sha384-[A-Za-z0-9+/=]+"', HTML)
    assert 'crossorigin="anonymous"' in HTML
    assert "<script>" not in HTML  # nenhum script embutido


def test_politica_de_conteudo_restrita() -> None:
    csp = re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"', HTML)
    assert csp
    regras = csp.group(1)
    assert "default-src 'none'" in regras
    assert "script-src 'self' https://cdn.jsdelivr.net;" in regras
    assert "'unsafe-eval'" not in regras
    assert "form-action 'none'" in regras
    assert 'name="robots" content="noindex, nofollow"' in HTML
    assert 'name="referrer" content="no-referrer"' in HTML


def test_escapa_o_que_vem_do_banco() -> None:
    assert "const esc = (v) =>" in APP
    assert 'if (!/^\\d+$/.test(n) || !prefixoFluig.startsWith("https://")) return esc(n);' in APP
    for campo in ("p.nome", "t.processo", "t.etapa_nome", "p.etapa_nome", "p.matricula"):
        for uso in re.findall(rf"\$\{{[^}}]*{re.escape(campo)}[^}}]*\}}", APP):
            assert "esc(" in uso, uso


def test_sair_limpa_o_que_estava_na_memoria() -> None:
    inicio = APP.index("async function sair()")
    corpo = APP[inicio : APP.index("\n}\n", inicio)]
    assert 'pessoas = []; aberta = null; prefixoFluig = "";' in corpo
    assert "location.replace(" in corpo
