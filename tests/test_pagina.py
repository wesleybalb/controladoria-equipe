"""Regras de privacidade e segurança da página (ver README, seção Privacidade).

A segurança dos dados está no banco (RLS). Aqui se garante que o repositório público não
carrega segredos nem dados, que a página só lê, e que nada aparece antes da entrada.
"""

import os
import re
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).parents[1]
HTML = (RAIZ / "index.html").read_text(encoding="utf-8")
APP = (RAIZ / "app.js").read_text(encoding="utf-8")
CONFIG = (RAIZ / "config.js").read_text(encoding="utf-8")
CSS = (RAIZ / "estilo.css").read_text(encoding="utf-8")
CODIGO = HTML + APP + CONFIG + CSS
PERMITIDOS = {
    ".gitignore", ".github/workflows/testes.yml", ".github/dependabot.yml", "README.md",
    "app.js", "config.js",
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


def _palavras_proibidas() -> list[str]:
    """Termos que identificam a instituição ou pessoas. Ficam num segredo do GitHub Actions
    (PALAVRAS_PROIBIDAS, separados por vírgula), nunca neste repositório público."""
    return [p.strip().lower() for p in os.environ.get("PALAVRAS_PROIBIDAS", "").split(",") if p.strip()]


def test_sem_emails_nem_documentos() -> None:
    """Nenhum e-mail, CPF ou CNPJ em lugar nenhum do repositório."""
    todos = CODIGO + (RAIZ / "README.md").read_text(encoding="utf-8")
    assert not re.search(r"[\w.+-]+@[A-Za-z][\w-]*\.[A-Za-z]{2,}", CODIGO)  # e-mails
    assert not re.search(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b", todos)  # CPF
    assert not re.search(r"\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b", todos)  # CNPJ


def test_sem_identificacao_da_instituicao() -> None:
    """No CI o segredo é obrigatório; fora dele, o teste roda se a variável existir."""
    palavras = _palavras_proibidas()
    if not palavras:
        assert not os.environ.get("CI"), "defina o segredo PALAVRAS_PROIBIDAS no repositório"
        pytest.skip("PALAVRAS_PROIBIDAS não definida neste computador")
    for arquivo in _versionados():
        texto = (RAIZ / arquivo).read_text(encoding="utf-8").lower()
        for palavra in palavras:
            assert not re.search(rf"(?<![a-z0-9]){re.escape(palavra)}(?![a-z0-9])", texto), arquivo


def test_nada_aparece_sem_entrada() -> None:
    """A página publicada só tem a tela de entrada; os dados ficam escondidos e só são
    pedidos ao banco depois que a entrada é confirmada."""
    assert 'id="tela-dados" hidden' in HTML
    assert 'id="tela-negado" class="cartao centro" hidden' in HTML
    inicio = APP.index("async function iniciar()")
    corpo = APP[inicio : APP.index("\n}\n", inicio)]
    assert corpo.index("if (!session)") < corpo.index('db.rpc("controladoria_entrar")')
    assert "if (error || liberado !== true) {" in corpo
    assert corpo.index("if (error || liberado !== true) {") < corpo.index('mostrar("tela-negado");')
    assert corpo.index('mostrar("tela-negado")') < corpo.index("await carregar();")
    assert "carregar()" not in APP[: APP.index("async function iniciar()")]


def test_so_le() -> None:
    for escrita in (".insert(", ".update(", ".upsert(", ".delete("):
        assert escrita not in APP, escrita
    assert sorted(re.findall(r'db\.rpc\("(\w+)"', APP)) == [
        "controladoria_entrar", "controladoria_lembrar", "controladoria_link_fluig",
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
    assert "localStorage.removeItem(CHAVE_LEMBRADO);" in APP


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
    assert "style-src 'self';" in regras
    assert "'unsafe-eval'" not in regras
    assert "'unsafe-inline'" not in regras
    assert "*" not in regras  # nenhum curinga: só o projeto do Supabase
    assert "connect-src https://" in regras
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


def test_lembrar_este_computador() -> None:
    """Opcional; sem prazo só no computador lembrado; desconexão no painel derruba a página."""
    assert '<input type="checkbox" id="lembrar">' in HTML
    assert "Não marque em computador compartilhado." in HTML
    assert 'if (localStorage.getItem(CHAVE_LEMBRADO) === "1") return false;' in APP
    assert 'db.rpc("controladoria_lembrar", {p_navegador: navegadorResumo()})' in APP
    assert 'if (localStorage.getItem(CHAVE_LEMBRADO) === "1") { await sair(); return; }' in APP
    inicio = APP.index("async function iniciar()")
    corpo = APP[inicio : APP.index("\n}\n", inicio)]
    assert corpo.index('db.rpc("controladoria_entrar")') < corpo.index("controladoria_lembrar")


def test_resumo_do_navegador_nao_identifica_a_pessoa() -> None:
    inicio = APP.index("function navegadorResumo()")
    corpo = APP[inicio : APP.index("\n}\n", inicio)]
    assert "navigator.userAgent" in corpo
    for proibido in ("hardwareConcurrency", "deviceMemory", "canvas", "screen.", "language",
                     "platform", "fingerprint"):  # fmt: skip
        assert proibido not in corpo, proibido


def test_sem_estilo_embutido() -> None:
    """Com style-src 'self', nada pode depender de style="..." (seria bloqueado)."""
    assert "style=" not in APP
    assert "style=" not in HTML


def test_nao_roda_dentro_de_outra_pagina() -> None:
    assert "if (window.top !== window.self) {" in APP
    assert APP.index("window.top !== window.self") < APP.index("createClient(")


def test_codigo_so_para_conta_ja_liberada() -> None:
    """Quem não foi liberado pelo administrador não recebe código nem ganha conta."""
    assert "shouldCreateUser: false" in APP
    assert "shouldCreateUser: true" not in APP


def test_acoes_do_github_fixadas_por_commit() -> None:
    fluxo = (RAIZ / ".github" / "workflows" / "testes.yml").read_text(encoding="utf-8")
    usos = re.findall(r"uses: (\S+)", fluxo)
    assert usos
    for uso in usos:
        assert re.search(r"@[0-9a-f]{40}$", uso), uso
    assert "persist-credentials: false" in fluxo
    assert "permissions:\n  contents: read" in fluxo
    assert re.search(r'pytest==\d+\.\d+\.\d+', fluxo)


def test_pedido_de_codigo_nao_revela_quem_tem_acesso() -> None:
    """A resposta é a mesma com e-mail liberado ou não (sem error.message na tela)."""
    inicio = APP.index("async function pedirCodigo")
    corpo = APP[inicio : APP.index("async function confirmarCodigo")]
    assert "error.message" not in corpo
    assert "error ?" not in corpo
