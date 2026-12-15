# Controladoria: visão da equipe

Página estática e **só de leitura** para acompanhar filas de trabalho. É publicada pelo GitHub Pages. Este repositório é público e por isso contém **apenas código**: nenhum dado, nome, e-mail, matrícula ou segredo.

## Privacidade (LGPD)
- **Sem login, nada é exibido.** A página publicada é só a tela de entrada. Os dados ficam no banco e só são lidos depois da entrada, com o token de quem entrou.
- **Quem decide é o banco, não a página.** Toda tabela tem RLS. A leitura só é liberada para contas que estão numa lista de acessos. Uma conta que entrou mas não está na lista recebe zero linhas, mesmo chamando a API à mão. Sem login, a API responde "permissão negada".
- **A lista de acessos não guarda e-mails legíveis.** Ela guarda só um HMAC-SHA-256 do e-mail, com o segredo no cofre do banco. Ela é administrada fora daqui.
- **Só a chave publicável do Supabase** está em `config.js`. Essa chave é feita para ficar em páginas públicas e não dá acesso a nada sem as regras acima. Chave secreta e chave de cifra **nunca** entram neste repositório.
- **Sessão de 8 horas**, com botão de sair. Ao sair, a sessão local é apagada.
- **"Lembrar este computador"** (opcional, na entrada): aquele navegador fica conectado sem prazo, até ser desconectado no painel do administrador, até a pessoa sair ou até o e-mail sair da lista de acessos. A desconexão vale na hora: o banco recusa a sessão já no pedido seguinte. O banco guarda só o tipo de navegador e sistema (por exemplo "Chrome no Windows") e as datas. Não guarda nome do computador, IP nem e-mail legível.
- A página não usa cookies de terceiros nem analytics. A única biblioteca externa é a do Supabase, em versão fixa e conferida por hash (SRI). A política de conteúdo (CSP) bloqueia qualquer outra origem.
- `noindex, nofollow`: a página pede aos buscadores que não a indexem.

Os testes em `tests/` conferem essas regras a cada envio, pelo GitHub Actions. **Antes de qualquer commit, nunca inclua** capturas de tela, exportações, exemplos com dados reais ou arquivos `.env`.

## Arquivos
| Arquivo | O que é |
|---|---|
| `index.html` | estrutura e política de conteúdo |
| `app.js` | entrada, leitura e desenho |
| `estilo.css` | aparência (claro e escuro) |
| `config.js` | URL do projeto, chave publicável e tipo de entrada |

## Publicação
Settings → Pages → Deploy from a branch → `main` / raiz. No Supabase: Authentication → URL Configuration → coloque o endereço publicado em **Site URL** e em **Redirect URLs**.

## Entrada pela conta Microsoft (`login: "azure"`)
No Microsoft Entra, vá em Aplicativos → Registros de aplicativo → Novo registro:
1. Tipos de conta: **somente contas deste diretório organizacional**.
2. URI de redirecionamento (Web): `https://<projeto>.supabase.co/auth/v1/callback`.
3. Em Certificados e segredos → Novo segredo do cliente, copie o **Valor**.

No Supabase, vá em Authentication → Sign In / Providers → Azure. Informe:
- o ID do aplicativo;
- o valor do segredo;
- em Azure Tenant URL, `https://login.microsoftonline.com/<ID do diretório>`.

O segredo fica só no Supabase, nunca aqui.

## Entrada por código no e-mail (`login: "email"`)
Exige SMTP próprio no Supabase. O modelo do e-mail precisa mostrar o código (`{{ .Token }}`).

## Testes
```
python -m pip install pytest
python -m pytest -q
```

## Segurança da página

- Política de conteúdo sem estilos ou scripts embutidos, e conexão só com o projeto do Supabase.
- A página se apaga se for aberta dentro de outra (proteção contra clickjacking).
- O código de entrada só é enviado para contas já liberadas pelo administrador. Ninguém cria conta sozinho.
- As ações do GitHub ficam fixadas por commit, e o teste de privacidade lê os termos proibidos de um segredo do repositório (`PALAVRAS_PROIBIDAS`), para que a lista não fique pública.
